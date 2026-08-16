"""Semantic, target-specific installation intent with no rendered file bytes."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class InstallationPlan:
    target: str
    scope: str
    input_digest: str
    release_digest: str
    profiles: tuple[str, ...]
    entrypoints: tuple[str, ...]
    content_placements: tuple[dict, ...]
    mcp_registrations: tuple[dict, ...]
    operation_filters: tuple[dict, ...]
    disclosure: dict
    lifecycle_bindings: tuple[dict, ...]
    conformance: tuple[dict, ...]
    degradations: tuple[dict, ...]
    health: dict
    rollback: dict

    def to_dict(self, include_digest: bool = True) -> dict[str, object]:
        body = {
            "schema": "oc.installation-plan/1",
            "target": self.target,
            "scope": self.scope,
            "input_digest": self.input_digest,
            "profiles": list(self.profiles),
            "entrypoints": list(self.entrypoints),
            "content_placements": list(self.content_placements),
            "mcp_registrations": list(self.mcp_registrations),
            "operation_filters": list(self.operation_filters),
            "disclosure": self.disclosure,
            "lifecycle_bindings": list(self.lifecycle_bindings),
            "conformance": list(self.conformance),
            "degradations": list(self.degradations),
            "health": self.health,
            "rollback": self.rollback,
        }
        return {**body, "release_digest": self.release_digest} if include_digest else body


__all__ = ["InstallationPlan"]
