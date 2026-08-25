"""One ASGI host for OC App's MCP and explicit REST surfaces."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from contexture.server import ContextureOptions, compile_application
from contexture.web import RestSurface
from mcp.server.transport_security import (
    TransportSecurityMiddleware,
    TransportSecuritySettings,
)
from starlette.requests import Request

from oc_app.bootstrap.application import app as oc_application
from oc_app.hosts.rest.distribution import DistributionHttpApplication
from oc_app.hosts.machine import RunnerHttpApplication
from oc_app.hosts.rest.agent_run import HermesRunHttpApplication

from .authentication import BearerAuthenticator
from .http import send_json, web_request
from .mcp import build_mcp_surface
from .rest import AccountHttpApplication, CockpitReadApplication, build_rest_surface
from .system import handle_liveness


_LOOPBACK_SECURITY = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*"],
    allowed_origins=[
        "http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*",
    ],
)


@dataclass(slots=True)
class SingleFacadeApplication:
    """Dispatch HTTP without introducing a second business gateway.

    The MCP child owns the one serving lifespan.  Its session manager opens
    the compiled Index exactly once; REST receives requests over another
    ``ApplicationRuntime`` view of that same Index and is never sent a second
    lifespan scope.
    """

    compiled: Any
    server: Any
    mcp: Any
    rest: RestSurface
    authenticate: BearerAuthenticator
    cockpit: CockpitReadApplication
    account: AccountHttpApplication
    hermes_runs: HermesRunHttpApplication
    distribution: DistributionHttpApplication
    runner: RunnerHttpApplication
    security: TransportSecurityMiddleware

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        scope_type = scope.get("type")
        if scope_type == "lifespan":
            await self.mcp(scope, receive, send)
            return
        if scope_type != "http":
            raise RuntimeError("SingleFacadeApplication supports ASGI http and lifespan scopes")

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

        if await self.cockpit.try_handle(scope, receive, send):
            return

        if path == "/admission" or path.startswith("/v1/account/") or path == "/v1/bootstrap/sessions":
            await self.account(scope, receive, send)
            return

        if path == "/v1/agent-runs" or path.startswith("/v1/agent-runs/"):
            await self.hermes_runs(scope, receive, send)
            return

        if path in {"/oc", "/v1/bootstrap/oc"} or path.startswith("/bundle/") or path.startswith("/v1/distribution/"):
            await self.distribution(scope, receive, send)
            return

        if path.startswith("/v1/runner/"):
            await self.runner(scope, receive, send)
            return

        if path.startswith("/v1/"):
            await self.rest(scope, receive, send)
            return
        if path == "/mcp" and self.authenticate.auth is not None:
            principal = await self.authenticate(web_request(scope))
            if principal is not None and principal.claims.get("credential_kind") == "bootstrap":
                await send_json(send, 403, {"error": "bootstrap_credentials_cannot_use_mcp"})
                return
        # The SDK app owns /mcp and its RFC 9728 metadata route.  Unknown
        # non-REST paths receive its ordinary 404 instead of being proxied.
        await self.mcp(scope, receive, send)


def _security(options: ContextureOptions, transport: dict[str, Any]) -> TransportSecurityMiddleware:
    settings = transport.get("transport_security")
    if settings is None and options.resolved_host in {"127.0.0.1", "localhost", "::1", "[::1]"}:
        settings = _LOOPBACK_SECURITY
    return TransportSecurityMiddleware(settings)


def create_application(options: ContextureOptions) -> SingleFacadeApplication:
    """Compile OC App once and build both protocol surfaces from that result."""

    if options.transport != "streamable-http":
        raise ValueError("the unified OC App Host requires streamable-http transport")
    compiled = compile_application(oc_application)
    mcp_surface = build_mcp_surface(compiled, options)
    authenticate = BearerAuthenticator(options.auth)
    rest = build_rest_surface(compiled, authenticate)
    runtime = compiled.runtime()
    return SingleFacadeApplication(
        compiled=compiled,
        server=mcp_surface.server,
        mcp=mcp_surface.application,
        rest=rest,
        authenticate=authenticate,
        cockpit=CockpitReadApplication(
            authenticate, compiled.index.channels.cockpit_query_api
        ),
        account=AccountHttpApplication(authenticate, compiled.index.channels.account_api),
        hermes_runs=HermesRunHttpApplication(
            authenticate, compiled.index.channels.agent_run_api
        ),
        distribution=DistributionHttpApplication(
            authenticate, compiled.index.channels.distribution_api
        ),
        runner=RunnerHttpApplication(authenticate, runtime),
        security=_security(options, mcp_surface.transport),
    )


__all__ = ["SingleFacadeApplication", "create_application"]
