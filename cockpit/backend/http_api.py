"""Private Cockpit Host over the shared OC App Controller runtime.

Business routes are explicit ``contexture.web.Route`` pointers into the same
compiled Role/Tool tree served to agents over MCP. Snapshot and Card-detail
reads remain Host projections: they shape multiple authorities for a browser
and are therefore not disguised as business Tools.
"""
from __future__ import annotations

import asyncio
import hmac
import json
import os
import re
from typing import Any, Mapping
from urllib.parse import parse_qs

from contexture import Principal
from contexture.server import compile_application
from contexture.web import RestSurface, WebRequest

from oc_app.app import app as oc_application
from oc_app.http.routes import HUMAN_ROUTES as ROUTES
from oc_app.policies.principal import Caller, caller_from_principal

from .snapshot import build, card_detail


_PRINCIPAL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_PROJECT = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")
_MAX_PROJECTS = 50

def _token_valid(headers: Mapping[str, str]) -> bool:
    configured = os.environ.get("OC_COCKPIT_BACKEND_TOKEN", "")
    supplied = headers.get("authorization", "")
    return bool(configured) and hmac.compare_digest(supplied, "Bearer " + configured)


def _principal(headers: Mapping[str, str]) -> Principal | None:
    """Accept only the identity assertion made by the token-authenticated Panel."""

    if not _token_valid(headers):
        return None
    subject = headers.get("x-oc-principal", "").strip()
    kind = headers.get("x-oc-principal-kind", "").strip()
    if not _PRINCIPAL.fullmatch(subject) or kind not in {"founder", "partner"}:
        return None
    projects = tuple(
        value.strip() for value in headers.get("x-oc-projects", "").split(",")
        if value.strip()
    )
    if len(projects) > _MAX_PROJECTS or any(
        not _PROJECT.fullmatch(value) for value in projects
    ):
        return None
    founder = kind == "founder"
    return Principal(
        subject=subject,
        client_id="oc-cockpit-panel",
        issuer="oc-cockpit-private-host",
        scopes=frozenset({"oc:founder"} if founder else ()),
        claims={"founder": founder, "projects": projects, "roles": (kind,)},
    )


def _authenticate(request: WebRequest) -> Principal | None:
    return _principal(request.headers)


def _scope_headers(scope: dict[str, Any]) -> dict[str, str]:
    return {
        bytes(key).decode("latin-1").lower(): bytes(value).decode("latin-1")
        for key, value in scope.get("headers") or ()
    }


async def _json(send: Any, status: int, value: object) -> None:
    body = json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), default=str
    ).encode()
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [
            (b"content-type", b"application/json; charset=utf-8"),
            (b"cache-control", b"no-store"),
            (b"content-length", str(len(body)).encode()),
        ],
    })
    await send({"type": "http.response.body", "body": body})


def _caller(principal: Principal) -> Caller:
    return caller_from_principal(principal)


class CockpitApplication:
    """Compose browser projections beside Contexture's explicit REST surface."""

    def __init__(self) -> None:
        self.compiled = compile_application(oc_application)
        self.rest = RestSurface(
            self.compiled.runtime(), routes=ROUTES,
            authenticate=_authenticate,
            # Desk accepts files up to 8 MiB. Allow for the JSON envelope and
            # base64 expansion when a browser writes binary content.
            max_body_bytes=12 * 1024 * 1024,
        )

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope.get("type") == "lifespan":
            await self.rest(scope, receive, send)
            return
        if scope.get("type") != "http":
            raise RuntimeError("CockpitApplication supports ASGI http and lifespan scopes")

        method = str(scope.get("method") or "GET").upper()
        path = str(scope.get("path") or "/")
        headers = _scope_headers(scope)
        if path == "/health":
            valid = _token_valid(headers)
            await _json(
                send, 200 if valid else 401,
                {"ok": True} if valid else {"error": "unauthorized"},
            )
            return

        principal = _principal(headers)
        if principal is None:
            await _json(send, 401, {"error": "unauthorized"})
            return
        caller = _caller(principal)

        if method == "GET" and path == "/v1/snapshot":
            value = await asyncio.to_thread(
                build,
                principal=caller.principal_id,
                allowed_projects=caller.allowed_projects,
                founder=caller.founder,
            )
            await _json(send, 200, value)
            return

        prefix = "/v1/board/card/"
        if method == "GET" and path.startswith(prefix):
            card_id = path[len(prefix):]
            query = bytes(scope.get("query_string") or b"").decode("ascii", "ignore")
            board = (parse_qs(query).get("board") or [""])[0]
            if not card_id or not board:
                await _json(send, 400, {"error": "card_and_board_required"})
                return
            value = await asyncio.to_thread(
                card_detail,
                principal=caller.principal_id,
                allowed_projects=caller.allowed_projects,
                founder=caller.founder,
                board=board,
                card_id=card_id,
            )
            await _json(
                send, 200 if value is not None else 404,
                value if value is not None else {"error": "not_found"},
            )
            return

        await self.rest(scope, receive, send)


application = CockpitApplication()


def main() -> None:
    if not os.environ.get("OC_COCKPIT_BACKEND_TOKEN"):
        raise RuntimeError("OC_COCKPIT_BACKEND_TOKEN is required")
    import uvicorn
    uvicorn.run(
        application,
        host=os.environ.get("OC_COCKPIT_BACKEND_HOST", "0.0.0.0"),
        port=int(os.environ.get("OC_COCKPIT_BACKEND_PORT", "8948")),
        access_log=False,
    )


if __name__ == "__main__":
    main()
