"""Contract checks for the stateless Resident Assistant application facade."""

from __future__ import annotations

import asyncio

from oc_app.modules.assistant.application import AssistantActor, ResidentAssistantApplication
from oc_app.modules.assistant.domain import AssistantCapabilityMissing, AssistantStateConflict


class FakeProvider:
    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.runs: dict[str, dict] = {}

    def capabilities(self):
        return {"features": {
            "run_submission": True,
            "run_events_sse": True,
            "run_stop": True,
            "run_approval_response": True,
            "run_steer": True,
            "session_resources": True,
        }}

    def list_sessions(self):
        return {"sessions": [{"id": "session-1", "title": "Native"}]}

    def get_session(self, session_id):
        return {"id": session_id, "messages": []}

    def start_turn(self, message, *, session_id, metadata):
        self.calls.append(("start", message, session_id, metadata))
        result = {
            "run_id": "run-1",
            "session_id": session_id or "session-1",
            "status": "running",
            "metadata": metadata,
        }
        self.runs["run-1"] = result
        return result

    def get_run(self, run_id):
        return self.runs[run_id]

    def events(self, run_id, *, cursor):
        self.calls.append(("events", run_id, cursor))
        return iter(({"event": "message.delta", "payload": {"delta": "ok"}},))

    def stop(self, run_id):
        self.calls.append(("stop", run_id))
        return {"ok": True}

    def approve(self, run_id, approval_id, choice):
        self.calls.append(("approve", run_id, approval_id, choice))
        return {"ok": True}

    def clarify(self, run_id, clarification_id, response):
        self.calls.append(("clarify", run_id, clarification_id, response))
        return {"ok": True}

    def message(self, run_id, message, mode):
        self.calls.append(("message", run_id, message, mode))
        return {"ok": True}


async def _checks() -> None:
    provider = FakeProvider()
    actor = AssistantActor(
        ref="principal://founder", founder=True,
        permissions=frozenset({"assistant.use"}),
    )
    app = ResidentAssistantApplication(
        provider, actor=lambda: actor,
        context_resolver=lambda ref: {
            "context_ref": ref,
            "resolved_refs": [ref, "project://one-creator"],
            "sites": ([{"site_ref": "session://omnigent/session-1"}]
                      if ref.startswith("execution://") else []),
            "observed_at": "2026-09-17T06:00:00Z",
        },
    )

    capabilities = await app.capabilities()
    assert capabilities["resident"] is True
    assert capabilities["capabilities"]["features"]["session_resources"] is True

    started = await app.start_turn(
        "What is the current focus?", context_ref="project://one-creator"
    )
    assert started["run_id"] == "run-1"
    assert started["session_id"] == "session-1"
    assert provider.calls[0][1].startswith("<oc-control-context>")
    assert '"context_ref":"project://one-creator"' in provider.calls[0][1]
    assert provider.calls[0][1].endswith("\nWhat is the current focus?")
    metadata = provider.calls[0][3]
    assert metadata == {
        "schema": "oc.resident-assistant-entry/1",
        "surface": "cockpit",
        "owner_ref": "principal://founder",
        "action_target_ref": "project://one-creator",
        "context_ref": "project://one-creator",
        "context": {
            "schema": "oc.assistant-context/1",
            "context_ref": "project://one-creator",
            "resolved_refs": ["project://one-creator"],
            "site_refs": [],
            "principal_ref": "principal://founder",
            "resolved_at": "2026-09-17T06:00:00Z",
        },
    }
    assert "profile" not in metadata and "toolsets" not in metadata

    execution = await app.start_turn(
        "Take over this execution and report its current state.",
        context_ref="execution://demo/task-2/session-1",
    )
    assert execution["session_id"] == "session-1"
    assert provider.calls[1][3]["action_target_ref"] == "execution://demo/task-2/session-1"
    assert provider.calls[1][3]["context"]["site_refs"] == [
        "session://omnigent/session-1",
    ]
    assert '"site_refs":["session://omnigent/session-1"]' in provider.calls[1][1]

    await app.message(
        "run-1", "Continue", "queue",
        context_ref="execution://demo/task-2/session-1",
    )
    delivered = provider.calls[-1]
    assert delivered[0] == "message" and delivered[3] == "queue"
    assert delivered[2].startswith("<oc-control-context>")
    assert delivered[2].endswith("\nContinue")

    continued = await app.start_turn("Continue", session_id="session-1")
    assert continued["session_id"] == "session-1"
    status = await app.get_run("run-1")
    assert status["status"] == "running"
    events = await app.events("run-1", "event-0")
    assert list(events)[0]["event"] == "message.delta"
    assert provider.calls[-1] == ("events", "run-1", "event-0")

    provider.runs["run-1"].update({
        "pending_approval_id": "approval-1",
        "pending_clarification_id": "clarification-1",
    })
    await app.approve("run-1", "approval-1", "once")
    await app.clarify("run-1", "clarification-1", "A")
    try:
        await app.approve("run-1", "stale-approval", "once")
    except AssistantStateConflict:
        pass
    else:
        raise AssertionError("stale approval id was accepted")

    incomplete = FakeProvider()
    incomplete.capabilities = lambda: {"features": {"run_submission": True}}
    incomplete_app = ResidentAssistantApplication(incomplete, actor=lambda: actor)
    try:
        await incomplete_app.capabilities()
    except AssistantCapabilityMissing:
        pass
    else:
        raise AssertionError("incomplete Resident contract was advertised as available")

    partner = ResidentAssistantApplication(
        provider, actor=lambda: AssistantActor(
            ref="principal://partner", founder=False,
            permissions=frozenset({"assistant.use"}),
        )
    )
    partner_started = await partner.start_turn("allowed by capability")
    assert partner_started["run_id"] == "run-1"
    revoked = ResidentAssistantApplication(
        provider, actor=lambda: AssistantActor(
            ref="principal://founder", founder=True, permissions=frozenset()
        )
    )
    try:
        await revoked.start_turn("not allowed")
    except PermissionError as error:
        assert "permission_required:assistant.use" in str(error)
    else:
        raise AssertionError("revoked founder used the Resident assistant")

    provider.runs["run-1"]["metadata"]["owner_ref"] = "principal://other"
    try:
        await app.stop("run-1")
    except PermissionError:
        pass
    else:
        raise AssertionError("cross-principal run control was accepted")


def check() -> None:
    asyncio.run(_checks())


def main() -> int:
    check()
    print("resident assistant domain: native Session facade, founder gate and ownership PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
