"""Closed machine command adapter for reviewed FounderSignal producers."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import re
from typing import Any

from oc_app.modules.founder_communication.adapters import (
    BoundFounderSignalSink, FounderSignalConflict,
)
from oc_app.platform.http import BearerAuthenticator, send_json, web_request


_PATH = "/internal/v1/founder-signal-commands/idea-top3"
_MAX_BODY = 8 * 1024
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


async def _body(receive: Any) -> dict:
    raw = bytearray()
    while True:
        message = await receive()
        if message.get("type") == "http.disconnect":
            raise asyncio.CancelledError
        if message.get("type") != "http.request":
            continue
        raw.extend(message.get("body") or b"")
        if len(raw) > _MAX_BODY:
            raise OverflowError("body_too_large")
        if not message.get("more_body"):
            break
    value = json.loads(raw or b"{}")
    if not isinstance(value, dict):
        raise ValueError("invalid_body")
    return value


class FounderSignalCommandHttpApplication:
    def __init__(self, authenticate: BearerAuthenticator, application: object) -> None:
        self.authenticate = authenticate
        self.application = application

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        if str(scope.get("path") or "") != _PATH:
            return False
        if str(scope.get("method") or "GET").upper() != "POST":
            await send_json(send, 405, {"error": "method_not_allowed"})
            return True
        principal = await self.authenticate(web_request(scope))
        claims = principal.claims if principal is not None else {}
        if principal is None:
            await send_json(send, 401, {"error": "unauthorized"})
            return True
        if (claims.get("credential_kind") != "producer"
                or claims.get("producer_id") != "idea_factory.daily"):
            await send_json(send, 403, {"error": "idea_top3_producer_required"})
            return True
        try:
            command = await _body(receive)
            if set(command) != {"date", "count", "source_version", "occurred_at"}:
                raise ValueError("idea-top3 command has unknown or missing fields")
            date = str(command["date"] or "").strip()
            version = str(command["source_version"] or "").strip()
            occurred_at = str(command["occurred_at"] or "").strip()
            count = command["count"]
            if (not _DATE.fullmatch(date) or len(version) > 128 or not version
                    or not occurred_at or type(count) is not int or count < 0 or count > 3):
                raise ValueError("idea-top3 command is invalid")
            sink = BoundFounderSignalSink(self.application, "idea_factory.daily", _now)
            result = sink.publish(
                source_event_id=f"top3:{date}:{version}",
                signal_type="idea_factory.daily_top3",
                summary=f"Idea Factory {date} 的 Top {count} 已发布",
                guide="",
                evidence_ref={"label": "Idea Factory", "href": "https://idea.enjoyapier.cloud"},
                subject_refs=("information://idea-factory/daily-top3",),
                occurred_at=occurred_at,
            )
            await send_json(send, 201 if result.get("created") else 200, result)
        except FounderSignalConflict as error:
            await send_json(send, 409, {"error": "idea_top3_idempotency_conflict",
                                        "detail": str(error)})
        except (ValueError, KeyError, TypeError, UnicodeDecodeError,
                json.JSONDecodeError, OverflowError) as error:
            await send_json(send, 422, {"error": "invalid_idea_top3_command", "detail": str(error)})
        return True


__all__ = ["FounderSignalCommandHttpApplication"]
