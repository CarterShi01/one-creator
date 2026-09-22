"""Transport-neutral public contracts for the Message owner module."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class MessageActor:
    principal_id: str

    @property
    def ref(self) -> str:
        return self.principal_id if self.principal_id.startswith("principal://") else f"principal://{self.principal_id}"


class MessageConflict(RuntimeError):
    """A revision or idempotency invariant was violated."""


class MessageSink(Protocol):
    def publish(self, *, source_event_key: str, message_type: str, summary: str,
                occurred_at: str, instruction: str = "", subject_refs: tuple[str, ...] = (),
                evidence_refs: tuple[str, ...] = ()) -> dict: ...
    def resolve(self, *, source_event_key: str, resolved_at: str = "") -> dict: ...
    def withdraw(self, *, source_event_key: str, reason_code: str,
                 withdrawn_at: str = "") -> dict: ...
    def open_for(self, *, message_type: str, subject_ref: str) -> tuple[dict, ...]: ...
    def open(self, *, message_type: str) -> tuple[dict, ...]: ...


class MessageAPI(Protocol):
    def list_messages(self, state: str = "open", kind: str = "", priority: str = "",
                      cursor: str = "", limit: int = 100,
                      include_snoozed: bool = False) -> dict: ...
    def get_message(self, message_ref: str) -> dict: ...
    def mark_read(self, message_ref: str, expected_revision: int,
                  idempotency_key: str) -> dict: ...
    def snooze(self, message_ref: str, until: str, expected_revision: int,
               idempotency_key: str) -> dict: ...
    def acknowledge(self, message_ref: str, expected_revision: int,
                    idempotency_key: str) -> dict: ...


__all__ = ["MessageAPI", "MessageActor", "MessageConflict", "MessageSink"]
