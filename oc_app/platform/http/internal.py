"""In-process HTTP sub-requests against an OC App ASGI surface.

The session surface composes a few existing human routes (for example the
Account self projection) without a network hop.  A sub-request goes through
exactly the same routing, authentication and authorization as an external
request carrying the same credential.
"""

from __future__ import annotations

import json
from typing import Any, Awaitable, Callable
from urllib.parse import urlencode

Handler = Callable[[dict, Any, Any], Awaitable[bool]]


async def internal_request(
    handle: Handler,
    method: str,
    path: str,
    *,
    bearer: str | None = None,
    query: dict[str, str] | None = None,
    body: dict | None = None,
) -> tuple[int, Any]:
    payload = json.dumps(body).encode() if body is not None else b""
    request_headers = [(b"accept", b"application/json")]
    if bearer:
        request_headers.append((b"authorization", f"Bearer {bearer}".encode()))
    if body is not None:
        request_headers.append((b"content-type", b"application/json"))
    scope = {
        "type": "http",
        "method": method.upper(),
        "path": path,
        "raw_path": path.encode(),
        "query_string": urlencode(query or {}).encode(),
        "headers": request_headers,
        "client": ("127.0.0.1", 0),
        "server": ("oc-app.internal", 0),
        "scheme": "http",
    }
    delivered = False

    async def receive() -> dict:
        nonlocal delivered
        if delivered:
            return {"type": "http.disconnect"}
        delivered = True
        return {"type": "http.request", "body": payload, "more_body": False}

    status = 500
    chunks: list[bytes] = []

    async def send(message: dict) -> None:
        nonlocal status
        if message["type"] == "http.response.start":
            status = int(message["status"])
        elif message["type"] == "http.response.body":
            chunks.append(bytes(message.get("body") or b""))

    handled = await handle(scope, receive, send)
    if handled is False:
        return 404, {"error": "not_found"}
    raw = b"".join(chunks)
    try:
        value = json.loads(raw) if raw else None
    except (UnicodeDecodeError, json.JSONDecodeError):
        value = None
    return status, value


__all__ = ["internal_request"]
