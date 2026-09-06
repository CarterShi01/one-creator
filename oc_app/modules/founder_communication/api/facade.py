"""Public transport-neutral Founder Communication contract."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class FounderCommunicationActor:
    principal_id: str
    founder: bool = False
    permissions: frozenset[str] = frozenset()


class FounderCommunicationAPI(Protocol):
    def overview(self, state: str = "open", group: str = "", limit: int = 100,
                 cursor: str = "") -> dict: ...
    def get_signal(self, signal_id: str) -> dict: ...


__all__ = ["FounderCommunicationAPI", "FounderCommunicationActor"]
