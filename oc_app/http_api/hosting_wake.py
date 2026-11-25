"""GET /v1/work/hosting/wake: a hosting computer waits here for something to fetch.

The adapter authenticates the caller, asks Work which computer it is and what
concerns it, and hands both to the platform event-stream runner. Frames carry
only ``reason`` and ``id``; the computer then fetches through the lease Tools
(ADR 0173).
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from oc_app.platform.http import send_json, web_request
from oc_app.platform.http.event_stream import EventStream, Frame
from oc_app.platform.http.operations import execute_operation
from oc_app.platform.resource_changes import ChangePublisher, ResourceChange

from .query import query_values

PATH = "/v1/work/hosting/wake"
_LOG = logging.getLogger("oc.hosting-wake")


class HostingWakeHttpApplication:
    def __init__(self, authenticate: Any, publisher: ChangePublisher, wake: Any, *,
                 heartbeat_seconds: float = 15):
        self.authenticate = authenticate
        self.wake = wake
        self.stream = EventStream(publisher, heartbeat_seconds, _LOG)

    async def try_handle(self, scope: dict, receive: Any, send: Any) -> bool:
        if scope.get("path") != PATH:
            return False
        if str(scope.get("method") or "GET").upper() != "GET":
            await send_json(send, 405, {"error": "method_not_allowed"})
            return True
        request = web_request(scope)
        principal = await self.authenticate(request)
        if principal is None:
            await send_json(send, 401, {"error": "unauthorized"})
            return True
        machine = query_values(scope).get("machine", "")
        try:
            target = await execute_operation(principal, lambda: self.wake.open(machine))
        except PermissionError:
            await send_json(send, 403, {"error": "forbidden"})
            return True
        except Exception as error:
            _LOG.error("hosting_wake_start_failed error_type=%s", type(error).__name__)
            await send_json(send, 503, {"error": "source_unavailable"})
            return True
        rules = self._stream_rules(request, principal, machine, target)
        await self.stream.serve(scope, receive, send, **rules)
        return True

    def _stream_rules(self, request: Any, principal: Any, machine: str, target: Any) -> dict:
        """This stream's rules: re-check the computer, wake it for what concerns it."""

        current = [target]

        async def recheck() -> Frame | None:
            again = await self.authenticate(request)
            if again is None or again.subject != principal.subject:
                return Frame("reset", {"reason": "authorization_changed"})
            try:
                current[0] = await execute_operation(again, lambda: self.wake.target(machine))
            except PermissionError:
                return Frame("reset", {"reason": "authorization_changed"})
            return None

        async def render(change: ResourceChange) -> Frame | None:
            reason = self.wake.reason(change, current[0])
            if reason is None:
                return None
            return Frame("wake", {"reason": reason[0], "id": reason[1]}, sequenced=True)

        return {
            "recheck": recheck, "render": render,
            "accepts": self.wake.accepts(lambda: current[0]),
            "on_close": lambda: asyncio.to_thread(self.wake.close, current[0]),
        }

    def _events(self, request: Any, principal: Any, machine: str, target: Any):
        return self.stream.frames(**self._stream_rules(request, principal, machine, target))


__all__ = ["HostingWakeHttpApplication", "PATH"]
