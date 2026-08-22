#!/usr/bin/env python3
"""Vendor-free WorkItem Store + Hermes root-graph projection regression."""

import os
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
BRAIN = os.path.dirname(HERE)
sys.path.insert(0, BRAIN)
sys.path.insert(0, os.path.dirname(BRAIN))
import _paths  # noqa: F401,E402
import egress  # noqa: E402
import workitems as source  # noqa: E402


def manifest(workitem_id="wi_projection", status="active", binding="bound"):
    from oc_app.domains.workitem.models import default_workitem_context
    unit = "%s-work" % workitem_id
    board_ref = "kanban://one-creator/%s" % unit
    return {
        "schema_version": 1,
        "id": workitem_id,
        "project_ref": "project://one-creator",
        "title": "Project WorkItems into Cockpit",
        "objective": "Compile business context and native execution without a second Task runtime.",
        "goal_refs": ["goal://context-os"],
        "success_criteria": ["Counts come from the root dependency closure"],
        "constraints": ["Do not expose Card bodies"],
        "labels": {
            "kind": "migration", "intent": "simplify", "source": "founder",
            "impact": "high", "urgency": "soon", "risk": "medium",
            "horizon": "this-cycle", "tags": ["workitem"],
        },
        "context": default_workitem_context("work://one-creator/%s" % unit),
        "execution_policy": {
            "coordinator_role_ref": "agent://cto",
            "required_role_refs": ["agent://dev"],
            "allowed_role_refs": ["agent://cto", "agent://dev"],
            "preferred_hand_refs": ["hand://codex-windows-dev"],
            "allowed_hand_refs": ["hand://codex-windows-dev"],
            "workflow_ref": "workflow://migration",
        },
        "runtime": {
            "board_ref": board_ref,
            "root_card_ref": (board_ref + "/41" if binding == "bound" else None),
            "binding_state": binding,
            "last_error": ("private filesystem detail" if binding == "failed" else None),
        },
        "artifact_index_ref": "work://one-creator/%s/artifact-index.yaml" % unit,
        "status": status,
        "created_by_ref": "principal://founder",
        "created_at": "2026-07-31T01:00:00+00:00",
        "updated_at": "2026-07-31T02:00:00+00:00",
        "revision": 2,
        "secret": "SHOULD-NOT-LEAK",
    }


class FakeStore:
    def list(self):
        return {"items": [manifest()], "errors": []}


def graph(root_id, board=None, limit=None):
    assert root_id == "41" and limit == 5000
    assert board in {"one-creator/wi_projection-work", "one-creator/wi_accepted-work"}
    return {
        "board": board,
        "root_id": root_id,
        "cards": [
            {"id": "41", "title": "root", "assignee": "cto", "status": "triage", "depth": 0},
            {"id": "40", "title": "build", "assignee": "dev", "status": "running", "depth": 1},
            {"id": "39", "title": "review", "assignee": "qa", "status": "review", "depth": 2},
            {"id": "38", "title": "done", "assignee": "dev", "status": "done", "depth": 2},
        ],
        "links": [],
        "truncated": False,
        "body": "SHOULD-NOT-LEAK",
    }


def main():
    raw = source.read(store=FakeStore(), graph_reader=graph)
    assert len(raw) == 1
    aggregate = raw[0]["_execution"]
    assert aggregate["state"] == "blocked"
    assert aggregate["summary"] == {
        "total": 4, "done": 1, "running": 1, "blocked": 1, "ready": 1,
        "complete": True,
    }
    assert aggregate["current_role_refs"] == ["agent://dev", "agent://qa"]
    assert aggregate["current_hand_refs"] is None
    assert aggregate["exceptions"][0]["kind"] == "blocked-cards"

    partial_hands = graph("41", board="one-creator/wi_projection-work", limit=5000)
    partial_hands["cards"][1]["hand_ref"] = "hand://codex-windows-dev"
    partial = source.read(store=FakeStore(), graph_reader=lambda *_args, **_kwargs: partial_hands)[0]
    assert partial["_execution"]["current_hand_refs"] is None

    projected = egress.workitems(raw)
    assert len(projected) == 1
    item = projected[0]
    assert item["business_status"] == "active" and item["execution_state"] == "blocked"
    assert item["execution_summary"]["blocked"] == 1
    assert item["work_unit_ref"] == "work://one-creator/wi_projection-work"
    assert item["root_card_ref"] == "kanban://one-creator/wi_projection-work/41"
    assert item["execution_surface_ref"] == "cockpit://workitems/board"
    assert "SHOULD-NOT-LEAK" not in str(projected)
    assert "body" not in str(projected).lower()

    pending = manifest("wi_pending", binding="pending")
    pending_raw = source.read(
        store=type("PendingStore", (), {"list": lambda self: {"items": [pending], "errors": []}})(),
        graph_reader=lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("must not read graph")),
    )[0]
    assert pending_raw["_execution"]["state"] == "pending"
    assert pending_raw["_execution"]["summary"]["total"] is None

    unavailable = source.read(
        store=FakeStore(),
        graph_reader=lambda *_args, **_kwargs: {"error": "private database path"},
    )[0]
    assert unavailable["_execution"]["state"] == "unknown"
    assert unavailable["_execution"]["exceptions"][0]["kind"] == "graph-unavailable"
    assert "private database path" not in str(egress.workitem_item(unavailable))

    accepted = manifest("wi_accepted", status="accepted")
    accepted["runtime"]["root_card_ref"] = "kanban://one-creator/wi_accepted-work/41"
    accepted_raw = source.read(
        store=type("AcceptedStore", (), {"list": lambda self: {"items": [accepted], "errors": []}})(),
        graph_reader=graph,
    )[0]
    assert accepted_raw["_execution"]["state"] == "completed"

    receipt = egress.record_item({
        "schema_version": 1,
        "receipt_id": "workitem:wi_accepted:accepted",
        "type": "workitem",
        "timestamp": "2026-07-31T03:00:00+00:00",
        "actor": "principal://founder",
        "target_refs": ["workitem://one-creator/wi_accepted", "project://one-creator"],
        "outcome": "accepted",
        "evidence_refs": ["artifact://wi_accepted/release"],
        "body": "SHOULD-NOT-LEAK",
    })
    assert receipt["type"] == "workitem" and receipt["outcome"] == "accepted"
    assert receipt["target_refs"][0] == "workitem://one-creator/wi_accepted"
    assert "SHOULD-NOT-LEAK" not in str(receipt)

    print("PASS WorkItem Store/root-graph aggregate/egress/terminal receipt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
