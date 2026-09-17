"""Guard the semantic boundary of the agent-facing remote-control cards."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from contexture.core.model.system_api import SystemAPI
from contexture.server.application import compile_parts

from oc_app.capabilities.hands.role import ExecutionControlRole, HandsRole


REMOTE_TOOLS = {
    "session-progress",
    "pending-elicitations",
    "send-session-message",
    "answer-elicitation",
    "interrupt-session",
    "stop-session",
}


def check() -> None:
    role = HandsRole()
    card = f"{role.description} {role.instructions}".lower()

    for phrase in (
        "any authorized hand",
        "explicit actionable message",
        "existing work site",
        "not normal task tools",
        "this conversation is responsible for doing the work",
        "never offload",
        "unavailable local capability",
        "resolve and inspect the exact target",
        "automatic execution",
        "re-read owner truth",
    ):
        assert phrase in card, f"Hands Role card lost required control boundary: {phrase}"

    tools = {tool.name: tool for tool in role.tools}
    assert REMOTE_TOOLS <= tools.keys()
    for name in REMOTE_TOOLS:
        description = tools[name].description.lower()
        assert "remote" in description, f"{name} no longer identifies a remote target"
        assert (
            "current conversation" in description
        ), f"{name} no longer rejects current-conversation task detours"

    assert "clear confirmation" in tools["stop-session"].description.lower()
    assert "re-read" in tools["answer-elicitation"].description.lower()

    control = ExecutionControlRole()
    control_card = f"{control.description} {control.instructions}".lower()
    for phrase in (
        "any authorized hand",
        "explicit actionable message",
        "existing remote work site",
        "current conversation is responsible for doing the work",
        "never offload",
        "missing local capability",
        "resolve the supplied context",
        "automatic execution",
        "clear confirmation",
        "fresh read of owner truth",
    ):
        assert phrase in control_card, (
            f"Execution Control Role card lost required boundary: {phrase}"
        )
    assert {tool.name for tool in control.tools} == {
        "resolve-control-context", "list-execution-sites",
        "get-execution-site", "get-execution-progress",
        "send-execution-command", "answer-execution-question",
        "interrupt-execution", "stop-execution", "archive-execution",
        "take-over-automation", "return-to-automation", "retry-execution",
    }
    control_tools = {tool.name: tool for tool in control.tools}
    for name in (
        "send-execution-command", "answer-execution-question", "interrupt-execution",
        "stop-execution", "take-over-automation", "return-to-automation",
        "retry-execution",
    ):
        text = control_tools[name].description.lower()
        assert "current" in text or "explicit" in text
    for name in (
        "stop-execution", "archive-execution", "take-over-automation",
        "return-to-automation", "retry-execution",
    ):
        assert "clear confirmation" in control_tools[name].description.lower()


async def check_mcp_delegation() -> None:
    class Runtime:
        def __init__(self): self.calls = []
        def get_execution_site(self, site_ref):
            self.calls.append(("get", site_ref))
            return {"site_ref": site_ref, "control": {"supported_actions": ["inspect"]}}

    class Execution:
        def __init__(self): self.calls = []
        def send_site_command(self, site_ref, message, **command):
            self.calls.append((site_ref, message, command))
            return {"state": "accepted", "site_ref": site_ref}

    runtime, execution = Runtime(), Execution()
    api = SystemAPI(compile_parts(
        name="hands-control-card-test", roots=(HandsRole,),
        channels=SimpleNamespace(
            runtime_center_api=runtime, task_execution_api=execution,
        ),
    ).disclosure)
    ref = "session://omnigent/session-1"
    site = await api.invoke_read_only(
        "hands/execution-control/get-execution-site", {"site_ref": ref},
    )
    assert site["site_ref"] == ref and runtime.calls == [("get", ref)]
    sent = await api.invoke(
        "hands/execution-control/send-execution-command",
        {"site_ref": ref, "message": "continue", "idempotency_key": "run:tool"},
    )
    assert sent["state"] == "accepted"
    assert execution.calls == [(ref, "continue", {
        "idempotency_key": "run:tool",
        "expected_control_revision": None,
        "interrupt": False,
    })]


def main() -> int:
    check()
    asyncio.run(check_mcp_delegation())
    print("Hands control cards: remote-only purpose and anti-detour guidance pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
