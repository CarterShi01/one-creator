"""Long-running ASGI container for OC App's mounted protocol surfaces."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from mcp.server.transport_security import (
    TransportSecurityMiddleware,
    TransportSecuritySettings,
)
from starlette.requests import Request

from oc_app.http_api import HttpApiApplication
from oc_app.platform.http import BearerAuthenticator, send_json, web_request
from oc_app.platform.http.browser import cross_site_rejection
from oc_app.platform.http.diagnostics import trace_request

from .health import handle_liveness
from .ratelimit import SignInRateLimit
from .web import WebEdge


_LOOPBACK_SECURITY = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*"],
    allowed_origins=[
        "http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*",
    ],
)


@dataclass(slots=True)
class ServiceHost:
    """Own serving lifecycle, transport security, and protocol mounts only."""

    compiled: Any
    server: Any
    mcp: Any
    http: HttpApiApplication
    authenticate: BearerAuthenticator
    security: TransportSecurityMiddleware
    #: Browser origins allowed to change state with the ``oc_session`` cookie.
    browser_origins: tuple[str, ...] = ()
    #: In-process Edge (Web Workspace + route allowlist) of a native Instance.
    web: WebEdge | None = None
    #: Sign-in rate limit of a publicly reachable (private-cloud) Instance.
    rate_limit: SignInRateLimit | None = None

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        scope_type = scope.get("type")
        if scope_type == "lifespan":
            await self.mcp(scope, receive, send)
            return
        if scope_type != "http":
            raise RuntimeError("ServiceHost supports ASGI http and lifespan scopes")

        await trace_request(scope, receive, send, self._http)

    async def _http(self, scope: dict, receive: Any, send: Any) -> None:
        method = str(scope.get("method") or "GET").upper()
        path = str(scope.get("path") or "/")
        request = Request(scope, receive=receive)
        rejection = await self.security.validate_request(
            request, is_post=path == "/mcp" and method == "POST"
        )
        if rejection is not None:
            await rejection(scope, receive, send)
            return

        if await handle_liveness(scope, send):
            return
        if self.rate_limit is not None:
            wait = self.rate_limit.retry_after(scope)
            if wait is not None:
                await self.rate_limit.reject(send, wait)
                return
        if self.web is not None and await self.web.try_handle(scope, receive, send):
            return
        rejected = cross_site_rejection(scope, self.browser_origins)
        if rejected is not None:
            await send_json(send, 403, {"error": rejected})
            return
        if await self.http.try_handle(scope, receive, send):
            return
        if path == "/mcp" and self.authenticate.auth is not None:
            principal = await self.authenticate(web_request(scope))
            kind = str(principal.claims.get("credential_kind") or "") if principal else ""
            if principal is not None and (
                kind not in {"hand", "oauth_mcp"} or "oc:mcp" not in principal.scopes
            ):
                await send_json(send, 403, {"error": "hand_credential_required"})
                return
        await self.mcp(scope, receive, send)


def transport_security(options: Any, transport: dict[str, Any]) -> TransportSecurityMiddleware:
    settings = transport.get("transport_security")
    if settings is None and options.resolved_host in {"127.0.0.1", "localhost", "::1", "[::1]"}:
        settings = _LOOPBACK_SECURITY
    return TransportSecurityMiddleware(settings)


__all__ = ["ServiceHost", "transport_security"]
