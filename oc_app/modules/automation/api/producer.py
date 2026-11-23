"""The producer port: how every other module writes a Message.

A producer receives a ``MessageSink`` already bound to its producer id and
recipient by the composition root (``AutomationModule.message_sink``). This
file is a leaf: Protocols and exceptions only, nothing under ``oc_app.modules``.
"""

from __future__ import annotations

from typing import Protocol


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


__all__ = ["MessageConflict", "MessageSink"]
