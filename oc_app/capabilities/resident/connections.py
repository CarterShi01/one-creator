"""Contexture projection of connections reachable through Resident providers."""

from contexture import Role, Skill, Tool
from typing import Annotated
from pydantic import Field, StrictInt

from oc_app.capabilities.access import services


class ListConnections(Tool):
    def __init__(self) -> None:
        super().__init__(name="list", description="List sanitized Resident external connections without private configuration.", read_only=True)

    async def invoke(self, provider_ref: str = "", kind: str = "", direction: str = "",
                     state: str = "", limit: int = 100,
                     cursor: str | None = None) -> dict:
        return await services(self).resident_api.list_connections(
            provider_ref=provider_ref, kind=kind, direction=direction,
            state=state, limit=limit, cursor=cursor,
        )


class GetConnection(Tool):
    def __init__(self) -> None:
        super().__init__(name="get", description="Read one Connection's declaration, provider, evidence, freshness, and supported actions.", read_only=True)

    async def invoke(self, connection_ref: str) -> dict:
        return await services(self).resident_api.get_connection(connection_ref)


class ReportConnectionObservation(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="report-observation",
            description="Report bounded health and authorization evidence for a Connection owned by this Provider principal.",
        )

    async def invoke(self, provider_ref: str, connection_ref: str, generation: Annotated[StrictInt, Field(gt=0)],
                     observed_at: str, state: str, evidence_digest: str,
                     detail_code: str, declaration: dict,
                     idempotency_key: str) -> dict:
        return await services(self).resident_api.report_connection_observation(
            provider_ref, connection_ref, generation, observed_at, state,
            evidence_digest, detail_code, declaration, idempotency_key,
        )


class DiagnoseConnection(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="diagnose-connection",
            description="Determine whether a Resident external connection is usable and why it is not.",
            instructions=(
                "1. List Connections while preserving source warnings. 2. Get the exact connection_ref "
                "and its Provider. 3. Compare declaration, authorization state, last passive evidence, "
                "freshness, and supported_actions. 4. Separate provider outage, expired authorization, "
                "connector failure, and downstream Information processing failure. 5. Report evidence "
                "and the narrowest next action; do not send a test message or change configuration while diagnosing."
            ),
            uses=(
                "resident/connections/list", "resident/connections/get",
                "resident/providers/get",
            ),
        )


class ConnectionsRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="connections",
            description=(
                "Inspect external channels, data sources, and applications reachable through Resident providers."
            ),
            instructions=(
                "A Resident Connection is a provider-facing external integration, not an OC Machine, "
                "program credential, or Team tool route. List first, then get the exact connection_ref. "
                "Distinguish declaration from live evidence and preserve stale or unavailable state. "
                "Never expose raw credentials, never treat a configured file as proof of connectivity, "
                "and never infer that an Information event was processed merely because its ingress is connected."
            ),
            skills=[DiagnoseConnection()],
            tools=[ListConnections(), GetConnection(), ReportConnectionObservation()],
        )


__all__ = ["ConnectionsRole"]
