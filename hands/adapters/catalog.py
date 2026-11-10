"""Validated Agent kinds OC knows by name; never executable shell templates.

Each row names one kind of Agent that may connect to OC over MCP and take
Tasks. OC does not launch, host or control any of them. ``harnesses`` lists
the kind ids a Team Hand accepts as compatible. Only installed or
deployment-owned manifests are trusted.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

_ID = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
DEFAULT_MANIFEST = Path(__file__).with_name("agents.json")
SCHEMA = "oc.agent-adapters/2"


@dataclass(frozen=True)
class AgentAdapter:
    id: str
    name: str
    label: str
    aliases: tuple[str, ...]
    binary: str | None
    harnesses: tuple[str, ...]
    supports: tuple[str, ...]
    description: str

    def public(self) -> dict:
        return {"agent": self.name, "hand": self.id, "label": self.label,
                "aliases": list(self.aliases), "supports": list(self.supports),
                "description": self.description,
                "enroll_command": f"oc enroll --agent {self.name}"}


def adapters(path: Path = DEFAULT_MANIFEST) -> tuple[AgentAdapter, ...]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("schema") != SCHEMA or not isinstance(value.get("agents"), list):
        raise ValueError("unsupported Agent adapter manifest")
    rows, names = [], set()
    for raw in value["agents"]:
        item = dict(raw)
        for key in ("aliases", "harnesses", "supports"):
            if not isinstance(item.get(key), list) or not all(isinstance(x, str) for x in item[key]):
                raise ValueError(f"invalid Agent adapter {key}")
            item[key] = tuple(item[key])
        try:
            row = AgentAdapter(**item)
        except TypeError as error:
            raise ValueError("invalid Agent adapter fields") from error
        identifiers = {row.id, row.name, *row.aliases}
        if any(not _ID.fullmatch(x) for x in (*identifiers, *row.harnesses)):
            raise ValueError("invalid Agent adapter identifier")
        if names & identifiers:
            raise ValueError("ambiguous Agent adapter alias")
        names.update(identifiers)
        if row.binary is not None and not _ID.fullmatch(row.binary):
            raise ValueError("Agent adapter binary must be a simple executable name")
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
