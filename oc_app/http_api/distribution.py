"""Permanent pre-MCP REST facade over Distribution's release seam."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import parse_qs

from contexture import Principal
from contexture.web import WebRequest

from oc_app.platform.http import HUMAN_SESSION_KINDS, BearerAuthenticator
from oc_app.platform.http.operations import execute_operation
from oc_app.modules.system.distribution.api import DistributionAPI, DistributionActor

from .public_origin import instance_origin


def _headers(scope: dict) -> dict[str, str]:
    return {bytes(key).decode("latin-1").lower(): bytes(value).decode("latin-1")
            for key, value in scope.get("headers") or ()}


def _web_request(scope: dict) -> WebRequest:
    return WebRequest(method=str(scope.get("method") or "GET").upper(),
                      path=str(scope.get("path") or "/"), headers=_headers(scope), query={})


async def _json(send: Any, status: int, value: object) -> None:
    body = json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str).encode()
    await send({"type": "http.response.start", "status": status, "headers": [
        (b"content-type", b"application/json; charset=utf-8"),
        (b"cache-control", b"no-store"),
        (b"content-length", str(len(body)).encode()),
    ]})
    await send({"type": "http.response.body", "body": body})


def _may_read(principal: Principal) -> bool:
    return bool(
        "distribution:read" in set(principal.scopes)
        or principal.claims.get("credential_kind") in HUMAN_SESSION_KINDS
    )


async def _bytes(send: Any, status: int, body: bytes, content_type: str, *, head: bool = False) -> None:
    await send({"type": "http.response.start", "status": status, "headers": [
        (b"content-type", content_type.encode("ascii")),
        (b"cache-control", b"no-store"),
        (b"content-length", str(len(body)).encode()),
    ]})
    await send({"type": "http.response.body", "body": b"" if head else body})


def _public_base(scope: dict) -> str:
    """This OC's address for launchers and the setup contract (one source with server-info)."""
    return instance_origin(scope) or ""


#: Old installer addresses and the one each now redirects to (06-F8).
_REDIRECTS = {
    "/v1/bootstrap/oc": "/oc",
    "/v1/bootstrap/oc.ps1": "/oc.ps1",
    "/oc-codex.ps1": "/oc.ps1?agent=codex",
    "/v1/bootstrap/oc-codex.ps1": "/oc.ps1?agent=codex",
    "/oc-mcp.ps1": "/oc.ps1?agent=mcp",
    "/v1/bootstrap/oc-mcp.ps1": "/oc.ps1?agent=mcp",
}


class DistributionHttpApplication:
    def __init__(self, authenticate: BearerAuthenticator, api: DistributionAPI,
                 access_resolver: Any | None = None) -> None:
        self.authenticate = authenticate
        self.api = api
        self.access_resolver = access_resolver

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        method = str(scope.get("method") or "GET").upper()
        path = str(scope.get("path") or "/")
        head = method == "HEAD"
        if method in {"GET", "HEAD"} and path in {
            "/oc", "/v1/bootstrap/oc", "/oc.ps1", "/v1/bootstrap/oc.ps1",
            "/oc-codex.ps1", "/v1/bootstrap/oc-codex.ps1",
            "/oc-mcp.ps1", "/v1/bootstrap/oc-mcp.ps1",
            "/setup", "/api/setup", "/setup-redirect.js",
        }:
            base = _public_base(scope)
            try:
                if path == "/api/setup":
                    contract = self.api.setup_contract(base)
                    await _bytes(send, 200, json.dumps(contract, ensure_ascii=False).encode(),
                                 "application/json; charset=utf-8", head=head)
                    return
                elif path == "/setup":
                    value = self.api.setup_guide(base)
                elif path == "/setup-redirect.js":
                    verification = (__import__("os").environ.get("OC_DEVICE_VERIFICATION_URL", "").strip()
                                    or base + "/link")
                    value = self.api.setup_redirect(verification)
                elif path == "/oc.ps1":
                    query = parse_qs(bytes(scope.get("query_string") or b"").decode())
                    agents = query.get("agent", ["mcp"])
                    if len(agents) != 1 or agents[0] not in {"mcp", "claude", "codex"}:
                        await _json(send, 422, {"error": "unsupported_windows_agent"})
                        return
                    value = self.api.windows_launcher(base, agents[0])
                elif path != "/oc":
                    # Old entrances (06-F8): launchers already handed out pull
                    # themselves again from these addresses; send them to the one.
                    query = bytes(scope.get("query_string") or b"").decode()
                    target = _REDIRECTS[path] + (("?" + query) if query and "?" not in _REDIRECTS[path] else "")
                    await send({"type": "http.response.start", "status": 308, "headers": [
                        (b"location", (base + target).encode()), (b"cache-control", b"no-store"),
                        (b"content-length", b"0")]})
                    await send({"type": "http.response.body", "body": b""})
                    return
                else:
                    value = self.api.launcher(base)
            except ValueError:
                await _json(send, 500, {"error": "public_url_not_configured"})
                return
            await _bytes(send, 200, value.body, value.content_type, head=head)
            return

        principal = await self.authenticate(_web_request(scope))
        if principal is None or principal.subject is None:
            await _json(send, 401, {"error": "unauthorized"})
            return
        if self.access_resolver is not None:
            try:
                self.access_resolver(principal.subject, principal)
            except (PermissionError, RuntimeError) as error:
                await _json(send, 403, {"error": str(error)})
                return
        actor = DistributionActor(
            principal_id=principal.subject,
            actor_ref=f"principal://{principal.subject}",
            may_read=True if self.access_resolver is not None else _may_read(principal),
        )
        try:
            if method in {"GET", "HEAD"} and path == "/v1/distribution/setup":
                # The same contract as /api/setup for a signed-in client whose
                # transport reaches only /v1 (the desktop app's Agent page).
                base = _public_base(scope)
                try:
                    contract = self.api.setup_contract(base)
                except ValueError as error:
                    # Name the address that was refused so the page can say which one.
                    # ``detail`` is what a client error keeps: "<code> <address>".
                    await _json(send, 422, {"error": str(error), "origin": base,
                                            "detail": f"{error} {base or '-'}"})
                    return
                await _bytes(send, 200, json.dumps(contract, ensure_ascii=False).encode(),
                             "application/json; charset=utf-8", head=head)
                return
            if method in {"GET", "HEAD"} and path.startswith("/v1/distribution/targets/") and path.endswith("/manifest"):
                target = path[len("/v1/distribution/targets/"):-len("/manifest")]
                query = parse_qs(bytes(scope.get("query_string") or b"").decode())
                payload = await execute_operation(
                    principal,
                    lambda: self.api.manifest(target, (query.get("channel") or ["stable"])[0], actor),
                    threaded=False,
                )
                await _bytes(send, 200, payload.body, payload.content_type, head=head)
                return
            if method in {"GET", "HEAD"} and path.startswith("/v1/distribution/artifacts/"):
                digest = path[len("/v1/distribution/artifacts/"):]
                payload = await execute_operation(
                    principal, lambda: self.api.artifact(digest, actor), threaded=False,
                )
                await _bytes(send, 200, payload.body, payload.content_type, head=head)
                return
            if method in {"GET", "HEAD"} and path.startswith("/bundle/"):
                rest = path[len("/bundle/"):]
                manifest = rest.endswith("/manifest")
                target = rest[:-len("/manifest")] if manifest else rest
                payload = await execute_operation(
                    principal, lambda: self.api.bundle(target, manifest, actor), threaded=False,
                )
                await _bytes(send, 200, payload.body, payload.content_type, head=head)
                return
        except LookupError as error:
            await _json(send, 404, {"error": str(error)})
            return
        except RuntimeError:
            await _json(send, 500, {"error": "release_corrupt"})
            return
        except ValueError as error:
            await _json(send, 422, {"error": str(error)})
            return
        except PermissionError as error:
            await _json(send, 403, {"error": str(error)})
            return
        await _json(send, 404, {"error": "not_found"})


__all__ = ["DistributionHttpApplication"]
