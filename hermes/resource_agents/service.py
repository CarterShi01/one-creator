"""Shared lifecycle and receipt storage for API-only Hermes instances."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import threading
import uuid

from aiohttp import web
from gateway.platforms.api_server import APIServerAdapter

from .execution_budget import ExecutionBudget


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
        self._successful_tools_by_run: dict[str, set[str]] = {}
        self.discovered_mcp_tools: tuple[str, ...] = ()
        self.execution_budget = ExecutionBudget(
            self.state / "execution-budget.json",
            max_active=int(os.environ.get("HERMES_RESOURCE_MAX_ACTIVE_RUNS", "2")),
            interactive_reserve=int(os.environ.get("HERMES_RESOURCE_INTERACTIVE_RESERVE", "1")),
            daily_starts=int(os.environ.get("HERMES_RESOURCE_DAILY_START_LIMIT", "48")),
            daily_tokens=int(os.environ.get("HERMES_RESOURCE_DAILY_TOKEN_LIMIT", "400000")),
        )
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
            required = self.required_completion_tool_prefixes()
            successful = self._successful_tools_by_run.get(run_id, set())
            if status == "completed" and required and not any(
                    tool.startswith(required) for tool in successful):
                status = "failed"
                fields.update(
                    error="pipeline_progress_missing",
                    completion_contract={
                        "status": "failed",
                        "reason": "A successful authoritative tool call is required",
                        "required_tool_prefixes": list(required),
                        "successful_tools": sorted(successful),
                    },
                    last_event="run.failed",
                )
            row = super()._set_run_status(run_id, status, **fields)
            temporary = self.state / (run_id + ".tmp")
            temporary.write_text(json.dumps(row, ensure_ascii=False))
            temporary.replace(self.state / (run_id + ".json"))
            if status in {"completed", "failed", "cancelled", "interrupted"}:
                self.execution_budget.complete(run_id, status, row.get("usage"))
                self._successful_tools_by_run.pop(run_id, None)
            return row

    def _make_run_tool_callbacks(self, run_id, loop):
        """Track exact successful tool completions for instance contracts."""
        started, completed = super()._make_run_tool_callbacks(run_id, loop)

        def _completed(tool_call_id, tool_name, arguments, result):
            try:
                from agent.tool_executor import _detect_tool_failure
                is_error, _ = _detect_tool_failure(str(tool_name or "tool"), result)
            except Exception:
                is_error = False
            if not is_error:
                with self._receipt_lock:
                    self._successful_tools_by_run.setdefault(run_id, set()).add(
                        str(tool_name or "tool"))
            return completed(tool_call_id, tool_name, arguments, result)

        return started, _completed

    def validate_run(self, body: dict) -> tuple[bool, str]:
        """Instance bindings validate resource IDs, workspace and tool scope."""
        raise NotImplementedError

    def required_toolsets(self) -> frozenset[str]:
        """Dynamic toolsets that must resolve before this instance accepts work."""
        return frozenset()

    def required_completion_tool_prefixes(self) -> tuple[str, ...]:
        """Successful authoritative tools required before a run may complete."""
        return ()

    def tool_plane(self) -> dict:
        from tools.registry import registry

        aliases = registry.get_registered_toolset_aliases()
        rows = {}
        for name in sorted(self.required_toolsets()):
            canonical = aliases.get(name, name)
            names = registry.get_tool_names_for_toolset(canonical)
            rows[name] = {
                "status": "ready" if names else "unavailable",
                "tool_count": len(names),
            }
        return rows

    def runtime_ready(self) -> tuple[bool, str]:
        unavailable = [name for name, row in self.tool_plane().items()
                       if row["status"] != "ready"]
        if unavailable:
            return False, "required toolsets are unavailable: " + ", ".join(unavailable)
        return True, "ready"

    async def _handle_runs(self, request):
        auth = self._check_auth(request)
        if auth is not None:
            return auth
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "invalid JSON"}, status=400)
        ready, readiness_detail = self.runtime_ready()
        if not ready:
            return web.json_response({"error": "resource_tool_plane_unavailable",
                                      "reason": readiness_detail,
                                      "tool_plane": self.tool_plane()}, status=503)
        valid, detail = self.validate_run(body)
        if not valid:
            return web.json_response({"error": detail}, status=400)
        for ident in list(self._run_streams):
            if self._run_statuses.get(ident, {}).get("status") in {
                    "completed", "failed", "cancelled", "interrupted"}:
                self._run_streams.pop(ident, None)
                self._run_streams_created.pop(ident, None)
        pending_ref = "admission_" + uuid.uuid4().hex
        workload = "background" if (body.get("metadata") or {}).get("workload") == "background" else "interactive"
        admitted, reason = self.execution_budget.admit(pending_ref, workload)
        if not admitted:
            return web.json_response({"error": "resource_budget_exhausted",
                                      "reason": reason,
                                      "budget": self.execution_budget.snapshot()}, status=429)
        try:
            response = await super()._handle_runs(request)
        except BaseException:
            self.execution_budget.complete(pending_ref, "rejected")
            raise
        if response.status != 202:
            self.execution_budget.complete(pending_ref, "rejected")
            return response
        try:
            run_id = str(json.loads(response.body or b"{}").get("run_id") or "")
        except (AttributeError, json.JSONDecodeError):
            run_id = ""
        if not run_id:
            self.execution_budget.complete(pending_ref, "rejected")
            return response
        self.execution_budget.rebind(pending_ref, run_id)
        current = self._run_statuses.get(run_id) or {}
        if current.get("status") in {"completed", "failed", "cancelled", "interrupted"}:
            self.execution_budget.complete(run_id, current["status"], current.get("usage"))
        return response

    def instance_routes(self) -> list[tuple[str, str, object]]:
        return []

    async def connect(self):
        if not self._api_key:
            return False
        # api_server is not one of Hermes' stock startup entry points, so it
        # must perform the MCP discovery that gateway/CLI normally perform.
        # Without this, configured MCP names resolve to an empty toolset and
        # the model falls back to probing internal HTTP with shell tools.
        from tools.mcp_tool import discover_mcp_tools
        self.discovered_mcp_tools = tuple(await asyncio.to_thread(discover_mcp_tools))
        self._app = web.Application(client_max_size=1_000_000)
        routes = [
            ("GET", "/health", self._handle_health),
            ("GET", "/v1/capabilities", self._handle_capabilities),
            ("GET", "/v1/toolsets", self._handle_toolsets),
            ("GET", "/v1/resource-usage", self._handle_resource_usage),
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
        from cron.jobs import get_due_jobs
        from cron.scheduler import tick
        while True:
            due = await asyncio.to_thread(get_due_jobs)
            if due:
                ref = "cron_" + uuid.uuid4().hex
                admitted, _reason = self.execution_budget.admit(ref, "background")
                if admitted:
                    try:
                        count = await asyncio.to_thread(tick, False)
                        self.execution_budget.complete(ref, "completed", jobs=count)
                    except asyncio.CancelledError:
                        self.execution_budget.complete(ref, "interrupted")
                        raise
                    except Exception:
                        self.execution_budget.complete(ref, "failed")
            await asyncio.sleep(60)

    async def _handle_resource_usage(self, request):
        auth = self._check_auth(request)
        if auth is not None:
            return auth
        return web.json_response({"budget": self.execution_budget.snapshot()})

    async def disconnect(self):
        for agent in list(self._active_run_agents.values()):
            agent.interrupt("Hermes resource instance shutting down")
        await self.cancel_background_tasks()
        await super().disconnect()


__all__ = ["ResourceAgentApi"]
