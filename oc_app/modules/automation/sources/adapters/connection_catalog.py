"""Declarative Information capability and connection projection."""

from __future__ import annotations

import copy
from pathlib import Path
import re

import yaml


_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_GROUPS = frozenset({"inbound", "agent", "processing", "outbound"})


class InformationConnectionCatalog:
    def __init__(self, path: Path | None = None, *, repo: Path | None = None) -> None:
        self.path = path or Path(__file__).resolve().parents[1] / "declaration_data/topology.yaml"
        self.repo = repo or Path(__file__).resolve().parents[5]

    def _document(self) -> dict:
        value = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
        if value.get("schema_version") != 1:
            raise RuntimeError("Information topology requires schema_version 1")
        capabilities = value.get("capabilities")
        connections = value.get("connections")
        if not isinstance(capabilities, list) or not isinstance(connections, list):
            raise RuntimeError("Information topology requires capability and connection lists")
        seen: set[str] = set()
        for row in [*capabilities, *connections]:
            if not isinstance(row, dict) or not _ID.fullmatch(str(row.get("id") or "")):
                raise RuntimeError("Information topology contains an invalid id")
            ident = str(row["id"])
            if ident in seen:
                raise RuntimeError(f"duplicate Information topology id: {ident}")
            seen.add(ident)
        for row in connections:
            if row.get("group") not in _GROUPS:
                raise RuntimeError(f"invalid Information connection group: {row.get('group')}")
        return value

    def snapshot(self, identity: dict | None = None) -> dict:
        document = self._document()
        live = identity if isinstance(identity, dict) else {}
        processor_available = live.get("instance_id") == "information"
        tool_plane = live.get("tool_plane") if isinstance(live.get("tool_plane"), dict) else {}
        capabilities = []
        for declared in document["capabilities"]:
            row = copy.deepcopy(declared)
            row["state"] = (
                "available" if processor_available or not row.pop("requires_processor", True)
                else "unavailable"
            )
            capabilities.append(row)
        connections = []
        for declared in document["connections"]:
            row = copy.deepcopy(declared)
            toolset = str(row.pop("toolset", ""))
            presence = str(row.pop("presence_path", ""))
            if toolset:
                status = (tool_plane.get(toolset) or {}).get("status")
                row["state"] = "connected" if status == "ready" else "unavailable"
                row["evidence"] = f"External Information processor tool plane: {status or 'unavailable'}"
            elif presence:
                installed = (self.repo / presence).is_file()
                row["state"] = "declared" if installed else "unavailable"
                row["evidence"] = "本地声明存在；运行健康由系统页观测" if installed else "本地声明缺失"
            else:
                row["state"] = "declared"
                row["evidence"] = "Information topology declaration"
            connections.append(row)
        return {"capabilities": capabilities, "connections": connections}


__all__ = ["InformationConnectionCatalog"]
