"""Persistent, isolated Hermes instance for unattended scheduled work."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import signal
import shutil
import tempfile
import uuid

from aiohttp import web
from gateway.config import PlatformConfig

from hermes.resource_agents import ResourceAgentApi
from hermes.instances.contexture_surface import validate_contexture_surface
from hermes.instances.cron.domain import CronError

from hermes.instances.cron.backend import NativeScheduleBackend


_TOOLS = frozenset({"oc-app", "web"})
_LEGACY_CONTEXTURE_HEADER = '      Contexture-Roots: "team,work"'
_PRE_PROJECT_READ_CONTEXTURE_HEADER = '      Contexture-Select: "team,work"'
_CURRENT_CONTEXTURE_HEADER = (
    '      Contexture-Select: "team,work,project/resource/read"'
)
_LEGACY_CONTEXTURE_TOOLS = (
    "      include: [contexture_discover, contexture_open, "
    "contexture_invoke_read_only, contexture_invoke]"
)
_CURRENT_CONTEXTURE_TOOLS = (
    "      include: [contexture_discover, contexture_inspect, contexture_open, "
    "contexture_invoke_read_only, contexture_invoke]"
)


def _migrate_instance_profile(path: Path) -> None:
    """Upgrade the one known durable Cron profile contract in place.

    Cron Home deliberately survives image and source upgrades.  Older Homes
    therefore need bounded migrations when the public MCP surface evolves;
    otherwise a previously valid deployment can enter a restart loop after an
    upgrade and repeatedly disturb the host network.
    """

    text = path.read_text(encoding="utf-8")
    updated = text.replace(
        _LEGACY_CONTEXTURE_HEADER, _CURRENT_CONTEXTURE_HEADER, 1,
    ).replace(
        _PRE_PROJECT_READ_CONTEXTURE_HEADER, _CURRENT_CONTEXTURE_HEADER, 1,
    ).replace(
        _LEGACY_CONTEXTURE_TOOLS, _CURRENT_CONTEXTURE_TOOLS, 1,
    )
    if updated == text:
        return
    descriptor, temporary = tempfile.mkstemp(
        prefix=".config.yaml.", suffix=".tmp", dir=path.parent,
    )
    temporary_path = Path(temporary)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(updated)
            handle.flush()
            os.fsync(handle.fileno())
        temporary_path.chmod(0o600)
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)


def ensure_instance_home(home: Path) -> Path:
    """Seed only public config; credentials arrive through dedicated env vars."""
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = home / "config.yaml"
    if not target.exists():
        source = Path("/one-creator/hermes/instances/cron/config.example.yaml")
        shutil.copyfile(source, target)
        target.chmod(0o600)
    else:
        _migrate_instance_profile(target)
    return target


def load_instance_environment(home: Path) -> tuple[Path, ...]:
    from hermes.mock_bootstrap import guarded_home_environment
    guarded = guarded_home_environment(home)
    if guarded is not None:
        if not os.environ.get("HERMES_MODEL_API_KEY"):
            raise RuntimeError("Cron mock model credential missing")
        return guarded
    from hermes_cli.env_loader import load_hermes_dotenv

    loaded = tuple(load_hermes_dotenv(hermes_home=home))
    if not os.environ.get("HERMES_MODEL_API_KEY"):
        raise RuntimeError("Cron Hermes Home is missing HERMES_MODEL_API_KEY")
    return loaded


def validate_instance_profile(home: Path) -> Path:
    import yaml

    path = Path(home) / "config.yaml"
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise RuntimeError(f"Cron Hermes profile is unreadable: {path}") from exc
    if not isinstance(value, dict):
        raise RuntimeError("Cron Hermes profile must be a YAML mapping")
    toolsets = value.get("platform_toolsets") or {}
    for platform in ("api_server", "cron"):
        if set(toolsets.get(platform) or []) != _TOOLS:
            raise RuntimeError(f"Cron Hermes {platform} toolsets must be exactly oc-app and web")
    servers = value.get("mcp_servers") or {}
    oc_app = servers.get("oc-app")
    validate_contexture_surface(
        oc_app,
        selection="team,work,project/resource/read",
        instance="Cron",
    )
    agent = value.get("agent") or {}
    if agent.get("tool_use_enforcement") is not True or agent.get("task_completion_guidance") is not True:
        raise RuntimeError("Cron Hermes requires tool and task-completion enforcement")
    memory = value.get("memory") or {}
    if memory.get("memory_enabled") is not False or memory.get("user_profile_enabled") is not False:
        raise RuntimeError("Cron Hermes shared memory and user profile must stay disabled")
    return path


class CronAgentApi(ResourceAgentApi):
    """One process owns the Cron ticker, schedule API, Sessions and outputs."""

    def __init__(self, config, state: Path, *, workspaces: Path = Path("/state/workspaces"),
                 backend=None) -> None:
        self.schedule = backend or NativeScheduleBackend()
        super().__init__(config, state, workspaces=workspaces, enable_cron=True)

    def required_toolsets(self) -> frozenset[str]:
        return frozenset({"oc-app"})

    def validate_run(self, body: dict) -> tuple[bool, str]:
        return False, "Cron Hermes accepts agent work only through scheduled jobs"

    async def _call(self, request, function, *args):
        auth = self._check_auth(request)
        if auth is not None:
            return auth
        try:
            result = await asyncio.to_thread(function, *args)
            if function in {self.schedule.create, self.schedule.update,
                            self.schedule.pause, self.schedule.resume, self.schedule.delete}:
                ident = str(result.get("id") or result.get("job_id") or "")
                if ident:
                    self.reporter.record("definition", ident, {
                        "definition_id": ident,
                        "state": "deleted" if function == self.schedule.delete else "configured",
                        "enabled": bool(result.get("enabled", function != self.schedule.delete)),
                    })
        except CronError as error:
            code = str(getattr(error, "code", "cron-error"))
            status = 404 if code.endswith("not-found") else 409 if code.endswith("already-running") else 400 if code.endswith("invalid") else 503
            return web.json_response({"ok": False, "error": {"code": code, "message": str(error)}}, status=status)
        except (TypeError, ValueError, json.JSONDecodeError) as error:
            return web.json_response({"ok": False, "error": {"code": "cron-invalid", "message": str(error)}}, status=400)
        except Exception as error:
            return web.json_response({"ok": False, "error": {
                "code": "schedule-provider-unavailable",
                "message": f"provider failed: {type(error).__name__}"}}, status=503)
        return web.json_response({"ok": True, "result": result})

    async def identity(self, request):
        auth = self._check_auth(request)
        if auth is not None:
            return auth
        return web.json_response({
            "provider": "hermes-cron", "engine": "hermes", "instance_id": "cron",
            "resource_kind": "automation", "lifecycle": "persistent", "api_only": True,
            "resident": False, "home_scope": "cron", "mode": "scheduled-work",
            "ticker": self.cron_status(), "tool_plane": self.tool_plane(),
            "execution_budget": self.execution_budget.snapshot(),
        })

    async def readiness(self, _request):
        ready, detail = self.runtime_ready()
        ticker = self.cron_status()
        healthy = ready and ticker["alive"]
        return web.json_response({"ok": healthy, "instance_id": "cron",
            "ticker_alive": ticker["alive"], "tool_plane": self.tool_plane(),
            "detail": detail}, status=200 if healthy else 503)

    async def list_schedules(self, request):
        return await self._call(request, self.schedule.list_jobs)

    async def create_schedule(self, request):
        body = await request.json()
        return await self._call(request, self.schedule.create, body.get("prompt"),
            body.get("schedule"), body.get("name"), body.get("deliver"),
            body.get("skills"), body.get("model"), body.get("provider"))

    async def schedule_status(self, request):
        job_id = request.query.get("job_id")
        if job_id:
            return await self._call(request, self.schedule.status, job_id)

        def overall():
            return {**self.schedule.status(None), "provider": "hermes-cron",
                    "instance_id": "cron", "lifecycle": "persistent",
                    "ticker": self.cron_status(), "timezone": os.environ.get("TZ", "")}
        return await self._call(request, overall)

    async def detail(self, request):
        return await self._call(request, self.schedule.detail, request.match_info["job_id"])

    async def update(self, request):
        body = await request.json()
        return await self._call(request, self.schedule.update, request.match_info["job_id"], body.get("updates") or {})

    async def delete(self, request):
        return await self._call(request, self.schedule.delete, request.match_info["job_id"])

    async def runs(self, request):
        return await self._call(request, self.schedule.runs, request.match_info["job_id"],
            request.query.get("offset", "0"), request.query.get("limit", "50"))

    async def output(self, request):
        return await self._call(request, self.schedule.run_output,
            request.match_info["job_id"], request.match_info["filename"])

    async def pause(self, request):
        body = await request.json() if request.can_read_body else {}
        return await self._call(request, self.schedule.pause, request.match_info["job_id"], body.get("reason"))

    async def resume(self, request):
        return await self._call(request, self.schedule.resume, request.match_info["job_id"])

    async def run_now(self, request):
        auth = self._check_auth(request)
        if auth is not None:
            return auth
        job_id = request.match_info["job_id"]
        budget_ref = "manual_cron_" + uuid.uuid4().hex
        admitted, reason = self.execution_budget.admit(budget_ref, "background")
        if not admitted:
            return web.json_response({"ok": False, "error": {
                "code": "cron-budget-exhausted", "message": reason}}, status=429)
        response = await self._call(request, self.schedule.run_now, job_id)
        if response.status != 200:
            self.execution_budget.complete(budget_ref, "rejected")
            return response
        tracker = asyncio.create_task(self._track_manual_run(job_id, budget_ref))
        self._background_tasks.add(tracker)
        tracker.add_done_callback(self._background_tasks.discard)
        return response

    async def _track_manual_run(self, job_id: str, budget_ref: str) -> None:
        try:
            while (await asyncio.to_thread(self.schedule.status, job_id)).get("running_here"):
                await asyncio.sleep(0.5)
            detail = await asyncio.to_thread(self.schedule.detail, job_id)
            history = await asyncio.to_thread(self.schedule.runs, job_id, 0, 1)
            rows = history.get("runs") or []
            usage = rows[0].get("usage") if rows else None
            success = str(detail.get("last_status") or "").lower() in {
                "ok", "success", "completed", "silent", "no_change"}
            self.execution_budget.complete(budget_ref, "completed" if success else "failed", usage)
        except asyncio.CancelledError:
            self.execution_budget.complete(budget_ref, "interrupted")
            raise
        except Exception:
            self.execution_budget.complete(budget_ref, "failed")

    def instance_routes(self) -> list[tuple[str, str, object]]:
        return [
            ("GET", "/health/ready", self.readiness),
            ("GET", "/cron/identity", self.identity),
            ("GET", "/v1/schedules", self.list_schedules),
            ("POST", "/v1/schedules", self.create_schedule),
            ("GET", "/v1/schedules/status", self.schedule_status),
            ("GET", "/v1/schedules/{job_id}", self.detail),
            ("PATCH", "/v1/schedules/{job_id}", self.update),
            ("DELETE", "/v1/schedules/{job_id}", self.delete),
            ("GET", "/v1/schedules/{job_id}/runs", self.runs),
            ("GET", "/v1/schedules/{job_id}/outputs/{filename}", self.output),
            ("POST", "/v1/schedules/{job_id}/pause", self.pause),
            ("POST", "/v1/schedules/{job_id}/resume", self.resume),
            ("POST", "/v1/schedules/{job_id}/run", self.run_now),
        ]

    def _http_route_table(self):
        allowed = {("GET", "/health"), ("GET", "/v1/capabilities"),
                   ("GET", "/v1/toolsets"), ("GET", "/v1/resource-usage")}
        return [row for row in super()._http_route_table()
                if (row[0], row[1]) in allowed or row[1] in {"/health/ready", "/cron/identity"}
                or row[1].startswith("/v1/schedules")]


async def main():
    if os.environ.get("HERMES_HOME") != "/state/home":
        raise RuntimeError("Cron Hermes requires its own /state/home")
    home = Path(os.environ["HERMES_HOME"])
    ensure_instance_home(home)
    load_instance_environment(home)
    validate_instance_profile(home)
    # Startup is never an ownership reconciliation operation. The owner may
    # explicitly run system_jobs.reconcile separately after reviewing its diff.
    config = PlatformConfig(enabled=True, extra={
        "host": "0.0.0.0", "port": 8645, "key": os.environ["OC_CRON_HERMES_KEY"],
    })
    adapter = CronAgentApi(config, Path("/state/receipts"))
    if not await adapter.connect():
        raise RuntimeError("Cron Hermes API did not start")
    stop = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    await stop.wait()
    await adapter.disconnect()


if __name__ == "__main__":
    asyncio.run(main())


__all__ = ["CronAgentApi", "ensure_instance_home", "load_instance_environment",
           "validate_instance_profile"]
