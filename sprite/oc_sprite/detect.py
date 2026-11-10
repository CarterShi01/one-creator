"""Which Code Agents and which engine this machine has."""

from __future__ import annotations

import shutil
from pathlib import Path

from .config import AGENT_KINDS

#: The command each Agent kind is started with, and where it keeps its sign-in.
_AGENT_COMMANDS = {"claude": "claude", "codex": "codex"}
_SIGN_IN_HINTS = {"claude": (".claude.json", ".claude"), "codex": (".codex/auth.json",)}


def agents(home: Path | None = None) -> list[dict]:
    root = home or Path.home()
    rows = []
    for agent in AGENT_KINDS:
        binary = shutil.which(_AGENT_COMMANDS[agent])
        signed_in = any((root / hint).exists() for hint in _SIGN_IN_HINTS[agent])
        rows.append({"agent": agent, "installed": bool(binary), "path": binary,
                     "signed_in_hint": signed_in})
    return rows


def installed_agents() -> list[str]:
    return [row["agent"] for row in agents() if row["installed"]]


def omnigent() -> str | None:
    return shutil.which("omnigent")


__all__ = ["agents", "installed_agents", "omnigent"]
