"""Composition-bound Producer port for FounderSignal writes."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..application.service import FounderCommunicationApplication


@dataclass(frozen=True, slots=True)
class BoundFounderSignalSink:
    application: FounderCommunicationApplication
    producer_id: str
    clock: Callable[[], str] | None = None

    def publish(self, *, source_event_id: str, signal_type: str, summary: str,
                evidence_ref: dict, occurred_at: str, action_ref: dict | None = None,
                guide: str = "", subject_refs: tuple[str, ...] = ()) -> dict:
        return self.application.publish(
            self.producer_id,
            source_event_id=source_event_id,
            signal_type=signal_type,
            summary=summary,
            evidence_ref=evidence_ref,
            occurred_at=occurred_at,
            action_ref=action_ref,
            guide=guide,
            subject_refs=subject_refs,
        )

    def resolve(self, *, source_event_id: str, resolved_at: str = "") -> dict:
        return self.application.resolve(
            self.producer_id, source_event_id,
            resolved_at=resolved_at or (self.clock() if self.clock else ""),
        )

    def open_for(self, *, signal_type: str, subject_ref: str) -> tuple[dict, ...]:
        return self.application.open_for(self.producer_id, signal_type, subject_ref)

    def open(self, *, signal_type: str) -> tuple[dict, ...]:
        return self.application.open(self.producer_id, signal_type)


__all__ = ["BoundFounderSignalSink"]
