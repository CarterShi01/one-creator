"""Persistent API-only Hermes bound to Notebook Authority over OC MCP."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
import re
import signal
import shutil

from aiohttp import web
from gateway.config import PlatformConfig

from hermes.instances.contexture_surface import validate_contexture_surface
from hermes.resource_agents import ResourceAgentApi


_SESSION = re.compile(r"oc_notebook_[a-f0-9]{32}")
_TOOLS = frozenset({"oc-app"})


def ensure_instance_home(home: Path, source: Path | None = None) -> Path:
    """Seed public config; all credentials arrive through dedicated env vars."""
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = home / "config.yaml"
    if not target.exists():
        template = source or Path("/one-creator/hermes/instances/notebook/config.example.yaml")
        shutil.copyfile(template, target)
        target.chmod(0o600)
    return target


def materialize_instance_model(home: Path) -> Path:
    """Keep gateway-facing model fields literal while leaving secrets env-bound."""
    import yaml

    path = home / "config.yaml"
    model_name = os.environ.get("OC_NOTEBOOK_MODEL", "").strip()
    base_url = os.environ.get("OC_NOTEBOOK_MODEL_BASE_URL", "").strip()
    if not model_name or not base_url:
        raise RuntimeError("Notebook Hermes model name and base URL must be configured")
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise RuntimeError(f"Notebook Hermes profile is unreadable: {path}") from error
    if not isinstance(value, dict):
        raise RuntimeError("Notebook Hermes profile must be a YAML mapping")
    model = value.get("model")
    if not isinstance(model, dict):
        raise RuntimeError("Notebook Hermes profile must define a model mapping")
    if model.get("default") == model_name and model.get("base_url") == base_url:
        return path
    model["default"] = model_name
    model["base_url"] = base_url
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(yaml.safe_dump(value, allow_unicode=True, sort_keys=False), encoding="utf-8")
    temporary.chmod(0o600)
    temporary.replace(path)
    return path


def load_instance_environment(home: Path) -> tuple[Path, ...]:
    from hermes_cli.env_loader import load_hermes_dotenv
    loaded = tuple(load_hermes_dotenv(hermes_home=home))
    if not os.environ.get("HERMES_MODEL_API_KEY"):
        raise RuntimeError("Notebook Hermes Home is missing HERMES_MODEL_API_KEY")
    return loaded


def validate_instance_profile(home: Path) -> Path:
    import yaml
    path = home / "config.yaml"
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise RuntimeError(f"Notebook Hermes profile is unreadable: {path}") from error
    if not isinstance(value, dict):
        raise RuntimeError("Notebook Hermes profile must be a YAML mapping")
    model = value.get("model") or {}
    if not isinstance(model.get("default"), str) or "${" in model["default"]:
        raise RuntimeError("Notebook Hermes model must be materialized before gateway startup")
    if not isinstance(model.get("base_url"), str) or "${" in model["base_url"]:
        raise RuntimeError("Notebook Hermes model base URL must be materialized before gateway startup")
    if set((value.get("platform_toolsets") or {}).get("api_server") or ()) != _TOOLS:
        raise RuntimeError("Notebook Hermes toolsets must be exactly oc-app")
    memory = value.get("memory") or {}
    if memory.get("memory_enabled") is not False or memory.get("user_profile_enabled") is not False:
        raise RuntimeError("Notebook Hermes shared memory and user profile must stay disabled")
    validate_contexture_surface(
        ((value.get("mcp_servers") or {}).get("oc-app")),
        selection="notebook,team/notebook-editor", instance="Notebook",
    )
    agent = value.get("agent") or {}
    if agent.get("tool_use_enforcement") is not True or agent.get("task_completion_guidance") is not True:
        raise RuntimeError("Notebook Hermes requires tool and task-completion enforcement")
    return path


class NotebookAgentApi(ResourceAgentApi):
    def __init__(self, config, state: Path, *, workspaces: Path = Path("/state/workspaces")) -> None:
        super().__init__(config, state, workspaces=workspaces, enable_cron=False)

    def required_toolsets(self) -> frozenset[str]:
        return _TOOLS

    def validate_run(self, body: dict) -> tuple[bool, str]:
        valid = (
            isinstance(body.get("session_id"), str)
            and bool(_SESSION.fullmatch(body["session_id"]))
            and body.get("source") == "oc-notebook-cockpit"
            and isinstance(body.get("input"), str)
            and 1 <= len(body["input"]) <= 4000
            and body.get("toolsets") == ["oc-app"]
            and not body.get("workspace")
        )
        return valid, "Notebook runtime accepts only Cockpit turns scoped to OC Notebook MCP"

    async def identity(self, request):
        auth = self._check_auth(request)
        if auth is not None:
            return auth
        return web.json_response({
            "provider": "notebook-hermes", "engine": "hermes",
            "instance_id": "notebook", "resource_kind": "notebook",
            "role": "notebook-editor", "lifecycle": "persistent",
            "api_only": True, "resident": True, "home_scope": "notebook",
            "mode": "interactive-vault-management", "tool_plane": self.tool_plane(),
            "execution_budget": self.execution_budget.snapshot(),
        })

    def instance_routes(self):
        return [("GET", "/notebook/identity", self.identity)]


async def main() -> None:
    if os.environ.get("HERMES_HOME") != "/state/home":
        raise RuntimeError("Notebook Hermes requires its own /state/home")
    home = Path(os.environ["HERMES_HOME"])
    ensure_instance_home(home)
    load_instance_environment(home)
    materialize_instance_model(home)
    validate_instance_profile(home)
    config = PlatformConfig(enabled=True, extra={
        "host": "0.0.0.0", "port": 8647, "key": os.environ["OC_NOTEBOOK_HERMES_KEY"],
    })
    adapter = NotebookAgentApi(config, Path("/state/receipts"))
    if not await adapter.connect():
        raise RuntimeError("Notebook Hermes API did not start")
    stop = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    await stop.wait()
    await adapter.disconnect()


if __name__ == "__main__":
    asyncio.run(main())


__all__ = ["NotebookAgentApi", "ensure_instance_home", "load_instance_environment",
           "materialize_instance_model", "validate_instance_profile"]
