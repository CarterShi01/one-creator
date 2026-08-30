"""Contract checks for the Prefect/Task/Session thin automation seam."""

from __future__ import annotations

from automation import TaskAutomationApplication
from automation.prefect_flows import attempt_key, configured_projects, deployments


class Work:
    def __init__(self) -> None:
        self.task = {
            "id": "2", "ref": "kanban://demo/_work/2", "project": "demo",
            "title": "Implement", "description": "Do it", "status": "ready",
            "assignee": "automation-operator",
            "dependencies": ["1"], "revision": "7",
            "execution": {"mode": "automatic", "hand": "pi"},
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

    def start(self, project, task_id, key, **options):
        assert options["origin"] == "automation"
        assert options["attempt_ref"].startswith("pat_")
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

    def update_control(self, attempt, *, mode, expected_revision, updated_at):
        if attempt.control_revision != expected_revision:
            raise RuntimeError("conflict")
        value = attempt.model_copy(update={
            "control_mode": mode, "control_revision": expected_revision + 1,
            "updated_at": updated_at,
        })
        self.rows[value.attempt_id] = value
        return value


def check() -> None:
    work, sessions, repository = Work(), Sessions(), Repository()
    controls = []
    app = TaskAutomationApplication(
        work, sessions, repository, clock=lambda: "2026-08-30T00:00:00Z",
        resource_resolver=lambda project, assignee, hand: {
            "runner_ref": "beijing-pi", "revision": 3,
            "machine_ref": "machine://beijing", "hand": hand,
            "agent_ref": "agent://worker",
            "resolved_assignee": assignee, "resolved_hand": "pi",
            "compatible_harnesses": ["pi"],
            "project_workspace": {
                "project": project, "machine_ref": "machine://beijing",
                "workspace": "/srv/demo", "verification": "confirmed",
                "root_fingerprint": "a" * 64, "revision": 2,
                "created_by": "founder", "updated_by": "founder",
                "created_at": "now", "updated_at": "now",
            },
        },
        agent_resolver=lambda agent_ref: {"ref": agent_ref, "harness": "pi"},
        host_resolver=lambda machine_ref: "host-1",
        suspend_flow=lambda flow, attempt: controls.append(("suspend", flow, attempt)),
        resume_flow=lambda flow: controls.append(("resume", flow)),
    )
    key = attempt_key("demo", "2", "7")
    begun = app.begin(
        "demo", "2", "7", flow_run_ref="flow-1", idempotency_key=key
    )
    attempt_id = begun["attempt"]["attempt_id"]
    assert begun["signal"] == "running" and work.task["status"] == "running"
    assert sessions.started == 1 and begun["attempt"]["task_session_binding_id"] == "tsb-2"
    assert begun["attempt"]["runner_ref"] == "beijing-pi"
    assert begun["attempt"]["runner_revision"] == 3
    assert begun["attempt"]["project_workspace_revision"] == 2
    assert begun["attempt"]["resolved_machine_ref"] == "machine://beijing"
    assert begun["attempt"]["resolved_agent_ref"] == "worker"
    assert begun["attempt"]["resolved_host_ref"] == "host-1"
    assert begun["attempt"]["resolved_assignee"] == "automation-operator"
    assert begun["attempt"]["resolved_hand"] == "pi"
    assert begun["attempt"]["resolved_agent_harness"] == "pi"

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

    takeover = app.request_takeover(attempt_id, 1)
    assert takeover["attempt"]["control_mode"] == "human_control"
    assert app.observe(attempt_id)["signal"] == "human_control"
    returned = app.return_control(attempt_id, takeover["attempt"]["control_revision"])
    assert returned["attempt"]["control_mode"] == "automation_control"
    assert [row[0] for row in controls] == ["suspend", "resume"]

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
