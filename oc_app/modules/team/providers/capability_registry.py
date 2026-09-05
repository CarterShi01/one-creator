"""Assembly-time registry for thin capability execution adapters."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable


RunCheck = Callable[[Path, dict], dict]


@dataclass(frozen=True, slots=True)
class CapabilityCheckerAdapter:
    checker_id: str
    label: str
    purpose: str
    version: str
    input_kinds: frozenset[str]
    run: RunCheck
    status: Callable[[], str] = lambda: "ready"
    maturity: str = "upstream"

    def descriptor(self) -> dict:
        return {
            "id": self.checker_id, "label": self.label, "kind": "cli",
            "status": self.status(), "purpose": self.purpose,
            "version": self.version, "operations": ["capability.check"],
            "input_kinds": sorted(self.input_kinds), "target_runtime": "isolated-bundle",
            "mode": "sync", "supports_cancel": False, "supports_resume": False,
            "maturity": self.maturity, "authority_ceiling": "evidence",
        }


class CapabilityCheckerRegistry:
    def __init__(self) -> None:
        self._adapters: list[CapabilityCheckerAdapter] = []

    def register(self, adapter: CapabilityCheckerAdapter) -> None:
        if any(current.checker_id == adapter.checker_id for current in self._adapters):
            raise ValueError(f"duplicate capability checker: {adapter.checker_id}")
        self._adapters.append(adapter)

    def descriptors(self) -> list[dict]:
        return [adapter.descriptor() for adapter in self._adapters]

    def applicable(self, kind: str) -> list[CapabilityCheckerAdapter]:
        return [adapter for adapter in self._adapters
                if "any" in adapter.input_kinds or kind in adapter.input_kinds]


__all__ = ["CapabilityCheckerAdapter", "CapabilityCheckerRegistry"]
