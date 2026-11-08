"""Validated, configuration-driven adapters; never executable shell templates.

Only installed/deployment-owned manifests are trusted. Provider inventory is
observational input and must never be passed as a manifest or CLI command.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

_ID = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
_MODULE = re.compile(r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)*$")
DEFAULT_MANIFEST = Path(__file__).with_name("agents.json")


@dataclass(frozen=True)
class AgentAdapter:
    id: str
    name: str
    label: str
    aliases: tuple[str, ...]
    strategy: str
    entrypoint: str | None
    harness: str
    harnesses: tuple[str, ...]
    binary: str | None
    modules: tuple[str, ...]
    extras: tuple[str, ...]
    supports: tuple[str, ...]
    resume: str
    description: str

    def launch_arguments(self) -> list[str]:
        return ([self.entrypoint] if self.strategy == "native"
                else ["run", "--harness", self.harness])

    def public(self) -> dict:
        return {"agent": self.name, "hand": self.id, "label": self.label,
                "strategy": self.strategy, "harnesses": list(self.harnesses),
                "resume": self.resume, "command": f"oc agent {self.name}",
                "resume_command": f"oc agent {self.name} --resume",
                "resident_command": f"oc agent {self.name} --background",
                "check_command": f"oc agent check {self.name}",
                "prepare_command": f"oc agent prepare {self.name}",
                "enroll_command": f"oc enroll --agent {self.name} --managed --confirmed",
                "mcp_only_command": f"oc enroll --agent {self.name} --mcp-only",
                "entry_capabilities": entry_capabilities(self.name)}


def adapters(path: Path = DEFAULT_MANIFEST) -> tuple[AgentAdapter, ...]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("schema") != "oc.agent-adapters/1" or not isinstance(value.get("agents"), list):
        raise ValueError("unsupported Agent adapter manifest")
    rows, names = [], set()
    for raw in value["agents"]:
        item = dict(raw)
        for key in ("aliases", "harnesses", "modules", "extras", "supports"):
            if not isinstance(item.get(key), list) or not all(isinstance(x, str) for x in item[key]):
                raise ValueError(f"invalid Agent adapter {key}")
            item[key] = tuple(item[key])
        row = AgentAdapter(**item)
        identifiers = {row.id, row.name, *row.aliases}
        if any(not _ID.fullmatch(x) for x in (*identifiers, row.harness, *row.harnesses, *row.extras)):
            raise ValueError("invalid Agent adapter identifier")
        if names & identifiers:
            raise ValueError("ambiguous Agent adapter alias")
        names.update(identifiers)
        if row.strategy not in {"native", "sdk"} or row.resume not in {"provider", "cold", "none"}:
            raise ValueError("unsupported Agent adapter strategy")
        for command in (row.entrypoint, row.binary):
            if command is not None and not _ID.fullmatch(command):
                raise ValueError("Agent adapter command must be a simple executable name")
        if (row.strategy == "native") != bool(row.entrypoint) or row.harness not in row.harnesses:
            raise ValueError("incomplete Agent adapter launch contract")
        if not all(_MODULE.fullmatch(x) for x in row.modules):
            raise ValueError("invalid Agent adapter module")
        if not row.label or len(row.label) > 100 or any(ord(x) < 32 for x in row.label):
            raise ValueError("invalid Agent adapter label")
        rows.append(row)
    return tuple(rows)


def adapter(name: str, path: Path = DEFAULT_MANIFEST) -> AgentAdapter:
    selected = str(name).strip().lower()
    for row in adapters(path):
        if selected in {row.id, row.name, *row.aliases}:
            return row
    raise ValueError(f"unsupported Agent: {name!r}")


def public_catalog() -> list[dict]:
    return [row.public() for row in adapters()]


def entry_capabilities(name: str) -> dict:
    """Installed MCP/hooks do not attest control over original native sessions."""
    selected = None if name == "mcp" else adapter(name)
    return {
        "managed_launch": {
            "state": "supported" if selected else "unsupported",
            "command": f"oc agent {selected.name}" if selected else None,
            "new_sessions": "supported-entry-only" if selected else "unsupported",
            "reenrollment_required": False if selected else None,
            "execution": "not-verified",
        },
        "original_cli": {
            "state": "unsupported",
            "reason": "no-installed-native-live-session-control-integration",
            "mcp": "registration-supported" if selected and selected.id in {
                "claude-code", "codex"} else "explicit-host-registration-required",
        },
        "original_ide": {
            "state": "unsupported",
            "reason": "mcp-tools-and-history-do-not-prove-live-session-control",
        },
        "existing_sessions": {"state": "not-adopted"},
    }