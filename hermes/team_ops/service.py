"""Independent API-only Hermes runtime for Team capability operations.

It shares the pinned Hermes installation, but has its own Home, credentials,
Sessions and workspaces. OC App remains the business authority through MCP.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import re
import signal
import sys
import tempfile
import threading

from aiohttp import web
from gateway.config import PlatformConfig
from gateway.platforms.api_server import APIServerAdapter


_TASK = re.compile(r"ta_[a-f0-9]{24}")
_SESSION = re.compile(r"oc_team_ta_[a-f0-9]{24}")
_TOOLS = frozenset({"oc-app", "web", "browser", "file", "terminal",
                    "code_execution", "vision"})


class TeamAgentApi(APIServerAdapter):
    _MAX_CONCURRENT_RUNS = 2

    def __init__(self, config, state: Path, *, workspaces: Path = Path("/state/workspaces")):
        self.state, self.workspaces = state, workspaces
        self.state.mkdir(parents=True, exist_ok=True)
        self.workspaces.mkdir(parents=True, exist_ok=True)
        self._receipt_lock = threading.RLock()
        super().__init__(config)
        for path in self.state.glob("run_*.json"):
            row = json.loads(path.read_text())
            if row.get("status") not in {"completed", "failed", "cancelled", "interrupted"}:
                row.update(status="interrupted", error="Team Hermes restarted before this turn completed")
                path.write_text(json.dumps(row))
            self._run_statuses[row["run_id"]] = row

    def _set_run_status(self, run_id, status, **fields):
        with self._receipt_lock:
            row = super()._set_run_status(run_id, status, **fields)
            temporary = self.state / (run_id + ".tmp")
            temporary.write_text(json.dumps(row, ensure_ascii=False))
            temporary.replace(self.state / (run_id + ".json"))
            return row

    async def _handle_runs(self, request):
        auth = self._check_auth(request)
        if auth is not None:
            return auth
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "invalid JSON"}, status=400)
        metadata = body.get("metadata")
        task_id = metadata.get("team_task_id") if isinstance(metadata, dict) else ""
        session_id = body.get("session_id")
        expected_workspace = str(self.workspaces / str(task_id))
        if (not isinstance(task_id, str) or not _TASK.fullmatch(task_id)
                or not isinstance(session_id, str) or not _SESSION.fullmatch(session_id)
                or session_id != "oc_team_" + task_id
                or body.get("source") != "oc-team-ops"
                or body.get("workspace") != expected_workspace
                or not isinstance(body.get("input"), str) or not 1 <= len(body["input"]) <= 4000
                or not isinstance(body.get("toolsets"), list)
                or any(tool not in _TOOLS for tool in body["toolsets"])):
            return web.json_response({"error": "Team runtime accepts only scoped capability-building turns"}, status=400)
        Path(expected_workspace).mkdir(parents=True, exist_ok=True, mode=0o700)
        for ident in list(self._run_streams):
            if self._run_statuses.get(ident, {}).get("status") in {"completed", "failed", "cancelled", "interrupted"}:
                self._run_streams.pop(ident, None)
                self._run_streams_created.pop(ident, None)
        # Rebuild the request because aiohttp's body has already been consumed.
        request["oc_team_body"] = body
        return await super()._handle_runs(request)

    async def discovery(self, request):
        auth = self._check_auth(request)
        if auth is not None:
            return auth
        body = await request.json()
        if not isinstance(body, dict) or body.get("operation") not in {"search", "fetch"}:
            return web.json_response({"error": "operation is not allowed"}, status=400)
        if body["operation"] == "search" and (not isinstance(body.get("query"), str) or len(body["query"]) > 300):
            return web.json_response({"error": "invalid search query"}, status=400)
        if body["operation"] == "fetch" and (body.get("source") not in {
                "official", "github", "skills-sh", "clawhub", "claude-marketplace", "lobehub", "hermes-index"}
                or not isinstance(body.get("identifier"), str) or len(body["identifier"]) > 2048):
            return web.json_response({"error": "invalid source"}, status=400)
        with tempfile.TemporaryDirectory(prefix="team-hub-") as home:
            environment = {key: value for key, value in os.environ.items()
                           if key in {"PATH", "PYTHONPATH", "LANG", "SSL_CERT_FILE", "SSL_CERT_DIR"}}
            environment["HERMES_HOME"] = home
            process = await asyncio.create_subprocess_exec(sys.executable,
                str(Path(__file__).with_name("hub_bridge.py")), cwd=home, env=environment,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL)
            try:
                output, _ = await asyncio.wait_for(process.communicate(json.dumps(body).encode()), 90)
            except BaseException:
                if process.returncode is None:
                    process.kill()
                await process.wait()
                raise
            if process.returncode or len(output) > 2_000_000:
                return web.json_response({"error": "Hub source failed"}, status=502)
            return web.Response(body=output, content_type="application/json")

    async def identity(self, request):
        auth = self._check_auth(request)
        if auth is not None:
            return auth
        return web.json_response({"provider": "hermes-team-ops", "resident": False,
            "home_scope": "team-ops", "api_only": True, "mode": "capability-collaboration"})

    async def connect(self):
        if not self._api_key:
            return False
        self._app = web.Application(client_max_size=1_000_000)
        routes = [
            ("GET", "/health", self._handle_health),
            ("GET", "/v1/capabilities", self._handle_capabilities),
            ("GET", "/team/identity", self.identity),
            ("POST", "/team/discovery", self.discovery),
            ("GET", "/api/jobs", self._handle_list_jobs),
            ("POST", "/api/jobs", self._handle_create_job),
            ("GET", "/api/jobs/{job_id}", self._handle_get_job),
            ("PATCH", "/api/jobs/{job_id}", self._handle_update_job),
            ("DELETE", "/api/jobs/{job_id}", self._handle_delete_job),
            ("POST", "/api/jobs/{job_id}/pause", self._handle_pause_job),
            ("POST", "/api/jobs/{job_id}/resume", self._handle_resume_job),
            ("POST", "/api/jobs/{job_id}/run", self._handle_run_job),
            ("GET", "/api/sessions", self._handle_list_sessions),
            ("POST", "/api/sessions", self._handle_create_session),
            ("GET", "/api/sessions/{session_id}", self._handle_get_session),
            ("PATCH", "/api/sessions/{session_id}", self._handle_patch_session),
            ("GET", "/api/sessions/{session_id}/messages", self._handle_session_messages),
            ("POST", "/v1/runs", self._handle_runs),
            ("GET", "/v1/runs/{run_id}", self._handle_get_run),
            ("GET", "/v1/runs/{run_id}/events", self._handle_run_events),
            ("POST", "/v1/runs/{run_id}/messages", self._handle_run_message),
            ("POST", "/v1/runs/{run_id}/stop", self._handle_stop_run),
            ("POST", "/v1/runs/{run_id}/approval", self._handle_run_approval),
            ("POST", "/v1/runs/{run_id}/clarifications/{clarify_id}/respond", self._handle_run_clarify),
        ]
        for method, path, handler in routes:
            self._app.router.add_route(method, path, handler)
        sweep = asyncio.create_task(self._sweep_orphaned_runs())
        self._background_tasks.add(sweep)
        sweep.add_done_callback(self._background_tasks.discard)
        ticker = asyncio.create_task(self._cron_ticker())
        self._background_tasks.add(ticker)
        ticker.add_done_callback(self._background_tasks.discard)
        self._runner = web.AppRunner(self._app)
        await self._runner.setup()
        self._site = web.TCPSite(self._runner, self._host, self._port)
        await self._site.start()
        self._mark_connected()
        return True

    async def _cron_ticker(self):
        from cron.scheduler import tick
        while True:
            await asyncio.to_thread(tick, False)
            await asyncio.sleep(60)

    async def disconnect(self):
        for agent in list(self._active_run_agents.values()):
            agent.interrupt("Team Hermes shutting down")
        await self.cancel_background_tasks()
        await super().disconnect()


async def main():
    if os.environ.get("HERMES_HOME") != "/state/home":
        raise RuntimeError("Team Hermes requires its own /state/home")
    config = PlatformConfig(enabled=True, extra={"host": "0.0.0.0", "port": 8644,
        "key": os.environ["OC_TEAM_HERMES_KEY"]})
    adapter = TeamAgentApi(config, Path("/state/receipts"))
    if not await adapter.connect():
        raise RuntimeError("Team Hermes API did not start")
    stop = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    await stop.wait()
    await adapter.disconnect()


if __name__ == "__main__":
    asyncio.run(main())


__all__ = ["TeamAgentApi"]
