"""Small ASGI/Contexture HTTP translation helpers shared by Host surfaces."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import parse_qs

from contexture.web import WebRequest


async def send_json(
    send: Any, status: int, value: object, *, head: bool = False
) -> None:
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
    await send({"type": "http.response.body", "body": b"" if head else body})


def headers(scope: dict) -> dict[str, str]:
    return {
        bytes(key).decode("latin-1").lower(): bytes(value).decode("latin-1")
        for key, value in scope.get("headers") or ()
    }


def web_request(scope: dict) -> WebRequest:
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
        headers=headers(scope),
        query=query,
    )


__all__ = ["headers", "send_json", "web_request"]
