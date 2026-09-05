"""Shared lifecycle and receipt storage for API-only Hermes instances."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
import threading

from aiohttp import web
from gateway.platforms.api_server import APIServerAdapter


class ResourceAgentApi(APIServerAdapter):
    """Extend Hermes' native API without introducing resource business rules."""

    _MAX_CONCURRENT_RUNS = 2

    def __init__(self, config, state: Path, *, workspaces: Path,
                 enable_cron: bool = True) -> None:
        self.state = Path(state)
        self.workspaces = Path(workspaces)
        self.enable_cron = bool(enable_cron)
        self.state.mkdir(parents=True, exist_ok=True)
        self.workspaces.mkdir(parents=True, exist_ok=True)
        self._receipt_lock = threading.RLock()
        super().__init__(config)
        for path in self.state.glob("run_*.json"):
            row = json.loads(path.read_text())
            if row.get("status") not in {"completed", "failed", "cancelled", "interrupted"}:
                row.update(status="interrupted",
                           error="Hermes instance restarted before this turn completed")
                path.write_text(json.dumps(row))
            self._run_statuses[row["run_id"]] = row

    def _set_run_status(self, run_id, status, **fields):
        with self._receipt_lock:
            row = super()._set_run_status(run_id, status, **fields)
            temporary = self.state / (run_id + ".tmp")
            temporary.write_text(json.dumps(row, ensure_ascii=False))
            temporary.replace(self.state / (run_id + ".json"))
            return row

    def validate_run(self, body: dict) -> tuple[bool, str]:
        """Instance bindings validate resource IDs, workspace and tool scope."""
        raise NotImplementedError

    async def _handle_runs(self, request):
        auth = self._check_auth(request)
        if auth is not None:
            return auth
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "invalid JSON"}, status=400)
        valid, detail = self.validate_run(body)
        if not valid:
            return web.json_response({"error": detail}, status=400)
        for ident in list(self._run_streams):
            if self._run_statuses.get(ident, {}).get("status") in {
                    "completed", "failed", "cancelled", "interrupted"}:
                self._run_streams.pop(ident, None)
                self._run_streams_created.pop(ident, None)
        return await super()._handle_runs(request)

    def instance_routes(self) -> list[tuple[str, str, object]]:
        return []

    async def connect(self):
        if not self._api_key:
            return False
        self._app = web.Application(client_max_size=1_000_000)
        routes = [
            ("GET", "/health", self._handle_health),
            ("GET", "/v1/capabilities", self._handle_capabilities),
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
            ("POST", "/v1/runs/{run_id}/clarifications/{clarify_id}/respond",
             self._handle_run_clarify),
            *self.instance_routes(),
        ]
        for method, path, handler in routes:
            self._app.router.add_route(method, path, handler)
        sweep = asyncio.create_task(self._sweep_orphaned_runs())
        self._background_tasks.add(sweep)
        sweep.add_done_callback(self._background_tasks.discard)
        if self.enable_cron:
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
            agent.interrupt("Hermes resource instance shutting down")
        await self.cancel_background_tasks()
        await super().disconnect()


__all__ = ["ResourceAgentApi"]
