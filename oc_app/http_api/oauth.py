"""OAuth 2.1 authorization-server boundary for external MCP clients."""

from __future__ import annotations

import html
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

from contexture import Principal

from oc_app.platform.http import BearerAuthenticator
from .account import LoginThrottle

# An origin that is safe to place verbatim in a CSP source list.
_CSP_ORIGIN = re.compile(r"^https?://[A-Za-z0-9.-]+(?::[0-9]{1,5})?$")


MAX_BODY = 16 * 1024
CORS = ((b"access-control-allow-origin", b"*"),)
OAUTH_PATHS = frozenset({
    "/.well-known/oauth-authorization-server",
    "/.well-known/oauth-protected-resource",
    "/.well-known/oauth-protected-resource/mcp",
    "/oauth/register", "/oauth/authorize", "/oauth/token", "/oauth/revoke",
})


def _headers(scope: dict) -> dict[str, str]:
    return {
        bytes(key).decode("latin-1").lower(): bytes(value).decode("latin-1")
        for key, value in scope.get("headers") or ()
    }


def _query(scope: dict) -> dict[str, str]:
    parsed = parse_qs(
        bytes(scope.get("query_string") or b"").decode("utf-8"),
        keep_blank_values=True,
    )
    if any(len(values) != 1 for values in parsed.values()):
        raise ValueError("invalid_request")
    return {key: values[0] for key, values in parsed.items()}


async def _raw_body(receive: Any) -> bytes:
    raw = bytearray()
    while True:
        message = await receive()
        if message.get("type") != "http.request":
            continue
        raw.extend(message.get("body") or b"")
        if len(raw) > MAX_BODY:
            raise ValueError("invalid_request")
        if not message.get("more_body"):
            return bytes(raw)


async def _form(receive: Any) -> dict[str, str]:
    try:
        parsed = parse_qs((await _raw_body(receive)).decode("utf-8"), keep_blank_values=True)
    except UnicodeDecodeError as error:
        raise ValueError("invalid_request") from error
    if any(len(values) != 1 for values in parsed.values()):
        raise ValueError("invalid_request")
    return {key: values[0] for key, values in parsed.items()}


async def _json_body(receive: Any) -> dict:
    try:
        value = json.loads(await _raw_body(receive) or b"{}")
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("invalid_client_metadata") from error
    if not isinstance(value, dict):
        raise ValueError("invalid_client_metadata")
    return value


async def _send(
    send: Any, status: int, body: bytes, content_type: bytes,
    headers: tuple[tuple[bytes, bytes], ...] = (),
) -> None:
    await send({
        "type": "http.response.start", "status": status,
        "headers": [
            (b"content-type", content_type), (b"cache-control", b"no-store"),
            (b"pragma", b"no-cache"), (b"x-content-type-options", b"nosniff"),
            (b"content-length", str(len(body)).encode()), *headers,
        ],
    })
    await send({"type": "http.response.body", "body": body})


async def _json(send: Any, status: int, value: object,
                headers: tuple[tuple[bytes, bytes], ...] = ()) -> None:
    await _send(
        send, status,
        json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode(),
        b"application/json; charset=utf-8", headers,
    )


async def _redirect(send: Any, location: str) -> None:
    await _send(send, 303, b"", b"text/plain; charset=utf-8", (
        (b"location", location.encode("utf-8")), (b"referrer-policy", b"no-referrer"),
    ))


def _cookie(headers: dict[str, str], name: str) -> str | None:
    for part in headers.get("cookie", "").split(";"):
        key, separator, value = part.strip().partition("=")
        if separator and key == name:
            return value or None
    return None


def _with_query(url: str, values: dict[str, str]) -> str:
    parsed = urlsplit(url)
    existing = parse_qs(parsed.query, keep_blank_values=True)
    query = [(key, item) for key, items in existing.items() for item in items]
    query.extend(values.items())
    suffix = urlencode(query)
    return parsed._replace(query=suffix).geturl()


@dataclass(slots=True)
class OAuthHttpApplication:
    authenticate: BearerAuthenticator
    store: Any
    issuer: str
    resource: str
    registration_throttle: LoginThrottle = field(default_factory=LoginThrottle)
    #: Automation's consent hooks: ``consent_choices`` and ``bind_at_consent``.
    #: ``None`` keeps the plain allow / deny page.
    consent: Any = None

    @property
    def enabled(self) -> bool:
        return bool(self.authenticate.auth and self.issuer and self.resource)

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        path = str(scope.get("path") or "/")
        if path not in OAUTH_PATHS:
            return False
        method = str(scope.get("method") or "GET").upper()
        if method == "OPTIONS" and path in {
            "/oauth/register", "/oauth/token", "/oauth/revoke",
            "/.well-known/oauth-authorization-server",
            "/.well-known/oauth-protected-resource",
            "/.well-known/oauth-protected-resource/mcp",
        }:
            await _send(send, 204, b"", b"text/plain", (
                (b"access-control-allow-origin", b"*"),
                (b"access-control-allow-methods", b"GET, POST, OPTIONS"),
                (b"access-control-allow-headers", b"content-type"),
            ))
            return True
        if not self.enabled:
            await _json(send, 503, {"error": "oauth_not_configured"})
            return True
        if method == "GET" and path == "/.well-known/oauth-authorization-server":
            await _json(send, 200, self.authorization_metadata(), (
                *CORS,
            ))
            return True
        if method == "GET" and path in {
            "/.well-known/oauth-protected-resource",
            "/.well-known/oauth-protected-resource/mcp",
        }:
            await _json(send, 200, self.resource_metadata(), (
                *CORS,
            ))
            return True
        if method == "POST" and path == "/oauth/register":
            await self._register(scope, receive, send)
            return True
        if path == "/oauth/authorize" and method in {"GET", "POST"}:
            await self._authorize(scope, receive, send)
            return True
        if method == "POST" and path == "/oauth/token":
            await self._token(scope, receive, send)
            return True
        if method == "POST" and path == "/oauth/revoke":
            await self._revoke(scope, receive, send)
            return True
        await _json(send, 405, {"error": "method_not_allowed"}, ((b"allow", b"GET, POST, OPTIONS"),))
        return True

    def authorization_metadata(self) -> dict:
        base = self.issuer.rstrip("/")
        return {
            "issuer": self.issuer,
            "authorization_endpoint": base + "/oauth/authorize",
            "token_endpoint": base + "/oauth/token",
            "registration_endpoint": base + "/oauth/register",
            "revocation_endpoint": base + "/oauth/revoke",
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code", "refresh_token"],
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": ["none"],
            "scopes_supported": ["oc:mcp"],
        }

    def resource_metadata(self) -> dict:
        return {
            "resource": self.resource,
            "authorization_servers": [self.issuer],
            "scopes_supported": ["oc:mcp"],
            "bearer_methods_supported": ["header"],
            "resource_name": "OC MCP",
        }

    async def _register(self, scope: dict, receive: Any, send: Any) -> None:
        source = str((scope.get("client") or ("unknown", 0))[0])
        now = time.monotonic()
        wait = self.registration_throttle.blocked_for(source, now)
        if wait:
            await _json(
                send, 429, {"error": "temporarily_unavailable"},
                (*CORS, (b"retry-after", str(wait).encode())),
            )
            return
        # Successful starts count too: the protected resource is bounded
        # client-ledger capacity rather than a guessable password.
        self.registration_throttle.fail(source, now)
        if _headers(scope).get("content-type", "").split(";", 1)[0].strip() != "application/json":
            await _json(send, 415, {"error": "invalid_client_metadata"}, CORS)
            return
        try:
            body = await _json_body(receive)
            redirects = body.get("redirect_uris")
            grants = body.get("grant_types")
            if not isinstance(redirects, list) or any(not isinstance(item, str) for item in redirects):
                raise ValueError("invalid_redirect_uri")
            if grants is not None and (not isinstance(grants, list)
                                       or any(not isinstance(item, str) for item in grants)):
                raise ValueError("invalid_client_metadata")
            result = self.store.register_client(
                client_name=str(body.get("client_name") or "External MCP Client"),
                redirect_uris=redirects,
                grant_types=grants,
                token_endpoint_auth_method=str(body.get("token_endpoint_auth_method") or "none"),
            )
        except ValueError as error:
            await _json(send, 400, {"error": str(error)}, CORS)
            return
        except RuntimeError:
            await _json(send, 503, {"error": "temporarily_unavailable"}, CORS)
            return
        await _json(send, 201, result, CORS)

    def _validated_authorization(self, params: dict[str, str]) -> tuple[dict, list[str]]:
        client = self.store.get_client(params.get("client_id", ""))
        if client is None:
            raise ValueError("unauthorized_client")
        if params.get("redirect_uri") not in client.get("redirect_uris", ()):
            raise ValueError("invalid_redirect_uri")
        if params.get("response_type") != "code":
            raise ValueError("unsupported_response_type")
        scopes = [item for item in params.get("scope", "").split(" ") if item]
        if scopes != ["oc:mcp"]:
            raise ValueError("invalid_scope")
        if params.get("resource") != self.resource:
            raise ValueError("invalid_target")
        if params.get("code_challenge_method") != "S256":
            raise ValueError("invalid_request")
        challenge = params.get("code_challenge", "")
        if len(challenge) != 43 or any(char not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-" for char in challenge):
            raise ValueError("invalid_request")
        if not params.get("state") or len(params["state"]) > 1_024:
            raise ValueError("invalid_request")
        return client, scopes

    async def _session_principal(self, scope: dict) -> Principal | None:
        token = _cookie(_headers(scope), "oc_session")
        if not token or self.authenticate.auth is None:
            return None
        principal = await self.authenticate.auth.verifier.verify(token)
        if principal is None or principal.claims.get("credential_kind") != "account_session":
            return None
        return principal

    async def _authorize(self, scope: dict, receive: Any, send: Any) -> None:
        method = str(scope.get("method") or "GET").upper()
        try:
            params = _query(scope) if method == "GET" else await _form(receive)
            client, scopes = self._validated_authorization(params)
        except ValueError as error:
            await _json(send, 400, {"error": str(error)})
            return
        principal = await self._session_principal(scope)
        if principal is None:
            raw_query = (bytes(scope.get("query_string") or b"").decode("utf-8")
                         if method == "GET" else urlencode({
                             key: value for key, value in params.items()
                             if key != "decision"
                         }))
            return_to = "/oauth/authorize" + (("?" + raw_query) if raw_query else "")
            await _redirect(send, "/v1/auth/start?" + urlencode({"return_to": return_to}))
            return
        if method == "GET":
            await self._consent(send, params, str(client.get("client_name") or "MCP client"),
                                self._choices(principal.subject, client))
            return
        headers = _headers(scope)
        origin = headers.get("origin")
        expected_origin = urlsplit(self.issuer).scheme + "://" + urlsplit(self.issuer).netloc
        if origin and origin != expected_origin:
            await _json(send, 403, {"error": "invalid_request"})
            return
        if params.get("decision") != "approve":
            await _redirect(send, _with_query(params["redirect_uri"], {
                "error": "access_denied", "state": params["state"],
            }))
            return
        try:
            grant = self.store.authorize(
                client_id=params["client_id"], owner=principal.subject,
                redirect_uri=params["redirect_uri"], scopes=scopes,
                resource=self.resource, code_challenge=params["code_challenge"],
            )
        except (ValueError, PermissionError) as error:
            await _redirect(send, _with_query(params["redirect_uri"], {
                "error": str(error), "state": params["state"],
            }))
            return
        except RuntimeError:
            await _redirect(send, _with_query(params["redirect_uri"], {
                "error": "temporarily_unavailable", "state": params["state"],
            }))
            return
        self._remember_choice(principal.subject, params, client)
        await _redirect(send, _with_query(params["redirect_uri"], {
            "code": grant["code"], "state": params["state"],
        }))

    def _choices(self, owner: str, client: dict) -> dict | None:
        if self.consent is None:
            return None
        try:
            return self.consent.consent_choices(owner, str(client.get("client_name") or ""))
        except Exception:
            return None  # the page still offers allow / deny

    def _remember_choice(self, owner: str, params: dict[str, str], client: dict) -> None:
        """Keep what the person picked: the Agent's kind, and whether it is their router."""

        agent = str(params.get("agent_kind") or "").strip().lower()
        role = str(params.get("role") or "work").strip().lower()
        if agent == "other":
            agent = ""
        try:
            setter = getattr(self.store, "set_client_agent", None)
            if setter is not None and agent:
                setter(params["client_id"], agent=agent)
            if self.consent is not None:
                self.consent.bind_at_consent(
                    owner, params["client_id"], str(client.get("client_name") or ""),
                    agent, role)
        except Exception:
            # The authorization stands; the person can still pick the role in OC.
            pass

    async def _consent(self, send: Any, params: dict[str, str], client_name: str,
                       choices: dict | None = None) -> None:
        hidden = "".join(
            f'<input type="hidden" name="{html.escape(key)}" value="{html.escape(value)}">'
            for key, value in params.items() if key not in {"agent_kind", "role"}
        )
        extra = ""
        if choices:
            picked = str(choices.get("agent") or "")
            options = "".join(
                f'<option value="{html.escape(row["id"])}"'
                f'{" selected" if row["id"] == picked else ""}>{html.escape(row["name"])}</option>'
                for row in choices.get("agents") or []
            ) + f'<option value="other"{"" if picked else " selected"}>其他 Agent</option>'
            router = bool(choices.get("router_preselected"))
            current = str(choices.get("current_router") or "")
            replaces = (f"<br><small>会替换现在的中控 {html.escape(current)}。</small>"
                        if current else "")
            extra = (
                '<p><label>这是哪个 Agent <select name="agent_kind">' + options + "</select></label></p>"
                "<fieldset><legend>让它做什么</legend>"
                f'<p><label><input type="radio" name="role" value="work"{"" if router else " checked"}> '
                "干活</label><br><small>可以读写你有权限的项目，在你让它去时领任务。</small></p>"
                f'<p><label><input type="radio" name="role" value="router"{" checked" if router else ""}> '
                "当我的中控</label><br><small>只能读消息、派活、转达你的回答和查看进度；"
                f"打不开你的项目和资料。</small>{replaces}</p></fieldset>"
            )
        body = (
            "<!doctype html><html lang=\"zh-CN\"><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>授权访问 OC</title><main><h1>授权访问 OC</h1>"
            f"<p><strong>{html.escape(client_name)}</strong> 请求通过 MCP 访问你的 OC。</p>"
            "<p>它只能使用 <code>oc:mcp</code>，具体数据权限仍由你的 OC Account 实时控制。</p>"
            f'<form method="post" action="/oauth/authorize">{hidden}{extra}'
            '<button name="decision" value="approve" type="submit">同意</button> '
            '<button name="decision" value="deny" type="submit">拒绝</button></form>'
            "</main></html>"
        ).encode()
        # Approving answers with a redirect to the client's registered
        # redirect_uri; form-action must name that origin or browsers refuse
        # the navigation after the form submission.
        target = urlsplit(params.get("redirect_uri", ""))
        client_origin = f"{target.scheme}://{target.netloc}"
        allowed = "'self'" if not _CSP_ORIGIN.fullmatch(client_origin) else f"'self' {client_origin}"
        policy = f"default-src 'none'; form-action {allowed}; base-uri 'none'; frame-ancestors 'none'"
        await _send(send, 200, body, b"text/html; charset=utf-8", (
            (b"content-security-policy", policy.encode("ascii")),
            # Chromium serializes the Origin of a form POST as ``null`` when
            # the source document uses ``no-referrer``.  The outer HTTP
            # transport must reject that opaque origin to keep its
            # DNS-rebinding guard fail-closed.  Preserve only this OC's origin
            # so the same-origin consent POST can prove where it came from;
            # the one-time authorization query is never disclosed.
            (b"referrer-policy", b"origin"), (b"x-frame-options", b"DENY"),
        ))

    async def _token(self, scope: dict, receive: Any, send: Any) -> None:
        if _headers(scope).get("content-type", "").split(";", 1)[0].strip() != "application/x-www-form-urlencoded":
            await _json(send, 415, {"error": "invalid_request"}, CORS)
            return
        try:
            body = await _form(receive)
            if body.get("grant_type") == "authorization_code":
                result = self.store.exchange_code(
                    code=body.get("code", ""), client_id=body.get("client_id", ""),
                    redirect_uri=body.get("redirect_uri", ""),
                    code_verifier=body.get("code_verifier", ""),
                    resource=body.get("resource", ""),
                )
            elif body.get("grant_type") == "refresh_token":
                scopes = [item for item in body.get("scope", "").split(" ") if item]
                result = self.store.exchange_refresh(
                    refresh_token=body.get("refresh_token", ""),
                    client_id=body.get("client_id", ""), scopes=scopes,
                    resource=body.get("resource", ""),
                )
            else:
                raise ValueError("unsupported_grant_type")
        except ValueError as error:
            await _json(send, 400, {"error": str(error)}, CORS)
            return
        await _json(send, 200, result, CORS)

    async def _revoke(self, scope: dict, receive: Any, send: Any) -> None:
        if _headers(scope).get("content-type", "").split(";", 1)[0].strip() != "application/x-www-form-urlencoded":
            await _json(send, 415, {"error": "invalid_request"}, CORS)
            return
        try:
            body = await _form(receive)
            if not body.get("token"):
                raise ValueError("invalid_request")
            self.store.revoke_token(body["token"])
        except ValueError as error:
            await _json(send, 400, {"error": str(error)}, CORS)
            return
        await _send(send, 200, b"", b"application/json", CORS)


__all__ = ["OAUTH_PATHS", "OAuthHttpApplication"]
