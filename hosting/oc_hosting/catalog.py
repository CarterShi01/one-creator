"""The Agent directory as hosting reads it: which Agents it can start, and how.

``catalog.json`` is a copy of ``hands/adapters/directory.json`` made at build
time (a test keeps the two equal). Rows with ``hosting`` are the Agents this
component can start over the Agent Client Protocol:

* ``launch.kind == "cli"``: run the installed CLI's own ACP command
  (``command`` + ``args``);
* ``launch.kind == "adapter"``: run the ACP adapter bundled with this
  component, ``<component>/adapters/<adapter>/``, with Node.

Nothing here branches on an Agent id.
"""

from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path

SCHEMA = "oc.agent-catalog/1"
CATALOG = Path(__file__).with_name("catalog.json")
_ID = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
_EXECUTABLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class CatalogError(ValueError):
    """The bundled directory is missing or malformed."""


def _strings(value: object, label: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise CatalogError(f"{label} must be a list of strings")
    return list(value)


def _hosting_row(row: dict) -> dict | None:
    agent_id = row.get("id")
    if not isinstance(agent_id, str) or not _ID.fullmatch(agent_id):
        raise CatalogError(f"invalid Agent id: {agent_id!r}")
    hosting = row.get("hosting")
    if hosting is None:
        return None
    detect = _strings(hosting.get("detect"), f"{agent_id}.hosting.detect")
    if not detect or not all(_EXECUTABLE.fullmatch(item) for item in detect):
        raise CatalogError(f"{agent_id}.hosting.detect must name executables")
    launch = dict(hosting.get("launch") or {})
    kind = launch.get("kind")
    if kind not in ("cli", "adapter"):
        raise CatalogError(f"{agent_id}.hosting.launch.kind must be cli or adapter")
    command = _strings(launch.get("command", []), f"{agent_id}.hosting.launch.command")
    args = _strings(launch.get("args", []), f"{agent_id}.hosting.launch.args")
    if kind == "cli" and not command:
        raise CatalogError(f"{agent_id}.hosting.launch.command is required for cli")
    adapter = str(launch.get("adapter") or "")
    if kind == "adapter" and not _EXECUTABLE.fullmatch(adapter):
        raise CatalogError(f"{agent_id}.hosting.launch.adapter must name a bundled adapter")
    login = _strings(hosting.get("login_hint", []), f"{agent_id}.hosting.login_hint")
    variable = str(launch.get("executable_env") or "")
    if variable and not re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", variable):
        raise CatalogError(f"{agent_id}.hosting.launch.executable_env must name a variable")
    return {
        "id": agent_id, "name": str(row.get("name") or agent_id)[:80],
        "detect": detect, "kind": kind, "command": command, "args": args, "adapter": adapter,
        "executable_env": variable,
        "install_hint": str(hosting.get("install_hint") or ""), "login_hint": login,
    }


@lru_cache(maxsize=4)
def hosting_agents(path: str | None = None) -> tuple[dict, ...]:
    """Every Agent hosting can start, in directory order."""

    source = Path(path or os.environ.get("OC_HOSTING_CATALOG") or CATALOG)
    try:
        value = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise CatalogError(f"the Agent directory cannot be read: {error}") from None
    if not isinstance(value, dict) or value.get("schema") != SCHEMA \
            or not isinstance(value.get("agents"), list):
        raise CatalogError("unsupported Agent directory")
    rows = [row for row in (_hosting_row(dict(raw)) for raw in value["agents"]) if row]
    ids = [row["id"] for row in rows]
    if len(ids) != len(set(ids)):
        raise CatalogError("duplicate Agent id in the directory")
    return tuple(rows)


def agent_ids() -> tuple[str, ...]:
    return tuple(row["id"] for row in hosting_agents())


def entry(agent_id: str) -> dict | None:
    return next((row for row in hosting_agents() if row["id"] == agent_id), None)


def adapters() -> tuple[str, ...]:
    """The adapters the component must carry: one per ``adapter`` launch."""

    return tuple(dict.fromkeys(row["adapter"] for row in hosting_agents() if row["kind"] == "adapter"))


__all__ = ["CATALOG", "CatalogError", "SCHEMA", "adapters", "agent_ids", "entry", "hosting_agents"]
