"""Transport-facing contract shapes shared with the OC composition root."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Protocol


class GatewayBinding(Protocol):
    """The declaration fields needed by the transport, without a Team import."""

    binding_id: str
    target: str
    route: str
    role_ref: str

    def load_contract(self) -> dict[str, Any]: ...


def _normalized(value: Any, *, key: str = "") -> Any:
    if isinstance(value, dict):
        return {name: _normalized(value[name], key=name) for name in sorted(value)}
    if isinstance(value, list):
        rows = [_normalized(item) for item in value]
        return sorted(rows) if key == "required" and all(isinstance(item, str) for item in rows) else rows
    return value


def contract_material(payload: dict[str, Any]) -> dict[str, Any]:
    """Return the frozen upstream facts covered by a snapshot digest."""

    tools = []
    for raw in payload.get("tools") or ():
        tool = {
            key: raw[key]
            for key in ("name", "description", "inputSchema", "outputSchema", "annotations")
            if key in raw
        }
        tools.append(_normalized(tool))
    return {
        "protocolVersion": str(payload.get("protocolVersion") or ""),
        "serverInfo": _normalized(payload.get("serverInfo") or {}),
        "tools": sorted(tools, key=lambda item: str(item.get("name") or "")),
    }


def _digest(material: dict[str, Any]) -> str:
    body = json.dumps(material, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(body).hexdigest()


def contract_digest(payload: dict[str, Any]) -> str:
    return _digest(contract_material(payload))


def tool_contract_material(payload: dict[str, Any]) -> dict[str, Any]:
    """Return the wire contract a proxy must preserve.

    The gateway is the MCP server visible to OC, so its serverInfo and
    negotiated protocol version may legitimately differ from the leaf
    provenance retained in the full snapshot.
    """

    return {"tools": contract_material(payload)["tools"]}


def tool_contract_digest(payload: dict[str, Any]) -> str:
    return _digest(tool_contract_material(payload))


__all__ = [
    "GatewayBinding", "contract_digest", "contract_material",
    "tool_contract_digest", "tool_contract_material",
]
