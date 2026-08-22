"""Stable Project Intent graph projections, independent of retired code."""

from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
for candidate in (ROOT / "brain-mcp" / "kernel", ROOT):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from oc_app.domains.project_intent.models import IntentNode  # noqa: E402
from oc_app.domains.project_intent.models.graph import (  # noqa: E402
    ask_context, dream_packet, graph_errors, graph_view, query_graph,
)


def _row(node_id: str, kind: str, title: str, **changes) -> dict:
    row = {
        "ref": f"project-intent://demo/{node_id}", "schema_version": 1,
        "protocol": "oc.project-intent/v1", "node_id": node_id,
        "project_ref": "project://demo", "kind": kind, "title": title,
        "body": None, "state": "proposed", "truth": None,
        "refinement_mode": None, "refined_by": [], "constrained_by": [],
        "supported_by": [], "conflicts_with": [], "supersedes": [],
        "ordinal": 1000, "created_by_ref": "principal://founder",
        "created_at": "2026-08-22T00:00:00Z", "updated_at": "2026-08-22T00:00:00Z",
        "revision": 1,
    }
    if kind == "intent":
        row["refinement_mode"] = "all"
    if kind == "assumption":
        row["truth"] = "unknown"
    row.update(changes)
    return row


def main() -> int:
    root = _row("I-000000000001", "intent", "Root", state="accepted", ordinal=10)
    child = _row("I-000000000002", "intent", "Child", ordinal=20)
    evidence = _row("E-000000000003", "evidence", "Rejected evidence", state="rejected", ordinal=30)
    assumption = _row("A-000000000004", "assumption", "Assume", ordinal=40)
    root["refined_by"] = [child["ref"]]
    root["supported_by"] = [evidence["ref"]]
    child["conflicts_with"] = [assumption["ref"]]
    rows = [assumption, evidence, child, root]
    nodes = [IntentNode.model_validate(row) for row in rows]

    errors = graph_errors("demo", nodes)
    view = graph_view("demo", nodes)
    query = query_graph("demo", nodes, start_refs=[root["ref"]], depth=2)
    ask = ask_context("demo", nodes)
    dream = dream_packet("demo", nodes)
    assert errors == [], errors
    assert view["project_ref"] == "project://demo" and len(view["nodes"]) == 4, view
    assert root["ref"] in [node["ref"] for node in query["nodes"]], query
    assert assumption["ref"] in str(ask) and root["ref"] in str(dream), (ask, dream)
    print("oc_app Project Intent: graph/get/query/ask/dream projections pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
