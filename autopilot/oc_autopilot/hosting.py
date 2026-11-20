"""The control surface the OC application uses to host Agents on this computer.

A person turns hosting on in the OC application. The application then drives
this module instead of a terminal: every call reads one JSON request and
answers one JSON document, so nothing has to be typed, pasted or parsed from
prose. The engine, the lease loop and the local limits are the same as when
the command line is used on a computer without a desktop.

What hosting may do on this computer still lives only in the local
configuration (which Projects, in which folders, which Agents). The
application edits it on the person's behalf; OC cannot.
"""

from __future__ import annotations

import json
import sys
from typing import Any, Callable

from . import __version__, pairing
from .config import AGENT_KINDS, LIMITS, Config, Credentials, Paths
from .http import check_base_url
from .state import State

SCHEMA = "oc.hosting/1"
MAX_REQUEST = 64 * 1024
ACTIONS = ("status", "agents", "enable", "disable", "project-add", "project-remove", "configure")
#: Engine answers for one Agent kind, in the words the application shows.
AGENT_STATES = ("ready", "binary-missing", "needs-auth", "version-too-low", "unavailable")


class HostingError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


def _text(value: Any, name: str, limit: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise HostingError("invalid_request", f"{name} 无效")
    return value.strip()


def snapshot(config: Config, paths: Paths) -> dict:
    """What hosting is set up to do here. Never contains the machine credential."""

    state = State.load(paths)
    return {
        "schema": SCHEMA,
        "version": __version__,
        "enabled": bool(config.connected and Credentials(paths).machine),
        "oc_url": config.oc_url or None,
        "machine": config.machine_ref,
        "machine_label": config.machine_label,
        "projects": dict(sorted(config.projects.items())),
        "allowed_agents": list(config.agents),
        "full_access": bool(config.full_access),
        "concurrency": config.concurrency,
        "holds": [{"task": hold.task_ref, "title": hold.title, "agent": hold.agent,
                   "round": hold.round, "restarts": hold.restarts} for hold in state.holds],
        "budgets": {"tasks_started": state.tasks_started,
                    "max_tasks_per_day": config.max_tasks_per_day},
    }


def _agents(config: Config, paths: Paths, report: Callable[[Config, Paths], dict]) -> dict:
    """Every Agent kind with what the local engine says about it on this computer."""

    from .engine.omnigent import AGENTS

    try:
        states = report(config, paths)
        engine_error = None
    except Exception as error:  # noqa: BLE001 - the engine is optional to answer
        states, engine_error = {}, str(error)[:300]
    rows = []
    for kind in AGENT_KINDS:
        state = states.get(kind)
        rows.append({
            "id": kind, "label": AGENTS[kind]["label"],
            "state": state if state in AGENT_STATES else ("unknown" if engine_error else "unavailable"),
            "allowed": not config.agents or kind in config.agents,
        })
    return {"engine_ready": engine_error is None, "engine_error": engine_error, "agents": rows}


def handle(request: Any, paths: Paths, *,
           agent_report: Callable[[Config, Paths], dict] | None = None) -> dict:
    if not isinstance(request, dict) or request.get("action") not in ACTIONS:
        raise HostingError("invalid_request", "不支持的托管操作")
    action = request["action"]
    config = Config.load(paths)

    if action == "status":
        return snapshot(config, paths)

    if action == "agents":
        if agent_report is None:
            from .cli import _agent_report as agent_report  # the engine is started only here
        return {**snapshot(config, paths), **_agents(config, paths, agent_report)}

    if action == "enable":
        # The one-time code comes from the OC the application is signed in to;
        # it is spent here and never stored.
        oc_url = check_base_url(_text(request.get("oc_url"), "OC 地址", 2048))
        token = _text(request.get("token"), "安装码", 512)
        label = request.get("label")
        if label is not None:
            config.machine_label, config.machine_ref = _text(label, "电脑名称", 80), ""
            config.__post_init__()
        if config.connected and config.oc_url != oc_url:
            # Hosting serves one OC. Serving another starts from a clean slate so
            # no Project folder is handed to an OC the person did not map it for.
            config.projects, config.agents = {}, []
        try:
            pairing.register(oc_url, token, config, paths)
        except RuntimeError as error:
            raise HostingError("registration_failed", str(error)) from None
        return snapshot(Config.load(paths), paths)

    if action == "disable":
        Credentials(paths).clear()
        config.oc_url = ""
        config.save(paths)
        return snapshot(config, paths)

    if action == "project-add":
        try:
            config.add_project(_text(request.get("project"), "项目名", 80),
                               _text(request.get("folder"), "文件夹", 4096))
        except ValueError as error:
            raise HostingError("invalid_project", str(error)) from None
        config.save(paths)
        return snapshot(config, paths)

    if action == "project-remove":
        if config.projects.pop(_text(request.get("project"), "项目名", 80), None) is None:
            raise HostingError("unknown_project", "没有配置这个项目")
        config.save(paths)
        return snapshot(config, paths)

    # configure
    changes = request.get("settings")
    if not isinstance(changes, dict) or not changes or set(changes) - {"full_access", "concurrency", "allowed_agents"}:
        raise HostingError("invalid_request", "只能设置 full_access、concurrency 和 allowed_agents")
    if "full_access" in changes:
        if not isinstance(changes["full_access"], bool):
            raise HostingError("invalid_request", "full_access 只能是 true 或 false")
        config.full_access = changes["full_access"]
    if "concurrency" in changes:
        low, high = LIMITS["concurrency"]
        value = changes["concurrency"]
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise HostingError("invalid_request", f"concurrency 要在 {low} 到 {high} 之间")
        config.concurrency = value
    if "allowed_agents" in changes:
        chosen = changes["allowed_agents"]
        if (not isinstance(chosen, list) or len(chosen) > len(AGENT_KINDS)
                or any(agent not in AGENT_KINDS for agent in chosen)):
            raise HostingError("invalid_request", "allowed_agents 含有不支持的 Agent")
        config.agents = list(dict.fromkeys(chosen))
    config.save(paths)
    return snapshot(config, paths)


def main(paths: Paths, *, stdin=None, stdout=None) -> int:
    """One request in, one document out; the exit code repeats ``ok``."""

    source, sink = stdin or sys.stdin, stdout or sys.stdout
    try:
        raw = source.read(MAX_REQUEST + 1)
        if len(raw) > MAX_REQUEST:
            raise HostingError("invalid_request", "请求过大")
        result = {"ok": True, **handle(json.loads(raw or "null"), paths)}
        code = 0
    except HostingError as error:
        result, code = {"ok": False, "code": error.code, "message": error.message}, 1
    except (ValueError, RuntimeError) as error:
        result, code = {"ok": False, "code": "failed", "message": str(error)[:300]}, 1
    sink.write(json.dumps(result, ensure_ascii=False) + "\n")
    sink.flush()
    return code


__all__ = ["ACTIONS", "HostingError", "SCHEMA", "handle", "main", "snapshot"]
