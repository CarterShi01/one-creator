"""Transport-neutral public contracts of the Inbox component."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from oc_app.modules.automation.api.producer import MessageConflict, MessageSink


@dataclass(frozen=True, slots=True)
class MessageActor:
    principal_id: str

    @property
    def ref(self) -> str:
        return self.principal_id if self.principal_id.startswith("principal://") else f"principal://{self.principal_id}"


class InboxAPI(Protocol):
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


__all__ = ["InboxAPI", "MessageActor", "MessageConflict", "MessageSink"]
