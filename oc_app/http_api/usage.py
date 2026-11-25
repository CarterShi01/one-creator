"""The usage ledger over HTTP (Contexture ADR 026; `oc_app.platform.usage`).

``GET /v1/usage?prefix=project://`` answers which objects under a prefix were
used: last read, last write, counts for 1/3/7/30 days and an ordering score.
``POST /v1/usage/views`` lets a client report that a person opened an object
(a project, Task, member or Agent page) — the one human read the server cannot
see by itself, because those pages are composed from list reads. A request the
client marks ``X-Contexture-Intent: background`` (refreshes, prefetch) is never
a use.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from oc_app.platform.http import BearerAuthenticator, send_json, web_request
from oc_app.platform.usage import VIEWABLE_PREFIXES, record_use, usage_telemetry

from .query import query_values
from .routing import _json_body

USAGE = "/v1/usage"
VIEWS = "/v1/usage/views"
#: At most this many objects in one view report.
MAX_VIEWS = 8


def _background(scope: dict) -> bool:
    for key, value in scope.get("headers") or ():
        if bytes(key).lower() == b"x-contexture-intent":
            return bytes(value).decode("latin-1").strip().lower() == "background"
    return False


def _windows(raw: str) -> tuple[int, ...]:
    values = []
    for part in (raw or "1,3,7,30").split(","):
        part = part.strip()
        if part.isdigit() and 1 <= int(part) <= 90:
            values.append(int(part))
    return tuple(sorted(set(values))) or (1, 3, 7, 30)


@dataclass(slots=True)
class UsageHttpApplication:
    authenticate: BearerAuthenticator

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        path = str(scope.get("path") or "/")
        if path not in {USAGE, VIEWS}:
            return False
        method = str(scope.get("method") or "GET").upper()
        principal = await self.authenticate(web_request(scope))
        if principal is None:
            await send_json(send, 401, {"error": "unauthorized"})
            return True
        if path == USAGE:
            if method != "GET":
                await send_json(send, 405, {"error": "method_not_allowed"})
                return True
            values = query_values(scope)
            prefix = str(values.get("prefix") or "")
            if not prefix.startswith(VIEWABLE_PREFIXES):
                await send_json(send, 422, {"error": "prefix must start with one of " + ", ".join(VIEWABLE_PREFIXES)})
                return True
            telemetry = usage_telemetry()
            if telemetry is None:
                await send_json(send, 200, {"schema": "oc.usage/1", "enabled": False, "prefix": prefix, "subjects": []})
                return True
            actor = str(values.get("actor") or "") or None
            rows = telemetry.ledger.query(prefix, windows=_windows(str(values.get("windows") or "")),
                                          actor=actor if actor in {"human", "agent", "system"} else None)
            await send_json(send, 200, {"schema": "oc.usage/1", "enabled": True, "prefix": prefix,
                                        "subjects": [row.as_dict() for row in rows[:2000]]})
            return True
        if method != "POST":
            await send_json(send, 405, {"error": "method_not_allowed"})
            return True
        try:
            body = await _json_body(receive)
        except (OverflowError, ValueError) as error:
            await send_json(send, 422, {"error": str(error)})
            return True
        subjects = body.get("subjects")
        if (not isinstance(subjects, list) or not subjects or len(subjects) > MAX_VIEWS
                or not all(isinstance(item, str) and item.startswith(VIEWABLE_PREFIXES) for item in subjects)):
            await send_json(send, 422, {"error": "subjects must be 1-8 project, Task, member or Agent refs"})
            return True
        if not _background(scope):
            record_use(subjects=subjects, action="read", node="POST /v1/usage/views", principal=principal, door="app")
        await send_json(send, 202, {"ok": True})
        return True


__all__ = ["UsageHttpApplication"]
