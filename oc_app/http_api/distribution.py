"""Permanent pre-MCP REST facade over Distribution's release seam."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import parse_qs

from contexture import Principal
from contexture.web import WebRequest

from oc_app.platform.http import HUMAN_SESSION_KINDS, BearerAuthenticator
from oc_app.platform.http.operations import execute_operation
from oc_app.modules.distribution.api import DistributionAPI, DistributionActor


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


def _may_write(principal: Principal) -> bool:
    return _may_read(principal) and bool(
        "distribution:write-receipt" in set(principal.scopes)
        or principal.claims.get("credential_kind") in HUMAN_SESSION_KINDS
    )


async def _bytes(send: Any, status: int, body: bytes, content_type: str, *, head: bool = False) -> None:
    await send({"type": "http.response.start", "status": status, "headers": [
        (b"content-type", content_type.encode("ascii")),
        (b"cache-control", b"no-store"),
        (b"content-length", str(len(body)).encode()),
    ]})
    await send({"type": "http.response.body", "body": b"" if head else body})


async def _body(receive: Any, maximum: int = 16 * 1024) -> dict:
    value = bytearray()
    while True:
        message = await receive()
        if message.get("type") != "http.request":
            continue
        value.extend(message.get("body") or b"")
        if len(value) > maximum:
            raise ValueError("body_too_large")
        if not message.get("more_body"):
            break
    try:
        document = json.loads(value or b"{}")
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("invalid_json") from error
    if not isinstance(document, dict):
        raise ValueError("body_must_be_object")
    return document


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
            headers = _headers(scope)
            forwarded = headers.get("x-forwarded-host", "").split(",", 1)[0].strip()
            host = forwarded or headers.get("host", "")
            proto = headers.get("x-forwarded-proto", "http").split(",", 1)[0].strip()
            configured = __import__("os").environ.get("OC_APP_PUBLIC_URL", "").rstrip("/")
            base = configured or f"{proto}://{host}"
            try:
                if path == "/api/setup":
                    runtime = __import__("os").environ.get("OC_RUNTIME_PUBLIC_URL", "")
                    contract = self.api.setup_contract(base, runtime)
                    await _bytes(send, 200, json.dumps(contract, ensure_ascii=False).encode(),
                                 "application/json; charset=utf-8", head=head)
                    return
                elif path == "/setup":
                    runtime = __import__("os").environ.get(
                        "OC_RUNTIME_PUBLIC_URL", ""
                    ).rstrip("/")
                    value = self.api.setup_guide(base, runtime)
                elif path == "/setup-redirect.js":
                    verification = __import__("os").environ.get(
                        "OC_DEVICE_VERIFICATION_URL",
                        "https://oc.enjoyapier.cloud/link",
                    )
                    value = self.api.setup_redirect(verification)
                elif path in {"/oc.ps1", "/v1/bootstrap/oc.ps1"}:
                    query = parse_qs(bytes(scope.get("query_string") or b"").decode())
                    agents = query.get("agent", ["mcp"])
                    if len(agents) != 1 or agents[0] not in {"mcp", "claude", "codex"}:
                        await _json(send, 422, {"error": "unsupported_windows_agent"})
                        return
                    value = self.api.windows_launcher(base, agents[0])
                elif path in {"/oc-codex.ps1", "/v1/bootstrap/oc-codex.ps1"}:
                    value = self.api.windows_launcher(base, "codex")
                elif path in {"/oc-mcp.ps1", "/v1/bootstrap/oc-mcp.ps1"}:
                    value = self.api.windows_launcher(base, "mcp")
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
            may_write_receipt=(
                True if self.access_resolver is not None else _may_write(principal)
            ),
        )
        try:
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
            if method == "POST" and path == "/v1/distribution/receipts":
                document = await _body(receive)
                result = self.api.append_receipt(document, actor)
                await _json(send, 201, result)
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
