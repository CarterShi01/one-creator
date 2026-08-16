"""Target-neutral join result for one Distribution-owned user entrypoint."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ResolvedEntrypoint:
    ref: str
    name: str
    discovery_description: str
    argument_hint: str
    body: str
    profiles: tuple[str, ...]
    operations: tuple[dict, ...]
    resources: tuple[dict, ...]

    def logical_view(self) -> dict[str, object]:
        return {
            "ref": self.ref,
            "kind": "entrypoint",
            "discovery_description": self.discovery_description,
            "profiles": list(self.profiles),
            "operations": [item["ref"] for item in self.operations],
            "resources": [item["ref"] for item in self.resources],
        }


__all__ = ["ResolvedEntrypoint"]
