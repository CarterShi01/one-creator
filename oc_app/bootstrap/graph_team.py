"""Accepted-generation Team projection; no authoring or permission authority."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable, Mapping
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, TypedDict, cast

from jsonschema import Draft202012Validator

from oc_app.modules.team.api.types import (
    HandDescriptor,
    McpBindingDescriptor,
    ProfileDescriptor,
    ProfileGraphVersion,
)

if TYPE_CHECKING:
    from contexture.application.managed_run_leases import RunLeaseContext
    from contexture.application.managed_runtime import ManagedRuntime
    from contexture.core.graph.compiler import StructuralPlan
    from contexture.core.graph.policy import VerifiedContext


PROFILE_EXTENSION = "one-creator:profile"
#: Node ids an approved add_profile draft mints (graph_team_drafts); seeded and
#: core-upgraded members keep the seed's ``oc.rt.node.`` ids.
DRAFT_PROFILE_PREFIX = "oc.rt.profile."
TEAM_EXTENSION = "one-creator:team"
_STRINGS = {"type": "array", "items": {"type": "string"}, "uniqueItems": True}
_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["schema", "profile_id", "hand", "project", "division", "model",
                 "fallback_hands", "connectors", "mcp_bindings", "plugins",
                 "is_orchestrator", "compatible_harnesses"],
    "properties": {
        "schema": {"const": "oc.profile-metadata/v1"},
        "profile_id": {"type": "string", "minLength": 1},
        "hand": {"type": "string", "minLength": 1},
        **{key: {"type": "string"} for key in ("project", "division", "model")},
        **{key: _STRINGS for key in ("fallback_hands", "connectors", "plugins", "compatible_harnesses")},
        "is_orchestrator": {"type": "boolean"},
        "mcp_bindings": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["binding_id", "target", "route", "role_ref", "contract_digest",
                         "tool_count", "exposure", "required"],
            "properties": {
                **{key: {"type": "string", "minLength": 1} for key in
                   ("binding_id", "target", "route", "role_ref", "contract_digest", "exposure")},
                "tool_count": {"type": "integer", "minimum": 0}, "required": {"type": "boolean"},
            },
        }},
    },
}
_VALIDATOR = Draft202012Validator(_SCHEMA)


def team_profile_paths(definition, paths: Mapping[str, str]) -> dict[str, str]:
    """Resolve business Profile keys independently from native display names."""
    result: dict[str, str] = {}
    for path, identity in paths.items():
        if not path.startswith("team/"):
            continue
        metadata = definition.nodes[identity].extensions.get(PROFILE_EXTENSION)
        if metadata is None:
            continue
        if not isinstance(metadata, Mapping) or not isinstance(metadata.get("profile_id"), str):
            raise ValueError("team_profile_metadata_invalid")
        name = metadata["profile_id"]
        if not name or name in result:
            raise ValueError("team_profile_identity_invalid_or_duplicated")
        result[name] = path
    return result


class _BindingMetadata(TypedDict):
    binding_id: str
    target: str
    route: str
    role_ref: str
    contract_digest: str
    tool_count: int
    exposure: str
    required: bool


class _ProfileMetadata(TypedDict):
    schema: str
    profile_id: str
    hand: str
    project: str
    division: str
    model: str
    fallback_hands: list[str]
    connectors: list[str]
    mcp_bindings: list[_BindingMetadata]
    plugins: list[str]
    is_orchestrator: bool
    compatible_harnesses: list[str]


def capture_profile_extensions(compiled, manifest) -> dict[str, dict[str, object]]:
    """Capture Profile and typed Team-root namespaces from the same native Index."""
    from oc_app.capabilities.team.declarations import profile_descriptor
    from oc_app.capabilities.team.profile import Profile
    from oc_app.capabilities.team.role import Team

    manifest.validate(compiled, "runtime")
    identities = dict(manifest.node_ids)
    result = {}
    for ref, node in compiled.index.walk():
        if isinstance(node, Team):
            result[identities[ref]] = {TEAM_EXTENSION: {"schema": "oc.team-root/v1"}}
        if not isinstance(node, Profile):
            continue
        profile = profile_descriptor(node)
        result[identities[ref]] = {PROFILE_EXTENSION: {
            "schema": "oc.profile-metadata/v1", "profile_id": profile.name,
            "hand": profile.hand, "project": profile.project, "division": profile.division,
            "model": profile.model, "fallback_hands": list(profile.fallback_hands),
            "connectors": list(profile.connectors),
            "mcp_bindings": [binding.to_dict() for binding in profile.mcp_bindings],
            "plugins": list(profile.plugins), "is_orchestrator": profile.is_orchestrator,
            "compatible_harnesses": list(profile.compatible_harnesses),
        }}
    return result


@dataclass(frozen=True)
class CatalogEvidence:
    """Fresh trusted Host routing evidence, not an independent authorization."""

    context: VerifiedContext
    selection: frozenset[str]


def _profile_digest(plan, identity: str) -> str:
    """Canonical digest of one Profile's accepted subtree (node, Skills, Tools)."""
    import hashlib

    from contexture.core.graph.canonical import canonical_json
    content = {node.node_id: node.as_json() for node in plan.index.subtree(identity)}
    return "sha256:" + hashlib.sha256(canonical_json(content)).hexdigest()


@dataclass(frozen=True)
class TeamGraphProjection:
    plan: StructuralPlan
    revision: str
    generation_uuid: str
    profiles: tuple[ProfileDescriptor, ...]
    hands: tuple[HandDescriptor, ...]

    @classmethod
    def build(cls, plan: StructuralPlan, *, revision: str, generation_uuid: str,
              hands: tuple[HandDescriptor, ...]) -> TeamGraphProjection:
        from contexture.core.graph.canonical import parse_counter, thaw_json
        from contexture.core.graph.errors import GraphError
        from contexture.core.graph.references import format_reference

        from oc_app.capabilities.team.hands import EXTERNAL_AGENT

        parse_counter(revision)
        format_reference(plan.definition.graph_id, generation_uuid, plan.index.preorder[0])
        known_hands = {hand.name for hand in hands}
        profile_hands = known_hands | {EXTERNAL_AGENT.name}
        # These canonical digests cover the entire managed graph.  Computing
        # them once per Profile made a single Team read monopolize the ASGI
        # event loop for minutes on the production graph.
        definition_digest = plan.definition_digest
        manifest_digest = plan.manifest.manifest_digest
        identities = set()
        profiles = []
        for identity in plan.index.preorder:
            node = plan.definition.nodes[identity]
            if PROFILE_EXTENSION not in node.extensions:
                continue
            raw = node.extensions[PROFILE_EXTENSION]
            value = thaw_json(raw)
            if node.kind != "role" or node.members is None or not _VALIDATOR.is_valid(value):
                raise GraphError("profile_contract_invalid", "Accepted Profile metadata is invalid")
            if not isinstance(value, dict):
                raise GraphError("profile_contract_invalid", "Profile metadata must be an object")
            metadata = cast(_ProfileMetadata, value)
            if metadata["profile_id"] in identities:
                raise GraphError("profile_contract_invalid", "Business Profile identity is duplicated")
            if metadata["hand"] not in profile_hands or not set(metadata["fallback_hands"]) <= known_hands:
                raise GraphError("profile_contract_invalid", "Profile Hand is not supported")
            identities.add(metadata["profile_id"])
            skills = tuple(sorted(node.members.skills,
                                  key=lambda child: (plan.definition.nodes[child].name, child)))
            profiles.append(ProfileDescriptor(
                name=metadata["profile_id"], hand=metadata["hand"], project=metadata["project"],
                division=metadata["division"], model=metadata["model"], description=node.description,
                fallback_hands=tuple(metadata["fallback_hands"]),
                skills=tuple(plan.definition.nodes[child].name for child in skills),
                connectors=tuple(metadata["connectors"]),
                mcp_bindings=tuple(McpBindingDescriptor(**binding) for binding in metadata["mcp_bindings"]),
                plugins=tuple(metadata["plugins"]),
                is_orchestrator=any(plan.definition.nodes[child].name == "kanban-orchestrator" for child in skills),
                compatible_harnesses=tuple(metadata["compatible_harnesses"]),
                origin="captured" if identity.startswith(DRAFT_PROFILE_PREFIX) else "builtin",
                title=node.name,
                graph_version=ProfileGraphVersion(
                    plan.definition.graph_id, identity, revision, definition_digest,
                    manifest_digest, generation_uuid, skills,
                    format_reference(plan.definition.graph_id, generation_uuid, identity),
                    profile_digest=_profile_digest(plan, identity),
                ),
            ))
        return cls(plan, revision, generation_uuid, tuple(profiles), tuple(hands))

    def program(self, identity: str, evidence: CatalogEvidence) -> bytes:
        from contexture.core.graph.disclosure import ManagedDisclosure
        from contexture.core.graph.errors import GraphError
        from contexture.core.graph.references import format_reference

        node = self.plan.definition.nodes[identity]
        if node.instruction_template is None:
            raise GraphError("instruction_review_required", "Profile material requires reviewed typed instructions")
        disclosure = ManagedDisclosure(
            plan=self.plan, generation_uuid=self.generation_uuid,
            authorized_ids=evidence.selection, current_view_evidence=evidence.context.authority_revision,
            audience="person",
        )
        card = disclosure.open(format_reference(self.plan.definition.graph_id, self.generation_uuid, identity))
        return card["instructions"].encode("utf-8")


@dataclass
class _Scope:
    projection: TeamGraphProjection
    initial: CatalogEvidence
    current: Callable[[], CatalogEvidence]
    task: asyncio.Task | None
    active: bool = True
    thread_id: int | None = None
    parent: _Scope | None = None
    disclosed_ids: set[str] = field(default_factory=set)


def _current_task() -> asyncio.Task | None:
    try:
        return asyncio.current_task()
    except RuntimeError:
        return None


class AcceptedTeamCatalog:
    """Synchronous Team port inside an explicit native, single-task lifetime pin.

    The pin never grants access: Native Host routing evidence is refreshed and
    attenuated; existing Team/Project domain authorization remains mandatory.
    Background/control-plane consumers must enter an explicit scope. There is
    no out-of-scope source/ROSTER fallback or ambient child-task permission.
    """

    def __init__(self, hands: tuple[HandDescriptor, ...]):
        self._hands = tuple(hands)
        self._scope: ContextVar[_Scope | None] = ContextVar("oc-accepted-team-catalog", default=None)
        self._projection_key: tuple[str, str] | None = None
        self._projection: TeamGraphProjection | None = None
        self._projection_lock = asyncio.Lock()

    @property
    def hand_types(self) -> tuple[HandDescriptor, ...]:
        return self._hands

    @asynccontextmanager
    async def request(self, runtime: ManagedRuntime, *,
                      current: Callable[[], CatalogEvidence],
                      selection: frozenset[str] | None = None,
                      run_context: RunLeaseContext | None = None):
        """Own the real request lease for an explicit Host/control-plane read."""
        from contexture.application.managed_runtime import ManagedRuntime
        from contexture.core.graph.errors import GraphError
        if not isinstance(runtime, ManagedRuntime):
            raise GraphError("profile_scope_invalid", "A real managed request runtime is required")
        async with runtime.request(selection=selection, run_context=run_context) as request:
            snapshot = await request.projection_snapshot()
            key = (snapshot.revision, snapshot.generation_uuid)
            async with self._projection_lock:
                projection = self._projection if self._projection_key == key else None
                if projection is None:
                    # Canonicalization is deliberately CPU-bound.  Keep the
                    # first read from blocking health/auth/browser requests;
                    # subsequent reads reuse the immutable accepted generation.
                    projection = await asyncio.to_thread(
                        TeamGraphProjection.build,
                        snapshot.plan,
                        revision=snapshot.revision,
                        generation_uuid=snapshot.generation_uuid,
                        hands=self._hands,
                    )
                    self._projection_key, self._projection = key, projection
            with self.bind(projection,
                    evidence=CatalogEvidence(snapshot.context, snapshot.authorized_ids), current=current):
                yield self
                scope = self._scope.get()
                assert scope is not None
                refreshed = await request.projection_snapshot()
                if (refreshed.context != snapshot.context
                        or not scope.disclosed_ids <= refreshed.authorized_ids):
                    raise GraphError("permission_denied", "Current Team response scope was revoked")

    @contextmanager
    def bind(self, projection: TeamGraphProjection, *, evidence: CatalogEvidence,
             current: Callable[[], CatalogEvidence]):
        from contexture.core.graph.errors import GraphError
        from contexture.core.graph.policy import VerifiedContext
        if not isinstance(projection, TeamGraphProjection) or projection.hands != self._hands:
            raise GraphError("profile_contract_invalid", "Explicit supported Team projection required")
        if (not isinstance(evidence, CatalogEvidence) or not isinstance(evidence.context, VerifiedContext)
                or type(evidence.selection) is not frozenset or not callable(current)):
            raise GraphError("profile_scope_invalid", "Explicit native catalog routing evidence required")
        task = _current_task()
        if task is None:
            raise GraphError("profile_scope_invalid", "An explicit async Team request task is required")
        scope = _Scope(projection, evidence, current, task)
        token = self._scope.set(scope)
        try:
            yield self
        finally:
            scope.active = False
            self._scope.reset(token)

    def _current(self) -> tuple[TeamGraphProjection, CatalogEvidence]:
        from contexture.core.graph.errors import GraphError
        from contexture.core.graph.policy import VerifiedContext
        scope = self._scope.get()
        if scope is None or not scope.active:
            raise GraphError("profile_scope_invalid", "Accepted Team catalog requires its explicit request scope")
        owned = (scope.task is not None and scope.task is _current_task()
                 if scope.thread_id is None else
                 scope.thread_id == threading.get_ident() and _current_task() is None
                 and scope.parent is not None and scope.parent.active)
        if not owned:
            raise GraphError("profile_scope_invalid", "Accepted Team catalog requires its explicit request scope")
        current = scope.current()
        if (not isinstance(current, CatalogEvidence) or not isinstance(current.context, VerifiedContext)
                or current.context != scope.initial.context or type(current.selection) is not frozenset):
            raise GraphError("permission_denied", "Current Team routing context differs")
        return scope.projection, CatalogEvidence(current.context, current.selection & scope.initial.selection)

    async def to_thread(self, call: Callable[[], object]) -> object:
        """Transfer one owned read explicitly; cancellation joins the real worker."""
        from contexture.application.managed_generation import settle
        projection, evidence = self._current()
        parent = self._scope.get()
        assert parent is not None

        def invoke():
            scope = _Scope(projection, evidence, parent.current, None,
                           thread_id=threading.get_ident(), parent=parent,
                           disclosed_ids=parent.disclosed_ids)
            token = self._scope.set(scope)
            try:
                self._current()
                return call()
            finally:
                scope.active = False
                self._scope.reset(token)

        result = await settle(asyncio.create_task(asyncio.to_thread(invoke)))
        from contexture.core.graph.errors import GraphError
        _, refreshed = self._current()
        if not parent.disclosed_ids <= refreshed.selection:
            raise GraphError("permission_denied", "Current Team worker response scope was revoked")
        return result

    def profiles(self) -> tuple[ProfileDescriptor, ...]:
        projection, evidence = self._current()
        scope = self._scope.get()
        assert scope is not None
        result = []
        for profile in projection.profiles:
            if profile.graph_version is None:
                continue
            identities = frozenset(node.node_id for node in
                projection.plan.index.subtree(profile.graph_version.node_id))
            if identities <= evidence.selection:
                scope.disclosed_ids.update(identities)
                result.append(profile)
        return tuple(result)

    def tree(self) -> dict[str, object]:
        """One filtered metadata view of this accepted plan, never source Index.

        The caller must first pass the existing Team domain read API. No
        instruction material, global structure digests or executable Tools
        are disclosed by this human metadata adapter.
        """
        import hashlib
        import json
        from datetime import UTC, datetime

        from contexture.core.graph.canonical import thaw_json
        from contexture.core.graph.errors import GraphError
        from contexture.core.graph.references import format_reference

        projection, evidence = self._current()
        plan = projection.plan
        roots = [identity for identity in plan.index.preorder
                 if TEAM_EXTENSION in plan.definition.nodes[identity].extensions]
        if len(roots) != 1:
            raise GraphError("team_tree_unsupported", "An accepted stable Team root is required")
        root = roots[0]
        if (plan.definition.nodes[root].kind != "role"
                or PROFILE_EXTENSION in plan.definition.nodes[root].extensions
                or thaw_json(plan.definition.nodes[root].extensions[TEAM_EXTENSION]) != {"schema": "oc.team-root/v1"}):
            raise GraphError("team_tree_unsupported", "Accepted Team root metadata is invalid")
        if root not in evidence.selection:
            raise GraphError("permission_denied", "Current Team root is not authorized")
        team_ids = frozenset(node.node_id for node in plan.index.subtree(root))
        visible = team_ids & evidence.selection
        if any(plan.index.locations[identity].plane != "model" for identity in visible):
            raise GraphError("team_tree_unsupported", "Only model Team metadata is supported")
        for identity in visible:
            parent = plan.index.locations[identity].parent_id
            if identity != root and parent not in visible:
                raise GraphError("team_tree_partial", "An authorized Team ancestor is missing")
        profiles = self.profiles()
        profile_ids = {profile.graph_version.node_id for profile in profiles
                       if profile.graph_version is not None}
        for identity in visible:
            if PROFILE_EXTENSION in plan.definition.nodes[identity].extensions and identity not in profile_ids:
                raise GraphError("team_tree_partial", "Accepted Profile subtree is incomplete")
        scope = self._scope.get()
        assert scope is not None
        scope.disclosed_ids.update(visible)

        def ref(identity: str) -> str:
            return format_reference(plan.definition.graph_id, projection.generation_uuid, identity)

        def digest(value: object) -> str:
            return "sha256:" + hashlib.sha256(json.dumps(
                value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False,
            ).encode()).hexdigest()

        nodes: list[dict[str, object]] = []
        identities: list[dict[str, str]] = []
        counts = {"role": 0, "skill": 0, "tool": 0}
        ordinals: dict[str, int] = {root: 0}
        for identity in plan.index.preorder:
            if identity not in visible:
                continue
            node = plan.definition.nodes[identity]
            members: list[dict[str, str]] = []
            if node.members is not None:
                slots = (
                    ("pre_process", (node.members.pre_process,) if node.members.pre_process else ()),
                    ("child", node.members.children),
                    ("post_process", (node.members.post_process,) if node.members.post_process else ()),
                    ("skill", node.members.skills), ("tool", node.members.tools),
                )
                for slot, children in slots:
                    for child in children:
                        if child in visible:
                            ordinals[child] = len(members)
                            members.append({"ref": ref(child), "kind": plan.definition.nodes[child].kind, "slot": slot})
            counts[node.kind] += 1
            parent = plan.index.locations[identity].parent_id
            uses = [target for target in node.uses if target in visible]
            dependents = [target for target in plan.index.reverse_uses.get(identity, ()) if target in visible]
            if identity != root and parent is None:
                raise GraphError("team_tree_partial", "Accepted Team parent is missing")
            nodes.append({
                "ref": ref(identity), "kind": node.kind, "name": node.name, "description": node.description,
                "presentation": None, "plane": "model", "parent_ref": ref(parent) if parent is not None and identity != root else None,
                "ordinal": ordinals[identity], "members": members,
                "uses": [ref(target) for target in uses], "dependents": [ref(target) for target in dependents],
                "role": None, "skill": None, "tool": None, "extensions": {},
            })
            profile = next((profile for profile in profiles if profile.graph_version is not None
                            and profile.graph_version.node_id == identity), None)
            identities.append({"ref": ref(identity), "node_id": identity,
                               **({"profile_id": profile.name} if profile is not None else {})})
        catalog: dict[str, object] = {
            "schema": "contexture.node-catalog/v1",
            "application": {"name": "Team", "mode": "disclosure-only", "view": "model",
                            "detail": "summary", "locale": None, "execution_bound": False},
            "roots": [ref(root)], "counts": counts, "nodes": nodes,
        }
        catalog["content_digest"] = digest(catalog)
        roster: list[dict[str, object]] = []
        for profile in profiles:
            version = profile.graph_version
            if version is None or version.node_id not in visible:
                continue
            roster.append({
                "name": profile.name, "division": profile.division, "hand": profile.hand,
                **({"project": profile.project} if profile.project else {}),
                "description": profile.description, "is_orchestrator": profile.is_orchestrator,
                # This is metadata, not proof of installed worker capabilities.
                "assignable": False,
                "graph_version": {key: value for key, value in version.to_dict().items()
                                  if key not in {"definition_digest", "manifest_digest", "profile_digest"}},
            })
        result: dict[str, object] = {
            "schema": "oc.team-tree/2", "source": "accepted-graph", "readiness": "read-only-metadata",
            "observed_at": datetime.now(UTC).isoformat(),
            "view": {"actor_id": evidence.context.actor_id,
                     "tenant_id": evidence.context.tenant_id,
                     "authority_revision": evidence.context.authority_revision,
                     "graph_id": plan.definition.graph_id, "revision": projection.revision,
                     "generation_uuid": projection.generation_uuid},
            "root_ref": ref(root), "catalog": catalog, "identities": identities, "roster": roster,
        }
        result["content_digest"] = digest(result)
        self._current()
        return result

    def hands(self) -> tuple[HandDescriptor, ...]:
        self._current()
        return self._hands

    def profile_body(self, name: str) -> bytes | None:
        projection, evidence = self._current()
        profile = next((profile for profile in self.profiles() if profile.name == name), None)
        if profile is None or profile.graph_version is None:
            return None
        return projection.program(profile.graph_version.node_id, evidence)

    def skill_body(self, name: str) -> bytes | None:
        from contexture.core.graph.errors import GraphError
        projection, evidence = self._current()
        identities = {
            identity for profile in self.profiles() if profile.graph_version is not None
            for identity in profile.graph_version.skill_node_ids if identity in evidence.selection
            and (identity == name or projection.plan.definition.nodes[identity].name == name)
        }
        if not identities:
            return None
        bodies = {projection.program(identity, evidence) for identity in identities}
        if len(bodies) != 1:
            raise GraphError("profile_body_ambiguous", "Use a stable Skill node ID for distinct bodies")
        return next(iter(bodies))
