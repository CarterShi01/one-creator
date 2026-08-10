"""Project Intent operation interface (ADR 0109).

Domain rules live here; runtime concerns are injected ports.  In particular,
there is deliberately no default store, identifier allocator, ordinal allocator,
or clock.  A future shared Markdown/Backlog/DB layer can satisfy these ports
without changing the graph protocol or Brain MCP API.
"""
from __future__ import annotations

import re
import uuid

from domain import (CitizenError, HumanConfirmation, InvariantError, Manager,
                    ValidatorSpec, cas, compile, read, transition, write)
from .model import (KIND_PREFIX, KINDS, NODE_REF_PATTERN, ProjectIntent, RELATIONS,
                    STORE, ask_context, dream_packet, graph_errors, graph_view,
                    make_ref, parse_ref, project_slug, query_graph)


_VALIDATORS = (ValidatorSpec(
    "project-intent",
    ("project-intent/project-intent-ops/validate_project_intent.py", "--protocol-only"),
),)
_WRITES = ("$OC_PROJECT_INTENT_STORE",)
_SEMANTIC_FIELDS = frozenset({"title", "body", "truth", "refinement_mode"})
_RELATION_FIELDS = tuple(RELATIONS)

_PORTS = {
    "clock": None,              # () -> ISO8601
    "id_allocator": None,       # (project_ref, kind, created_by_ref, request_id) -> I-XXXXXXXXXXXX
    "ordinal_allocator": None,  # (project_ref, kind) -> integer
    "project_refs": None,       # () -> iterable[project://slug]
}


class ProjectIntentRuntimeError(RuntimeError):
    """A required runtime adapter/allocator is absent or violated its contract."""


def configure_ports(*, store=None, **ports):
    """Bind runtime ports. Unknown names fail immediately; ``store`` is optional.

    Passing no store is the production shape in this phase.  The API is still
    registered, while every storage-backed call fails loudly through InjectedStore.
    """
    unknown = sorted(set(ports) - set(_PORTS))
    if unknown:
        raise KeyError("unknown project-intent ports: %s" % unknown)
    _PORTS.update(ports)
    if store is not None:
        STORE.bind(store)


def _port(name):
    value = _PORTS.get(name)
    if value is None:
        raise ProjectIntentRuntimeError("project-intent %s port is not configured" % name)
    return value


def _now():
    value = str(_port("clock")())
    if not value:
        raise ProjectIntentRuntimeError("project-intent clock returned an empty timestamp")
    return value


def _known_project(project_ref):
    known = set(_port("project_refs")())
    if project_ref not in known:
        raise InvariantError("unknown project_ref: %s" % project_ref)


def _allocated_node_id(project_ref, kind, created_by_ref, request_id):
    value = str(_port("id_allocator")(project_ref, kind, created_by_ref, request_id))
    expected = r"^%s-[A-F0-9]{12}$" % KIND_PREFIX[kind]
    if not re.fullmatch(expected, value):
        raise ProjectIntentRuntimeError(
            "project-intent id_allocator returned invalid id: %r" % value)
    return value


def _revision_bump(row):
    return {"revision": int(row.get("revision") or 0) + 1, "updated_at": _now()}


def _row(node_ref):
    return ProjectIntent.get(node_ref).to_dict(with_key=True)


def _project_rows_with(replacement):
    project, _node = parse_ref(replacement["ref"])
    rows = ProjectIntent.rows()
    out, replaced = [], False
    for row in rows:
        if row.get("ref") == replacement["ref"]:
            out.append(dict(replacement))
            replaced = True
        else:
            out.append(dict(row))
    if not replaced:
        out.append(dict(replacement))
    return project, out


def _reject_new_graph_errors(candidate):
    project, rows = _project_rows_with(candidate)
    before = set(graph_errors(project, ProjectIntent.rows()))
    after = set(graph_errors(project, rows))
    introduced = sorted(after - before)
    if introduced:
        raise InvariantError("; ".join(introduced))


class ProjectIntentManager(
        Manager, owns=[ProjectIntent], profile="project-intent-manager",
        domain="project-intent",
        manifest={
            "title": "Project Intent",
            "summary": "Project 内部可演进的规范意图图；Goal 是业务上游，WorkItem 是执行下游。",
            "truth_kind": "adapter-external",
            "truth_paths": ["$OC_PROJECT_INTENT_STORE"],
            "public_read_boundary": "project-intent/model.py",
            "providers": ["brain-mcp/domains/project_intent/project_intent_resources.py"],
            "api_bindings": ["brain-mcp/app/project_intent_api.py"],
            "mutation_api_binding": "brain-mcp/app/project_intent_api.py",
            "hand": "hermes",
            "skills": ["project-intent-governance"],
            "commands": [],
            "ops": {
                "validate": [
                    "python3 project-intent/project-intent-ops/validate_project_intent.py --protocol-only"
                ],
            },
            "disclosure_l2": [
                "project-intent://{project}",
                "project-intent://{project}/{node}",
            ],
            "extra_l3_tools": [
                "project_intent_get", "project_intent_query", "project_intent_validate",
                "project_intent_ask_context", "project_intent_dream",
            ],
            "extra_mutations": [{
                "name": "project_intent_link",
                "kind": "typed-link-update",
                "writes": ["$OC_PROJECT_INTENT_STORE"],
                "forbidden_fields": [
                    "schema_version", "protocol", "node_id", "project_ref", "kind", "state",
                    "created_by_ref", "created_at", "updated_at", "revision",
                ],
                "approval": "explicit-human-confirmation",
                "tool": "project_intent_link",
                "api_binding": "brain-mcp/app/project_intent_api.py",
                "implemented_by": "brain-mcp/app/project_intent_api.py",
                "command_exposure": "l3",
                "validate_after": [
                    "python3 project-intent/project-intent-ops/validate_project_intent.py --protocol-only"
                ],
                "status": "implemented",
            }],
            "manager_note": "Hermes 夜间 Dream 只生成 proposal；任何 canonical 写仍逐条经过 Brain MCP。",
        }):
    """Govern a Project's intent graph and compile bounded Ask/Dream context."""

    # ── stable resources ────────────────────────────────────────────────
    @read(address="project-intent://{project}", visibility="founder",
          name="project-intent-graph", title="Project Intent graph")
    def project_intent_graph(self, project):
        """The canonical graph view for one Project, including typed edges and errors."""
        return graph_view(project)

    @read(address="project-intent://{project}/{node}", visibility="founder",
          name="project-intent-node", title="Project Intent node")
    def project_intent_node(self, project, node):
        """One Project Intent node addressed by its stable node id."""
        return ProjectIntent.get(make_ref(project, node)).to_dict(with_key=True)

    # ── query tools ─────────────────────────────────────────────────────
    @read()
    def project_intent_get(self, node_ref):
        """Read one Project Intent node by full ``project-intent://`` ref."""
        parse_ref(node_ref)
        return ProjectIntent.get(node_ref).to_dict(with_key=True)

    @read()
    def project_intent_query(self, project, start_refs=None, kinds=None, states=None, depth=1):
        """Return a deterministic bounded subgraph; depth is limited to 0..8."""
        return query_graph(project, start_refs=start_refs, kinds=kinds,
                           states=states, depth=depth)

    @read()
    def project_intent_validate(self, project):
        """Validate one Project graph without mutating or repairing it."""
        errors = graph_errors(project)
        return {"ok": not errors, "project_ref": "project://%s" % project_slug(project),
                "errors": errors}

    @read()
    def project_intent_ask_context(self, project):
        """Compile the normative Project-local context consumed first by ``/ask``."""
        return ask_context(project)

    @compile()
    def project_intent_dream(self, project):
        """Build a propose-only DreamPacket; this operation never writes the graph."""
        return dream_packet(project)

    # ── create / edit ───────────────────────────────────────────────────
    @write(target=ProjectIntent,
           fields=("project_ref", "kind", "title", "body", "truth",
                   "refinement_mode", "ordinal"),
           mode="create", idempotency="request_id", key_source="derived",
           injected=("created_by_ref",),
           idempotent_on=("project_ref", "kind", "title", "body", "truth",
                          "refinement_mode", "created_by_ref"),
           approval=HumanConfirmation, revalidate=_VALIDATORS, writes=_WRITES)
    def project_intent_create(self, project_ref=None, kind=None, title=None, body=None,
                              truth=None, refinement_mode=None, ordinal=None,
                              request_id=None, created_by_ref="principal://founder"):
        """Create a proposed node. Identity and ordering come from injected allocators."""
        if kind not in KINDS:
            raise InvariantError("kind must be one of %s" % (KINDS,))
        _known_project(project_ref)
        if kind == "assumption":
            truth = truth or "unknown"
        elif truth is not None:
            raise InvariantError("truth is only valid on assumption")
        if kind == "intent":
            refinement_mode = refinement_mode or "all"
        elif refinement_mode is not None:
            raise InvariantError("refinement_mode is only valid on intent")
        if ordinal is None:
            ordinal = _port("ordinal_allocator")(project_ref, kind)
        node_id = _allocated_node_id(project_ref, kind, created_by_ref, request_id)
        ref = make_ref(project_ref, node_id)
        now = _now()
        changes = {
            "project_ref": project_ref, "kind": kind, "title": title, "body": body,
            "truth": truth, "refinement_mode": refinement_mode, "ordinal": ordinal,
        }
        server = {
            "schema_version": 1, "protocol": "oc.project-intent/v1", "node_id": node_id,
            "created_by_ref": created_by_ref, "created_at": now, "updated_at": now,
            "revision": 1,
        }
        return ProjectIntent.create(ref, changes, server=server)

    @write(target=ProjectIntent,
           fields=("title", "body", "truth", "refinement_mode", "ordinal"),
           precondition=cas(), approval=HumanConfirmation,
           revalidate=_VALIDATORS, writes=_WRITES)
    def project_intent_patch(self, node_ref=None, title=None, body=None, truth=None,
                             refinement_mode=None, ordinal=None, expected_revision=None):
        """CAS patch. Accepted nodes may only change display ``ordinal``."""
        old = _row(node_ref)
        semantic = {name for name, value in {
            "title": title, "body": body, "truth": truth,
            "refinement_mode": refinement_mode,
        }.items() if value is not None}
        if old.get("state") != "proposed" and semantic:
            raise InvariantError("accepted/terminal node semantics evolve through supersedes")
        if old.get("kind") != "assumption" and truth is not None:
            raise InvariantError("truth is only valid on assumption")
        if old.get("kind") != "intent" and refinement_mode is not None:
            raise InvariantError("refinement_mode is only valid on intent")
        changes = {"title": title, "body": body, "truth": truth,
                   "refinement_mode": refinement_mode, "ordinal": ordinal}
        return ProjectIntent.upsert(node_ref, changes, expected=expected_revision,
                                    server=_revision_bump(old))

    @write(target=ProjectIntent, fields=_RELATION_FIELDS, precondition=cas(),
           approval=HumanConfirmation, revalidate=_VALIDATORS, writes=_WRITES,
           exposure="internal")
    def project_intent_set_links(self, node_ref=None, refined_by=None,
                                 constrained_by=None, supported_by=None,
                                 conflicts_with=None, supersedes=None,
                                 expected_revision=None):
        """Internal typed write used only by the Brain MCP ``project_intent_link`` façade."""
        old = _row(node_ref)
        changes = {"refined_by": refined_by, "constrained_by": constrained_by,
                   "supported_by": supported_by, "conflicts_with": conflicts_with,
                   "supersedes": supersedes}
        candidate = dict(old)
        candidate.update({key: list(value) for key, value in changes.items()
                          if value is not None})
        _reject_new_graph_errors(candidate)
        return ProjectIntent.upsert(node_ref, changes, expected=expected_revision,
                                    server=_revision_bump(old))

    # ── lifecycle ───────────────────────────────────────────────────────
    @transition(target=ProjectIntent, state_field="state", to="accepted",
                from_=("proposed",), precondition=cas(),
                approval=HumanConfirmation, revalidate=_VALIDATORS, writes=_WRITES)
    def project_intent_accept(self, node_ref=None, expected_revision=None):
        """Accept a structurally valid proposed node into the Project's normative graph."""
        old = _row(node_ref)
        related = [error for error in graph_errors(parse_ref(node_ref)[0]) if node_ref in error]
        if related:
            raise InvariantError("; ".join(related))
        return ProjectIntent.transition(node_ref, expected_revision, bump=_revision_bump(old))

    @transition(target=ProjectIntent, state_field="state", to="rejected",
                from_=("proposed",), precondition=cas(),
                approval=HumanConfirmation, revalidate=_VALIDATORS, writes=_WRITES)
    def project_intent_reject(self, node_ref=None, expected_revision=None):
        """Reject a proposal while retaining its audit history."""
        old = _row(node_ref)
        return ProjectIntent.transition(node_ref, expected_revision, bump=_revision_bump(old))

    @transition(target=ProjectIntent, state_field="state", to="archived",
                from_=("proposed", "accepted", "rejected", "superseded"),
                precondition=cas(), approval=HumanConfirmation,
                revalidate=_VALIDATORS, writes=_WRITES)
    def project_intent_archive(self, node_ref=None, expected_revision=None):
        """Archive without hard deletion; refs remain resolvable for history."""
        old = _row(node_ref)
        return ProjectIntent.transition(node_ref, expected_revision, bump=_revision_bump(old))

    @transition(target=ProjectIntent, state_field="state", to="superseded",
                from_=("accepted",), precondition=cas(),
                approval=HumanConfirmation, revalidate=_VALIDATORS, writes=_WRITES)
    def project_intent_supersede(self, node_ref=None, replacement_ref=None,
                                 expected_revision=None):
        """Retire an accepted node after an accepted same-kind replacement points to it."""
        old = _row(node_ref)
        replacement = _row(replacement_ref)
        if parse_ref(node_ref)[0] != parse_ref(replacement_ref)[0]:
            raise InvariantError("replacement must be in the same project")
        if replacement.get("kind") != old.get("kind"):
            raise InvariantError("replacement must have the same kind")
        if replacement.get("state") != "accepted":
            raise InvariantError("replacement must be accepted first")
        if node_ref not in (replacement.get("supersedes") or []):
            raise InvariantError("replacement.supersedes must point to the old node")
        return ProjectIntent.transition(node_ref, expected_revision, bump=_revision_bump(old))


def default_test_allocators():
    """Return deterministic allocators for tests only; production wiring never calls this."""
    def allocate(project_ref, kind, created_by_ref, request_id):
        seed = "%s\0%s\0%s\0%s" % (project_ref, kind, created_by_ref,
                                      request_id or uuid.uuid4())
        return "%s-%s" % (KIND_PREFIX[kind], uuid.uuid5(uuid.NAMESPACE_URL, seed).hex[:12].upper())
    counters = {}
    def ordinal(project_ref, kind):
        key = (project_ref, kind)
        counters[key] = counters.get(key, 0) + 1
        return counters[key] * 1000
    return allocate, ordinal


__all__ = ["ProjectIntentManager", "ProjectIntentRuntimeError", "configure_ports",
           "default_test_allocators"]
