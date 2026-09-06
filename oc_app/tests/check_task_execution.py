"""Task Execution keeps Task readable when a runtime source is partial."""

from __future__ import annotations

from automation import TaskExecutionApplication
from hands.control.domain import RuntimeAgentView, RuntimeHostView, RuntimeProviderUnavailable


NOW = "2026-08-31T00:00:00Z"


class Work:
    def get_task(self, project, task_id):
        return {"id": str(task_id), "project": project, "title": "Task",
                "execution": {"mode": "manual", "hand": None}}


class Sessions:
    class Actor:
        founder = True
        permissions = frozenset({"runtime.workbench"})

    def actor(self):
        return self.Actor()

    def list(self, project, task_id, *, limit=100):
        return {"bindings": [{"binding_id": "binding-1", "origin": "manual_created"}]}

    def get(self, binding_id):
        raise RuntimeProviderUnavailable("offline")


class Automation:
    def attempts(self, project, task_id, *, limit=100):
        return {"attempts": []}


class Provider:
    def list_agents(self):
        return [RuntimeAgentView("omnigent", "pi", "Pi", "pi", NOW)]

    def list_hosts(self):
        return [RuntimeHostView(
            "omnigent", "host-1", "Host", "online", True, None, ("pi",), NOW,
        )]


def main() -> int:
    app = TaskExecutionApplication(
        Work(), Sessions(), Automation(), Provider(), clock=lambda: NOW,
    )
    page = app.task_execution("demo", "2")
    assert page["schema_version"] == "oc.task-execution/2"
    assert page["task"]["title"] == "Task" and page["partial"] is True
    assert page["bindings"][0]["availability"] == "unavailable"
    assert page["resources"]["agents"][0]["ref"] == "pi"
    print("Task Execution: Task, Session partial state and resources pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
