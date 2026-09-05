"""Team-bound API-only Hermes instance."""

from .client import TeamHermesClient

# Runtime services are imported from ``hermes.instances.team.service`` so an
# OC App client import never pulls aiohttp or the Hermes agent runtime.
__all__ = ["TeamHermesClient"]
