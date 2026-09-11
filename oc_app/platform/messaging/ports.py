"""Reliable messaging ports consumed by the generic outbox worker."""

from __future__ import annotations

from typing import Mapping, Protocol, Sequence

from .model import OutboxMessage


class MessageDispatcher(Protocol):
    async def publish(
        self, *, message_id: str, topic: str, payload: Mapping[str, object]
    ) -> None: ...


class OutboxStore(Protocol):
    def append(self, message: OutboxMessage) -> bool: ...

    def claim(self, *, worker_id: str, limit: int) -> Sequence[OutboxMessage]: ...

    def mark_sent(self, *, message_id: str, worker_id: str, lease_token: str) -> None: ...

    def release(self, *, message_id: str, worker_id: str, lease_token: str, error: str) -> None: ...


class InboxStore(Protocol):
    def record(self, *, consumer: str, message_id: str, payload_hash: str) -> bool: ...


__all__ = ["InboxStore", "MessageDispatcher", "OutboxStore"]
