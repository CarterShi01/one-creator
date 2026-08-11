#!/usr/bin/env python3
"""Real Workflow -> WorkItem -> Storage-addressed Backlog graph and retry E2E."""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
BRAIN = os.path.join(ROOT, "brain-mcp")
for path in (HERE, BRAIN):
    if path not in sys.path:
        sys.path.insert(0, path)

import _paths  # noqa: F401,E402
import backlog_backend as B  # noqa: E402
import kanban_backlog_facade as F  # noqa: E402
import kanban_tools as K  # noqa: E402
import wiring  # noqa: E402
import workflow as W  # noqa: E402
from workitem_service import WorkItemService  # noqa: E402
from workitem_store import WorkItemStore  # noqa: E402


def main():
    if not B.binary():
        print("SKIP Workflow Storage E2E: backlog binary is unavailable")
        return 0
    root = tempfile.mkdtemp(prefix="oc-workflow-storage-e2e-")
    try:
        B.register_memory_space(
            projects=lambda: [], units=lambda _project: [],
            unit_dir=lambda project, unit: os.path.join(root, "units", project, unit))
        roles = {"agent://cto", "agent://dev", "agent://qa"}
        authority = lambda: {
            "project_refs": {"project://one-creator"}, "goal_refs": set(),
            "role_refs": roles, "hand_refs": set(),
            "workflow_refs": {"workflow://storage-e2e"}, "board_refs_by_project": {},
        }
        service = WorkItemService(
            WorkItemStore(root=os.path.join(root, "store")),
            authority_provider=authority, kanban=K)
        wiring.wire_workitem_citizen(service=service)
        workflow = {
            "name": "storage-e2e", "version": 1,
            "project_ref": "project://one-creator",
            "description": "prove the complete Workflow Storage graph",
            "coordinator_role": "cto",
            "tasks": [
                {"id": "build", "role": "dev", "prompt": "build"},
                {"id": "verify", "role": "qa", "prompt": "verify",
                 "parents": ["build"], "gate": "human"},
            ],
        }
        first = W.instantiate(workflow, run_id="stable", workitems=service)
        second = W.instantiate(workflow, run_id="stable", workitems=service)
        board_ref = first["workitem"]["runtime"]["board_ref"]
        board = board_ref[len("kanban://"):]
        graph = F.subgraph(first["root"], board=board)
        assert first["deduped"] is False
        assert second["deduped"] is True and second["tasks"] == first["tasks"]
        assert len(graph.get("cards") or []) == 3
        assert set(F.get(first["root"], board=board).get("dependencies") or []) == \
            set(first["tasks"].values())
        assert F.get(first["tasks"]["verify"], board=board).get("status") == "blocked"
        print("PASS real Workflow -> WorkItem -> Storage unit -> Backlog DAG retry E2E", board)
        return 0
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
