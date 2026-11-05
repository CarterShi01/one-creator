"""Shared lifecycle and receipt storage for API-only Hermes instances."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import threading
import time
import uuid

from aiohttp import web
from gateway.platforms.api_server import APIServerAdapter

from .execution_budget import ExecutionBudget
from hermes.reporting import Reporter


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
        self.reporter = Reporter(self.state, os.environ.get("HERMES_INSTANCE", "resource"))
        self._receipt_lock = threading.RLock()
        self.discovered_mcp_tools: tuple[str, ...] = ()
        self._cron_ticker_started_at: float | None = None
        self._cron_last_tick_at: float | None = None
        self._cron_last_due_count = 0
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
                # Persist recovery evidence BEFORE replacing the receipt. A
                # crash retries the same event; acknowledged running survives.
                self._report_recovery(row)
                row.update(status="interrupted",
                           error="Hermes instance restarted before this turn completed")
                temporary = path.with_suffix(".recovery.tmp")
                temporary.write_text(json.dumps(row))
                temporary.replace(path)
            elif row.get("status") == "interrupted":
                self._report_recovery(row)
            self._run_statuses[row["run_id"]] = row

    def _report_recovery(self, row):
        definition = str((row.get("metadata") or {}).get("job_id") or row.get("session_id") or "native")
        from hermes.resident_sender import digest
        self.reporter.record("definition", definition, {"enabled": True, "state": "configured"})
        self.reporter.record("run", str(row["run_id"]),
                             {"definition_id": definition, "status": "interrupted"},
                             event_key="recovery:" + digest(str(row["run_id"])))

    def _set_run_status(self, run_id, status, **fields):
        with self._receipt_lock:
            row = super()._set_run_status(run_id, status, **fields)
            temporary = self.state / (run_id + ".tmp")
            temporary.write_text(json.dumps(row, ensure_ascii=False))
            temporary.replace(self.state / (run_id + ".json"))
            if status in {"completed", "failed", "cancelled", "interrupted"}:
                self.execution_budget.complete(run_id, status, row.get("usage"))
            definition = str((row.get("metadata") or {}).get("job_id") or row.get("session_id") or "native")
            self.reporter.record("definition", definition, {"enabled": True, "state": "configured"})
            facts = {"status": str(status), "definition_id": definition}
            usage = row.get("usage") or {}
            for key in ("input_tokens", "output_tokens", "total_tokens"):
                if isinstance(usage.get(key), int):
                    facts[key] = usage[key]
            self.reporter.record("run", str(run_id), facts)
            return row

    def validate_run(self, body: dict) -> tuple[bool, str]:
        """Instance bindings validate resource IDs, workspace and tool scope."""
        raise NotImplementedError

    def required_toolsets(self) -> frozenset[str]:
        """Dynamic toolsets that must resolve before this instance accepts work."""
        return frozenset()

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

    def _http_route_table(self):
        """Expose the small native surface used by resource workbenches."""
        allowed = {
            ("GET", "/health"),
            ("GET", "/v1/capabilities"),
            ("GET", "/v1/toolsets"),
            ("GET", "/api/jobs"),
            ("POST", "/api/jobs"),
            ("GET", "/api/jobs/{job_id}"),
            ("PATCH", "/api/jobs/{job_id}"),
            ("DELETE", "/api/jobs/{job_id}"),
            ("POST", "/api/jobs/{job_id}/pause"),
            ("POST", "/api/jobs/{job_id}/resume"),
            ("POST", "/api/jobs/{job_id}/run"),
            ("GET", "/api/sessions"),
            ("POST", "/api/sessions"),
            ("GET", "/api/sessions/{session_id}"),
            ("PATCH", "/api/sessions/{session_id}"),
            ("GET", "/api/sessions/{session_id}/messages"),
            ("POST", "/v1/runs"),
            ("GET", "/v1/runs/{run_id}"),
            ("GET", "/v1/runs/{run_id}/events"),
            ("POST", "/v1/runs/{run_id}/approval"),
            ("POST", "/v1/runs/{run_id}/steer"),
            ("POST", "/v1/runs/{run_id}/stop"),
        }
        routes = [row for row in super()._http_route_table()
                  if (row[0], row[1]) in allowed]
        instance_routes = self.instance_routes()
        ready_routes = [] if any(row[1] == "/health/ready" for row in instance_routes) else [
            ("GET", "/health/ready", self._handle_ready)]
        return [*routes,
            *ready_routes,
                ("GET", "/v1/resource-usage", self._handle_resource_usage),
            *instance_routes]

    async def connect(self):
        if not self._api_key:
            return False
        # api_server is not one of Hermes' stock startup entry points, so it
        # must perform the MCP discovery that gateway/CLI normally perform.
        # Without this, configured MCP names resolve to an empty toolset and
        # the model falls back to probing internal HTTP with shell tools.
        from tools.mcp_tool import discover_mcp_tools
        self.discovered_mcp_tools = tuple(await asyncio.to_thread(discover_mcp_tools))
        connected = await super().connect()
        if connected:
            for name, row in self.tool_plane().items():
                self.reporter.record("capability", name,
                                     {"state": row["status"], "tool_count": row["tool_count"]})
            self.reporter.record("connection", "oc-mcp", {
                "state": "discovered" if self.discovered_mcp_tools else "unavailable",
                "protocol": "mcp",
            })
            delivery = asyncio.create_task(self.reporter.drain())
            self._background_tasks.add(delivery)
            delivery.add_done_callback(self._background_tasks.discard)
        if connected and self.enable_cron:
            from hermes.native_reporting import replay_executions
            replay_executions()
            self._cron_ticker_started_at = time.time()
            ticker = asyncio.create_task(self._cron_ticker(), name="hermes-cron-ticker")
            self._background_tasks.add(ticker)
            ticker.add_done_callback(self._background_tasks.discard)
        return connected

    async def _cron_ticker(self):
        from cron.jobs import get_due_jobs
        from cron.scheduler import tick
        from cron import jobs
        previous = {}
        while True:
            # Startup and subsequent native changes are reported as definitions,
            # not only modifications originating in the mock-private HTTP UI.
            current = {}
            for raw in await asyncio.to_thread(jobs.list_jobs, include_disabled=True):
                row = raw if isinstance(raw, dict) else vars(raw)
                ident = str(row.get("id") or "")
                if ident:
                    current[ident] = {"definition_id": ident,
                                      "enabled": bool(row.get("enabled", True)),
                                      "state": str(row.get("state") or "configured")[:128]}
                    if current[ident] != previous.get(ident):
                        self.reporter.record("definition", ident, current[ident])
            for ident in previous.keys() - current.keys():
                self.reporter.record("definition", ident, {"definition_id": ident, "state": "deleted", "enabled": False})
            previous = current
            from hermes.native_reporting import replay_executions
            await asyncio.to_thread(replay_executions)
            due = await asyncio.to_thread(get_due_jobs)
            self._cron_last_tick_at = time.time()
            self._cron_last_due_count = len(due)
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

    def cron_status(self) -> dict:
        """Small health projection; timestamps are evidence, not durable state."""
        return {
            "enabled": self.enable_cron,
            "alive": bool(self._cron_ticker_started_at and any(
                not task.done() and task.get_name() == "hermes-cron-ticker"
                for task in self._background_tasks)),
            "started_at": self._cron_ticker_started_at,
            "last_tick_at": self._cron_last_tick_at,
            "last_due_count": self._cron_last_due_count,
        }

    async def _handle_resource_usage(self, request):
        auth = self._check_auth(request)
        if auth is not None:
            return auth
        return web.json_response({"budget": self.execution_budget.snapshot(),
                      "reporting": self.reporter.snapshot()})

    async def _handle_ready(self, request):
        ready, detail = self.runtime_ready()
        if self.enable_cron:
            ready = ready and self.cron_status()["alive"]
        return web.json_response({"ok": ready, "detail": detail,
                                  "reporting": self.reporter.snapshot()}, status=200 if ready else 503)

    async def disconnect(self):
        for agent in list(self._active_run_agents.values()):
            agent.interrupt("Hermes resource instance shutting down")
        await self.cancel_background_tasks()
        await super().disconnect()


__all__ = ["ResourceAgentApi"]
