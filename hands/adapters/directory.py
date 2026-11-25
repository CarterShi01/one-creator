"""The Agent directory: one list of Agent kinds for hosting, connecting and the router seat.

Each row names one kind of Agent. ``hosting`` says how the hosting component on
a person's computer starts it over the Agent Client Protocol; ``connect`` says
how a person connects it to OC over MCP; ``resident`` says how it keeps watch as
the router. Pages render these fields; no page or program branches on an id.
Commands here are shown or run on the person's own computer only; OC's server
never executes them.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

SCHEMA = "oc.agent-catalog/1"
DEFAULT_DIRECTORY = Path(__file__).with_name("directory.json")
_ID = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
_EXECUTABLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_LAUNCH_KINDS = ("cli", "adapter")


def _strings(value: object, label: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"{label} must be a list of strings")
    return list(value)


def _validate(row: dict) -> dict:
    if not isinstance(row, dict):
        raise ValueError("an Agent directory row must be an object")
    agent_id = row.get("id")
    if not isinstance(agent_id, str) or not _ID.fullmatch(agent_id):
        raise ValueError(f"invalid Agent id: {agent_id!r}")
    name = row.get("name")
    if not isinstance(name, str) or not name or len(name) > 80:
        raise ValueError(f"invalid Agent name for {agent_id}")
    hosting = row.get("hosting")
    if hosting is not None:
        detect = _strings(hosting.get("detect"), f"{agent_id}.hosting.detect")
        if not detect or not all(_EXECUTABLE.fullmatch(item) for item in detect):
            raise ValueError(f"{agent_id}.hosting.detect must name executables")
        launch = hosting.get("launch") or {}
        if launch.get("kind") not in _LAUNCH_KINDS:
            raise ValueError(f"{agent_id}.hosting.launch.kind must be cli or adapter")
        _strings(launch.get("command", []), f"{agent_id}.hosting.launch.command")
        _strings(launch.get("args", []), f"{agent_id}.hosting.launch.args")
        if launch["kind"] == "cli" and not launch.get("command"):
            raise ValueError(f"{agent_id}.hosting.launch.command is required for cli")
        if launch["kind"] == "adapter" and not _EXECUTABLE.fullmatch(str(launch.get("adapter") or "")):
            raise ValueError(f"{agent_id}.hosting.launch.adapter must name a bundled adapter")
        # An adapter is pointed at the Agent the person installed, through this variable.
        variable = launch.get("executable_env")
        if variable is not None and not re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", str(variable)):
            raise ValueError(f"{agent_id}.hosting.launch.executable_env must name a variable")
        _strings(hosting.get("login_hint", []), f"{agent_id}.hosting.login_hint")
    connect = row.get("connect")
    if connect is not None:
        _strings(connect.get("lines", []), f"{agent_id}.connect.lines")
        if not isinstance(connect.get("then", ""), str):
            raise ValueError(f"{agent_id}.connect.then must be text")
    resident = row.get("resident")
    if resident is not None and not isinstance(resident.get("schedule_recipe"), str):
        raise ValueError(f"{agent_id}.resident.schedule_recipe must be text")
    return row


@lru_cache(maxsize=4)
def directory(path: Path = DEFAULT_DIRECTORY) -> tuple[dict, ...]:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if value.get("schema") != SCHEMA or not isinstance(value.get("agents"), list):
        raise ValueError("unsupported Agent directory")
    rows = tuple(_validate(dict(row)) for row in value["agents"])
    ids = [row["id"] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate Agent id in the directory")
    return rows


def entry(agent_id: str, path: Path = DEFAULT_DIRECTORY) -> dict | None:
    wanted = str(agent_id or "").strip().lower()
    return next((row for row in directory(path) if row["id"] == wanted), None)


def hosting_agents(path: Path = DEFAULT_DIRECTORY) -> list[dict]:
    return [row for row in directory(path) if row.get("hosting")]


def resident_agents(path: Path = DEFAULT_DIRECTORY) -> list[dict]:
    return [row for row in directory(path) if row.get("resident")]


def public_directory(endpoint: str, path: Path = DEFAULT_DIRECTORY) -> list[dict]:
    """What pages render: names, roles and the text a person copies, with the endpoint filled in."""

    rows = []
    for row in directory(path):
        connect = row.get("connect")
        hosting = row.get("hosting")
        rows.append({
            "id": row["id"], "name": row["name"], "verified": bool(row.get("verified")),
            "roles": [role for role, present in (("hosting", hosting), ("router", row.get("resident")))
                      if present],
            "connect": None if connect is None else {
                "lines": [line.replace("{endpoint}", endpoint) for line in connect.get("lines", [])],
                "then": str(connect.get("then", "")).replace("{endpoint}", endpoint),
            },
            "hosting": None if hosting is None else {
                "install_hint": hosting.get("install_hint", ""),
                "login_hint": " ".join(hosting.get("login_hint", [])),
            },
            "resident": row.get("resident"),
        })
    return rows


__all__ = ["DEFAULT_DIRECTORY", "SCHEMA", "directory", "entry", "hosting_agents",
           "public_directory", "resident_agents"]
