"""Public immutable DTOs projected from Contexture-native Team declarations."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ProfileDescriptor:
    name: str
    hand: str
    project: str
    division: str
    model: str
    description: str
    fallback_hands: tuple[str, ...] = ()
    skills: tuple[str, ...] = ()
    connectors: tuple[str, ...] = ()
    plugins: tuple[str, ...] = ()
    is_orchestrator: bool = False
    compatible_harnesses: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {"name": self.name, "hand": self.hand, "project": self.project,
                "division": self.division, "model": self.model,
                "description": self.description,
                "execution": {"fallback_hands": list(self.fallback_hands)},
                "skills": list(self.skills), "mcp": list(self.connectors),
                "mcp_grants": {name: None for name in self.connectors},
                "oc_app_grants": [], "plugins": list(self.plugins), "toolsets": [],
                "is_orchestrator": self.is_orchestrator,
                "compatible_harnesses": list(self.compatible_harnesses)}


@dataclass(frozen=True, slots=True)
class HandDescriptor:
    name: str
    display: str
    when_to_use: str
    supports: tuple[str, ...] = ()
    harnesses: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {"name": self.name, "display": self.display,
                "when_to_use": self.when_to_use, "supports": list(self.supports),
                "harnesses": list(self.harnesses)}


@dataclass(frozen=True, slots=True)
class ResourceDescriptor:
    name: str
    kind: str
    description: str = ""
    hand: str = "*"
    project: str = "*"

    def to_dict(self) -> dict:
        return {"name": self.name, "kind": self.kind, "description": self.description,
                "labels": {"kind": self.kind, "hand": self.hand, "project": self.project}}


__all__ = ["HandDescriptor", "ProfileDescriptor", "ResourceDescriptor"]
