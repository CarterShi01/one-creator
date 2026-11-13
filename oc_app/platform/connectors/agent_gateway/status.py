"""In-memory observations for declared external MCP bindings."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from threading import RLock
from typing import Any, Iterable

from .contracts import GatewayBinding, tool_contract_digest
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True, slots=True)
class BindingStatus:
    binding_id: str
    target: str
    route: str
    role_ref: str
    state: str
    declared_tool_count: int
    contract_digest: str
    observed_tool_count: int | None = None
    observed_digest: str | None = None
    last_initialized: str | None = None
    last_success: str | None = None
    last_failure: str | None = None
    error: str | None = None
    next_retry: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ExternalToolStatusRegistry:
    """Thread-safe projection store; declarations remain the source of truth."""

    def __init__(self, bindings: Iterable[GatewayBinding]) -> None:
        self._lock = RLock()
        self._rows: dict[str, BindingStatus] = {}
        self._changes: ChangePublisher | None = None
        for binding in bindings:
            contract = binding.load_contract()
            self._rows[binding.binding_id] = BindingStatus(
                binding_id=binding.binding_id,
                target=binding.target,
                route=binding.route,
                role_ref=binding.role_ref,
                state="declared",
                declared_tool_count=len(contract["tools"]),
                # The runtime sees agentgateway as the MCP server, so its
                # serverInfo/protocol provenance is expected to differ from
                # the captured leaf.  Publish the tool-only digest here so it
                # is directly comparable with ``observed_digest``.
                contract_digest=tool_contract_digest(contract),
            )

    def bind_changes(self, publisher: ChangePublisher) -> None:
        if self._changes is not None and self._changes is not publisher:
            raise ValueError("A gateway status registry belongs to one application")
        self._changes = publisher

    def update(self, binding_id: str, **changes: Any) -> BindingStatus:
        with self._lock:
            current = self._rows[binding_id]
            updated = replace(current, **changes)
            self._rows[binding_id] = updated
        if updated != current:
            emit_change(self._changes, "system", "system://external-tools", scope={
                "read_path": "/v1/system/external-tools", "aggregate": True,
            })
        return updated

    def get(self, binding_id: str) -> BindingStatus:
        with self._lock:
            return self._rows[binding_id]

    def rows(self) -> tuple[BindingStatus, ...]:
        with self._lock:
            return tuple(self._rows[key] for key in sorted(self._rows))


__all__ = ["BindingStatus", "ExternalToolStatusRegistry", "now"]
