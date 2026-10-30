"""ASGI Host for Account's necessary pre-auth and session boundary."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs

from contexture import Principal
from contexture.core.principal import bound
from contexture.web import WebRequest

from oc_app.modules.account.api import AccountAPI

from oc_app.platform.http import BearerAuthenticator
from .account_session_config import secret_from_environment, ttl_from_environment
from .identity_assertion import IdentityAssertionVerifier


_MAX_BODY = 16 * 1024
_MAX_FAILURES = 8
_WINDOW_SECONDS = 300
_MAX_SOURCES = 1024


async def _json(
    send: Any,
    status: int,
    value: object,
    *,
    headers: tuple[tuple[bytes, bytes], ...] = (),
) -> None:
    body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [
            (b"content-type", b"application/json; charset=utf-8"),
            (b"cache-control", b"no-store"),
            (b"content-length", str(len(body)).encode()),
            *headers,
        ],
    })
    await send({"type": "http.response.body", "body": body})


def _headers(scope: dict) -> dict[str, str]:
    return {
        bytes(key).decode("latin-1").lower(): bytes(value).decode("latin-1")
        for key, value in scope.get("headers") or ()
    }


def _request(scope: dict) -> WebRequest:
    return WebRequest(
        method=str(scope.get("method") or "GET").upper(),
        path=str(scope.get("path") or "/"),
        headers=_headers(scope),
        query={
            key: tuple(values)
            for key, values in parse_qs(
                bytes(scope.get("query_string") or b"").decode("utf-8"),
                keep_blank_values=True,
            ).items()
        },
    )


def _invoke_as(principal: Principal, operation: Any) -> Any:
    """Bind the verified request principal for Account application policy."""
    with bound(principal):
        return operation()


def _service_error_status(error: Exception) -> int:
    """Map stable application reason codes without importing owner internals."""

    reason = str(error)
    if isinstance(error, PermissionError):
        return 404 if reason == "project_not_found" else 403
    if isinstance(error, RuntimeError):
        if (error.__class__.__name__ == "AuthorizationUnavailable"
                or reason in {"authorization_authority_inactive", "authorization_unavailable"}):
            return 503
        return 422
    if reason.endswith("_conflict") or reason.startswith("last_"):
        return 409
    if reason.endswith("_not_found"):
        return 404
    return 422


async def _body(receive: Any) -> dict:
    raw = bytearray()
    while True:
        message = await receive()
        if message.get("type") != "http.request":
            continue
        raw.extend(message.get("body") or b"")
        if len(raw) > _MAX_BODY:
            raise ValueError("body_too_large")
        if not message.get("more_body"):
            break
    try:
        value = json.loads(raw or b"{}")
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("invalid_body") from error
    if not isinstance(value, dict):
        raise ValueError("invalid_body")
    return value


@dataclass(slots=True)
class LoginThrottle:
    failures: dict[str, tuple[int, float]] = field(default_factory=dict)

    def blocked_for(self, source: str, now: float) -> int:
        count, started = self.failures.get(source, (0, now))
        if now - started >= _WINDOW_SECONDS:
            self.failures.pop(source, None)
            return 0
        if count < _MAX_FAILURES:
            return 0
        return max(1, int(_WINDOW_SECONDS - (now - started)))

    def fail(self, source: str, now: float) -> None:
        if len(self.failures) >= _MAX_SOURCES and source not in self.failures:
            oldest = min(self.failures, key=lambda key: self.failures[key][1])
            self.failures.pop(oldest, None)
        count, started = self.failures.get(source, (0, now))
        if now - started >= _WINDOW_SECONDS:
            count, started = 0, now
        self.failures[source] = (count + 1, started)

    def reset(self, source: str) -> None:
        self.failures.pop(source, None)


@dataclass(slots=True)
class AccountHttpApplication:
    authenticate: BearerAuthenticator
    account_api: AccountAPI
    access_administration: Any | None = None
    project_access_administration: Any | None = None
    access_resolver: Any | None = None
    throttle: LoginThrottle = field(default_factory=LoginThrottle)
    device_start_throttle: LoginThrottle = field(default_factory=LoginThrottle)
    recovery_throttle: LoginThrottle = field(default_factory=LoginThrottle)
    session_secret: str = field(default_factory=secret_from_environment, repr=False)
    session_ttl: int = field(default_factory=ttl_from_environment)
    identity_assertions: IdentityAssertionVerifier = field(default_factory=lambda:
        IdentityAssertionVerifier(
            secret=os.environ.get("OC_IDENTITY_ASSERTION_SECRET", ""),
            issuer=os.environ.get("OC_IDENTITY_ISSUER", "https://api.workos.com/"),
        )
    )

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            raise RuntimeError("AccountHttpApplication supports ASGI http scopes")
        method = str(scope.get("method") or "GET").upper()
        path = str(scope.get("path") or "/")
        source = str((scope.get("client") or ("unknown", 0))[0])

        # Hash-only admission data is safe for the exposed Gateway to cache;
        # it contains no plaintext credential and Account remains its owner.
        if method == "GET" and path in {"/admission", "/v1/account/admission"}:
            await _json(send, 200, self.account_api.public_admission())
            return

        if method == "POST" and path == "/v1/account/identity-session":
            if not self.session_secret:
                await _json(send, 503, {"error": "account_session_not_configured"})
                return
            try:
                identity = self.identity_assertions.verify(await _body(receive))
                result = self.account_api.authenticate_identity(**identity)
            except ValueError as error:
                await _json(send, 400, {"error": str(error)})
                return
            except RuntimeError as error:
                await _json(send, 503, {"error": str(error)})
                return
            if result.get("ok") is not True:
                status = 403 if result.get("error") in {
                    "identity_not_linked", "identity_not_active",
                } else 409
                await _json(send, status, result)
                return
            account = result["account"]
            token = self.account_api.issue_session(
                account, secret=self.session_secret, ttl_seconds=self.session_ttl,
            )
            await _json(send, 200, {
                "ok": True,
                "account": account,
                "session_token": token,
                "expires_in": self.session_ttl,
            })
            return

        recovery_paths = {
            "/v1/account/password-reset-requests",
            "/v1/account/password-reset",
            "/v1/account/owner-bootstrap/status",
            "/v1/account/owner-bootstrap",
        }
        if method == "POST" and path in recovery_paths:
            now = time.monotonic()
            wait = self.recovery_throttle.blocked_for(source, now)
            if wait:
                await _json(send, 429, {"error": "too_many_attempts", "retry_after_sec": wait},
                            headers=((b"retry-after", str(wait).encode()),))
                return
            try:
                body = await _body(receive)
                if path.endswith("/password-reset-requests"):
                    # Count every request so unknown IDs cannot be used for free
                    # ledger/CPU amplification. The response remains neutral.
                    self.recovery_throttle.fail(source, now)
                    self.account_api.request_password_reset(str(body.get("user_id") or ""))
                    await _json(send, 202, {"ok": True, "accepted": True})
                    return
                if path.endswith("/owner-bootstrap/status"):
                    result = self.account_api.owner_bootstrap_status(str(body.get("code") or ""))
                    await _json(send, 200, result)
                    return
                if not self.session_secret:
                    await _json(send, 503, {"error": "account_session_not_configured"})
                    return
                if path.endswith("/owner-bootstrap"):
                    result = self.account_api.activate_owner_bootstrap(
                        str(body.get("code") or ""),
                        str(body.get("user_id") or ""),
                        str(body.get("display_name") or ""),
                        str(body.get("password") or ""),
                    )
                else:
                    result = self.account_api.reset_password(
                        str(body.get("code") or ""), str(body.get("password") or "")
                    )
            except ValueError as error:
                self.recovery_throttle.fail(source, now)
                await _json(send, 413 if str(error) == "body_too_large" else 400,
                            {"error": str(error)})
                return
            except RuntimeError as error:
                self.recovery_throttle.fail(source, now)
                await _json(send, 422, {"error": str(error)})
                return
            if result.get("ok") is not True:
                self.recovery_throttle.fail(source, now)
                await _json(send, 400, result)
                return
            account = result["user"]
            if self.access_administration is not None:
                try:
                    self.access_administration.reconcile_account(account)
                except (ValueError, RuntimeError, PermissionError) as error:
                    await _json(send, _service_error_status(error), {"error": str(error)})
                    return
            token = self.account_api.issue_session(
                account, secret=self.session_secret, ttl_seconds=self.session_ttl,
            )
            self.recovery_throttle.reset(source)
            await _json(send, 200, {
                "ok": True,
                "account": account,
                "session_token": token,
                "expires_in": self.session_ttl,
                **({"lifecycle_receipt": result["lifecycle_receipt"]}
                   if "lifecycle_receipt" in result else {}),
            })
            return

        if method == "POST" and path in {
            "/v1/account/authenticate", "/v1/account/activate",
        }:
            now = time.monotonic()
            wait = self.throttle.blocked_for(source, now)
            if wait:
                await _json(send, 429, {"error": "too_many_attempts", "retry_after_sec": wait},
                            headers=((b"retry-after", str(wait).encode()),))
                return
            secret = self.session_secret
            if not secret:
                await _json(send, 503, {"error": "account_session_not_configured"})
                return
            try:
                body = await _body(receive)
            except ValueError as error:
                await _json(send, 413 if str(error) == "body_too_large" else 400,
                            {"error": str(error)})
                return

            if path.endswith("/authenticate"):
                result = self.account_api.authenticate_account(
                    str(body.get("user_id", "")),
                    str(body.get("password", "")),
                    record_login=True,
                )
                if result.get("ok") is not True:
                    self.throttle.fail(source, now)
                    await _json(send, 401, {"ok": False, "error": "bad_credentials"})
                    return
                account = result["account"]
            else:
                activate = (
                    self.access_administration.activate_account
                    if self.access_administration is not None
                    else self.account_api.activate_account
                )
                try:
                    result = activate(str(body.get("code", "")), str(body.get("password", "")))
                except (ValueError, RuntimeError, PermissionError) as error:
                    await _json(send, _service_error_status(error), {"error": str(error)})
                    return
                if result.get("ok") is not True:
                    self.throttle.fail(source, now)
                    await _json(send, 400, result)
                    return
                account = result["user"]

            ttl = self.session_ttl
            token = self.account_api.issue_session(
                account, secret=secret, ttl_seconds=ttl
            )
            self.throttle.reset(source)
            await _json(send, 200, {
                "ok": True,
                "account": account,
                "session_token": token,
                "expires_in": ttl,
            })
            return

        # Device enrollment begins without a credential: the whole purpose of
        # this protocol is to obtain the first machine credential.  The browser
        # returns a one-time code and the originating machine exchanges it with
        # its PKCE verifier; there is no anonymous polling surface.
        device_root = "/v1/account/device-authorizations"
        if method == "POST" and path in {device_root, device_root + "/exchange"}:
            if path == device_root:
                now = time.monotonic()
                wait = self.device_start_throttle.blocked_for(source, now)
                if wait:
                    await _json(
                        send, 429,
                        {"error": "too_many_attempts", "retry_after_sec": wait},
                        headers=((b"retry-after", str(wait).encode()),),
                    )
                    return
                # The same bounded-window primitive counts successful starts
                # here: unlike password auth, the protected resource is ledger
                # capacity rather than a guessable secret.
                self.device_start_throttle.fail(source, now)
            try:
                body = await _body(receive)
                if path == device_root:
                    result = self.account_api.start_device_authorization(
                        agent=str(body.get("agent") or ""),
                        machine_ref=str(body.get("machine_ref") or ""),
                        machine_label=str(body.get("machine_label") or ""),
                        code_challenge=str(body.get("code_challenge") or ""),
                        project_hint=(
                            str(body["project_hint"])
                            if body.get("project_hint") is not None else None
                        ),
                    )
                    verification = os.environ.get(
                        "OC_DEVICE_VERIFICATION_URL",
                        "https://oc.enjoyapier.cloud/link",
                    ).rstrip("/")
                    result["verification_uri"] = verification
                    result["verification_uri_complete"] = (
                        verification + "?request=" + result["user_code"]
                    )
                    await _json(send, 201, result)
                    return
                result = self.account_api.exchange_device_authorization(
                    str(body.get("authorization_code") or ""),
                    str(body.get("code_verifier") or ""),
                )
            except ValueError as error:
                await _json(send, 422, {"error": str(error)})
                return
            except RuntimeError as error:
                await _json(send, 503, {"error": str(error)})
                return
            if result.get("ok") is True:
                await _json(send, 200, result)
            else:
                await _json(send, 400, result)
            return

        principal = await self.authenticate(_request(scope))
        if principal is None:
            await _json(send, 401, {"error": "unauthorized"})
            return
        account = self.account_api.get_account(principal.subject)
        if account is None:
            await _json(send, 401, {"error": "unauthorized"})
            return
        credential_kind = str(principal.claims.get("credential_kind") or "")
        account_session = credential_kind == "account_session"
        client_manager = credential_kind == "client" and "client:manage" in principal.scopes
        credential_manager = account_session or client_manager
        access_context = None
        if self.access_resolver is not None:
            try:
                access_context = self.access_resolver(principal.subject, principal)
            except PermissionError as error:
                await _json(send, 403, {"error": str(error)})
                return
            except RuntimeError as error:
                await _json(send, 503, {"error": str(error)})
                return
        effective_permissions = set(
            access_context.capabilities if access_context is not None
            else account.get("effective_permissions") or ()
        )
        account_manager = "account.manage" in effective_permissions
        device_detail = (
            path[len(device_root) + 1:]
            if path.startswith(device_root + "/") and path != device_root + "/exchange"
            else None
        )
        if device_detail is not None and method in {"GET", "POST"}:
            if not account_session:
                await _json(send, 403, {"error": "account_session_required"})
                return
            if method == "GET":
                result = self.account_api.get_device_authorization(device_detail)
            else:
                result = self.account_api.approve_device_authorization(
                    device_detail, owner=principal.subject
                )
            await _json(send, 200 if result.get("ok") else 404, result)
            return
        if method == "POST" and path == "/v1/bootstrap/sessions":
            if not account_session:
                await _json(send, 403, {"error": "account_session_required"})
                return
            try:
                body = await _body(receive)
                result = self.account_api.issue_credential(
                    str(body.get("label") or "bootstrap"), owner=principal.subject,
                    engine=str(body.get("engine") or "cc"), kind="bootstrap",
                    ttl_seconds=int(body.get("ttl_seconds") or 900),
                )
            except (ValueError, PermissionError) as error:
                await _json(send, 422, {"error": str(error)})
                return
            await _json(send, 201, result)
            return
        if method == "GET" and path == "/v1/account/hands":
            if not credential_manager:
                await _json(send, 403, {"error": "credential_manager_required"})
                return
            await _json(send, 200, {"ok": True, "hands": self.account_api.list_credentials(principal.subject)})
            return
        if method == "POST" and path == "/v1/account/hands":
            if not credential_manager:
                await _json(send, 403, {"error": "credential_manager_required"})
                return
            try:
                body = await _body(receive)
                result = self.account_api.issue_credential(
                    str(body.get("label") or ""), owner=principal.subject,
                    engine=str(body.get("engine") or "cc"), kind="hand"
                )
            except (ValueError, PermissionError) as error:
                await _json(send, 422, {"error": str(error)})
                return
            await _json(send, 201, result)
            return
        if method == "POST" and path == "/v1/account/architecture-credentials":
            if not credential_manager or "architecture.use" not in effective_permissions:
                await _json(send, 403, {
                    "error": "permission_required", "permission": "architecture.use",
                })
                return
            try:
                body = await _body(receive)
                result = self.account_api.issue_credential(
                    str(body.get("label") or ""), owner=principal.subject,
                    engine=str(body.get("engine") or "cc"), kind="architecture",
                )
            except (ValueError, PermissionError) as error:
                await _json(send, 422, {"error": str(error)})
                return
            await _json(send, 201, result)
            return
        if method == "POST" and path == "/v1/account/client-credentials":
            if not account_session:
                await _json(send, 403, {"error": "account_session_required"})
                return
            try:
                body = await _body(receive)
                result = self.account_api.issue_credential(
                    str(body.get("label") or ""), owner=principal.subject,
                    engine="client", kind="client",
                )
            except (ValueError, PermissionError) as error:
                await _json(send, 422, {"error": str(error)})
                return
            await _json(send, 201, result)
            return
        prefix = "/v1/account/hands/"
        if method == "DELETE" and path.startswith(prefix):
            if not credential_manager:
                await _json(send, 403, {"error": "credential_manager_required"})
                return
            label = path[len(prefix):]
            found = self.account_api.revoke_credential(label, owner=principal.subject, kind="hand")
            await _json(send, 200 if found else 404,
                        {"ok": True} if found else {"error": "not_found"})
            return
        prefix = "/v1/account/credentials/"
        if method == "DELETE" and path.startswith(prefix):
            if not credential_manager:
                await _json(send, 403, {"error": "credential_manager_required"})
                return
            relative = path[len(prefix):].split("/", 1)
            if len(relative) != 2 or relative[0] not in {
                "hand", "architecture", "client"
            }:
                await _json(send, 404, {"error": "not_found"})
                return
            kind, label = relative
            found = self.account_api.revoke_credential(
                label, owner=principal.subject, kind=kind,
            )
            await _json(send, 200 if found else 404,
                        {"ok": True} if found else {"error": "not_found"})
            return

        # Machine workloads have their own explicit protocol surfaces.  They do
        # not inherit Account introspection merely because the bearer verifier
        # can identify their owner.
        if credential_kind in {"client", "bootstrap"}:
            await _json(send, 403, {"error": "workload_endpoint_forbidden"})
            return

        if method == "GET" and path == "/v1/account/self":
            account_view = dict(account)
            if access_context is not None:
                account_view.update({
                    "role": "owner" if access_context.tenant_role == "owner" else "member",
                    "tenant_role": access_context.tenant_role,
                    "effective_permissions": sorted(access_context.capabilities),
                    "permission_revision": access_context.permission_revision,
                    "access_revision": access_context.membership_revision,
                })
            await _json(send, 200, {
                "ok": True,
                "account": account_view,
                "projects": sorted(
                    grant.scope_ref.removeprefix("project://")
                    for grant in (access_context.scope_grants if access_context else ())
                    if grant.scope_kind == "project"
                ) if access_context is not None else list(principal.claims.get("projects") or ()),
            })
            return
        if method == "GET" and path == "/v1/account/projects":
            await _json(send, 200, {
                "ok": True,
                "projects": sorted(
                    grant.scope_ref.removeprefix("project://")
                    for grant in (access_context.scope_grants if access_context else ())
                    if grant.scope_kind == "project"
                ) if access_context is not None else list(principal.claims.get("projects") or ()),
            })
            return
        if method == "GET" and path == "/v1/account/access":
            if self.access_administration is None:
                await _json(send, 503, {"error": "authorization_unavailable"})
                return
            await _json(send, 200, _invoke_as(principal, self.access_administration.my_access))
            return
        project_access_prefix = "/v1/account/project-access/"
        if path.startswith(project_access_prefix):
            if self.project_access_administration is None:
                await _json(send, 503, {"error": "authorization_unavailable"})
                return
            relative = path[len(project_access_prefix):].split("/")
            if len(relative) != 2 or relative[1] != "members" or not relative[0]:
                await _json(send, 404, {"error": "not_found"})
                return
            project_id = relative[0]
            try:
                if method == "GET":
                    result = _invoke_as(
                        principal,
                        lambda: self.project_access_administration.list_members(project_id),
                    )
                elif method in {"POST", "DELETE"}:
                    body = await _body(receive)
                    if method == "DELETE" or body.get("status") == "removed":
                        result = _invoke_as(
                            principal,
                            lambda: self.project_access_administration.remove_member(
                                project_id, str(body.get("principal_id") or ""),
                                expected_revision=int(body.get("expected_revision") or 0),
                            ),
                        )
                    else:
                        expected = body.get("expected_revision")
                        result = _invoke_as(
                            principal,
                            lambda: self.project_access_administration.set_member(
                                project_id, str(body.get("principal_id") or ""),
                                str(body.get("role") or "viewer"),
                                expected_revision=(
                                    int(expected) if expected is not None else None
                                ),
                            ),
                        )
                else:
                    await _json(send, 405, {"error": "method_not_allowed"})
                    return
            except (ValueError, RuntimeError, PermissionError) as error:
                await _json(send, _service_error_status(error), {"error": str(error)})
                return
            await _json(send, 200, result)
            return
        admin_prefix = "/v1/account/accounts"
        if path == "/v1/account/permission-catalog" and method == "GET":
            if not account_session:
                await _json(send, 403, {"error": "account_session_required"})
                return
            catalog = (self.access_administration.permission_catalog()
                       if self.access_administration is not None
                       else self.account_api.permission_catalog())
            await _json(send, 200, catalog)
            return
        if path == admin_prefix and method == "GET":
            if not account_session or not account_manager:
                await _json(send, 403, {
                    "error": "permission_required", "permission": "account.manage",
                })
                return
            accounts = _invoke_as(
                principal,
                self.access_administration.list_members
                if self.access_administration is not None
                else self.account_api.list_accounts,
            )
            resets = _invoke_as(principal, self.account_api.pending_password_resets)
            await _json(send, 200, {**accounts, "password_reset_requests": resets["requests"]})
            return
        if path.startswith(admin_prefix) and (not account_session or not account_manager):
            await _json(send, 403, {
                "error": "permission_required", "permission": "account.manage",
            })
            return
        if path == admin_prefix + "/invite" and method == "POST":
            try:
                body = await _body(receive)
                administration = self.access_administration or self.account_api
                result = _invoke_as(principal, lambda: administration.invite_account(
                    str(body.get("user_id") or ""), str(body.get("display_name") or ""),
                    str(body.get("role") or "member"), int(body.get("ttl_days") or 7),
                ))
            except (ValueError, RuntimeError) as error:
                await _json(send, _service_error_status(error), {"error": str(error)})
                return
            await _json(send, 201 if result.get("ok") else 409, result)
            return
        if path == admin_prefix + "/identity-invite" and method == "POST":
            try:
                body = await _body(receive)
                result = _invoke_as(principal, lambda: self.account_api.invite_identity_account(
                    str(body.get("user_id") or ""), str(body.get("email") or ""),
                    str(body.get("display_name") or ""),
                    str(body.get("role") or "member"), int(body.get("ttl_days") or 7),
                ))
            except (ValueError, RuntimeError) as error:
                await _json(send, _service_error_status(error), {"error": str(error)})
                return
            await _json(send, 201 if result.get("ok") else 409, result)
            return
        if path == admin_prefix + "/status" and method == "POST":
            try:
                body = await _body(receive)
                administration = self.access_administration or self.account_api
                result = _invoke_as(principal, lambda: administration.set_account_status(
                    str(body.get("user_id") or ""), str(body.get("status") or "")
                ))
            except (ValueError, RuntimeError) as error:
                await _json(send, _service_error_status(error), {"error": str(error)})
                return
            await _json(send, 200 if result.get("ok") else 409, result)
            return
        if path == admin_prefix + "/revoke-sessions" and method == "POST":
            body = await _body(receive)
            result = _invoke_as(principal, lambda: self.account_api.revoke_account_sessions(
                str(body.get("user_id") or "")
            ))
            await _json(send, 200 if result.get("ok") else 404, result)
            return
        if path == admin_prefix + "/password-reset" and method == "POST":
            try:
                body = await _body(receive)
                result = _invoke_as(principal, lambda: self.account_api.issue_password_reset(
                    str(body.get("user_id") or ""), int(body.get("ttl_minutes") or 30),
                ))
            except (ValueError, RuntimeError) as error:
                await _json(send, _service_error_status(error), {"error": str(error)})
                return
            await _json(send, 201 if result.get("ok") else 409, result)
            return
        if path == admin_prefix + "/permissions" and method == "GET":
            user_id = (parse_qs(bytes(scope.get("query_string") or b"").decode("utf-8")).get("user_id") or [""])[0]
            result = _invoke_as(
                principal,
                lambda: self.access_administration.get_member(user_id)
                if self.access_administration is not None
                else self.account_api.get_account_permissions(user_id),
            )
            await _json(send, 200 if result.get("ok") else 404, result)
            return
        if path == admin_prefix + "/permissions" and method == "POST":
            try:
                body = await _body(receive)
                administration = self.access_administration or self.account_api
                result = _invoke_as(principal, lambda: administration.set_account_permissions(
                    str(body.get("user_id") or ""),
                    str(body.get("permission_profile") or ""),
                    body.get("permission_overrides"),
                    body.get("expected_revision"),
                ))
            except (ValueError, RuntimeError) as error:
                await _json(send, _service_error_status(error), {"error": str(error)})
                return
            status = 200 if result.get("ok") else 409 if result.get("error") == "revision_conflict" else 404
            await _json(send, status, result)
            return
        if path == admin_prefix + "/role" and method == "POST":
            if self.access_administration is None:
                await _json(send, 503, {"error": "authorization_unavailable"})
                return
            try:
                body = await _body(receive)
                result = _invoke_as(principal, lambda: self.access_administration.set_tenant_role(
                    str(body.get("user_id") or ""), str(body.get("role") or ""),
                    expected_revision=int(body.get("expected_revision") or 0),
                ))
            except (ValueError, RuntimeError, PermissionError) as error:
                await _json(send, _service_error_status(error), {"error": str(error)})
                return
            await _json(send, 200, result)
            return
        if path == admin_prefix + "/credentials" and method == "GET":
            user_id = (parse_qs(bytes(scope.get("query_string") or b"").decode("utf-8")).get("user_id") or [""])[0]
            await _json(send, 200, {
                "ok": True,
                "credentials": _invoke_as(
                    principal, lambda: self.account_api.list_account_credentials(user_id),
                ),
            })
            return
        if path == admin_prefix + "/credentials/revoke" and method == "POST":
            body = await _body(receive)
            result = _invoke_as(principal, lambda: self.account_api.revoke_account_credential(
                str(body.get("user_id") or ""), str(body.get("label") or ""),
                str(body.get("kind") or "") or None,
            ))
            await _json(send, 200 if result.get("ok") else 404, result)
            return
        if method == "GET" and path == "/v1/account/session-epoch":
            query = parse_qs(bytes(scope.get("query_string") or b"").decode("utf-8"))
            requested = (query.get("user_id") or [principal.subject])[0]
            if requested != principal.subject and not account_manager:
                await _json(send, 403, {
                    "error": "permission_required", "permission": "account.manage",
                })
                return
            await _json(send, 200, self.account_api.account_session_epoch(requested))
            return
        await _json(send, 404, {"error": "not_found"})


__all__ = ["AccountHttpApplication", "LoginThrottle"]
