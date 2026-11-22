"""Stable Contexture root for persistent Agent capabilities."""

from contexture import Role, Tool

from oc_app.capabilities.access import services

from .automations import AutomationsRole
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


class ResidentRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="resident",
            description=(
                "Manage unattended work supplied by persistent Agent providers; "
                "not Code Agent Sessions or Team tools."
            ),
            instructions=(
                "Use providers to inspect which persistent Agent runtimes are bound and what "
                "they can currently offer. Use automations for unattended definitions and their "
                "runs. Treat every returned ref as opaque. Provider "
                "unavailability never proves that its objects do not exist. Read the target and "
                "its supported_actions before a write, never send raw credentials, and re-read "
                "owner truth after every write receipt. Code Agent Sessions belong to hands; what an "
                "Agent is connected to belongs to its self-description."
            ),
            children=[ProvidersRole(), AutomationsRole()],
            tools=[GetResidentManifest()],
        )


__all__ = ["ResidentRole"]
