"""Composition-bound producer port for Message writes."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..application import MessageApplication


@dataclass(frozen=True, slots=True)
class BoundMessageSink:
    application: MessageApplication
    producer_id: str
    recipient_resolver: Callable[[], str]
    clock: Callable[[], str] | None = None

    def publish(self, *, source_event_key: str, message_type: str, summary: str,
                occurred_at: str, instruction: str = "", subject_refs: tuple[str, ...] = (),
                evidence_refs: tuple[str, ...] = ()) -> dict:
        recipient = str(self.recipient_resolver()).strip()
        return self.application.publish(
            self.producer_id, source_event_key=source_event_key, recipient_ref=recipient,
            message_type=message_type, summary=summary, instruction=instruction,
            subject_refs=subject_refs, evidence_refs=evidence_refs, occurred_at=occurred_at,
        )

    def resolve(self, *, source_event_key: str, resolved_at: str = "") -> dict:
        return self.application.resolve(
            self.producer_id, source_event_key,
            resolved_at=resolved_at or (self.clock() if self.clock else ""),
        )

    def withdraw(self, *, source_event_key: str, reason_code: str,
                 withdrawn_at: str = "") -> dict:
        return self.application.withdraw(
            self.producer_id, source_event_key, reason_code,
            withdrawn_at=withdrawn_at or (self.clock() if self.clock else ""),
        )

    def open_for(self, *, message_type: str, subject_ref: str) -> tuple[dict, ...]:
        return self.application.open_for(self.producer_id, message_type, subject_ref)

    def open(self, *, message_type: str) -> tuple[dict, ...]:
        return self.application.open(self.producer_id, message_type)


__all__ = ["BoundMessageSink"]
