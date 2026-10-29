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
        "open the execution-control child",
        "do not list sessions",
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
        "message has supplied an explicit owner ref",
        "automatic execution",
        "clear confirmation",
        "fresh read of owner truth",
    ):
        assert phrase in control_card, (
            f"Execution Control Role card lost required boundary: {phrase}"
        )
    assert {tool.name for tool in control.tools} == {
        "list-execution-sites",
        "get-execution-site", "get-execution-progress",
        "project-session-options", "start-project-session",
        "send-execution-command", "answer-execution-question",
        "set-execution-collaboration-mode",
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
    assert "same shared authority used by pc and mobile" in control_tools["start-project-session"].description.lower()
    assert "never uses an automation runner" in control_tools["start-project-session"].description.lower()
    assert "structured question" in control_tools["set-execution-collaboration-mode"].description.lower()
    assert "exact supplied site_ref" in control.instructions.lower()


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
        def set_site_collaboration_mode(self, site_ref, mode, **command):
            self.calls.append((site_ref, mode, command))
            return {"state": "applied", "site_ref": site_ref}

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
    mode = await api.invoke(
        "hands/execution-control/set-execution-collaboration-mode",
        {"site_ref": ref, "mode": "plan", "idempotency_key": "run:mode"},
    )
    assert mode["state"] == "applied"
    assert execution.calls[-1] == (ref, "plan", {"idempotency_key": "run:mode"})


async def check_canonical_legacy_redirect() -> None:
    class LegacyHands:
        def session(self, ref):
            raise AssertionError(f"canonical ref leaked to provider: {ref}")

        def send_session_message(self, ref, message, **command):
            raise AssertionError(f"canonical ref leaked to provider: {ref}")

    api = SystemAPI(compile_parts(
        name="hands-canonical-redirect-test", roots=(HandsRole,),
        channels=SimpleNamespace(hands_api=LegacyHands()),
    ).disclosure)
    ref = "session://omnigent/session-1"
    read = await api.invoke_read_only("hands/session-get", {"ref": ref})
    assert read == {
        "schema_version": "oc.execution-control-redirect/1",
        "accepted": False,
        "site_ref": ref,
        "reason": "canonical_site_ref_requires_execution_control",
        "next_role_ref": "hands/execution-control",
        "next_tool_ref": "hands/execution-control/get-execution-site",
        "instruction": (
            "Open hands/execution-control and invoke next_tool_ref with this exact "
            "site_ref. Do not strip, translate, enumerate, or substitute the target."
        ),
    }
    sent = await api.invoke("hands/send-session-message", {
        "ref": ref, "message": "continue", "idempotency_key": "mobile-redirect",
    })
    assert sent["accepted"] is False
    assert sent["next_tool_ref"] == "hands/execution-control/send-execution-command"


async def check_project_session_start() -> None:
    class Runtime:
        def __init__(self): self.started = []
        def runtime_center(self, session_limit=50, project_filter=None):
            assert session_limit == 10
            assert project_filter == "one-creator"
            return {
                "observed_at": "2026-09-20T00:00:00Z", "partial": False,
                "projects": [{"project": "one-creator", "session_ready": True}],
                "resources": {"agents": [{"ref": "codex", "name": "Codex"}], "hosts": []},
                "sessions": [],
            }
        def start_project_session(self, project, workspace_ref, provider_agent_ref, idempotency_key):
            self.started.append((project, workspace_ref, provider_agent_ref, idempotency_key))
            return {
                "site_ref": "session://omnigent/session-1",
                "session": {"ref": "session-1"}, "context": {"project": project},
            }

    class Workspaces:
        def list_workspace_instances(self, **query):
            return {"workspaces": [{"workspace_ref": "workspace://one", "project": query["project"], "eligible": True}]}

    runtime = Runtime()
    api = SystemAPI(compile_parts(
        name="hands-project-session-test", roots=(HandsRole,),
        channels=SimpleNamespace(runtime_center_api=runtime, project_workspace_api=Workspaces()),
    ).disclosure)
    options = await api.invoke_read_only(
        "hands/execution-control/project-session-options", {"project": "one-creator"},
    )
    assert options["workspaces"][0]["workspace_ref"] == "workspace://one"
    started = await api.invoke(
        "hands/execution-control/start-project-session", {
            "project": "one-creator", "workspace_ref": "workspace://one",
            "provider_agent_ref": "codex", "idempotency_key": "mobile-1",
        },
    )
    assert started["session"]["ref"] == "session-1"
    assert started["site_ref"] == "session://omnigent/session-1"
    assert runtime.started == [("one-creator", "workspace://one", "codex", "mobile-1")]


def main() -> int:
    check()
    asyncio.run(check_mcp_delegation())
    asyncio.run(check_canonical_legacy_redirect())
    asyncio.run(check_project_session_start())
    print("Hands control cards: remote-only purpose and anti-detour guidance pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
