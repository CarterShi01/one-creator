"""Compatibility import for the isolated Team Hermes client.

New code imports ``hermes.instances.team.client``. This module remains during
the state-preserving directory migration and contains no second implementation.
"""

from hermes.instances.team.client import TeamHermesClient


__all__ = ["TeamHermesClient"]
