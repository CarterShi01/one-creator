"""Pure deterministic cross-node rules for one Project Intent graph."""

from __future__ import annotations

from collections import deque
import hashlib
import json

from .entities import IntentNode, parse_ref


PROTOCOL = "oc.project-intent/v1"
KINDS = ("intent", "constraint", "assumption", "decision", "evidence")
STATES = ("proposed", "accepted", "rejected", "superseded", "archived")

RELATION_TARGETS = {
    "refined_by": {"intent"}, "constrained_by": {"constraint"}, "supported_by": {"evidence"},
    "conflicts_with": None, "supersedes": "same-kind",
}


def graph_errors(project: str, nodes: list[IntentNode]) -> list[str]:
    """Return all deterministic graph violations without mutating or repairing."""

    expected = f"project://{project.removeprefix('project://')}"
    by_ref = {node.ref: node for node in nodes}
    errors: set[str] = set()
    if len(by_ref) != len(nodes):
        # The Object DB has a uniqueness constraint, but retain the legacy
        # diagnostic for callers supplying an in-memory graph fixture.
        for ref in sorted(node.ref for node in nodes):
            if sum(other.ref == ref for other in nodes) > 1:
                errors.add(f"duplicate ref: {ref}")
    for node in nodes:
        if node.project_ref != expected:
            errors.add(f"{node.ref} belongs to {node.project_ref}, not {expected}")
        for relation, allowed in RELATION_TARGETS.items():
            for target_ref in getattr(node, relation):
                target = by_ref.get(target_ref)
                if target is None:
                    errors.add(f"{node.ref} {relation} dangling target: {target_ref}")
                elif allowed == "same-kind" and target.kind != node.kind:
                    errors.add(f"{node.ref} supersedes target must have same kind: {target_ref}")
                elif isinstance(allowed, set) and target.kind not in allowed:
                    errors.add(f"{node.ref} {relation} target must be {sorted(allowed)}: {target_ref}")
    for relation in ("refined_by", "supersedes"):
        errors.update(_cycle_errors(by_ref, relation))
    return sorted(errors)


def graph_view(project: str, nodes: list[IntentNode]) -> dict:
    """Stable graph projection for a Project Intent Resource/Tool."""

    ordered = sorted(nodes, key=lambda node: (node.ordinal, node.ref))
    edges = []
    backlinks: dict[str, list[dict[str, str]]] = {node.ref: [] for node in ordered}
    refined_targets: set[str] = set()
    for node in ordered:
        for relation in RELATION_TARGETS:
            for target in sorted(getattr(node, relation)):
                edges.append({"source": node.ref, "relation": relation, "target": target})
                if target in backlinks:
                    backlinks[target].append({"source": node.ref, "relation": relation})
                if relation == "refined_by":
                    refined_targets.add(target)
    roots = [node.ref for node in ordered if node.kind == "intent" and node.state == "accepted"
             and node.ref not in refined_targets]
    rows = [node.model_dump(mode="json") for node in ordered]
    return {"protocol": PROTOCOL,
            "project_ref": f"project://{project.removeprefix('project://')}",
            "fingerprint": graph_fingerprint(rows), "nodes": rows, "edges": edges,
            "backlinks": {ref: sorted(items, key=lambda item: (item["relation"], item["source"]))
                          for ref, items in sorted(backlinks.items())},
            "root_intents": sorted(roots), "errors": graph_errors(project, ordered)}


def query_graph(project: str, nodes: list[IntentNode], *, start_refs: list[str] | None = None,
                kinds: list[str] | None = None, states: list[str] | None = None, depth: int = 1) -> dict:
    """Return a deterministic, bounded undirected neighborhood projection."""
    if isinstance(depth, bool) or not isinstance(depth, int) or not 0 <= depth <= 8:
        raise ValueError("depth must be an integer between 0 and 8")
    view = graph_view(project, nodes)
    by_ref = {node["ref"]: node for node in view["nodes"]}
    wanted_kinds = set(kinds or KINDS)
    wanted_states = set(states or STATES)
    if wanted_kinds - set(KINDS):
        raise ValueError(f"unknown kinds: {sorted(wanted_kinds - set(KINDS))}")
    if wanted_states - set(STATES):
        raise ValueError(f"unknown states: {sorted(wanted_states - set(STATES))}")
    if start_refs:
        unknown = set(start_refs) - set(by_ref)
        if unknown:
            raise KeyError(f"unknown start refs: {sorted(unknown)}")
        neighbors = {ref: set() for ref in by_ref}
        for edge in view["edges"]:
            if edge["target"] in neighbors:
                neighbors[edge["source"]].add(edge["target"])
                neighbors[edge["target"]].add(edge["source"])
        distance = {ref: 0 for ref in start_refs}
        queue = deque(start_refs)
        while queue:
            ref = queue.popleft()
            if distance[ref] == depth:
                continue
            for target in sorted(neighbors[ref]):
                if target not in distance:
                    distance[target] = distance[ref] + 1
                    queue.append(target)
        included = set(distance)
    else:
        included, distance = set(by_ref), {}
    selected = [node for ref, node in sorted(by_ref.items()) if ref in included and node["kind"] in wanted_kinds and node["state"] in wanted_states]
    selected_refs = {node["ref"] for node in selected}
    return {"project_ref": view["project_ref"], "fingerprint": view["fingerprint"], "nodes": selected,
            "edges": [edge for edge in view["edges"] if edge["source"] in selected_refs and edge["target"] in selected_refs],
            "distance": {ref: distance[ref] for ref in sorted(selected_refs) if ref in distance}, "errors": view["errors"]}


def ask_context(project: str, nodes: list[IntentNode]) -> dict:
    """Deterministic normative material for an Ask; never a recommendation."""
    view = graph_view(project, nodes)
    return {"protocol": PROTOCOL, "project_ref": view["project_ref"], "fingerprint": view["fingerprint"], "normative_nodes": [node for node in view["nodes"] if node["state"] == "accepted"],
            "unresolved_or_refuted_assumptions": [node for node in view["nodes"] if node["kind"] == "assumption"
                                                   and node["state"] in ("proposed", "accepted")
                                                   and node["truth"] in ("unknown", "refuted")],
            "conflicts": [edge for edge in view["edges"] if edge["relation"] == "conflicts_with"],
            "root_intents": view["root_intents"], "graph_errors": view["errors"], "absence_is_approval": False}


def dream_packet(project: str, nodes: list[IntentNode]) -> dict:
    """Produce findings only; a caller must explicitly create/patch to act."""
    view = graph_view(project, nodes)
    by_ref = {node["ref"]: node for node in view["nodes"]}
    linked = {edge["source"] for edge in view["edges"]} | {edge["target"] for edge in view["edges"]}
    findings = []
    for node in view["nodes"]:
        ref = node["ref"]
        if ref not in linked and ref not in view["root_intents"]:
            findings.append({"type": "orphan", "refs": [ref]})
        if node["kind"] == "assumption" and node["state"] in ("proposed", "accepted") and node["truth"] in ("unknown", "refuted"):
            findings.append({"type": f"assumption-{node['truth']}", "refs": [ref]})
        if node["kind"] in ("intent", "decision", "assumption") and node["state"] == "accepted" and not node["supported_by"]:
            findings.append({"type": "evidence-gap", "refs": [ref]})
        for relation in ("refined_by", "constrained_by", "supported_by"):
            stale = [target for target in node[relation]
                     if (by_ref.get(target) or {}).get("state") in ("rejected", "archived")]
            if stale:
                findings.append({"type": f"stale-{relation}", "refs": [ref, *sorted(stale)]})
    findings.extend({"type": "explicit-conflict", "refs": [edge["source"], edge["target"]]} for edge in view["edges"] if edge["relation"] == "conflicts_with")
    findings.extend({"type": "graph-error", "message": error, "refs": []} for error in view["errors"])
    return {"protocol": "oc.project-intent.dream/v1", "mode": "propose-only", "project_ref": view["project_ref"],
            "input_fingerprint": view["fingerprint"],
            "graph": {"nodes": view["nodes"], "edges": view["edges"], "root_intents": view["root_intents"]},
            "findings": sorted(findings, key=lambda item: (item["type"], item.get("refs", []), item.get("message", ""))),
            "proposal_schema": {"allowed_actions": ["create", "patch", "link", "accept", "reject", "archive", "supersede", "no-change"],
                                "required": ["action", "reason", "source_refs", "confidence"],
                                "confidence": ["low", "medium", "high"], "canonical_write": False},
            "proposals": []}


def graph_fingerprint(rows: list[dict]) -> str:
    """Return the established byte-stable graph input fingerprint."""

    canonical = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _cycle_errors(nodes: dict[str, IntentNode], relation: str) -> set[str]:
    errors: set[str] = set()
    visiting: set[str] = set()
    seen: set[str] = set()

    def walk(ref: str, path: list[str]) -> None:
        if ref in seen:
            return
        if ref in visiting:
            errors.add(f"{relation} cycle: {' -> '.join(path[path.index(ref):] + [ref])}")
            return
        visiting.add(ref)
        for target in sorted(getattr(nodes[ref], relation)):
            if target in nodes:
                walk(target, path + [ref])
        visiting.remove(ref)
        seen.add(ref)

    for ref in sorted(nodes):
        walk(ref, [])
    return errors


__all__ = ["KINDS", "PROTOCOL", "RELATION_TARGETS", "STATES", "ask_context", "dream_packet", "graph_errors", "graph_fingerprint", "graph_view", "query_graph"]
