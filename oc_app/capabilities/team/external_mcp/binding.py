"""Immutable external-MCP implementation metadata attached to Team capabilities."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from oc_app.platform.connectors.agent_gateway.contracts import contract_digest

ROOT = Path(__file__).resolve().parents[4]
_IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9._-]*")
_EXPOSURES = frozenset({"native-all", "curated"})


@dataclass(frozen=True, slots=True)
class McpBinding:
    """One stable Team-capability-to-gateway-to-MCP relationship.

    A binding is sidecar metadata for a Role and its Tool cluster.  It is not
    a Contexture node, Team domain entity, deployable target, or live session.
    """

    binding_id: str
    target: str
    route: str
    contract: str
    exposure: str
    role_ref: str
    required: bool = False

    def __post_init__(self) -> None:
        for label, value in (("binding_id", self.binding_id), ("target", self.target)):
            if not _IDENTIFIER.fullmatch(value):
                raise ValueError(f"MCP {label} must be a stable lowercase identifier: {value!r}")
        if not self.route.startswith("/") or "//" in self.route:
            raise ValueError(f"MCP route must be an absolute logical path: {self.route!r}")
        if self.exposure not in _EXPOSURES:
            raise ValueError(f"unsupported MCP exposure: {self.exposure!r}")
        if self.role_ref != "team" and not self.role_ref.startswith("team/"):
            raise ValueError(f"MCP role_ref must name a Team Role: {self.role_ref!r}")
        path = self.contract_path
        try:
            path.relative_to(ROOT)
        except ValueError as failure:
            raise ValueError("MCP contract must live inside the repository") from failure

    @property
    def contract_path(self) -> Path:
        return (ROOT / self.contract).resolve()

    def load_contract(self) -> dict[str, Any]:
        try:
            payload = json.loads(self.contract_path.read_text(encoding="utf-8"))
        except FileNotFoundError as failure:
            raise ValueError(
                f"MCP binding {self.binding_id!r} is missing contract {self.contract!r}"
            ) from failure
        if payload.get("schema") != "oc.mcp-contract/1":
            raise ValueError(f"MCP binding {self.binding_id!r} has an unsupported contract schema")
        if payload.get("bindingId") != self.binding_id:
            raise ValueError(f"MCP contract identity does not match {self.binding_id!r}")
        names = [str(item.get("name") or "") for item in payload.get("tools") or ()]
        if not names or any(not name for name in names) or len(names) != len(set(names)):
            raise ValueError(f"MCP binding {self.binding_id!r} contract needs unique non-empty tools")
        actual = contract_digest(payload)
        if payload.get("digest") != actual:
            raise ValueError(
                f"MCP binding {self.binding_id!r} contract digest is stale: "
                f"expected {actual}, found {payload.get('digest')!r}"
            )
        return payload

    def to_dict(self) -> dict[str, Any]:
        contract = self.load_contract()
        return {
            "binding_id": self.binding_id,
            "target": self.target,
            "route": self.route,
            "contract": self.contract,
            "contract_digest": contract["digest"],
            "tool_count": len(contract["tools"]),
            "exposure": self.exposure,
            "role_ref": self.role_ref,
            "required": self.required,
        }


def validate_bindings(bindings: Iterable[McpBinding]) -> tuple[McpBinding, ...]:
    """Validate and freeze one complete Team external-MCP catalog."""

    rows = tuple(bindings)
    by_id: dict[str, McpBinding] = {}
    routes: set[str] = set()
    for binding in rows:
        if binding.binding_id in by_id:
            raise ValueError(f"duplicate MCP binding id: {binding.binding_id}")
        if binding.route in routes:
            raise ValueError(f"duplicate MCP binding route: {binding.route}")
        binding.load_contract()
        by_id[binding.binding_id] = binding
        routes.add(binding.route)
    return rows


__all__ = ["McpBinding", "validate_bindings"]
