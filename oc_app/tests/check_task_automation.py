"""Contract checks for the Prefect/Task/Session thin automation seam."""

from __future__ import annotations

from automation import TaskAutomationApplication
from automation.prefect_flows import attempt_key, configured_projects, deployments


class Work:
    def __init__(self) -> None:
        self.task = {
            "id": "2", "ref": "kanban://demo/_work/2", "project": "demo",
            "title": "Implement", "description": "Do it", "status": "ready",
            "dependencies": ["1"], "revision": "7",
            "execution": {"mode": "automatic", "hand_ref": "agent://worker"},
        }
        self.comments = []

    def get_task(self, project, task_id):
        assert project == "demo" and str(task_id) == "2"
        return dict(self.task)

    def move_task(self, project, task_id, status, expected_revision=None):
        assert expected_revision == self.task["revision"]
        self.task["status"] = "ready" if status == "todo" else status
        self.task["revision"] = str(int(self.task["revision"]) + 1)
        return {"ok": True, "task": dict(self.task)}

    def add_comment(self, project, task_id, body):
        self.comments.append(body)
        return {"ok": True}


class Sessions:
    def __init__(self) -> None:
        self.started = 0
        self.status = "running"
        self.pending = 0
        self.total_tokens = 0
        self.binding = None

    def start(self, project, task_id, key):
        self.started += 1
        self.binding = {
            "binding_id": "tsb-2", "project": project, "task_id": task_id,
            "provider_session_ref": "session-2", "idempotency_key": key,
        }
        return {"deduped": False, "binding": self.binding,
                "session": self._session()}

    def get(self, binding_id):
        assert binding_id == "tsb-2"
        return {
            "binding": self.binding,
            "session": self._session(),
            "usage": {"total_tokens": self.total_tokens, "output_tokens": 0,
                      "total_cost_usd": None},
        }

    def _session(self):
        return {"ref": "session-2", "status": self.status,
                "pending_elicitations": self.pending}


class Repository:
    def __init__(self) -> None:
        self.rows = {}

    def get(self, attempt_id):
        return self.rows.get(attempt_id)

    def by_key(self, key):
        return next((row for row in self.rows.values()
                     if row.idempotency_key == key), None)

    def reserve(self, attempt):
        current = self.by_key(attempt.idempotency_key)
        if current:
            return current
        self.rows[attempt.attempt_id] = attempt
        return attempt

    def bind_session(self, attempt, binding_id, updated_at):
        value = attempt.model_copy(update={
            "task_session_binding_id": binding_id, "updated_at": updated_at,
        })
        self.rows[value.attempt_id] = value
        return value

    def list(self, project, task_id, *, limit=100):
        return [row for row in self.rows.values()
                if row.project == project and row.task_id == task_id][:limit]


def check() -> None:
    work, sessions, repository = Work(), Sessions(), Repository()
    app = TaskAutomationApplication(
        work, sessions, repository, clock=lambda: "2026-08-30T00:00:00Z"
    )
    key = attempt_key("demo", "2", "7")
    begun = app.begin(
        "demo", "2", "7", flow_run_ref="flow-1", idempotency_key=key
    )
    attempt_id = begun["attempt"]["attempt_id"]
    assert begun["signal"] == "running" and work.task["status"] == "running"
    assert sessions.started == 1 and begun["attempt"]["task_session_binding_id"] == "tsb-2"

    # A Prefect retry adopts both joins; it does not create a second Session.
    repeated = app.begin(
        "demo", "2", "7", flow_run_ref="flow-1", idempotency_key=key
    )
    assert repeated["signal"] == "running" and sessions.started == 1
    assert app.attempts("demo", "2")["count"] == 1

    sessions.pending = 1
    assert app.observe(attempt_id)["signal"] == "waiting_human"
    app.block(attempt_id, "input required")
    assert work.task["status"] == "blocked" and len(work.comments) == 1
    sessions.pending = 0
    sessions.status = "running"
    resumed = app.resume(attempt_id)
    assert resumed["signal"] == "running" and work.task["status"] == "running"

    sessions.status = "idle"
    assert app.observe(attempt_id)["signal"] == "running"
    sessions.total_tokens = 12
    assert app.observe(attempt_id)["signal"] == "done"
    completed = app.complete(attempt_id)
    assert completed["task"]["status"] == "done" and len(work.comments) == 2

    assert configured_projects("a,b,a") == ("a", "b")
    assert attempt_key("a", "1", "9") == "oc-work-v1:a:1:9"
    assert [row.name for row in deployments(projects=("demo",))] == [
        "execute-task", "scan-ready", "resume-human-waits",
    ]


def main() -> int:
    check()
    print("Task automation: idempotent Prefect attempt, Session join, HITL and completion pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
