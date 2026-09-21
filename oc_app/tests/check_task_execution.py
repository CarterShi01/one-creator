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
        permissions = frozenset({"runtime.workbench", "automation.manage"})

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
    def stop(self, attempt_id, revision, *, expected_task_revision=None, reason):
        self.calls.append(("stop", attempt_id, revision, expected_task_revision, reason))
        return {"ok": True, "signal": "stopped"}
    def return_control(self, attempt_id, revision):
        self.calls.append(("return", attempt_id, revision))
        return {"ok": True, "attempt": {"control_mode": "automation_control"}}
    def retry(self, attempt_id, control_revision, task_revision, *, reason):
        self.calls.append(("retry", attempt_id, control_revision, task_revision, reason))
        return {"ok": True, "signal": "retry_requested"}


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
    def interrupt_session(self, ref):
        self.calls.append(("interrupt", ref)); return {"result": {"queued": True}}
    def stop_session(self, ref): self.calls.append(("stop", ref)); return {"result": {"queued": True}}
    def set_session_archived(self, ref, archived=True):
        self.calls.append(("archive", ref, archived))
        return {"changed": True, "session": {"ref": ref, "archived": archived}}
    def set_session_collaboration_mode(self, ref, mode):
        self.calls.append(("mode", ref, mode))
        return {"changed": True, "session": {"ref": ref, "collaboration_mode": mode}}


class Runtime:
    def __init__(self, mode="automation_control", category="running"):
        self.mode = mode
        self.category = category
        self.archived = []

    @staticmethod
    def _session_ref(site_ref):
        return site_ref.removeprefix("session://omnigent/")

    session_ref = _session_ref

    def get_execution_site(self, site_ref):
        automatic = site_ref.endswith("session-1")
        actions = ["inspect", "progress"]
        if automatic:
            if self.mode == "automation_control": actions += ["takeover", "stop"]
            if self.mode == "human_control": actions += ["send", "interrupt", "stop", "return"]
            if self.category == "failed": actions += ["archive", "retry"]
        else:
            actions += ["set_mode", "send", "interrupt", "stop", "archive"]
        return {
            "site_ref": site_ref,
            "kind": "task_automatic" if automatic else "project_manual",
            "category": self.category,
            "control": {"mode": self.mode if automatic else "manual_control",
                        "revision": 3 if automatic else 0,
                        "supported_actions": actions},
            "context": {"attempt_ref": "automation://attempt/pat_" + "a" * 32
                        if automatic else None},
        }

    def set_session_archived(self, ref, archived):
        self.archived.append((ref, archived))
        return {"changed": True, "session": {"ref": ref, "archived": archived}}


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
    try:
        live.send_execution_command(
            "demo", "2", "continue", idempotency_key="m-1",
            expected_control_revision=1,
        )
    except RuntimeError as error:
        assert "take over" in str(error)
    else:
        raise AssertionError("automatic command bypassed explicit takeover")
    answer = live.answer_execution_question(
        "demo", "2", "ask-1", action="accept",
        expected_control_revision=1,
    )
    assert answer["takeover"] is None and hands.calls[-1][0] == "answer"
    stopped = live.stop_execution("demo", "2", expected_control_revision=1)
    assert stopped["automation"]["signal"] == "stopped" and hands.calls[-1] == ("stop", "session-1")

    runtime = Runtime(mode="human_control")
    unified = TaskExecutionApplication(
        work, LiveSessions(), live_automation, Provider(), hands=hands,
        runtime_center=runtime, clock=lambda: NOW,
    )
    command = unified.send_site_command(
        "session://omnigent/session-1", "continue", idempotency_key="m-2",
        expected_control_revision=3,
    )
    assert command["state"] == "accepted" and command["command"] == "send"
    interrupted = unified.interrupt_site(
        "session://omnigent/session-1", idempotency_key="i-1",
        expected_control_revision=3,
    )
    assert interrupted["state"] == "accepted" and hands.calls[-1][0] == "interrupt"
    returned = unified.return_site(
        "session://omnigent/session-1", idempotency_key="return-1",
        expected_control_revision=3,
    )
    assert returned["state"] == "applied"
    stopped_site = unified.stop_site(
        "session://omnigent/session-1", idempotency_key="stop-1",
        expected_control_revision=3, expected_task_revision="7", reason="operator stop",
    )
    assert stopped_site["state"] == "applied"
    assert live_automation.calls[-1] == (
        "stop", "pat_" + "a" * 32, 3, "7", "operator stop",
    )
    runtime.category = "failed"
    retried = unified.retry_site(
        "session://omnigent/session-1", idempotency_key="retry-1",
        expected_control_revision=3,
        expected_task_revision="7", reason="fixed",
    )
    assert retried["state"] == "accepted"
    manual = unified.archive_site(
        "session://omnigent/session-manual", idempotency_key="archive-1",
    )
    assert manual["state"] == "applied"
    planned = unified.set_site_collaboration_mode(
        "session://omnigent/session-manual", "plan", idempotency_key="mode-1",
    )
    assert planned["state"] == "applied" and hands.calls[-1] == (
        "mode", "session-manual", "plan",
    )
    print("Task Execution: Task, Session partial state and resources pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
