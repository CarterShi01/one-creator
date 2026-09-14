"""Founder Communication application use cases."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..api import FounderCommunicationActor
from ..domain import GROUPS, STATES, canonical_signal
from .ports import FounderSignalRepository


@dataclass(slots=True)
class FounderCommunicationApplication:
    repository: FounderSignalRepository
    actor: Callable[[], FounderCommunicationActor]
    clock: Callable[[], str]
    notification_observer: Callable[[dict], object] | None = None

    def _founder(self) -> None:
        if not self.actor().founder:
            raise PermissionError("Founder Communication is founder-only")

    def publish(self, producer_id: str, **command: object) -> dict:
        signal = canonical_signal(dict(command), producer_id=producer_id, now=self.clock())
        result = self.repository.put(signal)
        if result["created"] and self.notification_observer is not None:
            # Push is a derived, best-effort reminder and cannot change the
            # FounderSignal transaction or authority.
            try:
                self.notification_observer(result["signal"])
            except Exception:
                pass
        return {
            "ok": True,
            "created": result["created"],
            "signal": result["signal"],
        }

    def resolve(self, producer_id: str, source_event_id: str,
                resolved_at: str = "") -> dict:
        source = str(source_event_id or "").strip()
        if not source:
            raise ValueError("source_event_id is required")
        signal = self.repository.get_by_source(str(producer_id or "").strip(), source)
        if signal is None:
            raise KeyError(source)
        value = self.repository.resolve(
            signal["signal_id"], str(producer_id or "").strip(),
            str(resolved_at or self.clock()),
        )
        return {"ok": True, **value}

    def open_for(self, producer_id: str, signal_type: str,
                 subject_ref: str) -> tuple[dict, ...]:
        return self.repository.open_for(
            str(producer_id or "").strip(), str(signal_type or "").strip(),
            str(subject_ref or "").strip(),
        )

    def open(self, producer_id: str, signal_type: str) -> tuple[dict, ...]:
        return self.repository.open(
            str(producer_id or "").strip(), str(signal_type or "").strip(),
        )

    def overview(self, state: str = "open", group: str = "", limit: int = 100,
                 cursor: str = "") -> dict:
        self._founder()
        selected_state = str(state or "open").strip().lower()
        selected_group = str(group or "").strip().lower()
        if selected_state not in {*STATES, "all"}:
            raise ValueError("state must be open, resolved or all")
        if selected_group and selected_group not in GROUPS:
            raise ValueError("unknown FounderSignal group")
        signals, next_cursor = self.repository.list(
            selected_state, selected_group, limit, str(cursor or ""),
        )
        return {
            "ok": True,
            "schema": "oc.founder-signal-overview/1",
            "observed_at": self.clock(),
            "signals": signals,
            "next_cursor": next_cursor or None,
            "source": {"ok": True, "state": "ready", "owner": "founder_communication"},
        }

    def get_signal(self, signal_id: str) -> dict:
        self._founder()
        signal = self.repository.get(str(signal_id or "").strip())
        if signal is None:
            raise KeyError(signal_id)
        return {"ok": True, "signal": signal}


__all__ = ["FounderCommunicationApplication"]
