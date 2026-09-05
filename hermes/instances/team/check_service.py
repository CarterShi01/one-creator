"""Exercise independent Team Hermes with fake inference and native HTTP state."""

import asyncio
import json
import os
from pathlib import Path
import tempfile
import threading


async def check(root):
    from aiohttp import ClientSession
    from gateway.config import PlatformConfig
    from hermes.instances.team.service import (
        TeamAgentApi, load_instance_environment, register_scope_hook,
        validate_instance_profile,
    )

    config = PlatformConfig(enabled=True, extra={"host": "127.0.0.1", "port": 0,
        "key": "team-test-key-with-at-least-thirty-two-bytes"})
    state, workspaces = root / "receipts", root / "workspaces"
    (root / "home/config.yaml").write_text(
        "mcp_servers:\n  oc-app:\n    url: ${OC_APP_BASE_URL}/mcp\n"
        "    headers:\n      Authorization: Bearer ${OC_TOKEN}\n"
        "    tools:\n      resources: false\n      prompts: false\n"
        "      include: [contexture_open, contexture_invoke_read_only, contexture_invoke]\n"
        "platform_toolsets:\n  api_server: [oc-app, web]\n"
        "  cron: [oc-app, web]\n"
        "agent:\n  tool_use_enforcement: true\n  task_completion_guidance: true\n"
        "hooks:\n  pre_tool_call:\n"
        "  - command: /opt/hermes/.venv/bin/python /one-creator/hermes/instances/team/tool_scope_hook.py\n"
        "    matcher: ^mcp_+oc_app_+.*$\n    timeout: 3\n    fail_closed: true\n"
        "memory:\n  memory_enabled: false\n  user_profile_enabled: false\n"
    )
    (root / "home/.env").write_text("HERMES_MODEL_API_KEY=fixture-router-key\n")
    os.environ.pop("HERMES_MODEL_API_KEY", None)
    assert load_instance_environment(root / "home") == (root / "home/.env",)
    assert os.environ["HERMES_MODEL_API_KEY"] == "fixture-router-key"
    assert validate_instance_profile(root / "home") == root / "home/config.yaml"
    register_scope_hook(root / "home/config.yaml")
    from hermes_cli.plugins import _dispatch_pre_tool_call_hooks
    blocked, _ = _dispatch_pre_tool_call_hooks(
        "mcp__oc_app__contexture_open", {"ref": "project"})
    allowed, _ = _dispatch_pre_tool_call_hooks(
        "mcp__oc_app__contexture_open", {"ref": "team/ops"})
    assert blocked and "Team Hermes" in blocked and allowed is None
    from hermes_cli.config import load_config
    from hermes_cli.tools_config import _get_platform_tools
    loaded_config = load_config()
    assert "oc-app" in _get_platform_tools(loaded_config, "api_server")
    assert loaded_config["agent"]["tool_use_enforcement"] is True
    calls, discovery_calls = [], []
    import tools.mcp_tool as mcp_tool
    mcp_tool.discover_mcp_tools = lambda: discovery_calls.append("oc-app") or []

    class FakeAgent:
        def __init__(self, **kwargs):
            calls.append(kwargs); self.stopped = threading.Event()
            self.session_prompt_tokens = 11
            self.session_completion_tokens = 7
            self.session_total_tokens = 18
        def run_conversation(self, **kwargs):
            if kwargs["user_message"] == "wait": self.stopped.wait(10)
            return {"final_response": "fixture: " + kwargs["user_message"]}
        def interrupt(self, reason): self.stopped.set()

    adapter = TeamAgentApi(config, state, workspaces=workspaces)
    adapter._create_agent = lambda **kwargs: FakeAgent(**kwargs)
    assert await adapter.connect()
    assert discovery_calls == ["oc-app"]
    port = adapter._site._server.sockets[0].getsockname()[1]
    headers = {"Authorization": "Bearer team-test-key-with-at-least-thirty-two-bytes"}
    task = "ta_" + "1" * 24
    session = "oc_team_" + task
    async with ClientSession(base_url=f"http://127.0.0.1:{port}", headers=headers) as client:
        assert (await client.get("/team/identity", headers={"Authorization": "Bearer wrong"})).status == 401
        identity = await (await client.get("/team/identity")).json()
        assert identity["resident"] is False and identity["mode"] == "capability-collaboration"
        assert identity["instance_id"] == "team" and identity["lifecycle"] == "persistent"
        assert identity["tool_plane"]["oc-app"]["status"] == "unavailable"
        assert identity["execution_budget"]["interactive_reserve"] == 1
        scheduled = await client.post("/api/jobs", json={"name": "team-learning:learn_fixture",
            "schedule": "15 3 * * 2", "prompt": "Open team/ops and collect new Session evidence.",
            "deliver": "local"})
        assert scheduled.status == 200
        job_id = (await scheduled.json())["job"]["id"]
        paused = await client.post(f"/api/jobs/{job_id}/pause", json={})
        resumed = await client.post(f"/api/jobs/{job_id}/resume", json={})
        assert paused.status == 200 and resumed.status == 200
        created = await client.post("/api/sessions", json={"id": session, "title": "Build paper skill"})
        assert created.status == 201

        unavailable = await client.post("/v1/runs", json={"input": "inspect",
            "source": "oc-team-ops", "session_id": session,
            "workspace": str(workspaces / task), "toolsets": ["oc-app", "web"],
            "instructions": "Open team/ops", "metadata": {"team_task_id": task}})
        assert unavailable.status == 503
        assert (await unavailable.json())["error"] == "resource_tool_plane_unavailable"
        adapter.tool_plane = lambda: {"oc-app": {"status": "ready", "tool_count": 7}}

        async def turn(message):
            return await client.post("/v1/runs", json={"input": message, "source": "oc-team-ops",
                "session_id": session, "workspace": str(workspaces / task),
                "toolsets": ["oc-app", "web"], "instructions": "Open team/ops",
                "metadata": {"team_task_id": task}})

        bad = await client.post("/v1/runs", json={"input": "bad", "source": "oc-team-ops",
            "session_id": session, "workspace": str(workspaces / task), "toolsets": ["file"],
            "metadata": {"team_task_id": "wrong"}})
        assert bad.status == 400
        first = await turn("inspect")
        assert first.status == 202
        run = (await first.json())["run_id"]
        for _ in range(100):
            row = await (await client.get("/v1/runs/" + run)).json()
            if row["status"] in {"completed", "failed"}: break
            await asyncio.sleep(.05)
        assert row["status"] == "completed" and row["output"] == "fixture: inspect"
        assert row["metadata"]["team_task_id"] == task
        second = await turn("compare candidates")
        assert second.status == 202, "a construction supports multiple continuous turns"
        second_run = (await second.json())["run_id"]
        for _ in range(100):
            second_row = await (await client.get("/v1/runs/" + second_run)).json()
            if second_row["status"] in {"completed", "failed"}: break
            await asyncio.sleep(.05)
        assert second_row["status"] == "completed"
        assert len(calls) == 2 and all(call["session_id"] == session for call in calls)
        waiting = await turn("wait")
        waiting_run = (await waiting.json())["run_id"]
        for _ in range(100):
            waiting_row = await (await client.get("/v1/runs/" + waiting_run)).json()
            if waiting_row["status"] == "running": break
            await asyncio.sleep(.01)
        background = await client.post("/v1/runs", json={"input": "background",
            "source": "oc-team-ops", "session_id": session,
            "workspace": str(workspaces / task), "toolsets": ["oc-app"],
            "instructions": "Open team/ops",
            "metadata": {"team_task_id": task, "workload": "background"}})
        assert background.status == 429
        denied = await background.json()
        assert denied["reason"] == "interactive-capacity-reserved"
        assert (await client.post(f"/v1/runs/{waiting_run}/stop", json={})).status == 200
        for _ in range(100):
            waiting_row = await (await client.get("/v1/runs/" + waiting_run)).json()
            if waiting_row["status"] in {"cancelled", "completed", "failed"}: break
            await asyncio.sleep(.02)
        usage = await (await client.get("/v1/resource-usage")).json()
        assert usage["budget"]["confirmed_tokens"] >= 36
        assert usage["budget"]["starts"]["interactive"] == 3
    await adapter.disconnect()
    fake = {"run_id": "run_crash", "status": "running", "metadata": {"team_task_id": task}}
    (state / "run_crash.json").write_text(json.dumps(fake))
    restored = TeamAgentApi(config, state, workspaces=workspaces)
    assert restored._run_statuses["run_crash"]["status"] == "interrupted"
    await restored.disconnect()
    # v0.21 resolves the fixed Team toolset from platform_toolsets.api_server.
    # The request still carries workspace/toolsets for fail-closed validation,
    # but no OC patch mutates upstream AIAgent construction.
    assert all(call["session_id"] == session for call in calls)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="team-api-check-") as temp:
        root = Path(temp); (root / "home").mkdir()
        os.environ["HERMES_HOME"] = str(root / "home")
        asyncio.run(check(root))
    print("Team Hermes: auth, isolated Home/workspace, continuous record session and restart receipts pass")
