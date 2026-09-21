"""Read-only System projection over declared bindings and runtime observations."""

from __future__ import annotations

from datetime import datetime, timezone

from .status import ExternalToolStatusRegistry


class ExternalToolsProjection:
    def __init__(self, registry: ExternalToolStatusRegistry) -> None:
        self.registry = registry

    def overview(self) -> dict:
        rows = [status.to_dict() | {
            "deployed_unit_ref": "deployed-unit://core/agentgateway",
        } for status in self.registry.rows()]
        return {
            "schema": "oc.external-tools/1",
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "source": {"ok": True, "state": "ok" if rows else "empty"},
            "count": len(rows),
            "external_tools": rows,
        }


__all__ = ["ExternalToolsProjection"]
