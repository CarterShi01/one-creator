"""Permanent pre-MCP REST facade over Distribution's release seam."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qs

from contexture import Principal
from contexture.core.model.runtime import ApplicationRuntime
from contexture.web import WebRequest

from distribution.bundle.service import ReleaseCatalog, ReleaseCorrupt, ReleaseNotFound, render_launcher
from oc_app.http.auth import BearerAuthenticator
from oc_app.policies.principal import caller_from_principal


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
    claims = principal.claims
    return bool(
        {"distribution:read", "oc:founder", "founder"} & set(principal.scopes)
        or claims.get("founder")
        or claims.get("credential_kind") == "account_session"
    )


def _may_write(principal: Principal) -> bool:
    return _may_read(principal) and bool(
        {"distribution:write-receipt", "oc:founder", "founder"} & set(principal.scopes)
        or principal.claims.get("founder")
        or principal.claims.get("credential_kind") == "account_session"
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
    def __init__(self, authenticate: BearerAuthenticator, runtime: ApplicationRuntime,
                 catalog: ReleaseCatalog | None = None) -> None:
        self.authenticate = authenticate
        self.runtime = runtime
        self.catalog = catalog or ReleaseCatalog.repository_default()

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        method = str(scope.get("method") or "GET").upper()
        path = str(scope.get("path") or "/")
        head = method == "HEAD"
        if method in {"GET", "HEAD"} and path in {"/oc", "/v1/bootstrap/oc"}:
            headers = _headers(scope)
            forwarded = headers.get("x-forwarded-host", "").split(",", 1)[0].strip()
            host = forwarded or headers.get("host", "")
            proto = headers.get("x-forwarded-proto", "http").split(",", 1)[0].strip()
            configured = __import__("os").environ.get("OC_APP_PUBLIC_URL", "").rstrip("/")
            base = configured or f"{proto}://{host}"
            try:
                value = render_launcher(base_url=base)
            except ValueError:
                await _json(send, 500, {"error": "public_url_not_configured"})
                return
            await _bytes(send, 200, value, "text/x-shellscript; charset=utf-8", head=head)
            return

        principal = await self.authenticate(_web_request(scope))
        if principal is None:
            await _json(send, 401, {"error": "unauthorized"})
            return
        if method in {"GET", "HEAD"} and not _may_read(principal):
            await _json(send, 403, {"error": "distribution_read_forbidden"})
            return
        try:
            if method in {"GET", "HEAD"} and path.startswith("/v1/distribution/targets/") and path.endswith("/manifest"):
                target = path[len("/v1/distribution/targets/"):-len("/manifest")]
                query = parse_qs(bytes(scope.get("query_string") or b"").decode())
                release = self.catalog.resolve(target, channel=(query.get("channel") or ["stable"])[0])
                await _bytes(send, 200, release.manifest_bytes, "application/json", head=head)
                return
            if method in {"GET", "HEAD"} and path.startswith("/v1/distribution/artifacts/"):
                digest = path[len("/v1/distribution/artifacts/"):]
                release = self.catalog.by_digest(digest)
                await _bytes(send, 200, release.artifact_bytes(), "application/gzip", head=head)
                return
            if method in {"GET", "HEAD"} and path.startswith("/bundle/"):
                rest = path[len("/bundle/"):]
                manifest = rest.endswith("/manifest")
                target = rest[:-len("/manifest")] if manifest else rest
                release = self.catalog.resolve(target)
                value = release.manifest_bytes if manifest else release.artifact_bytes()
                await _bytes(send, 200, value, "application/json" if manifest else "application/gzip", head=head)
                return
            if method == "POST" and path == "/v1/distribution/receipts":
                if not _may_write(principal):
                    await _json(send, 403, {"error": "distribution_receipt_forbidden"})
                    return
                document = await _body(receive)
                outcome = str(document.get("outcome") or "")
                if outcome not in {"prepared", "applied", "verified", "rolled_back", "failed"}:
                    raise ValueError("invalid_outcome")
                receipt_id = str(document.get("receipt_id") or "")
                target = str(document.get("target") or "")
                digest = str(document.get("digest") or "")
                if not receipt_id or target not in {"claude-code", "codex", "hermes", "runner", "activity"}:
                    raise ValueError("invalid_receipt")
                result = await self.runtime.invoke("audit/append", {
                    "receipt_id": "distribution:" + receipt_id,
                    "type": "distribution",
                    "timestamp": str(document.get("timestamp") or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")),
                    "actor": caller_from_principal(principal).ref,
                    "target_refs": [f"distribution://target/{target}", f"distribution://artifact/{digest}"],
                    "outcome": outcome,
                    "evidence_refs": [str(value) for value in document.get("evidence_refs") or [f"artifact://{digest}"]],
                }, principal=principal)
                await _json(send, 201, result)
                return
        except ReleaseNotFound as error:
            await _json(send, 404, {"error": str(error)})
            return
        except ReleaseCorrupt:
            await _json(send, 500, {"error": "release_corrupt"})
            return
        except ValueError as error:
            await _json(send, 422, {"error": str(error)})
            return
        await _json(send, 404, {"error": "not_found"})


__all__ = ["DistributionHttpApplication"]
