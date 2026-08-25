"""Host-owned liveness endpoint; it never enters a business module."""

from __future__ import annotations

import json
from typing import Any


async def handle_liveness(scope: dict, send: Any) -> bool:
    if str(scope.get("path") or "/") != "/health/live":
        return False
    method = str(scope.get("method") or "GET").upper()
    if method not in {"GET", "HEAD"}:
        value = {"error": "method_not_allowed"}
        status = 405
    else:
        value = {"ok": True, "service": "oc-app"}
        status = 200
    body = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json; charset=utf-8"),
                (b"cache-control", b"no-store"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send(
        {"type": "http.response.body", "body": b"" if method == "HEAD" else body}
    )
    return True


__all__ = ["handle_liveness"]
