#!/usr/bin/env python3
"""Gate-5: Cockpit's frozen board read model is unchanged over Kanboard."""
from pathlib import Path
import sys
from types import SimpleNamespace
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))

from oc_app.domains.work_execution.infrastructure import backlog as KB
from oc_app.domains.work_execution.infrastructure import cards, mailbox
from oc_app.domains.work_execution.models import pending as pending_model
from oc_app.read_models import human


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

        channels = SimpleNamespace(work_execution_unit_path=lambda *_args: Path("/unused"))
        item = SimpleNamespace(runtime=SimpleNamespace(board_ref="kanban://" + board))
        summary, detail, pending, internal = human._boards(channels, [item])
        row = detail[0]
        assert set(row) == {"board", "cursor", "columns", "truncated", "recent_events"}
        assert set(row["columns"]) == {"triage", "todo", "ready", "running", "blocked", "done"}
        actual = row["columns"]["running"]
        assert actual == [{"id": running["id"], "title": "worker", "assignee": "hermes",
                           "status": "running", "run_id": flow_id, "lease": None}], actual
        assert summary[board]["running"] == [running["id"]
                                               ] and internal[board]["columns"]["done"][0]["id"] == done["id"]
        assert pending == []

        cards.set_status(running["id"], "blocked", board=board)
        request = pending_model.request_body(pending_model.build_request(
            request_id="gate5-q", card=running["id"], board=board, run_id=flow_id,
            kind="input", question="approve?", options=[], tool_call={}, source="acp", resume={}))
        mailbox.append_control_notes(board, running["id"], "gate5", request)
        _summary, _detail, pending, _internal = human._boards(channels, [item])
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
