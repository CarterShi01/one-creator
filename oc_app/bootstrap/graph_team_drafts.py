"""Team Draft -> exact managed graph proposal (B2: one approval, auto release).

A Team Draft targets the managed graph through a bounded
``oc.team-graph-draft/2`` document: an exact base revision and up to ten
add/update Role/Skill operations become one native transaction. The legacy
single-operation ``oc.team-graph-draft/1`` format remains supported::

    schema: oc.team-graph-draft/1
    op: add_skill            # add_skill | update_skill | add_profile | update_profile | bind_tool
    profile: dev             # Team Profile name (team/<profile>)
    hand: claude-code        # add_profile only: the runtime Hand that runs it
    project: one-creator     # add_profile only (optional)
    tool: read-repo-file     # bind_tool: the new Tool's name in this Profile
    binding_of: team/get-role   # bind_tool: an existing deployed Tool (by path)
    skill: review-diff       # add_skill / update_skill only
    description: Review a diff before merge
    instructions: |          # literal text (a Text-only instruction template)
      Read the diff, then ...

The translation is deterministic and closed: it produces ordinary previewed,
admitted graph commands and never evaluates source or binds code. Barriers,
locks and approvals are enforced by the graph owner and ``OCHostPolicy``.
A managed Team refuses free-form drafts (no schema) when they are created: they could
never be approved here. The format itself lives in ``oc_app.modules.team.domain.graph_draft``.
"""

from __future__ import annotations

import hashlib
import re
from contextlib import contextmanager
from threading import RLock
from typing import Any, Iterator, Mapping

from contexture.core.graph.canonical import canonical_json
from contexture.core.graph.errors import GraphError

from oc_app.modules.team.application.ports import TeamRoleImpactReader

# The draft format is a Team domain rule; it is re-exported here for older importers.
from oc_app.modules.team.domain.graph_draft import (  # noqa: F401
    DRAFT_SCHEMA, DRAFT_SCHEMA_V2, OPS, graph_draft_operations, parse_graph_draft,
)

from .graph_authoring import (
    AuthoringFence,
    GraphProposal,
    NativeTeamAuthoring,
    digest,
    draft_subject,
)

def _paths(definition) -> dict[str, str]:
    paths: dict[str, str] = {}
    pending = [(root.node_id, "") for root in definition.roots]
    while pending:
        identity, parent = pending.pop()
        node = definition.nodes[identity]
        ref = parent + "/" + node.name if parent else node.name
        paths[ref] = identity
        if node.members:
            pending.extend((child, ref) for _, _, child in node.members.placements())
    return paths


#: Team management Tools moved from ``team/ops/{inspect,govern}/<tool>`` to
#: ``team/<tool>`` (same node ids). A draft written before the move still names
#: the old path in ``binding_of``; it resolves to the new one.
BINDING_ALIASES = {
    **{f"team/ops/inspect/{name}": f"team/{name}" for name in (
        "list-roster", "get-role", "list-resources", "scope-roster", "list-hands")},
    **{f"team/ops/govern/{name}": f"team/{name}" for name in (
        "create-draft", "list-drafts", "get-draft", "decide-draft", "review-draft-graph",
        "dispatch-draft-graph", "draft-graph-status")},
}


def _template(text: str) -> dict[str, Any]:
    return {"parts": [{"kind": "Text", "text": text}]}


def _update_node(definition, identity: str, fields: dict[str, Any]) -> list[dict]:
    unset = (["instructions"] if "instruction_template" in fields
             and definition.nodes[identity].instructions is not None else [])
    return [{"op": "update_node", "node_id": identity, "set_fields": fields, "unset_fields": unset}]


def draft_commands(draft: Mapping[str, Any], spec: Mapping[str, Any], definition) -> list[dict]:
    if spec.get("schema") == DRAFT_SCHEMA_V2:
        return _role_commands(draft, spec["operations"], definition)
    return _legacy_commands(draft, spec, definition)


def _role_commands(draft: Mapping[str, Any], operations: list[dict], definition) -> list[dict]:
    from .graph_team import (
        BUSINESS_ROLE_EXTENSION, DRAFT_ROLE_PREFIX, team_business_role_paths, team_root_path,
    )

    paths = _paths(definition)
    root_id = paths[team_root_path(definition, paths)]
    roles = {key: paths[path] for key, path in team_business_role_paths(definition, paths).items()}
    root = definition.nodes[root_id]
    child_position = len(root.members.children)
    skill_positions = {key: len(definition.nodes[identity].members.skills) for key, identity in roles.items()}
    commands: list[dict] = []
    written: set[str] = set()
    for ordinal, spec in enumerate(operations):
        key, op = spec["role"], spec["op"]
        seed = digest({"draft": draft["draft_id"], "ordinal": ordinal, "spec": spec})[7:27]
        fields: dict[str, Any] = {"description": spec["description"]}
        if "instructions" in spec:
            fields["instruction_template"] = _template(spec["instructions"])
        if op == "add_role":
            if key in roles:
                raise GraphError("identity_conflict", "Business Role already exists: " + key)
            identity = DRAFT_ROLE_PREFIX + seed
            metadata = {
                "schema": "oc.business-role-metadata/v1", "role_id": key,
                "project": spec.get("project", "*"), "tags": spec.get("tags", []),
                "compatible_harnesses": spec.get("compatible_harnesses", []), "origin": "captured",
            }
            commands.extend([
                {"op": "create_node", "node": {
                    "node_id": identity, "kind": "role", "name": spec.get("title", key),
                    "mutable": True, "members": {}, "extensions": {BUSINESS_ROLE_EXTENSION: metadata}, **fields,
                }},
                {"op": "attach_node", "node_id": identity,
                 "target": {"parent_id": root_id, "slot": "children", "position": child_position}},
            ])
            roles[key], skill_positions[key] = identity, 0
            child_position += 1
            written.add(identity)
            continue
        role_id = roles.get(key)
        if role_id is None:
            raise GraphError("reference_not_found", "Unknown business Role: " + key)
        if op == "add_skill":
            if "role_node_id" in spec and spec["role_node_id"] != role_id:
                raise GraphError("reference_mismatch", "Role key does not match role_node_id")
            existing = definition.nodes.get(role_id)
            native_name = spec.get("title", spec["skill"])
            if existing is not None and any(definition.nodes[child].name == native_name
                                            for child in existing.members.skills):
                raise GraphError("identity_conflict", "Skill already exists in Role: " + spec["skill"])
            identity = "oc.rt.skill." + seed
            commands.extend([
                {"op": "create_node", "node": {
                    "node_id": identity, "kind": "skill", "name": native_name, **fields,
                }},
                {"op": "attach_node", "node_id": identity,
                 "target": {"parent_id": role_id, "slot": "skills", "position": skill_positions[key]}},
            ])
            skill_positions[key] += 1
            written.add(identity)
            continue
        identity = spec["node_id"]
        node = definition.nodes.get(identity)
        if (node is None or identity in written
                or (op == "update_role" and identity != role_id)
                or (op == "update_skill" and (role_id not in definition.nodes or node.kind != "skill"
                    or identity not in definition.nodes[role_id].members.skills))):
            raise GraphError("reference_mismatch", "Draft business key and exact native target do not match")
        if op == "update_skill" and "skill" in spec and spec["skill"] != node.name:
            raise GraphError("reference_mismatch", "Skill name assertion does not match the native node")
        commands.extend(_update_node(definition, identity, fields))
        if "title" in spec:
            commands.append({"op": "rename_node", "node_id": identity, "new_name": spec["title"]})
        written.add(identity)
    return commands


def _legacy_commands(draft: Mapping[str, Any], spec: Mapping[str, str], definition) -> list[dict]:
    """Closed translation of one typed draft against the current head."""
    from .graph_team import team_business_role_paths, team_root_path

    paths = _paths(definition)
    root_path = team_root_path(definition, paths)
    profiles = team_business_role_paths(definition, paths)
    profile_path = profiles.get(spec["profile"], root_path + "/" + spec["profile"])
    seed = digest({"draft": draft["draft_id"], "spec": dict(spec)})[7:27]
    op = spec["op"]
    fields: dict[str, Any] = {"description": spec["description"]}
    if "instructions" in spec:
        fields["instruction_template"] = _template(spec["instructions"])
    if op in {"update_profile", "add_skill", "update_skill", "bind_tool"} and profile_path not in paths:
        raise GraphError("reference_not_found", "Unknown Team Profile: " + spec["profile"])
    if op == "add_profile":
        if profile_path in paths:
            raise GraphError("identity_conflict", "Team Profile already exists: " + spec["profile"])
        from .graph_team import DRAFT_PROFILE_PREFIX, PROFILE_EXTENSION
        node_id = DRAFT_PROFILE_PREFIX + seed
        team = definition.nodes[paths[root_path]]
        position = len(team.members.children) if team.members else 0
        metadata = {"schema": "oc.profile-metadata/v1", "profile_id": spec["profile"],
                    "hand": spec["hand"], "project": spec.get("project") or "*",
                    "division": "", "model": "", "fallback_hands": [], "connectors": [],
                    "mcp_bindings": [], "plugins": [], "is_orchestrator": False,
                    "compatible_harnesses": []}
        return [{"op": "create_node", "node": {"node_id": node_id, "kind": "role", "name": spec["profile"],
                                               "mutable": True, "extensions": {PROFILE_EXTENSION: metadata},
                                               "members": {}, **fields}},
                {"op": "attach_node", "node_id": node_id,
                 "target": {"parent_id": paths[root_path], "slot": "children", "position": position}}]
    if op == "update_profile":
        return _update_node(definition, paths[profile_path], fields)
    if op == "bind_tool":
        # B8: reuse a deployed binding (no code upload); a new Tool node with the
        # same exact binding descriptor executes without a restart.
        binding_ref = BINDING_ALIASES.get(spec["binding_of"], spec["binding_of"])
        parts = binding_ref.split("/", 2)
        if len(parts) == 3 and parts[0] == "team" and parts[1] in profiles:
            binding_ref = profiles[parts[1]] + "/" + parts[2]
        source = paths.get(binding_ref)
        node = definition.nodes.get(source) if source else None
        if node is None or node.kind != "tool" or getattr(node, "binding", None) is None:
            raise GraphError("reference_not_found", "Unknown deployed Tool: " + spec["binding_of"])
        tool_path = profile_path + "/" + spec["tool"]
        if tool_path in paths:
            raise GraphError("identity_conflict", "Tool already exists: " + tool_path)
        node_id = "oc.rt.tool." + seed
        profile = definition.nodes[paths[profile_path]]
        position = len(profile.members.tools) if profile.members else 0
        return [{"op": "create_node", "node": {"node_id": node_id, "kind": "tool", "name": spec["tool"],
                                               "description": spec["description"],
                                               "binding": node.binding.as_json()}},
                {"op": "attach_node", "node_id": node_id,
                 "target": {"parent_id": paths[profile_path], "slot": "tools", "position": position}}]
    skill_path = profile_path + "/" + spec["skill"]
    if op == "update_skill":
        if skill_path not in paths:
            raise GraphError("reference_not_found", "Unknown Skill: " + skill_path)
        return _update_node(definition, paths[skill_path], fields)
    if skill_path in paths:
        raise GraphError("identity_conflict", "Skill already exists: " + skill_path)
    node_id = "oc.rt.skill." + seed
    profile = definition.nodes[paths[profile_path]]
    position = len(profile.members.skills) if profile.members else 0
    return [{"op": "create_node", "node": {"node_id": node_id, "kind": "skill", "name": spec["skill"],
                                           **fields}},
            {"op": "attach_node", "node_id": node_id,
             "target": {"parent_id": paths[profile_path], "slot": "skills", "position": position}}]


_DRAFT_REASON = re.compile(r"^Team draft (?P<draft>\S+) · (?P<profile>[^:]+): (?P<title>.*)$", re.S)


def _impact_usage(reader: TeamRoleImpactReader | None, *, role_keys: tuple[str, ...],
                  profile_keys: tuple[str, ...],
                  role_nodes: Mapping[str, tuple[str, ...]]) -> dict:
    if reader is None:
        return {
            "complete": False, "truncated": False,
            "project_types": [], "allocations": [], "method_inputs": [],
            "omissions": [{"owner": owner, "reason": "impact_reader_unavailable"}
                          for owner in ("project", "work")],
        }
    value = reader(role_keys=role_keys, profile_keys=profile_keys, role_nodes=role_nodes)
    if (not isinstance(value, dict) or set(value) != {
            "complete", "truncated", "project_types", "allocations", "method_inputs", "omissions",
    } or type(value["complete"]) is not bool or type(value["truncated"]) is not bool):
        raise ValueError("team_role_impact_readout_invalid")
    for kind in ("project_types", "allocations", "method_inputs"):
        rows = value[kind]
        allowed = profile_keys if kind == "allocations" else role_keys
        if not isinstance(rows, list) or len(rows) > 128:
            raise ValueError("team_role_impact_readout_invalid")
        for row in rows:
            if (not isinstance(row, dict) or not {"ref", "role"} <= row.keys()
                    or row.keys() - {"ref", "role", "version"}
                    or not isinstance(row["ref"], str) or not row["ref"] or len(row["ref"]) > 1024
                    or row["role"] not in allowed
                    or ("version" in row and (not isinstance(row["version"], dict) or not row["version"]))):
                raise ValueError("team_role_impact_readout_invalid")
    omissions = value["omissions"]
    if (not isinstance(omissions, list) or len(omissions) > 16
            or any(not isinstance(row, dict) or set(row) != {"owner", "reason"}
                   or row["owner"] not in ("project", "work")
                   or not isinstance(row["reason"], str) or not row["reason"] or len(row["reason"]) > 200
                   for row in omissions)
            or (value["complete"] and (value["truncated"] or omissions))
            or len(canonical_json(value)) > 65536):
        raise ValueError("team_role_impact_readout_invalid")
    return value


def draft_reason(draft_id: str, profile: str, title: str) -> str:
    """The graph commit reason of an approved draft; it names the member it changes."""
    return f"Team draft {draft_id} · {profile}: {title}"


def parse_draft_reason(reason: object) -> dict[str, str] | None:
    """``{draft_id, profile, title}`` of a draft commit reason, else ``None``."""
    found = _DRAFT_REASON.match(str(reason or ""))
    # The authoring port appends its own lines (``Team-subject: ...``) to the reason.
    return None if found is None else {
        "draft_id": found["draft"], "profile": found["profile"],
        "title": found["title"].split("\n", 1)[0]}


class DraftProposalSources:
    """``AuthoringSources`` for typed Team drafts over one managed OC graph."""

    def __init__(self, graph, releases, *, impact_reader: TeamRoleImpactReader | None = None):
        if impact_reader is not None and not callable(impact_reader):
            raise TypeError("Team impact_reader must be callable")
        self.graph, self.releases = graph, releases
        self._proposals: dict[str, GraphProposal] = {}
        self._lock = RLock()
        self._impact_reader = impact_reader
        self._impact_epoch = 0
        self.identity_digest = "sha256:" + hashlib.sha256(
            canonical_json([list(pair) for pair in graph.manifest.node_ids])).hexdigest()

    def current(self) -> AuthoringFence:
        return AuthoringFence(self.graph.policy.current(), self.graph.build, self.identity_digest,
                              str(self._impact_epoch + 1))

    def set_impact_reader(self, reader: TeamRoleImpactReader | None) -> None:
        if reader is not None and not callable(reader):
            raise TypeError("Team impact_reader must be callable")
        with self._lock:
            if reader is not self._impact_reader:
                self._impact_reader = reader
                self._impact_epoch += 1

    @contextmanager
    def hold(self, expected: AuthoringFence) -> Iterator[None]:
        with self._lock:
            if self.current() != expected:
                raise GraphError("approval_stale", "Authoring identity changed")
            yield

    @staticmethod
    def _usage(impact_reader, operations, definition) -> tuple[list[str], tuple[str, ...], dict]:
        """Who else relies on the members a draft changes, as their owners report it."""
        role_keys = sorted({str(operation.get("role") or operation.get("profile"))
                            for operation in operations})
        from .graph_team import team_business_role_paths, team_profile_paths
        profile_keys = set(team_profile_paths(definition, _paths(definition)))
        profile_keys.update(operation["profile"] for operation in operations if operation["op"] == "add_profile")
        affected_profiles = tuple(sorted(profile_keys.intersection(role_keys)))
        paths = _paths(definition)
        business_paths = team_business_role_paths(definition, paths)
        role_nodes = {}
        for key in role_keys:
            path = business_paths.get(key)
            if path is None:
                continue
            identity = paths[path]
            node = definition.nodes[identity]
            role_nodes[key] = (identity, *(node.members.skills if node.members else ()))
        usage = _impact_usage(
            impact_reader, role_keys=tuple(role_keys), profile_keys=affected_profiles,
            role_nodes=role_nodes,
        )
        return role_keys, affected_profiles, usage

    def impacts(self, draft: Mapping[str, Any]) -> dict | None:
        """The same usage read-out a review carries, without preparing a proposal.

        The page shows it beside a pending draft so the person sees which
        Projects and Tasks lean on a member before deciding its change.
        ``None`` for a free-form draft, which names no member exactly.
        """

        with self._lock:
            impact_reader = self._impact_reader
        spec = parse_graph_draft(str(draft.get("body") or ""))
        if spec is None:
            return None
        head = self.graph.owner.read(self.graph.graph_id)
        return self._usage(impact_reader, graph_draft_operations(spec), head.definition)[2]

    def propose(self, draft: Mapping[str, Any]) -> str:
        with self._lock:
            impact_reader, business_version = self._impact_reader, str(self._impact_epoch + 1)
        spec = parse_graph_draft(str(draft.get("body") or ""))
        if spec is None:
            raise ValueError("draft is not an oc.team-graph-draft/1 or /2 document")
        from .graph_policy import later, utc_now
        head = self.graph.owner.read(self.graph.graph_id)
        if spec.get("schema") == DRAFT_SCHEMA_V2 and spec["base_revision"] != head.revision:
            raise GraphError("revision_conflict", "Team draft base_revision no longer matches the current graph")
        commands = draft_commands(draft, spec, head.definition)
        operations = graph_draft_operations(spec)
        role_keys, affected_profiles, usage = self._usage(impact_reader, operations, head.definition)
        member = role_keys[0] if len(role_keys) == 1 else ",".join(role_keys)
        subject = digest(draft_subject(draft))
        proposal_id = "oc.proposal." + subject[7:39]
        release_status = self.releases.status(self.graph.graph_id, self.graph.settings.target_id)
        desired = list(release_status["desired_releases"])
        expected_desired_epoch = "0" if not desired else str(desired[0]["release_epoch"])
        proposal = GraphProposal(
            proposal_id=proposal_id, draft_digest=subject,
            envelope={"schema": "contexture.transaction/v1", "graph_id": self.graph.graph_id,
                      "base_revision": head.revision, "idempotency_key": "oc.draft." + subject[7:39],
                      "reason": draft_reason(str(draft["draft_id"]), member,
                                                str(draft.get("title") or operations[0]["op"])),
                      "correlation_id": str(draft["draft_id"]), "commands": commands},
            source_digest=self.graph.build, identity_digest=self.identity_digest, business_version=business_version,
            target_id=self.graph.settings.target_id,
            expected_desired_epoch=expected_desired_epoch,
            release_key="oc.draft-release." + subject[7:39],
            expires_at=later(utc_now(), 900), evaluation={
                "operations": [dict(operation) for operation in operations],
                "business_roles": role_keys,
                "impacts": {"project_type_role_keys": role_keys,
                            "allocation_role_keys": list(affected_profiles),
                            "method_input_role_keys": role_keys,
                            "usage_lookup": "owner_integration_required" if impact_reader is None else "owner_port",
                            "usage": usage,
                            "deployment_bindings_changed": any(operation["op"] == "bind_tool"
                                                               for operation in operations)},
            })
        with self._lock:
            self._proposals[proposal_id] = proposal
        return proposal_id

    def resolve(self, proposal_id: str) -> GraphProposal:
        with self._lock:
            proposal = self._proposals.get(proposal_id)
        if proposal is None:
            raise GraphError("approval_stale", "Unknown or expired graph proposal")
        return proposal


class ManagedTeamDrafts(NativeTeamAuthoring):
    """Team authoring port: propose, one approval, commit and auto release."""

    auto_dispatch = True
    #: Only typed drafts can be proposed here, so Team refuses others at creation.
    requires_typed_drafts = True

    def __init__(self, graph, releases, *, impact_reader: TeamRoleImpactReader | None = None):
        self.graph = graph
        super().__init__(owner=graph.owner, provider=graph.provider, releases=releases,
                         sources=DraftProposalSources(graph, releases, impact_reader=impact_reader))

    def set_impact_reader(self, reader: TeamRoleImpactReader | None) -> None:
        self.sources.set_impact_reader(reader)  # type: ignore[attr-defined]

    def propose(self, draft: Mapping[str, Any]) -> str:
        return self.sources.propose(draft)  # type: ignore[attr-defined]

    def impacts(self, draft: Mapping[str, Any]) -> dict | None:
        return self.sources.impacts(draft)  # type: ignore[attr-defined]

    def mint_approvals(self, review: Mapping[str, Any]) -> tuple[str, str]:
        """The deciding Founder's one decision approves change and release."""
        policy = self.graph.policy
        context = policy.current()
        return (policy.approve(str(review["subject_digest"]), context=context),
                policy.approve(str(review["release_digest"]), context=context))

    def request_release(self, draft, review, *, approval_ref: str) -> dict:
        result = super().request_release(draft, review, approval_ref=approval_ref)
        # The durable desired release is now recorded; let this instance serve it.
        self.graph.retry_desired_release(reason="serve approved Team draft")
        return result


__all__ = ["DRAFT_SCHEMA", "DraftProposalSources", "draft_reason", "parse_draft_reason", "ManagedTeamDrafts", "draft_commands",
           "parse_graph_draft"]
