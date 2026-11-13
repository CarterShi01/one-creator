"""Content-free HTTP correlation, scoped across async and worker boundaries."""

from __future__ import annotations

import logging
import re
from time import perf_counter
from typing import Any
from uuid import uuid4

from oc_app.platform.invocation.context import current_request_id as request_id

_ID = re.compile(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}\Z")
_log = logging.getLogger("oc.http.requests")


async def trace_request(scope: dict, receive: Any, send: Any, handle: Any) -> None:
    supplied = [value for key, value in scope.get("headers", ())
                if key.lower() == b"x-request-id"]
    candidate = supplied[0].decode("ascii", errors="replace") if len(supplied) == 1 else ""
    identifier = candidate if _ID.fullmatch(candidate) else str(uuid4())
    scope["oc.request_id"] = identifier
    token = request_id.set(identifier)
    started = perf_counter()
    status = 500
    response_started = False

    async def traced_send(message: dict) -> None:
        nonlocal status, response_started
        if message["type"] == "http.response.start":
            response_started = True
            status = message["status"]
            message = {
                **message,
                "headers": [
                    (key, value) for key, value in message.get("headers", ())
                    if key.lower() != b"x-request-id"
                ] + [(b"x-request-id", identifier.encode("ascii"))],
            }
        await send(message)

    try:
        await handle(scope, receive, traced_send)
    except Exception:
        if not response_started:
            await traced_send({"type": "http.response.start", "status": 500,
                               "headers": [(b"content-type", b"application/json"),
                                           (b"cache-control", b"no-store")]})
            await traced_send({"type": "http.response.body",
                               "body": b'{"error":"internal_error"}'})
        raise
    finally:
        # No URL, headers, error messages or payloads: the request id is enough
        # to join the local action log without duplicating private content.
        _log.info("request_id=%s status=%s duration_ms=%s",
                  identifier, status, round((perf_counter() - started) * 1000))
        request_id.reset(token)
