"""One server-sent event stream over the resource-change bus, without business rules.

A stream subscribes to the bus (optionally with a filter), sends ``ready``, then on
every heartbeat and before every change asks its owner to re-check the caller,
and renders each accepted change into a frame or nothing. Overflow, an unavailable
source and unexpected failures end the stream with ``reset``; the client then
reconnects and reads current state. Who may connect, what a change means and how
it is shown belong to the HTTP adapter that serves the stream (ADR 0173).
"""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from sse_starlette import EventSourceResponse

from oc_app.platform.resource_changes import (
    Accepts, ChangePublisher, ChangeSourceUnavailable, ResourceChange, StreamResyncRequired,
)
from .asgi import send_json


@dataclass(frozen=True, slots=True)
class Frame:
    """One event. A sequenced frame gets the stream's next ``sequence`` (and SSE id)."""

    event: str
    data: Mapping[str, object] = field(default_factory=dict)
    sequenced: bool = False


#: Re-check the caller: ``None`` keeps the stream open; a frame is sent last and
#: then the stream ends.
Recheck = Callable[[], Awaitable[Frame | None]]
#: Turn an accepted change into a frame, or ``None`` to send nothing.
Render = Callable[[ResourceChange], Awaitable[Frame | None]]


def _encode(frame: Frame, sequence: int | None) -> dict[str, str]:
    data = dict(frame.data)
    if sequence is not None:
        data["sequence"] = sequence
    encoded = {"event": frame.event,
               "data": json.dumps(data, ensure_ascii=False, separators=(",", ":"))}
    if sequence is not None:
        encoded["id"] = str(sequence)
    return encoded


async def _closed(on_close: Callable[[], object] | None) -> None:
    if on_close is not None:
        result = on_close()
        if inspect.isawaitable(result):
            await result


@dataclass(slots=True)
class EventStream:
    publisher: ChangePublisher
    heartbeat_seconds: float = 15
    log: logging.Logger = field(default_factory=lambda: logging.getLogger("oc.event-stream"))

    def __post_init__(self) -> None:
        if self.heartbeat_seconds <= 0:
            raise ValueError("A positive stream heartbeat is required")

    async def serve(self, scope: dict, receive: Any, send: Any, *,
                    recheck: Recheck, render: Render, accepts: Accepts | None = None,
                    on_close: Callable[[], object] | None = None) -> None:
        """Serve one already-authenticated caller until it leaves or is refused."""

        if not self.publisher.available:
            await _closed(on_close)
            await send_json(send, 503, {"error": "source_unavailable"})
            return
        await EventSourceResponse(
            self.frames(recheck, render, accepts=accepts, on_close=on_close),
            headers={"Cache-Control": "no-cache, no-store"},
            ping=self.heartbeat_seconds,
            send_timeout=15,
        )(scope, receive, send)

    async def frames(self, recheck: Recheck, render: Render, *, accepts: Accepts | None = None,
                     on_close: Callable[[], object] | None = None):
        """The encoded frames of one stream; ``serve`` sends them as SSE."""

        sequence = 0

        def emit(frame: Frame) -> dict[str, str]:
            nonlocal sequence
            if frame.sequenced:
                sequence += 1
                return _encode(frame, sequence)
            return _encode(frame, None)

        event_task = None
        try:
            try:
                subscription = self.publisher.subscribe(accepts=accepts)
            except ChangeSourceUnavailable:
                yield emit(Frame("reset", {"reason": "source_unavailable"}))
                return
            async with subscription:
                try:
                    # Sequence is per stream; gaps must not disclose filtered writes.
                    yield _encode(Frame("ready", {"sequence": 0}), None)
                    event_task = asyncio.create_task(anext(subscription))
                    while True:
                        done, _ = await asyncio.wait({event_task}, timeout=self.heartbeat_seconds)
                        final = await recheck()
                        if final is not None:
                            yield emit(final)
                            return
                        if not done:
                            continue
                        try:
                            change = event_task.result()
                        except StopAsyncIteration:
                            return
                        except StreamResyncRequired as error:
                            yield emit(Frame("reset", {"reason": error.reason}))
                            return
                        frame = await render(change)
                        if frame is not None:
                            yield emit(frame)
                        event_task = asyncio.create_task(anext(subscription))
                except asyncio.CancelledError:
                    raise
                except Exception as error:
                    self.log.error("resource_stream_failed error_type=%s", type(error).__name__)
                    yield emit(Frame("reset", {"reason": "source_unavailable"}))
                finally:
                    if event_task is not None:
                        event_task.cancel()
                        await asyncio.gather(event_task, return_exceptions=True)
        finally:
            await _closed(on_close)


__all__ = ["EventStream", "Frame", "Recheck", "Render"]
