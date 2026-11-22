"""Team Draft -> exact managed graph proposal (B2: one approval, auto release).

A Team Draft targets the managed graph when its body is a typed
``oc.team-graph-draft/1`` document::

    schema: oc.team-graph-draft/1
    op: add_skill            # add_skill | update_skill | add_profile | update_profile | bind_tool
    profile: dev             # Team Profile name (team/<profile>)
    hand: claude-code        # add_profile only: the runtime Hand that runs it
    project: one-creator     # add_profile only (optional)
    tool: read-repo-file     # bind_tool: the new Tool's name in this Profile
    binding_of: team/ops/inspect/get-role   # bind_tool: an existing deployed Tool (by path)
    skill: review-diff       # add_skill / update_skill only
    description: Review a diff before merge
    instructions: |          # literal text (a Text-only instruction template)
      Read the diff, then ...

The translation is deterministic and closed: it produces ordinary previewed,
admitted graph commands and never evaluates source or binds code. Barriers,
locks and approvals are enforced by the graph owner and ``OCHostPolicy``.
Free-form drafts (no schema) keep the code-release path.
"""

from __future__ import annotations

import hashlib
import re
from contextlib import contextmanager
from threading import RLock
from typing import Any, Iterator, Mapping

import yaml

from contexture.core.graph.canonical import canonical_json
from contexture.core.graph.errors import GraphError

from .graph_authoring import (
    AuthoringFence,
    GraphProposal,
    NativeTeamAuthoring,
    digest,
    draft_subject,
)

DRAFT_SCHEMA = "oc.team-graph-draft/1"
OPS = frozenset({"add_skill", "update_skill", "add_profile", "update_profile", "bind_tool"})
_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*(/[A-Za-z0-9][A-Za-z0-9._-]*)*$")
_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_MAX_TEXT = 64 * 1024


def parse_graph_draft(body: str) -> dict[str, str] | None:
    """The typed graph draft, ``None`` for a free-form draft, or ValueError."""
    try:
        value = yaml.safe_load(body)
    except yaml.YAMLError:
        return None
    if not isinstance(value, dict) or value.get("schema") != DRAFT_SCHEMA:
        return None
    op = value.get("op")
    if op not in OPS:
        raise ValueError("graph draft op must be one of " + ", ".join(sorted(OPS)))
    required = ({"op", "profile", "description"} | ({"skill"} if "skill" in op else set())
                | ({"hand"} if op == "add_profile" else set())
                | ({"tool", "binding_of"} if op == "bind_tool" else set()))
    allowed = required | {"schema", "instructions"} | ({"project"} if op == "add_profile" else set())
    if not required <= set(value) or not set(value) <= allowed:
        raise ValueError("graph draft fields: " + ", ".join(sorted(allowed)))
    result = {key: value[key] for key in value if key != "schema"}
    for key in ("profile", "skill", "hand", "tool"):
        if key in result and (not isinstance(result[key], str) or not _NAME.fullmatch(result[key])):
            raise ValueError(f"graph draft {key} must be a lowercase name")
    for key in ("description", "instructions"):
        if key in result and (not isinstance(result[key], str) or not result[key].strip()
                              or len(result[key]) > _MAX_TEXT):
            raise ValueError(f"graph draft {key} must be non-empty text")
    if "binding_of" in result and (not isinstance(result["binding_of"], str)
                                   or not _REF.fullmatch(result["binding_of"])):
        raise ValueError("graph draft binding_of must be an existing Tool path")
    if op == "bind_tool" and "instructions" in result:
        raise ValueError("bound Tools take no instructions")
    if "project" in result and not isinstance(result["project"], str):
        raise ValueError("graph draft project must be text")
    if op in {"add_skill", "add_profile"} and "instructions" not in result:
        raise ValueError("new Skills and Profiles need instructions")
    return result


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


def _template(text: str) -> dict[str, Any]:
    return {"parts": [{"kind": "Text", "text": text}]}


def draft_commands(draft: Mapping[str, Any], spec: Mapping[str, str], definition) -> list[dict]:
    """Closed translation of one typed draft against the current head."""
    paths = _paths(definition)
    profile_path = "team/" + spec["profile"]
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
        from .graph_team import PROFILE_EXTENSION
        node_id = "oc.rt.profile." + seed
        team = definition.nodes[paths["team"]]
        position = len(team.members.children) if team.members else 0
        metadata = {"schema": "oc.profile-metadata/v1", "profile_id": spec["profile"],
                    "hand": spec["hand"], "project": spec.get("project", "one-creator"),
                    "division": "", "model": "", "fallback_hands": [], "connectors": [],
                    "mcp_bindings": [], "plugins": [], "is_orchestrator": False,
                    "compatible_harnesses": []}
        return [{"op": "create_node", "node": {"node_id": node_id, "kind": "role", "name": spec["profile"],
                                               "mutable": True, "extensions": {PROFILE_EXTENSION: metadata},
                                               "members": {}, **fields}},
                {"op": "attach_node", "node_id": node_id,
                 "target": {"parent_id": paths["team"], "slot": "children", "position": position}}]
    if op == "update_profile":
        return [{"op": "update_node", "node_id": paths[profile_path], "set_fields": fields,
                 "unset_fields": []}]
    if op == "bind_tool":
        # B8: reuse a deployed binding (no code upload); a new Tool node with the
        # same exact binding descriptor executes without a restart.
        source = paths.get(spec["binding_of"])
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
        return [{"op": "update_node", "node_id": paths[skill_path], "set_fields": fields,
                 "unset_fields": []}]
    if skill_path in paths:
        raise GraphError("identity_conflict", "Skill already exists: " + skill_path)
    node_id = "oc.rt.skill." + seed
    profile = definition.nodes[paths[profile_path]]
    position = len(profile.members.skills) if profile.members else 0
    return [{"op": "create_node", "node": {"node_id": node_id, "kind": "skill", "name": spec["skill"],
                                           **fields}},
            {"op": "attach_node", "node_id": node_id,
             "target": {"parent_id": paths[profile_path], "slot": "skills", "position": position}}]


class DraftProposalSources:
    """``AuthoringSources`` for typed Team drafts over one managed OC graph."""

    def __init__(self, graph, releases):
        self.graph, self.releases = graph, releases
        self._proposals: dict[str, GraphProposal] = {}
        self._lock = RLock()
        self.identity_digest = "sha256:" + hashlib.sha256(
            canonical_json([list(pair) for pair in graph.manifest.node_ids])).hexdigest()

    def current(self) -> AuthoringFence:
        return AuthoringFence(self.graph.policy.current(), self.graph.build, self.identity_digest, "1")

    @contextmanager
    def hold(self, expected: AuthoringFence) -> Iterator[None]:
        with self._lock:
            if self.current() != expected:
                raise GraphError("approval_stale", "Authoring identity changed")
            yield

    def propose(self, draft: Mapping[str, Any]) -> str:
        spec = parse_graph_draft(str(draft.get("body") or ""))
        if spec is None:
            raise ValueError("draft is not an oc.team-graph-draft/1 document")
        from .graph_policy import later, utc_now
        head = self.graph.owner.read(self.graph.graph_id)
        commands = draft_commands(draft, spec, head.definition)
        subject = digest(draft_subject(draft))
        proposal_id = "oc.proposal." + subject[7:39]
        release_status = self.releases.status(self.graph.graph_id, self.graph.settings.target_id)
        desired = list(release_status["desired_releases"])
        expected_desired_epoch = "0" if not desired else str(desired[0]["release_epoch"])
        proposal = GraphProposal(
            proposal_id=proposal_id, draft_digest=subject,
            envelope={"schema": "contexture.transaction/v1", "graph_id": self.graph.graph_id,
                      "base_revision": head.revision, "idempotency_key": "oc.draft." + subject[7:39],
                      "reason": f"Team draft {draft['draft_id']}: {draft.get('title') or spec['op']}",
                      "correlation_id": str(draft["draft_id"]), "commands": commands},
            source_digest=self.graph.build, identity_digest=self.identity_digest, business_version="1",
            target_id=self.graph.settings.target_id,
            expected_desired_epoch=expected_desired_epoch,
            release_key="oc.draft-release." + subject[7:39],
            expires_at=later(utc_now(), 900), evaluation={"op": spec["op"], "profile": spec["profile"]})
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

    def __init__(self, graph, releases):
        self.graph = graph
        super().__init__(owner=graph.owner, provider=graph.provider, releases=releases,
                         sources=DraftProposalSources(graph, releases))

    def propose(self, draft: Mapping[str, Any]) -> str:
        return self.sources.propose(draft)  # type: ignore[attr-defined]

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


__all__ = ["DRAFT_SCHEMA", "DraftProposalSources", "ManagedTeamDrafts", "draft_commands",
           "parse_graph_draft"]
