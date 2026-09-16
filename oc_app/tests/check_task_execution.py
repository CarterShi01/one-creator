"""Task Execution keeps Task readable when a runtime source is partial."""

from __future__ import annotations

from automation import TaskExecutionApplication
from hands.control.domain import RuntimeAgentView, RuntimeHostView, RuntimeProviderUnavailable


NOW = "2026-08-31T00:00:00Z"


class Work:
    calls = 0

    def get_task(self, project, task_id):
        self.calls += 1
        return {"id": str(task_id), "project": project, "title": "Task",
                "execution": {"mode": "manual", "hand": None}}


class Sessions:
    class Actor:
        founder = True
        permissions = frozenset({"runtime.workbench"})

    def actor(self):
        return self.Actor()

    def list_for_authorized_task(self, task, *, limit=100):
        return {"bindings": [{"binding_id": "binding-1", "origin": "manual_created"}]}

    def get(self, binding_id):
        raise RuntimeProviderUnavailable("offline")


class Automation:
    def attempts_for_authorized_task(self, task, *, limit=100):
        return {"attempts": []}


class Provider:
    def list_agents(self):
        return [RuntimeAgentView("omnigent", "pi", "Pi", "pi", NOW)]

    def list_hosts(self):
        return [RuntimeHostView(
            "omnigent", "host-1", "Host", "online", True, None, ("pi",), NOW,
        )]


class LiveSessions(Sessions):
    def get(self, binding_id):
        return {"binding": {"binding_id": binding_id, "provider_session_ref": "session-1",
                            "origin": "automation", "released_at": None},
                "session": {"ref": "session-1", "status": "running"}, "usage": {}}


class LiveAutomation(Automation):
    def __init__(self): self.calls = []
    def attempts_for_authorized_task(self, task, *, limit=100):
        return {"attempts": [{"attempt_id": "pat_" + "a" * 32,
                               "control_mode": "automation_control", "control_revision": 1}]}
    def request_takeover(self, attempt_id, revision):
        self.calls.append(("takeover", attempt_id, revision))
        return {"ok": True, "attempt": {"control_mode": "human_control", "control_revision": 3}}
    def stop(self, attempt_id, revision, *, reason):
        self.calls.append(("stop", attempt_id, revision, reason))
        return {"ok": True, "signal": "stopped"}


class Hands:
    def __init__(self): self.calls = []
    def session_progress(self, ref, *, after=None, limit=20):
        self.calls.append(("progress", ref, after, limit)); return {"items": [{"text": "working"}]}
    def pending_elicitations(self, ref):
        self.calls.append(("questions", ref)); return {"elicitations": [{"ref": "ask-1"}]}
    def send_session_message(self, ref, message, *, idempotency_key, interrupt=False):
        self.calls.append(("message", ref, message, idempotency_key, interrupt)); return {"delivery_state": "posted"}
    def answer_elicitation(self, ref, elicitation_ref, *, action, content=None):
        self.calls.append(("answer", ref, elicitation_ref, action, content)); return {"result": {"queued": True}}
    def stop_session(self, ref): self.calls.append(("stop", ref)); return {"result": {"queued": True}}


def main() -> int:
    work = Work()
    app = TaskExecutionApplication(work, Sessions(), Automation(), Provider(), clock=lambda: NOW)
    page = app.task_execution("demo", "2")
    assert page["schema_version"] == "oc.task-execution/2"
    assert page["task"]["title"] == "Task" and page["partial"] is True
    assert page["bindings"][0]["availability"] == "unavailable"
    assert page["resources"]["agents"][0]["ref"] == "pi"
    assert work.calls == 1
    live_automation, hands = LiveAutomation(), Hands()
    live = TaskExecutionApplication(work, LiveSessions(), live_automation, Provider(), hands=hands, clock=lambda: NOW)
    assert live.execution_progress("demo", "2")["progress"]["items"][0]["text"] == "working"
    command = live.send_execution_command("demo", "2", "continue", idempotency_key="m-1", expected_control_revision=1)
    assert command["takeover"]["changed"] is True and hands.calls[-1][0] == "message"
    assert live_automation.calls[0] == ("takeover", "pat_" + "a" * 32, 1)
    stopped = live.stop_execution("demo", "2", expected_control_revision=1)
    assert stopped["automation"]["signal"] == "stopped" and hands.calls[-1] == ("stop", "session-1")
    print("Task Execution: Task, Session partial state and resources pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
