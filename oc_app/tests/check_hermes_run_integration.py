"""Hermes interactive runs are OC App-owned and principal fenced."""

from __future__ import annotations

import os

from oc_app.modules.agent_run.application import AgentRunApplication
from oc_app.modules.agent_run.adapters import hermes_gateway
from oc_app.modules.agent_run.api import AgentRunActor
from oc_app.modules.agent_run.domain import AgentRunInvalid


def _principal(subject: str, *, founder: bool = False, projects=()) -> AgentRunActor:
    return AgentRunActor(subject, founder=founder, allowed_projects=tuple(projects))


class FakeRuntime:
    def __init__(self) -> None:
        self.next_run = {"run_id": "run_1", "status": "started", "session_id": None}
        self.metadata = {"principal": "founder-a", "allowed_projects": []}
        self.approvals = []

    def start(self, _message, *, session_id, metadata):
        self.metadata = metadata
        return {**self.next_run, "session_id": session_id}
    def get(self, run_id): return {"run_id": run_id, "status": "running", "metadata": self.metadata}
    def events(self, _run_id): return iter(())
    def cancel(self, _run_id): return {"ok": True}
    def approve(self, *args): self.approvals.append(args); return {"ok": True}
    def clarify(self, *_args): return {"ok": True}
    def message(self, *_args): return {"ok": True}


class TestAgentRunApplication(AgentRunApplication):
    def ensure_pump(self, _run_id: str) -> None:
        pass


def check() -> None:
    founder = _principal("founder-a", founder=True)
    partner = _principal("partner-a", projects=("alpha",))
    stranger = _principal("partner-b", projects=("alpha",))
    runtime = FakeRuntime()
    current = {"actor": founder}
    app = TestAgentRunApplication(runtime, actor=lambda: current["actor"])
    started = app.start(
            "inspect", actor=founder, session_id="s_1",
            action_target_ref="project://one-creator",
        )
    assert started["run_id"] == "run_1" and started["status"] == "running"
    assert app.journals["run_1"]["owner"] == "founder-a"

    app.append_event("run_1", {"event": "approval.request", "payload": {}})
    observed = app.observe("run_1", "0", actor=founder)
    assert observed["cursor"] == "1"
    assert observed["events"][0]["payload"]["approval_id"] == "approval_1"

    try:
        app.observe("run_1", "0", actor=stranger)
    except PermissionError:
        pass
    else:
        raise AssertionError("another principal observed a foreign Agent Run")

    app.approve("run_1", "approval_1", "once", actor=founder)
    assert runtime.approvals == [("run_1", "approval_1", "once")]
    try:
        app.approve("run_1", "approval_1", "once", actor=founder)
    except AgentRunInvalid:
        pass
    else:
        raise AssertionError("approval replay was accepted")

    try:
        app.start(
                "inspect", actor=partner,
                action_target_ref="project://not-allowed",
            )
    except PermissionError:
        pass
    else:
        raise AssertionError("partner started an Agent Run for another project")

    runtime.next_run = {"run_id": "run_2", "status": "running"}
    allowed = app.start("inspect", actor=partner, action_target_ref="project://alpha")
    assert allowed["run_id"] == "run_2"

    # Journal restart recovery trusts only provider metadata stamped by OC App.
    app.journals.clear()
    runtime.metadata = {"principal": "partner-a", "allowed_projects": ["alpha"]}
    assert app.status("run_2", actor=partner)["status"] == "running"
    try:
        app.status("run_2", actor=stranger)
    except PermissionError:
        pass
    else:
        raise AssertionError("provider metadata recovery ignored owner")

    # Cockpit is only an ingress.  OC App compiles the already-authorized target
    # into a run for the one resident Hermes, including its real project workspace.
    captured = {}
    original_request = hermes_gateway._request
    original_root = os.environ.get("OC_HERMES_WORKSPACE_ROOT")
    try:
        os.environ["OC_HERMES_WORKSPACE_ROOT"] = "/workspace"

        def capture(method, path, payload=None, *, timeout=60):
            captured.update(method=method, path=path, payload=payload, timeout=timeout)
            return {"run_id": "run_resident", "status": "started"}

        hermes_gateway._request = capture
        hermes_gateway.start_run(
            "inspect the selected project",
            session_id="session_resident",
            metadata={
                "principal": "founder-a",
                "allowed_projects": (),
                "action_target_ref": "project://idea-factory",
            },
        )
    finally:
        hermes_gateway._request = original_request
        if original_root is None:
            os.environ.pop("OC_HERMES_WORKSPACE_ROOT", None)
        else:
            os.environ["OC_HERMES_WORKSPACE_ROOT"] = original_root

    payload = captured["payload"]
    assert captured["method"] == "POST" and captured["path"] == "/v1/runs"
    assert payload["source"] == "oc-cockpit"
    assert payload["workspace"] == "/workspace/idea-factory"
    assert "resident One-Creator Hermes agent" in payload["instructions"]
    assert "external interaction" in payload["instructions"]
    assert "scheduled trigger/cron management" in payload["instructions"]
    assert "resident agent runs" in payload["instructions"]
    assert "OC App" in payload["instructions"] and "shell and files" in payload["instructions"]


def main() -> int:
    check()
    print("oc_app Hermes Agent Runs: owner/project/replay fencing passes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
