#!/usr/bin/env python3
"""Gate-5: Cockpit's frozen board read model is unchanged over Kanboard."""
from pathlib import Path
import sys
from types import SimpleNamespace
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))

from oc_app.modules.work_plan.adapters import backlog as KB, cards
from oc_app.modules.execution.adapters import mailbox
from oc_app.modules.execution.domain import pending as pending_model
from oc_app.read_models.cockpit import CockpitActor, CockpitQueryApplication
from oc_app.modules.execution.adapters import NativeExecutionEngine, plan_gateway
from oc_app.modules.execution.application import ExecutionActor, ExecutionApplication
from oc_app.modules.work_plan.adapters import KanboardPlanStore
from oc_app.modules.work_plan.application import PlanningActor, WorkPlanApplication


def check():
    board = "gate5/%s" % uuid4().hex[:10]
    project_id = None
    try:
        cards.ensure_board(board)
        done = cards.create("upstream", assignee="builder", body="build", board=board,
                            skills=["external-bridge"], created_by="gate5")
        running = cards.create("worker", assignee="hermes", body="work", board=board,
                               skills=["external-bridge"], created_by="gate5")
        project, unit = board.split("/", 1)
        KB.edit_card(project, unit, running["id"], deps=[done["id"]])
        cards.set_status(done["id"], "done", board=board)
        flow_id = str(uuid4())
        cards.set_status(running["id"], "running", board=board)
        KB.annotate(running["id"], run_id=flow_id)

        item = {"status": "active", "project_ref": "project://gate5",
                "created_by_ref": "principal://founder",
                "runtime": {"board_ref": "kanban://" + board}}
        workitems = SimpleNamespace(list_workitems=lambda *_args: {"workitems": [item]})
        planning = WorkPlanApplication(
            KanboardPlanStore(unit_path=lambda *_args: Path("/unused")), workitems,
            SimpleNamespace(role_names=lambda: {"builder", "hermes"}),
            actor=lambda: PlanningActor("founder", founder=True),
        )
        plan_gateway.configure(planning)
        execution = ExecutionApplication(
            NativeExecutionEngine(), planning, workitems,
            SimpleNamespace(nodes=lambda: []), SimpleNamespace(placements_for_role=lambda *_args: []),
            actor=lambda: ExecutionActor("founder", founder=True), clock=lambda: "now",
        )
        query = CockpitQueryApplication(
            SimpleNamespace(list_projects=lambda: {"projects": []}),
            SimpleNamespace(list_goals=lambda: {"goals": []}),
            workitems, planning, execution,
            SimpleNamespace(list_roster=lambda: {"roles": []},
                            list_resources=lambda: {"resources": []}),
        )
        actor = CockpitActor("founder", founder=True)
        assert planning.board_summary(board, limit=500)["cards"]
        assert execution.work_changes(board=board, limit=50)["board"] == board
        assert execution.pending_work(board=board, limit=200)["pending"] == []
        document = query.snapshot(actor)
        summary, detail, pending = document["boards"], document["boards_detail"], document["pending"]
        row = detail[0]
        assert set(row) == {"board", "cursor", "columns", "truncated", "recent_events"}
        assert set(row["columns"]) == {"triage", "todo", "ready", "running", "blocked", "done"}
        actual = row["columns"]["running"]
        assert actual == [{"id": running["id"], "title": "worker", "assignee": "hermes",
                           "status": "running", "run_id": flow_id, "lease": None}], actual
        assert summary[board]["running"] == [running["id"]]
        assert row["columns"]["done"][0]["id"] == done["id"]
        assert pending == []

        cards.set_status(running["id"], "blocked", board=board)
        request = pending_model.request_body(pending_model.build_request(
            request_id="gate5-q", card=running["id"], board=board, run_id=flow_id,
            kind="input", question="approve?", options=[], tool_call={}, source="acp", resume={}))
        mailbox.append_control_notes(board, running["id"], "gate5", request)
        pending = query.snapshot(actor)["pending"]
        assert len(pending) == 1 and pending[0]["request_id"] == "gate5-q"
        print("0119 Gate-5 Kanboard: Cockpit read-model field diff is zero")
    finally:
        with KB.client() as client:
            row = next((p for p in client.get_all_projects() if p.get("name") == board), None)
            if row:
                project_id = int(row["id"])
                client.remove_project(project_id=project_id)


if __name__ == "__main__":
    check()
