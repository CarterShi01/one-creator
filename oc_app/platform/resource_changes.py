"""Application-local, ephemeral notifications of committed resource changes.

Owners publish after committing a meaningful write. This module does not perform
authorization, retain history, or define a transport representation. In particular,
scope and ordinal are internal: controllers select public fields explicitly and
assign a sequence independently for each authorized stream.

The bus knows no business vocabulary. The composition root registers the resource
kinds owners may publish; a subscriber may declare, at subscription time, a pure
in-memory predicate over a change, and then receives only the changes it accepts.

What a change means (ADR 0173): a fact that a person or an executor needs to
know. Owners publish after a meaningful committed write, name the business object
that changed, and put what subscribers need for filtering into ``scope``.
Liveness mechanisms (heartbeat refreshes, renewals that change nothing) publish
nothing.
"""

from __future__ import annotations

import asyncio
import logging
import math
import re
import threading
import unicodedata
from collections import deque
from collections.abc import Callable, AsyncIterator, Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TypeAlias

from .operation_context import current_operation

__all__ = [
    "ChangePublisher",
    "ChangeSubscription",
    "ResourceChange",
    "StreamResyncRequired",
    "ChangeSourceUnavailable",
]

_LOGGER = logging.getLogger(__name__)
_KIND = re.compile(r"[a-z][a-z0-9_-]{0,31}\Z")
Scope: TypeAlias = Mapping[str, object] | tuple[object, ...]
#: A subscriber's filter: pure, in-memory, called once per publication.
Accepts: TypeAlias = Callable[["ResourceChange"], bool]


def _validate_kind(resource: object) -> None:
    if not isinstance(resource, str) or not _KIND.match(resource):
        raise ValueError("Unsupported resource kind")


def _validate_identity(resource: str, resource_id: str) -> None:
    _validate_kind(resource)
    if not isinstance(resource_id, str) or not 1 <= len(resource_id) <= 4096:
        raise ValueError("Resource ID must contain between 1 and 4096 characters")
    if any(unicodedata.category(char) in {"Cc", "Cs"} for char in resource_id):
        raise ValueError("Resource ID contains a control character or surrogate")


def _freeze_value(value: object, depth: int = 0) -> object:
    if depth > 32:
        raise ValueError("Scope nesting is too deep or cyclic")
    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError("Scope numbers must be finite")
        return value
    if isinstance(value, Mapping):
        result: dict[str, object] = {}
        for key, item in value.items():
            if type(key) is not str:
                raise ValueError("Scope mapping keys must be strings")
            result[key] = _freeze_value(item, depth + 1)
        return MappingProxyType(result)
    if isinstance(value, (tuple, list)):
        return tuple(_freeze_value(item, depth + 1) for item in value)
    raise ValueError("Unsupported scope metadata value")


def _freeze_scope(scope: Scope | None) -> Scope | None:
    if scope is None:
        return None
    if not isinstance(scope, (Mapping, tuple)):
        raise ValueError("Scope must be a mapping, tuple, or None")
    frozen = _freeze_value(scope)
    if isinstance(frozen, (Mapping, tuple)):
        return frozen
    raise ValueError("Invalid scope")


@dataclass(frozen=True, slots=True)
class ResourceChange:
    """An internal event; scope is deeply frozen and omitted from its repr."""

    resource: str
    resource_id: str
    ordinal: int
    scope: Scope | None = field(default=None, repr=False, hash=False)
    operation_id: str | None = None

    def __post_init__(self) -> None:
        _validate_identity(self.resource, self.resource_id)
        if type(self.ordinal) is not int or self.ordinal < 1:
            raise ValueError("Ordinal must be a positive integer")
        if self.operation_id is not None and (
            not isinstance(self.operation_id, str) or not 1 <= len(self.operation_id) <= 128
        ):
            raise ValueError("Invalid Operation id")
        object.__setattr__(self, "scope", _freeze_scope(self.scope))


class StreamResyncRequired(Exception):
    """The subscriber overflowed and must reconnect and fetch current state."""

    def __init__(self, reason: str = "overflow") -> None:
        super().__init__("Resource-change stream requires a full refresh")
        self.reason = reason


class ChangeSourceUnavailable(RuntimeError):
    """A configured observation source is unavailable; use read polling."""


def _log_expired(expired: bool) -> None:
    if expired:
        _LOGGER.warning("Resource-change subscriber event-loop wakeup unavailable")


class ChangePublisher:
    """A thread-safe publisher owned by exactly one application instance.

    ``kinds`` are the resource kinds the composition root registered for the
    owners it wires; publishing any other kind is refused. Without ``kinds``
    (tests, tools) every well-formed kind is accepted.
    """

    def __init__(self, kinds: Iterable[str] | None = None) -> None:
        if kinds is None:
            self._kinds: frozenset[str] | None = None
        else:
            registered = frozenset(kinds)
            for kind in registered:
                _validate_kind(kind)
            self._kinds = registered
        self._lock = threading.Lock()
        self._ordinal = 0
        self._closed = False
        self._subscribers: set[ChangeSubscription] = set()
        self._unavailable: set[str] = set()
        self._observers: list[Callable[[ResourceChange], object]] = []

    def observe(self, observer: Callable[[ResourceChange], object]) -> None:
        """Call ``observer`` in the writer's own thread after each publication.

        Unlike a subscription this runs inside the request that made the write,
        so the observer still knows who the caller is. It can never fail a write.
        """

        with self._lock:
            self._observers.append(observer)

    @property
    def available(self) -> bool:
        with self._lock:
            return not self._closed and not self._unavailable

    def _check_kind(self, resource: str) -> None:
        _validate_kind(resource)
        if self._kinds is not None and resource not in self._kinds:
            raise ValueError("Unsupported resource kind")

    def set_source_available(self, resource: str, available: bool) -> None:
        self._check_kind(resource)
        with self._lock:
            if available:
                self._unavailable.discard(resource)
            else:
                self._unavailable.add(resource)
        if not available:
            self.resync(reason="source_unavailable")

    def publish(
        self,
        resource: str,
        resource_id: str,
        *,
        scope: Scope | None = None,
    ) -> ResourceChange:
        # Snapshot caller-owned metadata before acquiring the publication lock.
        self._check_kind(resource)
        _validate_identity(resource, resource_id)
        frozen_scope = _freeze_scope(scope)
        expired = False
        with self._lock:
            if self._closed:
                raise RuntimeError("Change publisher is closed")
            operation = current_operation()
            change = ResourceChange(
                resource, resource_id, self._ordinal + 1, frozen_scope,
                operation.operation_id if operation is not None else None,
            )
            self._ordinal = change.ordinal
            for subscriber in tuple(self._subscribers):
                if subscriber._accepts_locked(change):
                    expired = subscriber._enqueue_locked(change) or expired
            observers = tuple(self._observers)
        _log_expired(expired)
        for observer in observers:
            try:
                observer(change)
            except Exception as error:
                _LOGGER.warning("Resource-change observer failed: %s", type(error).__name__)
        return change

    def subscribe(self, capacity: int = 128, *,
                  accepts: Accepts | None = None) -> ChangeSubscription:
        """Subscribe on the running loop.

        ``accepts`` runs under the publication lock in the writer's thread, once
        per publication: it must read only in-memory data and never block. A
        predicate that raises counts as "no" and is reported once.
        """

        if type(capacity) is not int or capacity < 1:
            raise ValueError("Subscriber capacity must be a positive integer")
        if accepts is not None and not callable(accepts):
            raise TypeError("accepts must be callable")
        loop = asyncio.get_running_loop()
        with self._lock:
            if self._closed:
                raise RuntimeError("Change publisher is closed")
            if self._unavailable:
                raise ChangeSourceUnavailable("Resource-change source unavailable")
            subscriber = ChangeSubscription(self, loop, capacity, accepts)
            self._subscribers.add(subscriber)
            return subscriber

    def resync(self, *, reason: str = "overflow") -> None:
        if reason not in {"overflow", "source_unavailable"}:
            raise ValueError("Invalid resource-change resync reason")
        expired = False
        with self._lock:
            for subscriber in tuple(self._subscribers):
                subscriber._resync_pending = True
                subscriber._resync_reason = reason
                subscriber._close_locked()
                expired = subscriber._request_wake_locked() or expired
        _log_expired(expired)

    def close(self) -> None:
        expired = False
        with self._lock:
            if self._closed:
                return
            self._closed = True
            for subscriber in tuple(self._subscribers):
                subscriber._close_locked()
                expired = subscriber._request_wake_locked() or expired
        _log_expired(expired)


class ChangeSubscription(AsyncIterator[ResourceChange]):
    """A single-consumer subscription with synchronous, thread-safe close.

    Use async-with to unsubscribe when exiting iteration early. Cancelling a
    pending read also unsubscribes. Close discards queued events; overflow raises
    StreamResyncRequired once, then subsequent reads stop iteration.
    """

    def __init__(
        self,
        publisher: ChangePublisher,
        loop: asyncio.AbstractEventLoop,
        capacity: int,
        accepts: Accepts | None = None,
    ) -> None:
        self._publisher = publisher
        self._accepts = accepts
        self._accepts_failed = False
        self._loop = loop
        self._capacity = capacity
        self._queue: deque[ResourceChange] = deque()
        self._ready = asyncio.Event()
        self._closed = False
        self._resync_pending = False
        self._resync_reason = "overflow"
        self._reading = False
        self._wake_scheduled = False
        self._notified = False

    def _accepts_locked(self, change: ResourceChange) -> bool:
        if self._accepts is None:
            return True
        try:
            return bool(self._accepts(change))
        except Exception as error:
            if not self._accepts_failed:
                self._accepts_failed = True
                _LOGGER.warning("Resource-change subscriber filter failed: %s", type(error).__name__)
            return False

    def _close_locked(self) -> None:
        self._closed = True
        self._queue.clear()
        self._publisher._subscribers.discard(self)

    def _expire_locked(self) -> None:
        self._close_locked()
        self._wake_scheduled = False
        self._notified = False

    def _request_wake_locked(self) -> bool:
        if self._loop.is_closed():
            self._expire_locked()
            return True
        if self._wake_scheduled or self._notified:
            return False
        self._wake_scheduled = True
        try:
            self._loop.call_soon_threadsafe(self._wake)
        except RuntimeError:
            # A loop may close between is_closed() and scheduling.
            self._expire_locked()
            return True
        return False

    def _enqueue_locked(self, change: ResourceChange) -> bool:
        if self._loop.is_closed():
            self._expire_locked()
            return True
        if len(self._queue) >= self._capacity:
            self._resync_pending = True
            self._close_locked()
        else:
            self._queue.append(change)
        return self._request_wake_locked()

    def _wake(self) -> None:
        with self._publisher._lock:
            self._wake_scheduled = False
            self._notified = True
            self._ready.set()

    def close(self) -> None:
        with self._publisher._lock:
            if self._closed:
                return
            self._close_locked()
            expired = self._request_wake_locked()
        _log_expired(expired)

    def _check_loop(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise RuntimeError("Subscription must be consumed on its owning loop")

    async def __aenter__(self) -> ChangeSubscription:
        self._check_loop()
        return self

    async def __aexit__(self, exc_type, exc_value, traceback) -> None:
        self.close()

    def __aiter__(self) -> ChangeSubscription:
        return self

    async def __anext__(self) -> ResourceChange:
        self._check_loop()
        if self._reading:
            raise RuntimeError("Subscription allows only one pending read")
        self._reading = True
        try:
            while True:
                with self._publisher._lock:
                    if self._resync_pending:
                        self._resync_pending = False
                        raise StreamResyncRequired(self._resync_reason)
                    if self._closed:
                        raise StopAsyncIteration
                    if self._queue:
                        return self._queue.popleft()
                    self._notified = False
                    self._ready.clear()
                    # Do not clear _wake_scheduled: an earlier publication's
                    # callback may still be queued even after its data was read.
                await self._ready.wait()
        except asyncio.CancelledError:
            self.close()
            raise
        finally:
            self._reading = False
