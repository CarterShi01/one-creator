"""Browser and desktop-application sessions for the one human ``/v1`` API.

Routes:

* ``GET  /v1/me`` — public session probe used by every frontend.
* ``GET  /v1/auth/start`` → official identity handoff → ``GET /v1/auth/callback``
  establishes the ``oc_session`` browser cookie.  ``GET /v1/auth/logout`` signs that
  session out (its id is recorded until it would expire) and clears the cookie.
* ``GET  /v1/auth/client/start`` → (browser login) → ``GET|POST /v1/auth/client/approve``
  → loopback redirect with a one-time code → ``POST /v1/auth/client/exchange`` issues a
  per-device ``app_session`` credential.  ``POST /v1/auth/client/revoke`` revokes it.
  A refusal, or a sign-in that did not succeed, also returns to the loopback
  listener (``error=…``) so the application stops waiting and says why.

Every outcome is recorded as one secret-free stage event on the ``oc.auth``
logger: no code, state, verifier, token, cookie or e-mail address.

Authorization is never decided here: the probe and every business route resolve
the caller through Account and Authorization exactly like any other request.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import logging
import re
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

from contexture.web import WebRequest

from oc_app.platform.http import BearerAuthenticator, web_request
from oc_app.platform.http.authentication import SESSION_COOKIE, cookie_value, request_credential
from oc_app.platform.http.internal import Handler, internal_request

from .config import SessionConfig
from .handoff import (
    HandoffError,
    HandoffExpectation,
    load_verification_key,
    verify_identity_handoff,
)

SESSION_PATHS = frozenset({
    "/v1/me", "/v1/auth/start", "/v1/auth/callback", "/v1/auth/logout",
    "/v1/auth/client/start", "/v1/auth/client/approve", "/v1/auth/client/exchange",
    "/v1/auth/client/revoke",
})
DEFAULT_RETURN = "/cockpit"
FLOW_TTL_SECONDS = 10 * 60
CODE_TTL_SECONDS = 60
MAX_FLOWS = 1024
_MAX_BODY = 16 * 1024
_LOOPBACK_CALLBACK = re.compile(r"^http://127\.0\.0\.1:([0-9]{1,5})/oc-client/callback$")
_STATE = re.compile(r"^[A-Za-z0-9_-]{16,128}$")
_CHALLENGE = re.compile(r"^[A-Za-z0-9_-]{43}$")
_LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$")
_LOG = logging.getLogger("oc.auth")
#: What a refused or failed device sign-in may tell the waiting application.
CLIENT_ERRORS = frozenset({"access_denied", "identity_not_linked", "sign_in_failed"})


def flow_id_of(value: str | None) -> str | None:
    """A one-way id that joins the events of one flow without exposing its state."""

    if not value:
        return None
    return hashlib.sha256(b"oc.auth-flow/1\0" + value.encode("utf-8", "replace")).hexdigest()[:16]


def stage_event(event: str, stage: str, result: str, *, code: str | None = None,
                flow: str | None = None) -> dict[str, str | None]:
    """Record one bounded stage outcome; returns what was logged."""

    document = {
        "event": event, "flow_id": flow_id_of(flow), "stage": stage, "result": result,
        "public_error_code": code if code and re.fullmatch(r"[a-z][a-z0-9_]{0,63}", code) else (
            "unclassified" if code else None),
    }
    _LOG.info(json.dumps(document, separators=(",", ":")))
    return document


def safe_return_to(value: str | None, default: str = DEFAULT_RETURN) -> str:
    """Accept only a same-origin relative path; never an open redirect."""

    candidate = str(value or "")
    if (not candidate.startswith("/") or candidate.startswith("//") or "\\" in candidate
            or len(candidate) > 2048 or any(ord(char) < 0x20 for char in candidate)):
        return default
    parts = urlsplit(candidate)
    if parts.scheme or parts.netloc:
        return default
    return candidate


def _b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


class BoundedFlows:
    """Small in-memory, single-use, expiring map for login flows and codes."""

    def __init__(self, ttl_seconds: int, clock: Callable[[], float]):
        self.ttl = ttl_seconds
        self.clock = clock
        self.values: dict[str, tuple[float, dict]] = {}

    def put(self, key: str, value: dict) -> None:
        now = self.clock()
        for stale in [item for item, (expires, _) in self.values.items() if expires <= now]:
            self.values.pop(stale, None)
        while len(self.values) >= MAX_FLOWS:
            self.values.pop(next(iter(self.values)))
        self.values[key] = (now + self.ttl, value)

    def peek(self, key: str) -> dict | None:
        entry = self.values.get(key)
        if entry is None or entry[0] <= self.clock():
            return None
        return entry[1]

    def take(self, key: str) -> dict | None:
        entry = self.values.pop(key, None)
        if entry is None or entry[0] <= self.clock():
            return None
        return entry[1]


@dataclass(slots=True)
class SessionHttpApplication:
    authenticate: BearerAuthenticator
    account_api: Any
    session_secret: str
    session_ttl: int
    config: SessionConfig = field(default_factory=SessionConfig.from_environment)
    clock: Callable[[], float] = time.time
    handle: Handler | None = None
    _flows: BoundedFlows = field(init=False)
    _client_flows: BoundedFlows = field(init=False)
    _client_codes: BoundedFlows = field(init=False)
    _verification_key: Any = field(init=False, default=None)

    def __post_init__(self) -> None:
        self._flows = BoundedFlows(FLOW_TTL_SECONDS, self.clock)
        self._client_flows = BoundedFlows(FLOW_TTL_SECONDS, self.clock)
        self._client_codes = BoundedFlows(CODE_TTL_SECONDS, self.clock)
        if self.config.handoff is not None:
            self._verification_key = load_verification_key(
                self.config.handoff.verification_public_key_pem
            )

    # ------------------------------------------------------------------ transport

    async def _respond(self, send: Any, status: int, body: object | None = None, *,
                       headers: list[tuple[bytes, bytes]] | None = None,
                       content_type: bytes = b"application/json; charset=utf-8",
                       referrer_policy: bytes = b"no-referrer") -> None:
        if body is None:
            payload = b""
        elif isinstance(body, (bytes, bytearray)):
            payload = bytes(body)
        else:
            payload = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
        response_headers = [
            (b"cache-control", b"no-store"),
            (b"x-content-type-options", b"nosniff"),
            (b"referrer-policy", referrer_policy),
            (b"content-length", str(len(payload)).encode()),
        ]
        if payload:
            response_headers.append((b"content-type", content_type))
        response_headers.extend(headers or ())
        await send({"type": "http.response.start", "status": status, "headers": response_headers})
        await send({"type": "http.response.body", "body": payload})

    async def _redirect(self, send: Any, location: str, *, status: int = 303,
                        cookies: list[str] | None = None) -> None:
        headers = [(b"location", location.encode("utf-8"))]
        headers.extend((b"set-cookie", cookie.encode("utf-8")) for cookie in cookies or ())
        await self._respond(send, status, headers=headers)

    def _cookie(self, token: str) -> str:
        attributes = [
            f"{SESSION_COOKIE}={token}", "Path=/", "HttpOnly", "SameSite=Lax",
            f"Max-Age={int(self.session_ttl)}",
        ]
        if self.config.cookie_secure:
            attributes.append("Secure")
        return "; ".join(attributes)

    def _binder_cookie_name(self) -> str:
        return "__Host-oc_login" if self.config.cookie_secure else "oc_login"

    def _binder_cookie(self, value: str, max_age: int) -> str:
        attributes = [f"{self._binder_cookie_name()}={value}", "Path=/", "HttpOnly", "SameSite=Lax",
                      f"Max-Age={max_age}"]
        if self.config.cookie_secure:
            attributes.append("Secure")
        return "; ".join(attributes)

    def _cleared_cookie(self) -> str:
        attributes = [f"{SESSION_COOKIE}=", "Path=/", "HttpOnly", "SameSite=Lax", "Max-Age=0"]
        if self.config.cookie_secure:
            attributes.append("Secure")
        return "; ".join(attributes)

    def _cache_cookie(self, account: str = "", credential: str = "") -> str:
        # A non-credential hint selects the browser's local read cache before
        # HTTP returns. Login/logout replace it together with the HttpOnly session.
        name = "__Host-oc_cache_scope" if self.config.cookie_secure else "oc_cache_scope"
        tag = hmac.new(self.session_secret.encode(), f"oc-cache-scope\0{account}\0{credential}".encode(),
                       hashlib.sha256).hexdigest() if account and credential and self.session_secret else ""
        attributes = [f"{name}={tag}", "Path=/", "SameSite=Lax",
                      f"Max-Age={int(self.session_ttl) if tag else 0}"]
        if self.config.cookie_secure:
            attributes.append("Secure")
        return "; ".join(attributes)

    @staticmethod
    async def _body(receive: Any) -> bytes:
        raw = bytearray()
        while True:
            message = await receive()
            if message.get("type") != "http.request":
                continue
            raw.extend(message.get("body") or b"")
            if len(raw) > _MAX_BODY:
                raise ValueError("body_too_large")
            if not message.get("more_body"):
                return bytes(raw)

    # ------------------------------------------------------------------ principal

    async def _self_projection(self, credential: str) -> dict | None:
        if self.handle is None or not credential:
            return None
        status, value = await internal_request(
            self.handle, "GET", "/v1/account/self", bearer=credential,
        )
        if status != 200 or not isinstance(value, dict) or value.get("ok") is not True:
            return None
        return value

    @staticmethod
    def public_principal(document: dict) -> dict | None:
        account = document.get("account")
        if not isinstance(account, dict) or not isinstance(account.get("id"), str):
            return None
        role = account.get("role")
        if role not in {"owner", "member"}:
            return None
        identity = document.get("identity") if isinstance(document.get("identity"), dict) else None
        permissions = [
            item for item in account.get("effective_permissions") or () if isinstance(item, str)
        ]
        return {
            "kind": "founder" if role == "owner" else "partner",
            "id": account["id"],
            "identity": {
                "email": str(identity.get("email") or ""),
                "display_name": str(identity.get("display_name") or ""),
            } if identity and isinstance(identity.get("email"), str) else None,
            "permissions": permissions,
            "permission_revision": int(account.get("permission_revision") or 1),
            "access_revision": int(account.get("access_revision") or 0),
            "projects": [
                item for item in document.get("projects") or () if isinstance(item, str)
            ],
        }

    def _credential(self, request: WebRequest) -> str | None:
        credential, _ = request_credential(request)
        return credential or self.config.bypass_token

    async def _browser_principal(self, request: WebRequest):
        token, from_cookie = request_credential(request)
        if not token or not from_cookie:
            return None
        return await self.authenticate.verify_token(token, from_cookie=True)

    # ------------------------------------------------------------------ routes

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        path = str(scope.get("path") or "/")
        if path not in SESSION_PATHS:
            return False
        method = str(scope.get("method") or "GET").upper()
        request = web_request(scope)
        query = {key: values[0] for key, values in request.query.items() if values}
        if path == "/v1/me" and method == "GET":
            await self._me(request, send)
        elif path == "/v1/auth/start" and method == "GET":
            await self._start(query, send)
        elif path == "/v1/auth/callback" and method == "GET":
            await self._callback(request, query, send)
        elif path == "/v1/auth/logout" and method in {"GET", "POST"}:
            await self._logout(request, send)
        elif path == "/v1/auth/client/start" and method == "GET":
            await self._client_start(request, query, send)
        elif path == "/v1/auth/client/approve" and method == "GET":
            await self._client_approve_page(request, query, send)
        elif path == "/v1/auth/client/approve" and method == "POST":
            await self._client_approve(request, receive, send)
        elif path == "/v1/auth/client/exchange" and method == "POST":
            await self._client_exchange(receive, send)
        elif path == "/v1/auth/client/revoke" and method == "POST":
            await self._client_revoke(request, send)
        else:
            await self._respond(send, 405, {"error": "method_not_allowed"})
        return True

    async def _me(self, request: WebRequest, send: Any) -> None:
        credential = self._credential(request)
        principal = None
        if credential:
            document = await self._self_projection(credential)
            principal = self.public_principal(document) if document else None
        bypass = self.config.bypass_token is not None
        cookie = None if request.headers.get("authorization") else self._cache_cookie(principal["id"] if principal else "", credential or "")
        await self._respond(send, 200, {
            "login_required": not bypass,
            "authed": bypass or principal is not None,
            "user": principal["id"] if principal else None,
            "principal": principal,
            "bypass": bypass,
            "login_url": "/v1/auth/start" if self.config.login_enabled else None,
        }, headers=[(b"set-cookie", cookie.encode())] if cookie else None)

    async def _start(self, query: dict[str, str], send: Any) -> None:
        handoff = self.config.handoff
        if handoff is None:
            await self._respond(send, 503, {"error": "identity_provider_not_configured"})
            return
        state = _b64url(secrets.token_bytes(32))
        nonce = _b64url(secrets.token_bytes(32))
        # The binder ties this flow to the browser that started it, so a
        # callback URL captured from someone else's login cannot sign this
        # browser into that other account (login CSRF / session fixation).
        binder = _b64url(secrets.token_bytes(32))
        self._flows.put(state, {
            "nonce": nonce, "return_to": safe_return_to(query.get("return_to")),
            "binder": hashlib.sha256(binder.encode()).hexdigest(),
        })
        target = f"{handoff.official_origin}/api/home/identity-handoff?" + urlencode({
            "instance_id": handoff.instance_id, "state": state, "nonce": nonce,
        })
        await self._redirect(send, target, status=302,
                             cookies=[self._binder_cookie(binder, FLOW_TTL_SECONDS)])

    def _sign_in(self, identity) -> tuple[str, str]:
        handoff = self.config.handoff
        # WorkOS and the official Home both define the issuer as an HTTPS
        # origin. AuthKit normalizes that origin without a trailing slash,
        # while older native service configuration included one. Treat those
        # two spellings as the same origin; all other issuer differences still
        # fail closed before the local Account binding is consulted.
        if handoff is not None and handoff.identity_issuer \
                and identity.issuer.rstrip("/") != handoff.identity_issuer.rstrip("/"):
            raise PermissionError("identity_issuer_mismatch")
        result = self.account_api.authenticate_identity(
            issuer=identity.issuer, subject=identity.subject,
            email=identity.email, display_name=identity.display_name,
        )
        if not isinstance(result, dict) or result.get("ok") is not True:
            error = str((result or {}).get("error") or "sign_in_failed")
            raise PermissionError(error)
        if not self.session_secret:
            raise RuntimeError("account_session_not_configured")
        token = self.account_api.issue_session(
            result["account"], secret=self.session_secret, ttl_seconds=self.session_ttl,
        )
        return token, str(result["account"]["id"])

    async def _callback(self, request: WebRequest, query: dict[str, str], send: Any) -> None:
        handoff = self.config.handoff
        if handoff is None:
            await self._respond(send, 503, {"error": "identity_provider_not_configured"})
            return
        raw_state = query.get("state", "")
        flow = self._flows.take(raw_state)
        return_to = flow["return_to"] if flow else DEFAULT_RETURN
        binder = cookie_value(request.headers.get("cookie"), self._binder_cookie_name()) or ""
        clear_binder = self._binder_cookie("", 0)
        stage = "handoff_state"
        try:
            if flow is None or "error" in query:
                raise HandoffError("identity_handoff_failed")
            stage = "handoff_browser_binding"
            if not hmac.compare_digest(hashlib.sha256(binder.encode()).hexdigest(), flow["binder"]):
                raise HandoffError("identity_handoff_not_bound_to_browser")
            stage = "handoff_verification"
            identity = verify_identity_handoff(
                query.get("handoff", ""), self._verification_key,
                HandoffExpectation(
                    issuer=handoff.official_origin,
                    instance_id=handoff.instance_id,
                    instance_public_key_thumbprint=handoff.instance_public_key_thumbprint,
                    callback_origin=handoff.public_origin,
                    nonce=flow["nonce"],
                ),
                now_ms=int(self.clock() * 1000),
            )
            stage = "account_mapping"
            token, account = self._sign_in(identity)
        except (HandoffError, PermissionError, RuntimeError, ValueError) as error:
            reason = "identity_not_linked" if str(error) == "identity_not_linked" else "sign_in_failed"
            stage_event("browser_sign_in", stage, "failed", code=reason, flow=raw_state)
            separator = "&" if "?" in return_to else "?"
            await self._redirect(send, f"{return_to}{separator}auth_error={reason}", cookies=[clear_binder])
            return
        stage_event("browser_sign_in", "session_issue", "ok", flow=raw_state)
        await self._redirect(send, return_to, cookies=[self._cookie(token), clear_binder, self._cache_cookie(account, token)])

    async def _logout(self, request: WebRequest, send: Any) -> None:
        # Only this browser session is signed out; Agent and desktop credentials
        # and the Account epoch are untouched (other tokens are not session ones).
        token, _ = request_credential(request)
        if token and token.startswith("oc1.") and self.session_secret:
            try:
                self.account_api.revoke_session(token, secret=self.session_secret)
            except Exception:  # noqa: BLE001 - sign-out still clears the cookie
                stage_event("browser_sign_out", "session_revoke", "failed", code="revoke_failed")
        target = (f"{self.config.handoff.official_origin}/api/auth/logout"
                  if self.config.handoff is not None else "/")
        await self._redirect(send, target, cookies=[self._cleared_cookie(), self._cache_cookie()])

    # ------------------------------------------------------------------ desktop application

    async def _client_start(self, request: WebRequest, query: dict[str, str], send: Any) -> None:
        redirect_uri = query.get("redirect_uri", "")
        state = query.get("state", "")
        challenge = query.get("code_challenge", "")
        method = query.get("code_challenge_method", "S256")
        label = query.get("device_label", "oc-desktop")
        match = _LOOPBACK_CALLBACK.fullmatch(redirect_uri)
        if (match is None or not 1024 <= int(match.group(1)) <= 65535
                or not _STATE.fullmatch(state) or not _CHALLENGE.fullmatch(challenge)
                or method != "S256" or not _LABEL.fullmatch(label)):
            stage_event("device_authorization", "request_validation", "failed",
                        code="invalid_client_authorization_request")
            await self._respond(send, 400, {"error": "invalid_client_authorization_request"})
            return
        flow_id = _b64url(secrets.token_bytes(24))
        self._client_flows.put(flow_id, {
            "redirect_uri": redirect_uri, "state": state, "challenge": challenge, "label": label,
        })
        stage_event("device_authorization", "request_validation", "ok", flow=flow_id)
        approve = f"/v1/auth/client/approve?flow={flow_id}"
        if await self._browser_principal(request) is not None:
            await self._redirect(send, approve)
            return
        if not self.config.login_enabled:
            await self._respond(send, 503, {"error": "identity_provider_not_configured"})
            return
        await self._redirect(send, "/v1/auth/start?" + urlencode({"return_to": approve}))

    def _target_description(self) -> tuple[str, str]:
        """(what this OC is, where it is) in the words of the approval page."""

        origin = self.config.public_origin or (
            self.config.handoff.public_origin if self.config.handoff is not None else "") or ""
        host = urlsplit(origin).hostname or ""
        if not host or host in {"127.0.0.1", "localhost", "::1"}:
            return "这台电脑上的 OC", origin or "仅本机可访问"
        return "你的 OC", origin

    def _approval_page(self, flow_id: str, label: str, account: str) -> bytes:
        escaped_label = html.escape(label)
        escaped_account = html.escape(account)
        escaped_flow = html.escape(flow_id, quote=True)
        target, where = self._target_description()
        return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>允许这台电脑连接 OC</title>
<style>body{{font:16px/1.6 system-ui,sans-serif;max-width:32rem;margin:10vh auto;padding:0 1rem;color:#1d2433}}
h1{{font-size:1.5rem;line-height:1.3}}dl{{margin:1.25rem 0;border-top:1px solid #dfe3ea}}
dl div{{display:flex;justify-content:space-between;gap:1.5rem;padding:.6rem 0;border-bottom:1px solid #dfe3ea}}
dt{{color:#5b6475;flex:none}}dd{{margin:0;font-weight:600;text-align:right;overflow-wrap:anywhere}}
.actions{{display:flex;flex-wrap:wrap;gap:.75rem}}form{{margin:0}}
button{{font:inherit;padding:.6rem 1.4rem;border-radius:.5rem;border:1px solid #1f6feb;background:#1f6feb;color:#fff;cursor:pointer}}
button.quiet{{background:transparent;color:#1d2433;border-color:#c5ccd8}}
.muted{{color:#5b6475;font-size:.9375rem}}</style></head>
<body><h1>允许这台电脑连接{html.escape(target)}？</h1>
<dl>
<div><dt>连接到</dt><dd id="target">{html.escape(where)}</dd></div>
<div><dt>这台电脑</dt><dd id="device">{escaped_label}</dd></div>
<div><dt>登录账号</dt><dd id="account">{escaped_account}</dd></div>
<div><dt>允许的范围</dt><dd>以你的身份使用 OC 应用</dd></div>
</dl>
<div class="actions">
<form method="post" action="/v1/auth/client/approve"><input type="hidden" name="flow" value="{escaped_flow}">
<button type="submit" name="decision" value="allow">允许这台电脑</button></form>
<form method="post" action="/v1/auth/client/approve"><input type="hidden" name="flow" value="{escaped_flow}">
<button class="quiet" type="submit" name="decision" value="deny">不允许</button></form>
</div>
<p class="muted">这只让这台电脑上的 OC 应用以你的身份工作，不会授权任何 Agent。允许后可随时在 OC 的 Agent › 接入新 Agent 的「已允许」里单独撤销这台电脑，撤销立即生效。</p>
<p class="muted">如果不是你自己刚刚在 OC 应用里发起的连接，请点"不允许"。</p>
</body></html>""".encode("utf-8")

    async def _account_label(self, request: WebRequest, fallback: str) -> str:
        """The signed-in person as they recognise themselves: e-mail when known."""

        credential, _ = request_credential(request)
        document = await self._self_projection(credential or "")
        identity = document.get("identity") if isinstance(document, dict) else None
        email = identity.get("email") if isinstance(identity, dict) else None
        return email if isinstance(email, str) and email else fallback

    async def _client_return(self, send: Any, flow: dict, error: str) -> None:
        """Tell the waiting application why it will not be signed in."""

        await self._redirect(send, flow["redirect_uri"] + "?" + urlencode({
            "error": error if error in CLIENT_ERRORS else "sign_in_failed", "state": flow["state"],
        }))

    async def _client_approve_page(self, request: WebRequest, query: dict[str, str], send: Any) -> None:
        flow_id = query.get("flow", "")
        flow = self._client_flows.peek(flow_id)
        if flow is None:
            await self._respond(send, 404, {"error": "client_authorization_not_found"})
            return
        principal = await self._browser_principal(request)
        if principal is None:
            if not self.config.login_enabled:
                await self._respond(send, 401, {"error": "unauthorized"})
                return
            if "auth_error" in query:
                # The browser sign-in just failed. Starting it again would only
                # repeat the same refusal in a loop; end the flow and let the
                # application explain.
                self._client_flows.take(flow_id)
                reason = query["auth_error"] if query["auth_error"] in CLIENT_ERRORS else "sign_in_failed"
                stage_event("device_authorization", "human_identity", "failed", code=reason, flow=flow_id)
                await self._client_return(send, flow, reason)
                return
            await self._redirect(send, "/v1/auth/start?" + urlencode({
                "return_to": f"/v1/auth/client/approve?flow={flow_id}",
            }))
            return
        callback = urlsplit(flow["redirect_uri"])
        policy = ("default-src 'none'; style-src 'unsafe-inline'; "
                  f"form-action 'self' {callback.scheme}://{callback.netloc}; frame-ancestors 'none'")
        await self._respond(
            send, 200,
            self._approval_page(flow_id, flow["label"], await self._account_label(request, principal.subject)),
            content_type=b"text/html; charset=utf-8",
            headers=[(b"content-security-policy", policy.encode("ascii"))],
            # Chromium serializes the Origin of a form POST as ``null`` when
            # the source document says ``Referrer-Policy: no-referrer``.  The
            # transport's DNS-rebinding guard must keep rejecting that opaque
            # origin.  Send only this OC's origin (never the one-time flow path)
            # so the browser can prove the approval is same-origin.
            referrer_policy=b"origin",
        )

    async def _client_approve(self, request: WebRequest, receive: Any, send: Any) -> None:
        principal = await self._browser_principal(request)
        if principal is None:
            await self._respond(send, 401, {"error": "unauthorized"})
            return
        try:
            form = parse_qs((await self._body(receive)).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            await self._respond(send, 400, {"error": "invalid_body"})
            return
        flow_id = (form.get("flow") or [""])[0]
        # An absent decision is the approval an older page submits.
        decision = (form.get("decision") or ["allow"])[0]
        if decision not in {"allow", "deny"}:
            await self._respond(send, 400, {"error": "invalid_body"})
            return
        flow = self._client_flows.take(flow_id)
        if flow is None:
            await self._respond(send, 404, {"error": "client_authorization_not_found"})
            return
        if decision == "deny":
            stage_event("device_authorization", "human_approval", "failed", code="access_denied", flow=flow_id)
            await self._client_return(send, flow, "access_denied")
            return
        code = _b64url(secrets.token_bytes(32))
        self._client_codes.put(hashlib.sha256(code.encode()).hexdigest(), {
            "owner": principal.subject, "challenge": flow["challenge"], "label": flow["label"],
            "flow": flow_id,
        })
        stage_event("device_authorization", "human_approval", "ok", flow=flow_id)
        await self._redirect(
            send, flow["redirect_uri"] + "?" + urlencode({"code": code, "state": flow["state"]}),
        )

    async def _client_exchange(self, receive: Any, send: Any) -> None:
        try:
            body = json.loads((await self._body(receive)) or b"{}")
        except (ValueError, UnicodeDecodeError):
            await self._respond(send, 400, {"error": "invalid_body"})
            return
        if not isinstance(body, dict):
            await self._respond(send, 400, {"error": "invalid_body"})
            return
        code = str(body.get("code") or "")
        verifier = str(body.get("code_verifier") or "")
        grant = self._client_codes.take(hashlib.sha256(code.encode()).hexdigest()) if code else None
        flow = grant.get("flow") if grant else None
        if grant is None or not re.fullmatch(r"[A-Za-z0-9._~-]{43,128}", verifier):
            stage_event("device_authorization", "code_exchange", "failed", code="invalid_grant", flow=flow)
            await self._respond(send, 400, {"error": "invalid_grant"})
            return
        expected = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
        if not hmac.compare_digest(expected, grant["challenge"]):
            stage_event("device_authorization", "code_exchange", "failed", code="invalid_grant", flow=flow)
            await self._respond(send, 400, {"error": "invalid_grant"})
            return
        try:
            credential = self.account_api.issue_credential(
                grant["label"], owner=grant["owner"], engine="client", kind="app_session",
            )
        except PermissionError:
            stage_event("device_authorization", "credential_issue", "failed", code="account_not_active", flow=flow)
            await self._respond(send, 403, {"error": "account_not_active"})
            return
        except ValueError as error:
            stage_event("device_authorization", "credential_issue", "failed", code=str(error), flow=flow)
            await self._respond(send, 400, {"error": str(error)})
            return
        stage_event("device_authorization", "credential_issue", "ok", flow=flow)
        await self._respond(send, 200, {
            "ok": True, "token": credential["token"], "label": credential["label"],
            "expires_in": credential.get("expires_in"), "account_id": grant["owner"],
        })

    async def _client_revoke(self, request: WebRequest, send: Any) -> None:
        principal = await self.authenticate(request)
        if principal is None or principal.claims.get("credential_kind") != "app_session":
            await self._respond(send, 401, {"error": "unauthorized"})
            return
        label = str(principal.claims.get("hand") or "")
        revoked = self.account_api.revoke_credential(label, owner=principal.subject, kind="app_session")
        stage_event("device_authorization", "revoke", "ok" if revoked else "failed",
                    code=None if revoked else "credential_not_found")
        await self._respond(send, 200, {"ok": bool(revoked)})


__all__ = ["CLIENT_ERRORS", "SESSION_PATHS", "SessionHttpApplication", "flow_id_of", "safe_return_to", "stage_event"]
