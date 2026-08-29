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
from oc_app.machine_api import ActivityHttpApplication, RunnerHttpApplication
from oc_app.platform.http import BearerAuthenticator, send_json, web_request

from .health import handle_liveness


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
    runner: RunnerHttpApplication
    activity: ActivityHttpApplication
    authenticate: BearerAuthenticator
    security: TransportSecurityMiddleware

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        scope_type = scope.get("type")
        if scope_type == "lifespan":
            await self.mcp(scope, receive, send)
            return
        if scope_type != "http":
            raise RuntimeError("ServiceHost supports ASGI http and lifespan scopes")

        method = str(scope.get("method") or "GET").upper()
        request = Request(scope, receive=receive)
        rejection = await self.security.validate_request(
            request, is_post=method in {"POST", "PUT", "PATCH"}
        )
        if rejection is not None:
            await rejection(scope, receive, send)
            return

        path = str(scope.get("path") or "/")
        if await handle_liveness(scope, send):
            return
        if path.startswith("/v1/runner/"):
            await self.runner(scope, receive, send)
            return
        if path in {"/v1/activity/beat", "/v1/activity/scan"}:
            await self.activity(scope, receive, send)
            return
        if await self.http.try_handle(scope, receive, send):
            return
        if path == "/mcp" and self.authenticate.auth is not None:
            principal = await self.authenticate(web_request(scope))
            kind = str(principal.claims.get("credential_kind") or "") if principal else ""
            if principal is not None and (
                kind != "hand" or "oc:mcp" not in principal.scopes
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
