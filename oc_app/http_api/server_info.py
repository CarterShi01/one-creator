"""Public server facts and the published MCP role map for human clients."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from oc_app.platform.http import BearerAuthenticator, web_request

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


def server_info(environ: dict[str, str] | None = None) -> dict:
    env = os.environ if environ is None else environ

    def value(name: str) -> str | None:
        raw = str(env.get(name, "") or "").strip().rstrip("/")
        return raw or None

    return {
        "schema": "oc.server-info/1",
        "product_version": value("CONTEXTOCTOPUS_RELEASE_VERSION") or "development",
        "api_contract": API_CONTRACT,
        "official_origin": value("OC_OFFICIAL_HOME_ORIGIN"),
        "public_origin": value("OC_PRIVATE_PUBLIC_ORIGIN") or value("OC_APP_PUBLIC_URL"),
        "workbench": {
            "url": value("OC_OMNIGENT_WORKBENCH_URL"),
            "sso_enabled": str(env.get("OC_OIDC_PROVIDER_ENABLED", "")).strip() == "1",
        },
    }


@dataclass(slots=True)
class ServerInfoHttpApplication:
    authenticate: BearerAuthenticator
    role_map_file: Path = ROLE_MAP_FILE
    _role_map: tuple[bytes, str] | None = field(default=None, init=False)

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
            payload = json.dumps(server_info(), separators=(",", ":")).encode()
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
        etag = f'"{digest}"'
        headers = [
            (b"etag", etag.encode()),
            (b"cache-control", b"private, max-age=300, stale-while-revalidate=600"),
            (b"x-content-type-options", b"nosniff"),
        ]
        if request.headers.get("if-none-match", "") in {etag, digest}:
            await _send(send, 304, b"", headers)
            return True
        await _send(send, 200, b"" if method == "HEAD" else raw, headers)
        return True


__all__ = ["API_CONTRACT", "ServerInfoHttpApplication", "server_info"]
