"""Target-neutral Agent Profile model."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping


@dataclass(frozen=True)
class Requirement:
    ref: str
    mode: str = "required"
    source_name: str | None = None
    content_ref: str | None = None

    def __post_init__(self):
        if self.mode not in ("required", "optional"):
            raise ValueError(f"invalid requirement mode: {self.mode}")
        if "://" not in self.ref:
            raise ValueError(f"invalid logical ref: {self.ref}")

    def to_dict(self) -> dict[str, object]:
        return {"ref": self.ref, "mode": self.mode,
                **({"source_name": self.source_name} if self.source_name else {}),
                **({"content_ref": self.content_ref} if self.content_ref else {})}


@dataclass(frozen=True)
class AgentProfile:
    ref: str
    kind: str
    source_ref: str
    display_name: str
    discovery_description: str
    routing_description: str
    instructions: tuple[str, ...]
    hands: tuple[str, ...]
    primary_hand: str | None
    skills: tuple[Requirement, ...] = ()
    operations: tuple[Requirement, ...] = ()
    resources: tuple[Requirement, ...] = ()
    plugins: tuple[Requirement, ...] = ()
    constraints: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self):
        if self.kind not in ("system", "business"):
            raise ValueError(f"invalid profile kind: {self.kind}")
        if not self.discovery_description or not self.routing_description or not self.instructions:
            raise ValueError(f"profile identity incomplete: {self.ref}")
        if len(self.discovery_description) > 180 or "\n" in self.discovery_description:
            raise ValueError(f"profile discovery description is not short: {self.ref}")
        if not self.hands:
            raise ValueError(f"profile has no Hand applicability: {self.ref}")
        if self.primary_hand and self.primary_hand not in self.hands:
            raise ValueError(f"primary Hand not applicable: {self.ref}")
        refs = [item.ref for item in (*self.skills, *self.operations,
                                      *self.resources, *self.plugins)]
        if len(refs) != len(set(refs)):
            raise ValueError(f"duplicate requirement: {self.ref}")

    def to_dict(self) -> dict[str, object]:
        return {
            "ref": self.ref,
            "kind": self.kind,
            "source": {"ref": self.source_ref},
            "identity": {
                "display_name": self.display_name,
                "discovery_description": self.discovery_description,
                "routing_description": self.routing_description,
                "instructions": list(self.instructions),
            },
            "applicability": {
                "hands": list(self.hands),
                **({"primary_hand": self.primary_hand} if self.primary_hand else {}),
            },
            "requirements": {
                "skills": [item.to_dict() for item in self.skills],
                "operations": [item.to_dict() for item in self.operations],
                "resources": [item.to_dict() for item in self.resources],
                "plugins": [item.to_dict() for item in self.plugins],
            },
            "constraints": dict(self.constraints),
        }


__all__ = ["AgentProfile", "Requirement"]
