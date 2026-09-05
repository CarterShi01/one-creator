"""Isolated Team binding over the shared API-only Hermes host."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import re
import signal
import sys
import tempfile

from aiohttp import web
from gateway.config import PlatformConfig

from hermes.resource_agents import ResourceAgentApi


_TASK = re.compile(r"ta_[a-f0-9]{24}")
_SESSION = re.compile(r"oc_team_ta_[a-f0-9]{24}")
_TOOLS = frozenset({"oc-app", "web"})
_SCOPE_HOOK = "/opt/hermes/.venv/bin/python /one-creator/hermes/instances/team/tool_scope_hook.py"


def load_instance_environment(home: Path) -> tuple[Path, ...]:
    """Load only this instance's Home credentials before config expansion."""
    from hermes_cli.env_loader import load_hermes_dotenv

    loaded = tuple(load_hermes_dotenv(hermes_home=home))
    if not os.environ.get("HERMES_MODEL_API_KEY"):
        raise RuntimeError("Team Hermes Home is missing HERMES_MODEL_API_KEY")
    return loaded


def validate_instance_profile(home: Path) -> Path:
    """Fail closed when the deployed Team profile escapes its declared scope."""
    import yaml

    path = Path(home) / "config.yaml"
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise RuntimeError(f"Team Hermes profile is unreadable: {path}") from exc
    if not isinstance(value, dict):
        raise RuntimeError("Team Hermes profile must be a YAML mapping")
    toolsets = value.get("platform_toolsets") or {}
    for platform in ("api_server", "cron"):
        if set(toolsets.get(platform) or []) != _TOOLS:
            raise RuntimeError(
                f"Team Hermes {platform} toolsets must be exactly oc-app and web")
    agent = value.get("agent") or {}
    if (agent.get("tool_use_enforcement") is not True
            or agent.get("task_completion_guidance") is not True):
        raise RuntimeError("Team Hermes requires tool and task-completion enforcement")
    memory = value.get("memory") or {}
    if (memory.get("memory_enabled") is not False
            or memory.get("user_profile_enabled") is not False):
        raise RuntimeError("Team Hermes shared memory and user profile must stay disabled")
    servers = value.get("mcp_servers") or {}
    oc_app = servers.get("oc-app")
    if not isinstance(oc_app, dict):
        raise RuntimeError("Team Hermes requires the oc-app MCP declaration")
    tools = oc_app.get("tools") or {}
    included = set((tools.get("include") or []))
    if included != {"contexture_open", "contexture_invoke_read_only",
                    "contexture_invoke"} or tools.get("resources") is not False \
            or tools.get("prompts") is not False:
        raise RuntimeError("Team Hermes must expose exactly three Contexture call tools")
    hooks = (value.get("hooks") or {}).get("pre_tool_call") or []
    scope_hooks = [hook for hook in hooks if isinstance(hook, dict)
                   and hook.get("command") == _SCOPE_HOOK]
    if len(scope_hooks) != 1 or scope_hooks[0].get("fail_closed") is not True:
        raise RuntimeError("Team Hermes requires one fail-closed Team Role scope hook")
    return path


def register_scope_hook(profile: Path) -> None:
    """Register the upstream Hermes shell-hook contract for this API host."""
    import yaml
    from agent.shell_hooks import register_from_config

    value = yaml.safe_load(profile.read_text(encoding="utf-8"))
    registered = register_from_config(value, accept_hooks=True)
    if not any(spec.event == "pre_tool_call" and spec.command == _SCOPE_HOOK
               for spec in registered):
        raise RuntimeError("Team Hermes Role scope hook was not registered")


class TeamAgentApi(ResourceAgentApi):
    def __init__(self, config, state: Path, *,
                 workspaces: Path = Path("/state/workspaces")) -> None:
        super().__init__(config, state, workspaces=workspaces, enable_cron=True)

    def required_toolsets(self) -> frozenset[str]:
        return frozenset({"oc-app"})

    def validate_run(self, body: dict) -> tuple[bool, str]:
        metadata = body.get("metadata")
        task_id = metadata.get("team_task_id") if isinstance(metadata, dict) else ""
        session_id = body.get("session_id")
        expected_workspace = str(self.workspaces / str(task_id))
        valid = (
            isinstance(task_id, str) and bool(_TASK.fullmatch(task_id))
            and isinstance(session_id, str) and bool(_SESSION.fullmatch(session_id))
            and session_id == "oc_team_" + task_id
            and body.get("source") == "oc-team-ops"
            and body.get("workspace") == expected_workspace
            and isinstance(body.get("input"), str) and 1 <= len(body["input"]) <= 4000
            and isinstance(body.get("toolsets"), list)
            and "oc-app" in body["toolsets"]
            and not any(tool not in _TOOLS for tool in body["toolsets"])
        )
        if valid:
            Path(expected_workspace).mkdir(parents=True, exist_ok=True, mode=0o700)
        return valid, "Team runtime accepts only scoped capability-building turns"

    async def discovery(self, request):
        auth = self._check_auth(request)
        if auth is not None:
            return auth
        body = await request.json()
        if not isinstance(body, dict) or body.get("operation") not in {"search", "fetch"}:
            return web.json_response({"error": "operation is not allowed"}, status=400)
        if (body["operation"] == "search"
                and (not isinstance(body.get("query"), str) or len(body["query"]) > 300)):
            return web.json_response({"error": "invalid search query"}, status=400)
        allowed = {"official", "github", "skills-sh", "clawhub",
                   "claude-marketplace", "lobehub", "hermes-index"}
        if (body["operation"] == "fetch"
                and (body.get("source") not in allowed
                     or not isinstance(body.get("identifier"), str)
                     or len(body["identifier"]) > 2048)):
            return web.json_response({"error": "invalid source"}, status=400)
        with tempfile.TemporaryDirectory(prefix="team-hub-") as home:
            environment = {key: value for key, value in os.environ.items()
                           if key in {"PATH", "PYTHONPATH", "LANG", "SSL_CERT_FILE", "SSL_CERT_DIR"}}
            environment["HERMES_HOME"] = home
            process = await asyncio.create_subprocess_exec(
                sys.executable, "/one-creator/hermes/integrations/skills_hub/bridge.py",
                cwd=home, env=environment, stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            )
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
        return web.json_response({
            "provider": "hermes-team-ops",
            "engine": "hermes",
            "instance_id": "team",
            "resource_kind": "team",
            "lifecycle": "persistent",
            "api_only": True,
            "resident": False,
            "home_scope": "team-ops",
            "mode": "capability-collaboration",
            "tool_plane": self.tool_plane(),
            "execution_budget": self.execution_budget.snapshot(),
        })

    def instance_routes(self) -> list[tuple[str, str, object]]:
        return [
            ("GET", "/team/identity", self.identity),
            ("POST", "/team/discovery", self.discovery),
        ]


async def main():
    if os.environ.get("HERMES_HOME") != "/state/home":
        raise RuntimeError("Team Hermes requires its own /state/home")
    load_instance_environment(Path(os.environ["HERMES_HOME"]))
    profile = validate_instance_profile(Path(os.environ["HERMES_HOME"]))
    register_scope_hook(profile)
    config = PlatformConfig(enabled=True, extra={
        "host": "0.0.0.0", "port": 8644, "key": os.environ["OC_TEAM_HERMES_KEY"],
    })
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


__all__ = ["TeamAgentApi", "load_instance_environment", "validate_instance_profile",
           "register_scope_hook"]
