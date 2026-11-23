"""What Agents report about the work they run themselves: providers and automations."""

from contexture import Role, Tool

from oc_app.capabilities.access import services

from .automations import AutomationDefinitionsRole, AutomationRunsRole
from .providers import ProvidersRole


class GetResidentManifest(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="manifest",
            description="Read the sanitized Resident provider, offer, and automation summary.",
            read_only=True,
        )

    async def invoke(self) -> dict:
        return await services(self).resident_api.manifest()


class ReportsRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="reports",
            description=(
                "What Agents report about the unattended work they run on their own platforms: "
                "providers, definitions and runs; not Code Agent Sessions or Team tools."
            ),
            instructions=(
                "Use providers to inspect which persistent Agent runtimes are bound and what "
                "they can currently offer. Automation does not belong to OC: Agents run their own "
                "scheduled tasks and report them here, and OC only keeps the record. Open "
                "definitions for what an automation does and its declared schedule; open runs for "
                "what it reported. A Definition is not a Run, and a Run is not a Work Task. "
                "Treat every returned ref as opaque. Provider "
                "unavailability never proves that its objects do not exist. Read the target and "
                "its supported_actions before a write, never send raw credentials, and re-read "
                "owner truth after every write receipt. Code Agent Sessions belong to hands; what an "
                "Agent is connected to belongs to its self-description."
            ),
            children=[ProvidersRole(), AutomationDefinitionsRole(), AutomationRunsRole()],
            tools=[GetResidentManifest()],
        )


__all__ = ["ReportsRole"]
