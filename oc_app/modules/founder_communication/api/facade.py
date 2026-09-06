"""Public transport-neutral Founder Communication contract."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class FounderCommunicationActor:
    principal_id: str
    founder: bool = False
    permissions: frozenset[str] = frozenset()


class FounderSignalConflict(RuntimeError):
    """A producer reused one source id with a different immutable payload."""


class FounderSignalSink(Protocol):
    def publish(self, *, source_event_id: str, signal_type: str, summary: str,
                evidence_ref: dict, occurred_at: str, action_ref: dict | None = None,
                guide: str = "", subject_refs: tuple[str, ...] = ()) -> dict: ...
    def resolve(self, *, source_event_id: str, resolved_at: str = "") -> dict: ...
    def open_for(self, *, signal_type: str, subject_ref: str) -> tuple[dict, ...]: ...
    def open(self, *, signal_type: str) -> tuple[dict, ...]: ...


class FounderCommunicationAPI(Protocol):
    def publish(self, producer_id: str, **command: object) -> dict: ...
    def resolve(self, producer_id: str, source_event_id: str,
                resolved_at: str = "") -> dict: ...
    def open_for(self, producer_id: str, signal_type: str,
                 subject_ref: str) -> tuple[dict, ...]: ...
    def open(self, producer_id: str, signal_type: str) -> tuple[dict, ...]: ...
    def overview(self, state: str = "open", group: str = "", limit: int = 100,
                 cursor: str = "") -> dict: ...
    def get_signal(self, signal_id: str) -> dict: ...


__all__ = [
    "FounderCommunicationAPI", "FounderCommunicationActor",
    "FounderSignalConflict", "FounderSignalSink",
]
