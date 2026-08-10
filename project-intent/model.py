"""Project Intent data contract and deterministic graph reasoning (ADR 0109).

This module has no storage implementation and no LLM dependency.  The citizen
uses ``InjectedStore``; Brain MCP may bind a future Markdown/Backlog/DB adapter.
All graph views are pure functions over rows, which keeps Ask and Dream honest:
they can derive context and proposals, but cannot silently mutate canonical data.
"""
import hashlib
import json
import re
from collections import deque

from domain import Citizen, InjectedStore, field, invariant, item, server_managed, transition_only


PROTOCOL = "oc.project-intent/v1"
KINDS = ("intent", "constraint", "assumption", "decision", "evidence")
STATES = ("proposed", "accepted", "rejected", "superseded", "archived")
TRUTH_STATES = ("unknown", "supported", "refuted")
REFINEMENT_MODES = ("all", "any")
RELATIONS = ("refined_by", "constrained_by", "supported_by", "conflicts_with", "supersedes")
KIND_PREFIX = {"intent": "I", "constraint": "C", "assumption": "A",
               "decision": "D", "evidence": "E"}
RELATION_TARGET_KINDS = {
    "refined_by": frozenset({"intent"}),
    "constrained_by": frozenset({"constraint"}),
    "supported_by": frozenset({"evidence"}),
    "conflicts_with": frozenset(KINDS),
    "supersedes": None,  # same kind as source
}

_SLUG = r"[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?"
_NODE_ID = r"[ICADE]-[A-F0-9]{12}"
PROJECT_REF_PATTERN = r"^project://%s$" % _SLUG
NODE_REF_PATTERN = r"^project-intent://%s/%s$" % (_SLUG, _NODE_ID)
ACTOR_REF_PATTERN = r"^(?:principal|role|agent)://[A-Za-z0-9][A-Za-z0-9._:/-]{0,126}$"
_REF_RE = re.compile(r"^project-intent://(?P<project>%s)/(?P<node>%s)$" % (_SLUG, _NODE_ID))

STORE = InjectedStore("project-intent", key="ref")


def parse_ref(ref: str) -> tuple[str, str]:
    match = _REF_RE.fullmatch(str(ref or ""))
    if not match:
        raise ValueError("invalid project-intent ref: %r" % ref)
    return match.group("project"), match.group("node")


def project_slug(project: str) -> str:
    text = str(project or "")
    if text.startswith("project://"):
        text = text[len("project://"):]
    if not re.fullmatch(_SLUG, text):
        raise ValueError("invalid project slug/ref: %r" % project)
    return text


def make_ref(project: str, node_id: str) -> str:
    ref = "project-intent://%s/%s" % (project_slug(project), node_id)
    parse_ref(ref)
    return ref


def _links_field():
    return field(factory=list, maxitems=256, uniqueitems=True,
                 item=item(pattern=NODE_REF_PATTERN, annotation=str))


class ProjectIntent(Citizen, store=STORE, key="ref", key_param="node_ref",
                    key_field=field(nonempty=True, pattern=NODE_REF_PATTERN)):
    """One typed node in a Project's internal normative intent graph."""

    schema_version: int = server_managed(1, minimum=1, maximum=1)
    protocol: str = server_managed(PROTOCOL, choices=(PROTOCOL,))
    node_id: str = server_managed(None, pattern=r"^%s$" % _NODE_ID)
    project_ref: str = field(pattern=PROJECT_REF_PATTERN)
    kind: str = field(choices=KINDS)
    title: str = field(nonempty=True, maxlen=160)
    body: str | None = field(maxlen=20000)
    state: str = transition_only("proposed", choices=STATES)
    truth: str | None = field(choices=TRUTH_STATES)
    refinement_mode: str | None = field(choices=REFINEMENT_MODES)
    refined_by: list = _links_field()
    constrained_by: list = _links_field()
    supported_by: list = _links_field()
    conflicts_with: list = _links_field()
    supersedes: list = _links_field()
    ordinal: int = field(1000, minimum=0, maximum=999999)
    created_by_ref: str = server_managed(None, pattern=ACTOR_REF_PATTERN)
    created_at: str = server_managed(None, nonempty=True)
    updated_at: str = server_managed(None, nonempty=True)
    revision: int = server_managed(1, minimum=1)

    @classmethod
    def scheme(cls):
        return "project-intent"

    @invariant()
    def identity_matches_ref(self):
        project, node_id = parse_ref(self.key)
        assert self.project_ref == "project://%s" % project, \
            "project_ref must match ref project"
        assert self.node_id == node_id, "node_id must match ref"
        assert node_id.startswith(KIND_PREFIX[self.kind] + "-"), \
            "node_id prefix must match kind"

    @invariant()
    def kind_specific_fields(self):
        if self.kind == "assumption":
            assert self.truth in TRUTH_STATES, "assumption requires truth"
        else:
            assert self.truth is None, "truth is only valid on assumption"
        if self.kind == "intent":
            assert self.refinement_mode in REFINEMENT_MODES, \
                "intent requires refinement_mode"
        else:
            assert self.refinement_mode is None, \
                "refinement_mode is only valid on intent"

    @invariant()
    def no_self_links(self):
        for relation in RELATIONS:
            assert self.key not in (getattr(self, relation) or []), \
                "%s cannot point to itself" % relation


def _raw_rows(rows=None) -> list[dict]:
    source = ProjectIntent.rows() if rows is None else rows
    return [dict(row) for row in source if isinstance(row, dict)]


def rows_for_project(project: str, rows=None) -> list[dict]:
    slug = project_slug(project)
    prefix = "project-intent://%s/" % slug
    selected = [row for row in _raw_rows(rows) if str(row.get("ref", "")).startswith(prefix)]
    return sorted(selected, key=lambda row: (row.get("ordinal", 1000), row.get("ref", "")))


def graph_fingerprint(rows) -> str:
    canonical = json.dumps(list(rows), ensure_ascii=False, sort_keys=True,
                           separators=(",", ":"))
    return "sha256:%s" % hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _cycle_errors(by_ref: dict[str, dict], relation: str) -> list[str]:
    errors, visiting, visited = [], set(), set()

    def walk(ref, path):
        if ref in visited:
            return
        if ref in visiting:
            start = path.index(ref) if ref in path else 0
            errors.append("%s cycle: %s" % (relation, " -> ".join(path[start:] + [ref])))
            return
        visiting.add(ref)
        row = by_ref.get(ref) or {}
        for target in sorted(row.get(relation) or []):
            if target in by_ref:
                walk(target, path + [ref])
        visiting.discard(ref)
        visited.add(ref)

    for ref in sorted(by_ref):
        walk(ref, [])
    return errors


def graph_errors(project: str, rows=None) -> list[str]:
    selected = rows_for_project(project, rows)
    errors, by_ref = [], {}
    for row in selected:
        ref = row.get("ref")
        if ref in by_ref:
            errors.append("duplicate ref: %s" % ref)
            continue
        by_ref[ref] = row
        try:
            errors.extend(ProjectIntent._from_row(row).check())
        except Exception as error:  # malformed hand-written rows must remain diagnosable
            errors.append("%s cannot be decoded: %s" % (ref, error))

    for ref, row in sorted(by_ref.items()):
        source_kind = row.get("kind")
        for relation in RELATIONS:
            for target in row.get(relation) or []:
                if target == ref:
                    errors.append("%s %s self-link" % (ref, relation))
                    continue
                target_row = by_ref.get(target)
                if target_row is None:
                    errors.append("%s %s dangling target: %s" % (ref, relation, target))
                    continue
                allowed = RELATION_TARGET_KINDS[relation]
                if relation == "supersedes":
                    if target_row.get("kind") != source_kind:
                        errors.append("%s supersedes target must have same kind: %s" %
                                      (ref, target))
                elif target_row.get("kind") not in allowed:
                    errors.append("%s %s target must be %s: %s" %
                                  (ref, relation, sorted(allowed), target))
    errors.extend(_cycle_errors(by_ref, "refined_by"))
    errors.extend(_cycle_errors(by_ref, "supersedes"))
    return sorted(set(errors))


def graph_view(project: str, rows=None) -> dict:
    selected = rows_for_project(project, rows)
    by_ref = {row["ref"]: row for row in selected if row.get("ref")}
    edges, backlinks = [], {ref: [] for ref in by_ref}
    refined_targets = set()
    for source, row in sorted(by_ref.items()):
        for relation in RELATIONS:
            for target in sorted(row.get(relation) or []):
                edge = {"source": source, "relation": relation, "target": target}
                edges.append(edge)
                if target in backlinks:
                    backlinks[target].append({"source": source, "relation": relation})
                if relation == "refined_by":
                    refined_targets.add(target)
    roots = [ref for ref, row in by_ref.items()
             if row.get("kind") == "intent" and row.get("state") == "accepted"
             and ref not in refined_targets]
    return {
        "protocol": PROTOCOL,
        "project_ref": "project://%s" % project_slug(project),
        "fingerprint": graph_fingerprint(selected),
        "nodes": selected,
        "edges": edges,
        "backlinks": {ref: sorted(items, key=lambda item: (item["relation"], item["source"]))
                      for ref, items in sorted(backlinks.items())},
        "root_intents": sorted(roots),
        "errors": graph_errors(project, selected),
    }


def query_graph(project: str, *, start_refs=None, kinds=None, states=None, depth=1,
                rows=None) -> dict:
    if not isinstance(depth, int) or isinstance(depth, bool) or not 0 <= depth <= 8:
        raise ValueError("depth must be an integer between 0 and 8")
    graph = graph_view(project, rows)
    by_ref = {row["ref"]: row for row in graph["nodes"]}
    wanted_kinds = set(kinds or KINDS)
    wanted_states = set(states or STATES)
    if wanted_kinds - set(KINDS):
        raise ValueError("unknown kinds: %s" % sorted(wanted_kinds - set(KINDS)))
    if wanted_states - set(STATES):
        raise ValueError("unknown states: %s" % sorted(wanted_states - set(STATES)))

    starts = list(start_refs or [])
    if starts:
        unknown = sorted(set(starts) - set(by_ref))
        if unknown:
            raise KeyError("unknown start refs: %s" % unknown)
        neighbors = {ref: set() for ref in by_ref}
        for edge in graph["edges"]:
            if edge["source"] in neighbors and edge["target"] in neighbors:
                neighbors[edge["source"]].add(edge["target"])
                neighbors[edge["target"]].add(edge["source"])
        distance = {ref: 0 for ref in starts}
        queue = deque(starts)
        while queue:
            source = queue.popleft()
            if distance[source] >= depth:
                continue
            for target in sorted(neighbors[source]):
                if target not in distance:
                    distance[target] = distance[source] + 1
                    queue.append(target)
        candidate_refs = set(distance)
    else:
        distance = {}
        candidate_refs = set(by_ref)
    nodes = [row for ref, row in sorted(by_ref.items()) if ref in candidate_refs
             and row.get("kind") in wanted_kinds and row.get("state") in wanted_states]
    selected_refs = {row["ref"] for row in nodes}
    return {
        "project_ref": graph["project_ref"],
        "fingerprint": graph["fingerprint"],
        "nodes": nodes,
        "edges": [edge for edge in graph["edges"]
                  if edge["source"] in selected_refs and edge["target"] in selected_refs],
        "distance": {ref: distance[ref] for ref in sorted(selected_refs) if ref in distance},
        "errors": graph["errors"],
    }


def ask_context(project: str, rows=None) -> dict:
    graph = graph_view(project, rows)
    accepted = [row for row in graph["nodes"] if row.get("state") == "accepted"]
    assumptions = [row for row in graph["nodes"] if row.get("kind") == "assumption"
                   and (row.get("state") in ("proposed", "accepted"))
                   and row.get("truth") in ("unknown", "refuted")]
    conflicts = [edge for edge in graph["edges"] if edge["relation"] == "conflicts_with"]
    return {
        "protocol": PROTOCOL,
        "project_ref": graph["project_ref"],
        "fingerprint": graph["fingerprint"],
        "normative_nodes": accepted,
        "unresolved_or_refuted_assumptions": assumptions,
        "conflicts": conflicts,
        "root_intents": graph["root_intents"],
        "graph_errors": graph["errors"],
        "absence_is_approval": False,
    }


def dream_packet(project: str, rows=None) -> dict:
    graph = graph_view(project, rows)
    by_ref = {row["ref"]: row for row in graph["nodes"]}
    linked = {edge["source"] for edge in graph["edges"]} | \
             {edge["target"] for edge in graph["edges"]}
    findings = []
    for row in graph["nodes"]:
        ref, kind, state = row["ref"], row.get("kind"), row.get("state")
        if ref not in linked and ref not in graph["root_intents"]:
            findings.append({"type": "orphan", "refs": [ref]})
        if kind == "assumption" and state in ("proposed", "accepted") \
                and row.get("truth") in ("unknown", "refuted"):
            findings.append({"type": "assumption-%s" % row.get("truth"), "refs": [ref]})
        if kind in ("intent", "decision", "assumption") and state == "accepted" \
                and not row.get("supported_by"):
            findings.append({"type": "evidence-gap", "refs": [ref]})
        for relation in ("refined_by", "constrained_by", "supported_by"):
            stale = [target for target in row.get(relation) or []
                     if (by_ref.get(target) or {}).get("state") in ("rejected", "archived")]
            if stale:
                findings.append({"type": "stale-%s" % relation,
                                 "refs": [ref, *sorted(stale)]})
    for edge in graph["edges"]:
        if edge["relation"] == "conflicts_with":
            findings.append({"type": "explicit-conflict",
                             "refs": [edge["source"], edge["target"]]})
    findings.extend({"type": "graph-error", "message": error, "refs": []}
                    for error in graph["errors"])
    findings.sort(key=lambda item: (item["type"], item.get("refs", []), item.get("message", "")))
    return {
        "protocol": "oc.project-intent.dream/v1",
        "mode": "propose-only",
        "project_ref": graph["project_ref"],
        "input_fingerprint": graph["fingerprint"],
        # Immutable semantic input for Hermes.  Findings alone contain refs but
        # not the meaning under review; this snapshot is a view, never a truth.
        "graph": {
            "nodes": graph["nodes"],
            "edges": graph["edges"],
            "root_intents": graph["root_intents"],
        },
        "findings": findings,
        "proposal_schema": {
            "allowed_actions": ["create", "patch", "link", "accept", "reject",
                                "archive", "supersede", "no-change"],
            "required": ["action", "reason", "source_refs", "confidence"],
            "confidence": ["low", "medium", "high"],
            "canonical_write": False,
        },
        "proposals": [],
    }


__all__ = [
    "ACTOR_REF_PATTERN", "KIND_PREFIX", "KINDS", "NODE_REF_PATTERN", "PROTOCOL",
    "PROJECT_REF_PATTERN", "ProjectIntent", "REFINEMENT_MODES", "RELATIONS",
    "RELATION_TARGET_KINDS", "STATES", "STORE", "TRUTH_STATES", "ask_context",
    "dream_packet", "graph_errors", "graph_fingerprint", "graph_view", "make_ref",
    "parse_ref", "project_slug", "query_graph", "rows_for_project",
]
