"""One ASGI host for OC App's MCP and explicit REST surfaces."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs

from contexture.server import ContextureOptions, compile_application
from contexture.web import RestSurface, WebRequest
from mcp.server.transport_security import (
    TransportSecurityMiddleware,
    TransportSecuritySettings,
)
from starlette.requests import Request

from oc_app.app import app as oc_application
from oc_app.domains.account.http import AccountHttpApplication
from oc_app.domains.distribution import DistributionHttpApplication
from oc_app.domains.runner import RunnerHttpApplication
from oc_app.integrations.hermes.http import HermesRunHttpApplication
from oc_app.policies.principal import caller_from_principal
from oc_app.read_models.human import build as build_human_snapshot
from oc_app.read_models.human import card_detail

from .auth import BearerAuthenticator
from .routes import HUMAN_ROUTES


_LOOPBACK_SECURITY = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*"],
    allowed_origins=[
        "http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*",
    ],
)


async def _json(send: Any, status: int, value: object, *, head: bool = False) -> None:
    body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [
            (b"content-type", b"application/json; charset=utf-8"),
            (b"cache-control", b"no-store"),
            (b"content-length", str(len(body)).encode()),
        ],
    })
    await send({"type": "http.response.body", "body": b"" if head else body})


def _headers(scope: dict) -> dict[str, str]:
    return {
        bytes(key).decode("latin-1").lower(): bytes(value).decode("latin-1")
        for key, value in scope.get("headers") or ()
    }


def _web_request(scope: dict) -> WebRequest:
    query = {
        key: tuple(values)
        for key, values in parse_qs(
            bytes(scope.get("query_string") or b"").decode("utf-8"),
            keep_blank_values=True,
        ).items()
    }
    return WebRequest(
        method=str(scope.get("method") or "GET").upper(),
        path=str(scope.get("path") or "/"),
        headers=_headers(scope),
        query=query,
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
        if path == "/health/live":
            if method not in {"GET", "HEAD"}:
                await _json(send, 405, {"error": "method_not_allowed"})
                return
            await _json(send, 200, {"ok": True, "service": "oc-app"}, head=method == "HEAD")
            return

        if method == "GET" and path == "/v1/snapshot":
            principal = await self.authenticate(_web_request(scope))
            if principal is None:
                await _json(send, 401, {"error": "unauthorized"})
                return
            caller = caller_from_principal(principal)
            value = await asyncio.to_thread(
                build_human_snapshot,
                principal=caller.principal_id,
                allowed_projects=caller.allowed_projects,
                founder=caller.founder,
            )
            await _json(send, 200, value)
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

        card_prefix = "/v1/board/card/"
        if method == "GET" and path.startswith(card_prefix):
            principal = await self.authenticate(_web_request(scope))
            if principal is None:
                await _json(send, 401, {"error": "unauthorized"})
                return
            card_id = path[len(card_prefix):]
            query = parse_qs(
                bytes(scope.get("query_string") or b"").decode("utf-8"),
                keep_blank_values=True,
            )
            board = (query.get("board") or [""])[0]
            if not card_id or not board:
                await _json(send, 400, {"error": "card_and_board_required"})
                return
            caller = caller_from_principal(principal)
            value = await asyncio.to_thread(
                card_detail,
                principal=caller.principal_id,
                allowed_projects=caller.allowed_projects,
                founder=caller.founder,
                board=board,
                card_id=card_id,
            )
            await _json(
                send,
                200 if value is not None else 404,
                value if value is not None else {"error": "not_found"},
            )
            return
        if path.startswith("/v1/"):
            await self.rest(scope, receive, send)
            return
        if path == "/mcp" and self.authenticate.auth is not None:
            principal = await self.authenticate(_web_request(scope))
            if principal is not None and principal.claims.get("credential_kind") == "bootstrap":
                await _json(send, 403, {"error": "bootstrap_credentials_cannot_use_mcp"})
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
    server = compiled.server()
    wire = server.build(auth=options.auth)
    transport = options.transport_kwargs()
    transport.pop("port", None)  # uvicorn owns the listening socket.
    mcp = wire.streamable_http_app(**transport)
    authenticate = BearerAuthenticator(options.auth)
    rest = RestSurface(
        compiled.runtime(),
        routes=HUMAN_ROUTES,
        authenticate=authenticate,
        # Desk may carry an 8 MiB binary through a JSON/base64 envelope.
        max_body_bytes=12 * 1024 * 1024,
    )
    runtime = compiled.runtime()
    return SingleFacadeApplication(
        compiled=compiled,
        server=server,
        mcp=mcp,
        rest=rest,
        authenticate=authenticate,
        account=AccountHttpApplication(authenticate),
        hermes_runs=HermesRunHttpApplication(authenticate),
        distribution=DistributionHttpApplication(authenticate, runtime),
        runner=RunnerHttpApplication(authenticate, runtime),
        security=_security(options, transport),
    )


__all__ = ["SingleFacadeApplication", "create_application"]
