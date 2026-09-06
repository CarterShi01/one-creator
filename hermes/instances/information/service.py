"""Isolated InfoInteractionOfficer binding over the shared Hermes API host."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
import re
import signal

from aiohttp import web
from gateway.config import PlatformConfig

from hermes.resource_agents import ResourceAgentApi
from hermes.instances.information.client import InformationHermesClient
from hermes.instances.information.inbound import InboundSpool, canonical_envelope


_EVENT = re.compile(r"info_[a-f0-9]{24}")
_INBOUND = re.compile(r"inbound_[a-f0-9]{24}")
_TOOLS = frozenset({"oc-app", "web"})
_SCOPE_HOOK = "/opt/hermes/.venv/bin/python /one-creator/hermes/instances/information/tool_scope_hook.py"


def load_instance_environment(home: Path) -> tuple[Path, ...]:
    from hermes_cli.env_loader import load_hermes_dotenv
    loaded = tuple(load_hermes_dotenv(hermes_home=home))
    if not os.environ.get("HERMES_MODEL_API_KEY"):
        raise RuntimeError("Information Hermes Home is missing HERMES_MODEL_API_KEY")
    return loaded


def validate_instance_profile(home: Path) -> Path:
    import yaml
    path = home / "config.yaml"
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise RuntimeError(f"Information Hermes profile is unreadable: {path}") from error
    if not isinstance(value, dict):
        raise RuntimeError("Information Hermes profile must be a YAML mapping")
    toolsets = value.get("platform_toolsets") or {}
    if set(toolsets.get("api_server") or []) != _TOOLS:
        raise RuntimeError("Information Hermes toolsets must be exactly oc-app and web")
    memory = value.get("memory") or {}
    if memory.get("memory_enabled") is not False or memory.get("user_profile_enabled") is not False:
        raise RuntimeError("Information Hermes shared memory and user profile must stay disabled")
    oc_app = (value.get("mcp_servers") or {}).get("oc-app") or {}
    tools = oc_app.get("tools") or {}
    if (set(tools.get("include") or []) != {"contexture_open", "contexture_invoke_read_only", "contexture_invoke"}
            or tools.get("resources") is not False or tools.get("prompts") is not False):
        raise RuntimeError("Information Hermes requires the three Contexture call tools")
    agent = value.get("agent") or {}
    if agent.get("tool_use_enforcement") is not True or agent.get("task_completion_guidance") is not True:
        raise RuntimeError("Information Hermes requires tool and task-completion enforcement")
    hooks = (value.get("hooks") or {}).get("pre_tool_call") or []
    if not any(isinstance(hook, dict) and hook.get("command") == _SCOPE_HOOK
               and hook.get("fail_closed") is True for hook in hooks):
        raise RuntimeError("Information Hermes requires its fail-closed Role scope hook")
    return path


def register_scope_hook(profile: Path) -> None:
    import yaml
    from agent.shell_hooks import register_from_config
    registered = register_from_config(yaml.safe_load(profile.read_text(encoding="utf-8")), accept_hooks=True)
    if not any(spec.event == "pre_tool_call" and spec.command == _SCOPE_HOOK for spec in registered):
        raise RuntimeError("Information Hermes scope hook was not registered")


class InformationAgentApi(ResourceAgentApi):
    def __init__(self, config, state: Path, *, workspaces: Path = Path("/state/workspaces")) -> None:
        super().__init__(config, state, workspaces=workspaces, enable_cron=False)
        self.inbound = InboundSpool(Path("/state/inbound"))

    def required_toolsets(self) -> frozenset[str]:
        return frozenset({"oc-app"})

    def validate_run(self, body: dict) -> tuple[bool, str]:
        metadata = body.get("metadata") if isinstance(body.get("metadata"), dict) else {}
        event_id = str(metadata.get("information_event_id") or "")
        inbound_id = str(metadata.get("information_inbound_id") or "")
        session_id = str(body.get("session_id") or "")
        event_turn = (
            bool(_EVENT.fullmatch(event_id))
            and session_id == "oc_information_" + event_id
            and body.get("source") == "oc-information-pipeline"
            and body.get("workspace") == str(self.workspaces / event_id)
        )
        inbound_turn = (
            bool(_INBOUND.fullmatch(inbound_id))
            and session_id == "oc_information_" + inbound_id
            and body.get("source") == "information-inbound"
            and body.get("workspace") == str(self.workspaces / inbound_id)
        )
        valid = (
            (event_turn or inbound_turn)
            and isinstance(body.get("toolsets"), list)
            and "oc-app" in body["toolsets"]
            and not any(tool not in _TOOLS for tool in body["toolsets"])
        )
        if valid:
            Path(str(body["workspace"])).mkdir(parents=True, exist_ok=True, mode=0o700)
        return valid, "Information runtime accepts only event- or inbound-bound Officer turns"

    def _inbound_client(self) -> InformationHermesClient:
        return InformationHermesClient(
            "http://127.0.0.1:8646", os.environ["OC_INFORMATION_HERMES_KEY"]
        )

    async def _dispatch_inbound(self, envelope: dict) -> None:
        try:
            run = await asyncio.to_thread(self._inbound_client().start_inbound, envelope)
            self.inbound.mark_dispatched(str(envelope["envelope_id"]), run)
        except Exception:
            # The durable pending envelope is retried by the drainer.  Transport
            # acknowledgement never depends on model or OC App availability.
            return

    async def _inbound_drainer(self) -> None:
        while True:
            for envelope in self.inbound.pending():
                await self._dispatch_inbound(envelope)
            await asyncio.sleep(10)

    async def accept_inbound(self, request):
        auth = self._check_auth(request)
        if auth is not None:
            return auth
        if request.content_length is not None and request.content_length > 80 * 1024:
            return web.json_response({"error": "transport envelope is too large"}, status=413)
        try:
            envelope = canonical_envelope(await request.json())
            current, created = self.inbound.put(envelope)
        except (ValueError, TypeError):
            return web.json_response({"error": "invalid transport envelope"}, status=400)
        if created:
            task = asyncio.create_task(self._dispatch_inbound(current))
            self._background_tasks.add(task)
            task.add_done_callback(self._background_tasks.discard)
        return web.json_response({
            "ok": True,
            "accepted": True,
            "created": created,
            "envelope_id": current["envelope_id"],
            "state": current.get("state", "pending"),
            **({"run_id": current["run_id"]} if current.get("run_id") else {}),
        }, status=202)

    async def identity(self, request):
        auth = self._check_auth(request)
        if auth is not None:
            return auth
        return web.json_response({
            "provider": "information-hermes", "engine": "hermes",
            "instance_id": "information", "resource_kind": "information",
            "role": "info-interaction-officer", "lifecycle": "persistent",
            "api_only": True, "resident": True, "home_scope": "information",
            "mode": "information-pipeline", "tool_plane": self.tool_plane(),
            "execution_budget": self.execution_budget.snapshot(),
        })

    def instance_routes(self):
        return [
            ("GET", "/information/identity", self.identity),
            ("POST", "/information/inbound", self.accept_inbound),
        ]

    async def connect(self):
        connected = await super().connect()
        if connected:
            task = asyncio.create_task(self._inbound_drainer())
            self._background_tasks.add(task)
            task.add_done_callback(self._background_tasks.discard)
        return connected


async def main():
    if os.environ.get("HERMES_HOME") != "/state/home":
        raise RuntimeError("Information Hermes requires its own /state/home")
    home = Path(os.environ["HERMES_HOME"])
    load_instance_environment(home)
    profile = validate_instance_profile(home)
    register_scope_hook(profile)
    config = PlatformConfig(enabled=True, extra={
        "host": "0.0.0.0", "port": 8646, "key": os.environ["OC_INFORMATION_HERMES_KEY"],
    })
    adapter = InformationAgentApi(config, Path("/state/receipts"))
    if not await adapter.connect():
        raise RuntimeError("Information Hermes API did not start")
    stop = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    await stop.wait()
    await adapter.disconnect()


if __name__ == "__main__":
    asyncio.run(main())


__all__ = ["InformationAgentApi", "load_instance_environment", "register_scope_hook", "validate_instance_profile"]
