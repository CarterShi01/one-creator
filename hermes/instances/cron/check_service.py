"""Exercise the isolated Cron Hermes HTTP contract without model inference."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
import tempfile


class FakeBackend:
    def __init__(self) -> None:
        self.job = {"id": "daily-1", "name": "Daily", "prompt": "Review TeamOps",
                    "schedule": "0 9 * * *", "enabled": True}

    def list_jobs(self): return [dict(self.job)]
    def detail(self, job_id): assert job_id == "daily-1"; return dict(self.job)
    def runs(self, job_id, offset, limit): return {"job_id": job_id, "runs": [], "total": 0, "offset": int(offset), "limit": int(limit)}
    def run_output(self, job_id, filename): return {"job_id": job_id, "filename": filename, "content": "done"}
    def create(self, prompt, schedule, name, deliver, skills, model, provider): self.job.update(prompt=prompt, schedule=schedule, name=name or ""); return dict(self.job)
    def update(self, job_id, updates): self.job.update(updates); return dict(self.job)
    def delete(self, job_id): return {"ok": True, "job_id": job_id}
    def pause(self, job_id, reason): self.job["enabled"] = False; return dict(self.job)
    def resume(self, job_id): self.job["enabled"] = True; return dict(self.job)
    def run_now(self, job_id): return {"ok": True, "job_id": job_id, "status": "running"}
    def status(self, job_id=None): return {"job_id": job_id, "running_here": bool(job_id)}


async def check(root: Path) -> None:
    from aiohttp import ClientSession
    from gateway.config import PlatformConfig
    import tools.mcp_tool as mcp_tool
    from hermes.instances.cron.service import (
        CronAgentApi, ensure_instance_home, validate_instance_profile,
    )
    profile = root / "home/config.yaml"
    current = profile.read_text(encoding="utf-8")
    legacy = current.replace(
        'Contexture-Select: "team,work,project/resource/read"',
        'Contexture-Roots: "team,work"',
    ).replace(
        "contexture_discover, contexture_inspect, contexture_open",
        "contexture_discover, contexture_open",
    )
    profile.write_text(legacy, encoding="utf-8")
    assert ensure_instance_home(root / "home") == profile
    migrated = profile.read_text(encoding="utf-8")
    assert 'Contexture-Select: "team,work,project/resource/read"' in migrated
    assert "Contexture-Roots" not in migrated
    assert "contexture_discover, contexture_inspect, contexture_open" in migrated
    assert validate_instance_profile(root / "home") == root / "home/config.yaml"

    # Homes created after Contexture-Select but before Project Resource reads
    # receive the same bounded migration without widening to the Project role.
    profile.write_text(current.replace(
        'Contexture-Select: "team,work,project/resource/read"',
        'Contexture-Select: "team,work"',
    ), encoding="utf-8")
    assert ensure_instance_home(root / "home") == profile
    migrated = profile.read_text(encoding="utf-8")
    assert 'Contexture-Select: "team,work,project/resource/read"' in migrated
    assert validate_instance_profile(root / "home") == profile

    mcp_tool.discover_mcp_tools = lambda: []
    config = PlatformConfig(enabled=True, extra={"host": "127.0.0.1", "port": 0,
        "key": "cron-test-key-with-at-least-thirty-two-bytes"})
    adapter = CronAgentApi(config, root / "receipts", workspaces=root / "workspaces",
                           backend=FakeBackend())
    await adapter.connect()
    port = adapter._site._server.sockets[0].getsockname()[1]
    headers = {"Authorization": "Bearer cron-test-key-with-at-least-thirty-two-bytes"}
    async with ClientSession(base_url=f"http://127.0.0.1:{port}", headers=headers) as client:
        identity = await (await client.get("/cron/identity")).json()
        assert identity["instance_id"] == "cron" and identity["ticker"]["alive"] is True
        assert (await client.get("/health/ready")).status == 503
        assert (await client.get("/v1/schedules", headers={"Authorization": "Bearer wrong"})).status == 401
        listed = await (await client.get("/v1/schedules")).json()
        assert listed["ok"] is True and listed["result"][0]["id"] == "daily-1"
        made = await (await client.post("/v1/schedules", json={
            "name": "Changed", "schedule": "@daily", "prompt": "Open team/ops"})).json()
        assert made["result"]["name"] == "Changed"
        assert (await client.post("/v1/schedules/daily-1/pause", json={})).status == 200
        assert (await client.post("/v1/schedules/daily-1/resume", json={})).status == 200
        assert (await client.post("/v1/schedules/daily-1/run", json={})).status == 200
        budget = adapter.execution_budget.snapshot()
        assert budget["active"] == 1 and budget["starts"]["background"] == 1
        assert (await client.post("/v1/runs", json={})).status == 404
    await adapter.disconnect()
    budget = adapter.execution_budget.snapshot()
    assert budget["active"] == 0 and budget["recent"][-1]["status"] == "interrupted"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="cron-hermes-check-") as temp:
        root = Path(temp)
        (root / "home").mkdir()
        template = Path(__file__).with_name("config.example.yaml").read_text(encoding="utf-8")
        (root / "home/config.yaml").write_text(template, encoding="utf-8")
        os.environ["HERMES_HOME"] = str(root / "home")
        os.environ["HERMES_MODEL_API_KEY"] = "fixture-router-key"
        asyncio.run(check(root))
    print("Cron Hermes: isolated identity, ticker, Role scope and Schedule API pass")
