"""Build the isolated Architecture MCP process without Runtime services."""

from __future__ import annotations

import hmac
from dataclasses import dataclass
from typing import Any

from mcp.server.transport_security import TransportSecurityMiddleware
from starlette.requests import Request

from oc_app.architecture import compile_architecture
from oc_app.architecture.validation import architecture_digest
from oc_app.hosts.service.application import transport_security
from oc_app.platform.http import send_json
from oc_app.platform.http.asgi import headers


@dataclass(slots=True)
class ArchitectureHost:
    """Own only Architecture transport, admission, health, and MCP lifespan."""

    compiled: Any
    server: Any
    mcp: Any
    security: TransportSecurityMiddleware
    auth: Any
    allow_anonymous: bool

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        scope_type = scope.get("type")
        if scope_type == "lifespan":
            await self.mcp(scope, receive, send)
            return
        if scope_type != "http":
            raise RuntimeError("ArchitectureHost supports ASGI http and lifespan scopes")

        method = str(scope.get("method") or "GET").upper()
        request = Request(scope, receive=receive)
        rejection = await self.security.validate_request(
            request, is_post=method in {"POST", "PUT", "PATCH"}
        )
        if rejection is not None:
            await rejection(scope, receive, send)
            return

        path = str(scope.get("path") or "/")
        if path in {"/health/live", "/health/ready"}:
            if method not in {"GET", "HEAD"}:
                await send_json(send, 405, {"error": "method_not_allowed"})
                return
            value = {
                "ok": True,
                "service": "oc-architecture",
                "version": self.server.version,
            }
            if path.endswith("ready"):
                value["architecture_digest"] = architecture_digest(self.compiled)
            await send_json(send, 200, value, head=method == "HEAD")
            return

        if path.startswith("/architecture/mcp"):
            admission = await self._admit(scope)
            if admission is not None:
                status, body = admission
                await send_json(send, status, body)
                return
        await self.mcp(scope, receive, send)

    async def _admit(self, scope: dict) -> tuple[int, dict[str, str]] | None:
        if self.auth is None:
            return None if self.allow_anonymous else (401, {"error": "authentication_required"})
        supplied = headers(scope).get("authorization", "")
        scheme, separator, token = supplied.partition(" ")
        if not separator or not hmac.compare_digest(scheme.lower(), "bearer") or not token.strip():
            return 401, {"error": "authentication_required"}
        principal = await self.auth.verifier.verify(token.strip())
        if principal is None:
            return 401, {"error": "invalid_credential"}
        kind = str(principal.claims.get("credential_kind") or "")
        if kind != "architecture" or "oc:architecture" not in principal.scopes:
            return 403, {"error": "architecture_credential_required"}
        return None


def build_architecture_host(
    options: Any,
    *,
    locale: str | None = None,
) -> ArchitectureHost:
    """Compile one independent Index and mount it on its own MCP application."""

    if options.transport != "streamable-http":
        raise ValueError("Architecture Host requires streamable-http transport")
    if options.path != "/architecture/mcp":
        raise ValueError("Architecture Host path must be /architecture/mcp")
    compiled = compile_architecture()
    server = compiled.server(locale=locale)
    wire = server.build(auth=options.auth)
    transport = options.transport_kwargs()
    transport.pop("port", None)
    mcp = wire.streamable_http_app(**transport)
    return ArchitectureHost(
        compiled=compiled,
        server=server,
        mcp=mcp,
        security=transport_security(options, transport),
        auth=options.auth,
        allow_anonymous=bool(options.allow_anonymous),
    )


__all__ = ["ArchitectureHost", "build_architecture_host"]
