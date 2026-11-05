"""Read adapter for Providers whose host reports facts through OC MCP."""

from __future__ import annotations

from datetime import datetime, timezone

from ..domain import automation_ref, provider_ref


def _unsupported() -> dict:
    return {"ok": False, "error": {
        "code": "resident-action-unsupported",
        "message": "This Agent Reported Provider does not expose an OC control API",
    }}


class ReportedResidentProvider:
    """A Provider implementation backed only by the OC report ledger."""

    def __init__(self, provider_id: str, display_name: str, reports,
                 *, declared_offers: tuple[str, ...] = (), clock=None,
                 ttl_seconds: int = 300) -> None:
        self.provider_id = provider_id
        self.provider_ref = provider_ref(provider_id)
        self.display_name = str(display_name or provider_id)[:160]
        self.reports = reports
        self.declared_offers = tuple(sorted(set(declared_offers)))
        self.clock = clock or (lambda: datetime.now(timezone.utc).isoformat())
        self.ttl_seconds = max(1, min(int(ttl_seconds), 86_400))

    def _freshness(self, observed_at: str | None) -> dict:
        try:
            observed = datetime.fromisoformat(str(observed_at).replace("Z", "+00:00"))
            now = datetime.fromisoformat(str(self.clock()).replace("Z", "+00:00"))
            if now.tzinfo is None or observed.tzinfo is None or observed > now:
                raise ValueError("invalid observation time")
            age = int((now - observed).total_seconds())
        except (TypeError, ValueError):
            return {"state": "unknown", "ttl_seconds": self.ttl_seconds}
        return {
            "state": "fresh" if age <= self.ttl_seconds else "stale",
            "ttl_seconds": self.ttl_seconds, "age_seconds": age,
        }

    def _observed(self, value: dict) -> dict:
        return {**value, "freshness": self._freshness(value.get("observed_at"))}

    async def describe(self) -> dict:
        record = self.reports.latest("provider", self.provider_ref)
        observed = record["payload"] if record is not None else {}
        freshness = self._freshness(record["observed_at"] if record is not None else None)
        return {
            "schema": "oc.resident-provider/1", "ref": self.provider_ref,
            "kind": self.provider_id, "display_name": self.display_name,
            "state": (observed.get("state", "declared")
                      if freshness["state"] == "fresh" else
                      "stale" if record is not None else "declared"),
            "control_mode": "agent-reported",
            "offers": observed.get("offers", list(self.declared_offers)),
            "supported_actions": ["read", "report"],
            "observed_at": record["observed_at"] if record is not None else None,
            "freshness": freshness,
            "observation": ({
                "generation": record["sequence"], "observed_at": record["observed_at"],
                "evidence_digest": observed.get("evidence_digest", ""),
            } if record is not None else None),
        }

    async def list_definitions(self) -> dict:
        rows = [self._observed(record["payload"]) for record in self.reports.latest_for_provider(
            "definition", self.provider_ref,
        )]
        return {"ok": True, "automations": [
            {key: value for key, value in row.items() if key != "instruction"}
            for row in rows
        ]}

    async def get_definition(self, external_id: str) -> dict:
        ref = automation_ref(self.provider_id, external_id)
        record = self.reports.latest("definition", ref)
        if record is None:
            raise KeyError("Resident Automation not found")
        return {"ok": True, "automation": self._observed(record["payload"])}

    async def validate_definition(self, proposal: dict) -> dict:
        return _unsupported()

    async def create_definition(self, proposal: dict) -> dict:
        return _unsupported()

    async def update_definition(self, external_id: str, patch: dict,
                                expected_revision: str = "") -> dict:
        return _unsupported()

    async def delete_definition(self, external_id: str,
                                expected_revision: str = "") -> dict:
        return _unsupported()

    async def pause_definition(self, external_id: str, reason: str = "",
                               expected_revision: str = "") -> dict:
        return _unsupported()

    async def resume_definition(self, external_id: str,
                                expected_revision: str = "") -> dict:
        return _unsupported()

    async def list_runs(self, external_id: str, offset: int = 0,
                        limit: int = 50) -> dict:
        parent = automation_ref(self.provider_id, external_id)
        rows = [self._observed(record["payload"]) for record in self.reports.latest_for_provider(
            "run", self.provider_ref,
        ) if record["payload"].get("automation_ref") == parent]
        page = rows[offset:offset + max(1, min(int(limit), 500))]
        return {"ok": True, "runs": page, "total": len(rows), "offset": offset}

    async def get_run(self, external_id: str, run_external_id: str) -> dict:
        from ..domain import run_ref
        ref = run_ref(self.provider_id, external_id, run_external_id)
        record = self.reports.latest("run", ref)
        if record is None:
            raise KeyError("Resident Automation Run not found")
        return {"ok": True, "run": self._observed(record["payload"])}

    async def get_run_output(self, external_id: str, run_external_id: str,
                             byte_budget: int = 262_144) -> dict:
        return _unsupported()

    async def start_run(self, external_id: str) -> dict:
        return _unsupported()

    async def list_connections(self) -> dict:
        rows = [self._observed(record["payload"]) for record in self.reports.latest_for_provider(
            "connection", self.provider_ref,
        )]
        return {"ok": True, "connections": rows}

    async def get_connection(self, external_id: str) -> dict:
        from ..domain import connection_ref
        ref = connection_ref(self.provider_id, external_id)
        record = self.reports.latest("connection", ref)
        if record is None:
            raise KeyError("Resident Connection not found")
        return {"ok": True, "connection": self._observed(record["payload"])}


__all__ = ["ReportedResidentProvider"]
