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
class ProfileGraphVersion:
    """Exact accepted-generation coordinates, never permission or a run token."""

    graph_id: str
    node_id: str
    revision: str
    definition_digest: str
    manifest_digest: str
    generation_uuid: str
    skill_node_ids: tuple[str, ...] = ()
    reference: str = ""
    # Digest of this Profile's own accepted content (its node and Skills).
    # Present on managed projections; lets unrelated graph releases keep a
    # pinned Task valid while a change to this Profile still needs an upgrade.
    profile_digest: str | None = None

    @classmethod
    def from_dict(cls, value: object) -> "ProfileGraphVersion":
        if not isinstance(value, dict):
            raise TypeError("graph_version must be a typed Profile version object")
        required = {
            "graph_id", "node_id", "revision", "definition_digest",
            "manifest_digest", "generation_uuid", "skill_node_ids", "reference",
        }
        if set(value) - {"profile_digest"} != required:
            raise ValueError("graph_version has missing or unsupported coordinates")
        digest = value.get("profile_digest")
        if digest is not None and (not isinstance(digest, str) or not digest.startswith("sha256:")
                                   or len(digest) != 71):
            raise ValueError("graph_version.profile_digest must be an exact SHA256 digest")
        strings: dict[str, str] = {}
        for name in required - {"skill_node_ids"}:
            coordinate = value[name]
            if not isinstance(coordinate, str) or not coordinate:
                raise ValueError(f"graph_version.{name} must be a nonempty string")
            strings[name] = coordinate
        skills = value["skill_node_ids"]
        if (not isinstance(skills, (list, tuple))
                or any(not isinstance(item, str) or not item for item in skills)
                or len(skills) != len(set(skills))):
            raise ValueError("graph_version.skill_node_ids must be unique node IDs")
        return cls(
            graph_id=strings["graph_id"], node_id=strings["node_id"],
            revision=strings["revision"], definition_digest=strings["definition_digest"],
            manifest_digest=strings["manifest_digest"],
            generation_uuid=strings["generation_uuid"], reference=strings["reference"],
            skill_node_ids=tuple(skills), profile_digest=digest,
        )

    def same_profile(self, other: "ProfileGraphVersion") -> bool:
        """Same accepted Profile content (exact coordinates without a digest)."""
        if self.profile_digest is not None and other.profile_digest is not None:
            return (self.graph_id, self.node_id, self.profile_digest) == (
                other.graph_id, other.node_id, other.profile_digest)
        return self == other

    def to_dict(self) -> dict:
        return {
            "graph_id": self.graph_id, "node_id": self.node_id,
            "revision": self.revision, "definition_digest": self.definition_digest,
            "manifest_digest": self.manifest_digest, "generation_uuid": self.generation_uuid,
            "skill_node_ids": list(self.skill_node_ids),
            "reference": self.reference,
            **({} if self.profile_digest is None else {"profile_digest": self.profile_digest}),
        }


def same_profile_version(left: object, right: object) -> bool:
    """Compare two serialized Profile pins by Profile content (None == None)."""
    if left is None or right is None:
        return left is right
    return ProfileGraphVersion.from_dict(left).same_profile(ProfileGraphVersion.from_dict(right))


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
    graph_version: ProfileGraphVersion | None = None
    #: ``builtin`` (shipped with OC, seeded or upgraded in) or ``captured`` (added
    #: by an approved draft). Derived from the accepted graph, never stored.
    origin: str = "builtin"
    #: What the accepted graph calls the member now; a renamed Role keeps its ``name``.
    title: str = ""

    def to_dict(self) -> dict:
        value = {"name": self.name, "title": self.title or self.name, "origin": self.origin, "hand": self.hand, "project": self.project,
                "assignable": True,
                "division": self.division, "model": self.model,
                "description": self.description,
                "execution": {"fallback_hands": list(self.fallback_hands)},
                # ``mcp``: the external tools suggested to go with this member
                # (declared connectors); the Agent connects them itself.
                "skills": list(self.skills), "mcp": list(self.connectors),
                "oc_app_grants": [], "plugins": list(self.plugins), "toolsets": [],
                "is_orchestrator": self.is_orchestrator,
                "compatible_harnesses": list(self.compatible_harnesses)}
        if self.graph_version is not None:
            value["graph_version"] = self.graph_version.to_dict()
        return value


@dataclass(frozen=True, slots=True)
class BusinessRoleDescriptor:
    """A native business responsibility, not an executable Work allocation."""

    name: str
    description: str
    project: str = "*"
    tags: tuple[str, ...] = ()
    skills: tuple[str, ...] = ()
    compatible_harnesses: tuple[str, ...] = ()
    graph_version: ProfileGraphVersion | None = None
    origin: str = "captured"
    title: str = ""

    def to_dict(self) -> dict:
        value = {
            "name": self.name, "title": self.title or self.name,
            "description": self.description, "project": self.project,
            "tags": list(self.tags), "skills": list(self.skills),
            "compatible_harnesses": list(self.compatible_harnesses),
            "origin": self.origin, "assignable": False,
            "hand": "", "division": "", "mcp": [], "plugins": [],
            "is_orchestrator": False,
        }
        if self.graph_version is not None:
            value["graph_version"] = self.graph_version.to_dict()
        return value


TeamRoleDescriptor = ProfileDescriptor | BusinessRoleDescriptor


@dataclass(frozen=True, slots=True)
class MethodDescriptor:
    ref: str
    name: str
    kind: str
    description: str
    role: str
    role_ref: str
    graph_version: ProfileGraphVersion
    origin: str

    def to_dict(self) -> dict:
        return {
            "ref": self.ref, "name": self.name, "kind": self.kind,
            "description": self.description, "role": self.role,
            "role_ref": self.role_ref, "node_id": self.graph_version.node_id,
            "graph_version": self.graph_version.to_dict(), "origin": self.origin,
        }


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
    "BusinessRoleDescriptor", "HandDescriptor", "McpBindingDescriptor", "MethodDescriptor",
    "ProfileDescriptor", "ProfileGraphVersion", "ResourceDescriptor", "TeamRoleDescriptor",
]
