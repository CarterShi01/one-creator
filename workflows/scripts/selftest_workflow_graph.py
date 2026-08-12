#!/usr/bin/env python3
"""Vendor-free contract test for the shared Backlog Workflow graph writer."""
import copy
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BRAIN = os.path.join(ROOT, "brain-mcp")
sys.path.insert(0, BRAIN)
import _paths  # noqa: F401,E402

import backlog_backend as B  # noqa: E402
from backlog_graph_writer import inspect_template_graph, instantiate_template_graph  # noqa: E402

CARDS = {}
COUNTER = 0


def _root(card_id):
    CARDS[card_id] = {"id": card_id, "title": "root", "status": "Triage",
                      "assignee": "cto", "dependencies": [], "sections": {"DESCRIPTION": "root"}}


def _list(_project, _unit, include_archive=False):
    return [copy.deepcopy(card) for card in CARDS.values()
            if include_archive or card.get("status") != "Archived"]


def _get(_project, _unit, card_id):
    card = CARDS.get(card_id)
    return copy.deepcopy(card) if card else None


def _ready(_project, _unit):
    done = {cid for cid, card in CARDS.items() if card.get("status") == "Done"}
    return [copy.deepcopy(card) for card in CARDS.values()
            if card.get("status") == "To Do"
            and all(dep in done for dep in card.get("dependencies") or [])]


def _create_graph(_project, _unit, children):
    global COUNTER
    ids = []
    for child in children:
        COUNTER += 1
        ids.append("TASK-%d" % COUNTER)
    for index, child in enumerate(children):
        CARDS[ids[index]] = {
            "id": ids[index], "title": child["title"], "status": "To Do",
            "assignee": child.get("assignee"),
            "dependencies": [ids[i] for i in child.get("depends_on") or []],
            "sections": {"DESCRIPTION": child.get("body") or ""},
        }
    return {"ok": True, "ids": ids, "staged": []}


def _edit(_project, _unit, card_id, status=None, assignee=None, milestone=None, deps=None):
    card = CARDS.get(card_id)
    if not card:
        return {"ok": False, "error": "missing"}
    if status:
        card["status"] = status
    if assignee:
        card["assignee"] = assignee
    if deps is not None:
        card["dependencies"] = list(deps)
    return {"ok": True, "error": ""}


def _archive(_project, _unit, card_id):
    CARDS[card_id]["status"] = "Archived"
    return {"ok": True, "error": ""}


def children():
    return [
        {"step_key": "build", "title": "Build", "body": "brief", "assignee": "dev",
         "parents": [], "skills": ["software-development"], "workspace_kind": "scratch"},
        {"step_key": "verify", "title": "Verify", "body": "brief", "assignee": "qa",
         "parents": [0], "gate": "human", "workspace_kind": "scratch"},
    ]


def main():
    originals = (B.list_cards, B.get_card, B.ready_cards, B.create_graph, B.edit_card, B.archive_card)
    B.list_cards, B.get_card, B.ready_cards = _list, _get, _ready
    B.create_graph, B.edit_card, B.archive_card = _create_graph, _edit, _archive
    checks = []

    def check(name, condition):
        checks.append(bool(condition))
        print(("PASS " if condition else "FAIL ") + name)

    try:
        _root("ROOT-1")
        first = instantiate_template_graph(
            "ROOT-1", children(), "contract-flow", "cto", board="one-creator/wi_flow")
        build, verify = first["tasks"]["build"], first["tasks"]["verify"]
        check("writer creates stable workflow step map", set(first["tasks"]) == {"build", "verify"})
        check("sibling dependency survives", CARDS[verify]["dependencies"] == [build])
        check("human gate persists as Blocked", CARDS[verify]["status"] == "Blocked")
        check("root is completion sink for every card",
              CARDS["ROOT-1"]["status"] == "To Do"
              and set(CARDS["ROOT-1"]["dependencies"]) == {build, verify})
        check("workflow metadata survives in card body",
              "oc:workflow_step=contract-flow/build" in CARDS[build]["sections"]["DESCRIPTION"]
              and "software-development" in CARDS[build]["sections"]["DESCRIPTION"])
        observed = inspect_template_graph(
            "ROOT-1", "contract-flow", board="one-creator/wi_flow")
        check("reader adopts a completely attached durable graph",
              observed.get("complete") and observed.get("tasks") == first["tasks"])

        # Simulate a crash after child promotion but before gates/root attachment.
        CARDS["ROOT-1"]["status"] = "Triage"
        CARDS["ROOT-1"]["dependencies"] = []
        CARDS[verify]["status"] = "To Do"
        second = instantiate_template_graph(
            "ROOT-1", children(), "contract-flow", "cto", board="one-creator/wi_flow")
        check("retry dedupes by durable step markers",
              second.get("deduped") and second["tasks"] == first["tasks"])
        check("retry repairs gate and root attachment after post-promote crash",
              CARDS[verify]["status"] == "Blocked"
              and set(CARDS["ROOT-1"]["dependencies"]) == {build, verify}
              and CARDS["ROOT-1"]["status"] == "To Do")

        _root("ROOT-2")
        partial = children()[0]
        _create_graph("one-creator", "wi_flow", [{
            "title": partial["title"],
            "body": "<!-- oc:workflow_step=broken-flow/build -->",
            "assignee": partial["assignee"], "depends_on": [],
        }])
        incomplete = inspect_template_graph(
            "ROOT-2", "broken-flow", board="one-creator/wi_flow")
        check("reader leaves an unattached crash graph to writer recovery",
              incomplete.get("ok") and not incomplete.get("complete"))
        refused = instantiate_template_graph(
            "ROOT-2", children(), "broken-flow", "cto", board="one-creator/wi_flow")
        check("partial marked graph fails closed instead of duplicating", bool(refused.get("error")))
    finally:
        (B.list_cards, B.get_card, B.ready_cards, B.create_graph,
         B.edit_card, B.archive_card) = originals

    passed = sum(checks)
    print("workflow graph selftest: %d passed, %d failed" % (passed, len(checks) - passed))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
