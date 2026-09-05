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
    from hermes.instances.team.service import TeamAgentApi

    config = PlatformConfig(enabled=True, extra={"host": "127.0.0.1", "port": 0, "key": "team-test-key"})
    state, workspaces = root / "receipts", root / "workspaces"
    (root / "home/config.yaml").write_text(
        "mcp_servers:\n  oc-app:\n    url: ${OC_APP_BASE_URL}/mcp\n"
        "    headers:\n      Authorization: Bearer ${OC_TOKEN}\n"
        "platform_toolsets:\n  api_server: [oc-app, web, file, terminal]\n"
    )
    from hermes_cli.config import load_config
    from hermes_cli.tools_config import _get_platform_tools
    assert "oc-app" in _get_platform_tools(load_config(), "api_server")
    calls = []

    class FakeAgent:
        def __init__(self, **kwargs): calls.append(kwargs); self.stopped = threading.Event()
        def run_conversation(self, **kwargs):
            if kwargs["user_message"] == "wait": self.stopped.wait(10)
            return {"final_response": "fixture: " + kwargs["user_message"]}
        def interrupt(self, reason): self.stopped.set()

    adapter = TeamAgentApi(config, state, workspaces=workspaces)
    adapter._create_agent = lambda **kwargs: FakeAgent(**kwargs)
    assert await adapter.connect()
    port = adapter._site._server.sockets[0].getsockname()[1]
    headers = {"Authorization": "Bearer team-test-key"}
    task = "ta_" + "1" * 24
    session = "oc_team_" + task
    async with ClientSession(base_url=f"http://127.0.0.1:{port}", headers=headers) as client:
        assert (await client.get("/team/identity", headers={"Authorization": "Bearer wrong"})).status == 401
        identity = await (await client.get("/team/identity")).json()
        assert identity["resident"] is False and identity["mode"] == "capability-collaboration"
        assert identity["instance_id"] == "team" and identity["lifecycle"] == "persistent"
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

        async def turn(message):
            return await client.post("/v1/runs", json={"input": message, "source": "oc-team-ops",
                "session_id": session, "workspace": str(workspaces / task),
                "toolsets": ["oc-app", "file"], "instructions": "Open team/ops",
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
        second = await turn("compare candidates")
        assert second.status == 202, "a construction supports multiple continuous turns"
        second_run = (await second.json())["run_id"]
        for _ in range(100):
            second_row = await (await client.get("/v1/runs/" + second_run)).json()
            if second_row["status"] in {"completed", "failed"}: break
            await asyncio.sleep(.05)
        assert second_row["status"] == "completed"
        assert len(calls) == 2 and all(call["session_id"] == session for call in calls)
    await adapter.disconnect()
    fake = {"run_id": "run_crash", "status": "running", "metadata": {"team_task_id": task}}
    (state / "run_crash.json").write_text(json.dumps(fake))
    restored = TeamAgentApi(config, state, workspaces=workspaces)
    assert restored._run_statuses["run_crash"]["status"] == "interrupted"
    await restored.disconnect()
    assert all(call["working_dir_override"] == str(workspaces / task) for call in calls)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="team-api-check-") as temp:
        root = Path(temp); (root / "home").mkdir()
        os.environ["HERMES_HOME"] = str(root / "home")
        asyncio.run(check(root))
    print("Team Hermes: auth, isolated Home/workspace, continuous record session and restart receipts pass")
