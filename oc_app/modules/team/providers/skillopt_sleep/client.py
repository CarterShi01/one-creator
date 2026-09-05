"""MCP client binding for the allowlisted SkillOpt-Sleep provider."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path


class SkillOptSleepMCPProvider:
    name = "skillopt-sleep"

    def __init__(self, *, python: str | None = None, module: str | None = None) -> None:
        self.python = python or os.environ.get("OC_SKILLOPT_PYTHON") or sys.executable
        self.module = module or "oc_app.modules.team.providers.skillopt_sleep.server"

    def descriptor(self) -> dict:
        installed = importlib.util.find_spec("skillopt_sleep") is not None
        scheduler = "windows-task-scheduler" if os.name == "nt" else "cron"
        scheduler_available = bool(shutil.which("schtasks" if os.name == "nt" else "crontab"))
        return {
            "name": self.name,
            "kind": "internal-mcp-provider",
            "status": "ready" if installed else "unavailable",
            "capabilities": ["skill.evolve", "skill.gate", "skill.stage", "routine.daily"],
            "authority_ceiling": "propose",
            "scheduler": scheduler,
            "scheduler_available": scheduler_available,
            "adopt_exposed": False,
            "mode": "blocking-async", "supports_cancel": False,
            "supports_resume": False, "target_runtime": "isolated-skill-workspace",
        }

    def prepare(self, workspace: Path, *, skill_name: str, body: bytes,
                description: str = "") -> Path:
        target = Path(workspace) / "skills" / skill_name / "SKILL.md"
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        text = body.decode("utf-8")
        header = (
            "---\n"
            f"name: {skill_name}\n"
            f"description: {description or 'OC Contexture Team Skill'}\n"
            "---\n\n"
        )
        temporary = target.with_suffix(".tmp")
        temporary.write_text(header + text.lstrip(), encoding="utf-8")
        temporary.replace(target)
        return target

    async def _call(self, name: str, arguments: dict) -> dict:
        from mcp import ClientSession
        from mcp.client.stdio import StdioServerParameters, stdio_client

        environment = dict(os.environ)
        async with stdio_client(StdioServerParameters(
            command=self.python, args=["-m", self.module], env=environment,
            cwd=Path(__file__).resolve().parents[5],
        )) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                result = await session.call_tool(name, arguments, read_timeout_seconds=3660)
        payload = (getattr(result, "structuredContent", None)
                   or getattr(result, "structured_content", None))
        if not isinstance(payload, dict):
            for item in getattr(result, "content", []) or []:
                try:
                    candidate = json.loads(str(getattr(item, "text", "")))
                except (TypeError, ValueError):
                    continue
                if isinstance(candidate, dict):
                    payload = candidate
                    break
        if bool(getattr(result, "isError", False) or getattr(result, "is_error", False)):
            raise RuntimeError(str((payload or {}).get("detail") or "SkillOpt MCP failed"))
        if not isinstance(payload, dict):
            raise RuntimeError("SkillOpt MCP returned no structured result")
        return payload

    @staticmethod
    def _arguments(*, workspace: Path, target: Path | None = None,
                   tasks_file: Path | None = None, backend: str = "mock",
                   model: str = "", max_tasks: int = 40,
                   edit_budget: int = 4) -> dict:
        value = {
            "project": os.fspath(workspace), "backend": backend,
            "model": model, "max_tasks": max_tasks, "edit_budget": edit_budget,
            "tasks_file": os.fspath(tasks_file) if tasks_file else None,
        }
        if target is not None:
            value["target_skill_path"] = os.fspath(target)
        return value

    async def run(self, *, workspace: Path, target: Path, tasks_file: Path | None,
                  backend: str, model: str, max_tasks: int,
                  edit_budget: int, dry_run: bool) -> dict:
        args = self._arguments(
            workspace=workspace, target=target, tasks_file=tasks_file,
            backend=backend, model=model, max_tasks=max_tasks, edit_budget=edit_budget,
        )
        args["dry_run"] = dry_run
        return await self._call("evolve_skill", args)

    async def history(self, *, workspace: Path, limit: int = 30) -> list[dict]:
        payload = await self._call("skill_history", {
            "project": os.fspath(workspace), "limit": limit,
        })
        return list(payload.get("runs") or [])

    async def schedule(self, *, workspace: Path, target: Path,
                       tasks_file: Path | None, backend: str, model: str,
                       max_tasks: int, edit_budget: int,
                       hour: int, minute: int) -> dict:
        args = self._arguments(
            workspace=workspace, target=target, tasks_file=tasks_file,
            backend=backend, model=model, max_tasks=max_tasks, edit_budget=edit_budget,
        )
        args.update({"hour": hour, "minute": minute})
        return await self._call("schedule_skill", args)

    async def unschedule(self, *, workspace: Path) -> dict:
        return await self._call("unschedule_skill", {"project": os.fspath(workspace)})


__all__ = ["SkillOptSleepMCPProvider"]
