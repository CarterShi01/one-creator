"""Stable Contexture root for persistent Agent capabilities."""

from contexture import Role, Tool

from oc_app.capabilities.access import services

from .automations import AutomationsRole
from .connections import ConnectionsRole
from .providers import ProvidersRole


class GetResidentManifest(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="manifest",
            description="Read the sanitized Resident provider, offer, automation, and connection summary.",
            read_only=True,
        )

    async def invoke(self) -> dict:
        return await services(self).resident_api.manifest()


class ResidentRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="resident",
            description=(
                "Manage unattended work and external service connections supplied by "
                "persistent Agent providers; not Code Agent Sessions, Machines, or Team tools."
            ),
            instructions=(
                "Use providers to inspect which persistent Agent runtimes are bound and what "
                "they can currently offer. Use automations for unattended definitions and their "
                "runs. Use connections for external channels, data sources, and applications "
                "reachable through those providers. Treat every returned ref as opaque. Provider "
                "unavailability never proves that its objects do not exist. Read the target and "
                "its supported_actions before a write, never send raw credentials, and re-read "
                "owner truth after every write receipt. Machine identity belongs to infrastructure, "
                "Code Agent Sessions belong to hands, and Team tool routing belongs to agentgateway."
            ),
            children=[ProvidersRole(), AutomationsRole(), ConnectionsRole()],
            tools=[GetResidentManifest()],
        )


__all__ = ["ResidentRole"]
