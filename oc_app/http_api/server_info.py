"""Public server facts and the published MCP role map for human clients."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from oc_app.platform.http import BearerAuthenticator, web_request
from oc_app.platform.http.authentication import request_credential
from oc_app.platform.http.internal import Handler, internal_request

from .public_origin import instance_origin

#: Bumped only when a frontend must change to keep working against ``/v1``.
API_CONTRACT = 1
SERVER_INFO = "/v1/server-info"
ROLE_MAP = "/v1/system/role-map"
ROLE_MAP_FILE = Path(__file__).resolve().parents[1] / "architecture" / "mcp-role-map.v2.json"


async def _send(send: Any, status: int, payload: bytes, headers: list[tuple[bytes, bytes]]) -> None:
    response = [(b"content-length", str(len(payload)).encode()), *headers]
    if payload:
        response.append((b"content-type", b"application/json; charset=utf-8"))
    await send({"type": "http.response.start", "status": status, "headers": response})
    await send({"type": "http.response.body", "body": payload})


def role_map_digest(value: object) -> str:
    """Match the role-map generator: key-sorted, whitespace-free JSON."""

    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def with_served_runtime(static_map: dict, served: object) -> dict:
    """Replace the Runtime surface with the one the managed graph serves.

    The Architecture surface stays the reviewed static one.
    """

    if not isinstance(served, dict) or served.get("schema") != "oc.mcp-role-map-surface/1":
        raise ValueError("served Runtime surface schema mismatch")
    surface = served.get("surface")
    if not isinstance(surface, dict) or surface.get("id") != "runtime":
        raise ValueError("served surface must be the Runtime surface")
    architecture = [item for item in static_map["surfaces"] if item.get("id") == "architecture"]
    body = {"schema": "oc.mcp-role-map/2", "surfaces": [surface, *architecture]}
    return {**body, "content_digest": role_map_digest(body)}


def server_info(environ: dict[str, str] | None = None, scope: dict | None = None) -> dict:
    """Public facts about this OC. ``public_origin`` is the one address the
    Agent setup contract also uses (``public_origin.instance_origin``)."""
    env = os.environ if environ is None else environ

    def value(name: str) -> str | None:
        raw = str(env.get(name, "") or "").strip().rstrip("/")
        return raw or None

    return {
        "schema": "oc.server-info/1",
        "product": "oc",
        "product_version": value("CONTEXTOCTOPUS_RELEASE_VERSION") or "development",
        "api_contract": API_CONTRACT,
        "official_origin": value("OC_OFFICIAL_HOME_ORIGIN"),
        "public_origin": instance_origin(scope, env),
        # How a person proves who they are here; never who the members are.
        "sign_in": "official_account" if value("OC_IDENTITY_PROVIDER") == "home_handoff" else None,
        "device_authorization": "/v1/auth/client/start",
    }


@dataclass(slots=True)
class ServerInfoHttpApplication:
    authenticate: BearerAuthenticator
    role_map_file: Path = ROLE_MAP_FILE
    #: In-process access to the managed graph's served Runtime surface.
    handle: Handler | None = None
    _role_map: tuple[bytes, str] | None = field(default=None, init=False)

    async def _served_runtime(self, request) -> object | None:
        """The managed graph's Runtime surface, or None when the static Team serves."""

        credential, _ = request_credential(request)
        if self.handle is None or not credential:
            return None
        status, value = await internal_request(
            self.handle, "GET", "/v1/graph/role-map-surface", bearer=credential,
        )
        return value if status == 200 else None

    def _load_role_map(self) -> tuple[bytes, str] | None:
        if self._role_map is None:
            try:
                raw = self.role_map_file.read_bytes()
                document = json.loads(raw)
            except (OSError, ValueError):
                return None
            digest = document.get("content_digest") if isinstance(document, dict) else None
            if (not isinstance(digest, str) or document.get("schema") != "oc.mcp-role-map/2"
                    or not isinstance(document.get("surfaces"), list)):
                return None
            self._role_map = (raw, digest)
        return self._role_map

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        path = str(scope.get("path") or "/")
        if path not in {SERVER_INFO, ROLE_MAP}:
            return False
        method = str(scope.get("method") or "GET").upper()
        if method not in {"GET", "HEAD"}:
            await _send(send, 405, b'{"error":"method_not_allowed"}', [(b"allow", b"GET")])
            return True
        if path == SERVER_INFO:
            payload = json.dumps(server_info(scope=scope), separators=(",", ":")).encode()
            await _send(send, 200, b"" if method == "HEAD" else payload, [(b"cache-control", b"no-store")])
            return True
        request = web_request(scope)
        if await self.authenticate(request) is None:
            await _send(send, 401, b'{"error":"unauthorized","login_required":true}',
                        [(b"cache-control", b"no-store")])
            return True
        loaded = self._load_role_map()
        if loaded is None:
            await _send(send, 503, b'{"error":"role_map_unavailable"}', [(b"cache-control", b"no-store")])
            return True
        raw, digest = loaded
        source = b"static"
        served = await self._served_runtime(request)
        if served is not None:
            try:
                merged = with_served_runtime(json.loads(raw), served)
            except (ValueError, KeyError, TypeError):
                await _send(send, 503, b'{"error":"role_map_unavailable"}', [(b"cache-control", b"no-store")])
                return True
            raw = json.dumps(merged, ensure_ascii=False, separators=(",", ":")).encode()
            digest = merged["content_digest"]
            source = b"served"
        etag = f'"{digest}"'
        headers = [
            (b"etag", etag.encode()),
            (b"cache-control", b"private, max-age=300, stale-while-revalidate=600"
             if source == b"static" else b"private, no-store"),
            (b"x-oc-role-map-source", source),
            (b"x-content-type-options", b"nosniff"),
        ]
        if request.headers.get("if-none-match", "") in {etag, digest}:
            await _send(send, 304, b"", headers)
            return True
        await _send(send, 200, b"" if method == "HEAD" else raw, headers)
        return True


__all__ = ["API_CONTRACT", "ServerInfoHttpApplication", "role_map_digest", "server_info", "with_served_runtime"]
