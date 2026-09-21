"""Public immutable DTOs projected from Contexture-native Team declarations."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class McpBindingDescriptor:
    binding_id: str
    target: str
    route: str
    role_ref: str
    contract_digest: str
    tool_count: int
    exposure: str
    required: bool = False

    def to_dict(self) -> dict:
        return {
            "binding_id": self.binding_id, "target": self.target,
            "route": self.route, "role_ref": self.role_ref,
            "contract_digest": self.contract_digest,
            "tool_count": self.tool_count, "exposure": self.exposure,
            "required": self.required,
        }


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
    mcp_bindings: tuple[McpBindingDescriptor, ...] = ()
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
                "mcp_bindings": [binding.to_dict() for binding in self.mcp_bindings],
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


__all__ = [
    "HandDescriptor", "McpBindingDescriptor", "ProfileDescriptor", "ResourceDescriptor",
]
