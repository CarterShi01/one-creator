"""Contexture projection of reported provider declarations and observations."""

from contexture import Role, Skill, Tool
from typing import Annotated
from pydantic import Field, StrictInt

from oc_app.capabilities.access import services


class ListProviders(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="list",
            description="List bound persistent Agent providers without private configuration.",
            read_only=True,
        )

    async def invoke(self, state: str = "", offer: str = "") -> dict:
        return await services(self).resident_api.list_providers(state=state, offer=offer)


class GetProvider(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="get",
            description="Read one provider's declaration, offers, observation evidence, and freshness.",
            read_only=True,
        )

    async def invoke(self, provider_ref: str) -> dict:
        return await services(self).resident_api.get_provider(provider_ref)


class ReportProviderObservation(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="report-observation",
            description="Report bounded health and capability evidence for the Provider bound to this principal.",
        )

    async def invoke(self, provider_ref: str, generation: Annotated[StrictInt, Field(gt=0)], observed_at: str,
                     state: str, offers: list[str], evidence_digest: str,
                     idempotency_key: str) -> dict:
        return await services(self).resident_api.report_provider_observation(
            provider_ref, generation, observed_at, state, offers,
            evidence_digest, idempotency_key,
        )


class DiagnoseProvider(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="diagnose-provider",
            description="Determine whether a persistent Agent provider can perform a requested job.",
            instructions=(
                "1. List providers and preserve partial-source warnings. "
                "2. Get the exact provider_ref; do not choose by display name alone. "
                "3. Compare the requested capability with offers and required evidence. "
                "4. Treat stale evidence as unknown, not ready, and distinguish provider outage "
                "from an unsupported capability. 5. Report the evidence and the narrowest safe "
                "next action; do not change an Automation or Connection while diagnosing."
            ),
            uses=("automation/reports/providers/list", "automation/reports/providers/get"),
        )


class ProvidersRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="providers",
            description=(
                "Inspect persistent Agent provider bindings, capability offers, and observed readiness."
            ),
            instructions=(
                "A Provider is the persistent runtime that executes Resident work; it is not an "
                "OC Machine or a Hands Session. List before selecting, then get the chosen Provider "
                "for evidence, freshness, offers, and supported actions. Distinguish declared, ready, "
                "degraded, unavailable, and stale. Never infer readiness from a configured URL or "
                "installed file, and never expose provider credentials or private runtime metadata."
            ),
            skills=[DiagnoseProvider()],
            tools=[ListProviders(), GetProvider(), ReportProviderObservation()],
        )


__all__ = ["ProvidersRole"]
