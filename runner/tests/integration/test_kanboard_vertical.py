#!/usr/bin/env python3
"""Gate-4: one real Kanboard Card covers OC DAG/task/HITL semantics."""
from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))

from prefect.client.orchestration import get_client
from prefect.concurrency.sync import concurrency

from oc_app.modules.work_plan.adapters import backlog as KB, cards
from oc_app.modules.work_plan.adapters import KanboardPlanStore
from oc_app.modules.work_plan.application import PlanningActor, WorkPlanApplication
from oc_app.modules.execution.adapters import mailbox, plan_gateway


def check() -> None:
    board = "gate4/%s" % uuid4().hex[:10]
    project, unit = board.split("/", 1)
    project_id = None
    try:
        planning = WorkPlanApplication(
            KanboardPlanStore(unit_path=lambda *_args: Path("/unused")),
            SimpleNamespace(list_workitems=lambda *_args: {"workitems": []}),
            SimpleNamespace(role_names=lambda: {"hermes"}),
            actor=lambda: PlanningActor("gate4", founder=True),
        )
        plan_gateway.configure(planning)
        assert cards.ensure_board(board)["ok"]
        parent = cards.create("parent", assignee="hermes", body="upstream", board=board,
                              skills=["external-bridge"], created_by="gate4")
        child = cards.create("child", assignee="hermes", body="downstream", board=board,
                             skills=["external-bridge"], created_by="gate4")
        assert parent["ok"] and child["ok"]
        p, c = parent["id"], child["id"]
        assert KB.edit_card(project, unit, c, deps=[p])["ok"]
        assert cards.get(c, board=board)["status"] == "todo"
        assert cards.set_status(p, "done", board=board)["ok"]
        assert cards.get(c, board=board)["status"] == "ready"

        KB.annotate(c, run_id="flow-gate4", autonomy="mode-a",
                    acceptance={"criteria": ["golden contract unchanged"]})
        with KB.client() as client:
            project_id = int(next(row["id"] for row in client.get_all_projects()
                                  if row["name"] == board))
            meta = client.get_task_metadata(task_id=int(c))
            links = client.get_all_task_links(task_id=int(c))
        assert meta["run_id"] == "flow-gate4" and meta["autonomy"] == "mode-a"
        assert json.loads(meta["acceptance"])["criteria"]
        assert any(row["label"] == "is blocked by" and str(row["task_id"]) == p for row in links)

        request = """```oc-hitl-request\n{"request_id":"gate4-q","run_id":"flow-gate4","kind":"input","question":"approve?"}\n```"""
        assert mailbox.append_control_notes(board, c, "gate4", request)["ok"]
        assert any("gate4-q" in row["body"] for row in mailbox.pending_rows(board, c))

        with get_client(sync_client=True) as client:
            client.upsert_global_concurrency_limit_by_name("oc-work-claim", 1)

        def claim() -> bool:
            with concurrency("oc-work-claim", occupy=1, strict=True):
                current = cards.get(c, board=board)
                if current.get("status") != "ready":
                    return False
                return bool(cards.set_status(c, "running", board=board).get("ok"))

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _index: claim(), range(2)))
        assert results.count(True) == 1, results
        print("0119 Gate-4 Kanboard: task links/metadata/comment/atomic claim passed")
    finally:
        if project_id is not None:
            with KB.client() as client:
                client.remove_project(project_id=project_id)


if __name__ == "__main__":
    check()
