"""What else happens when a person disconnects one of their Agents."""

from __future__ import annotations

from dataclasses import dataclass

from .ports import WorkPresence


@dataclass(slots=True)
class AgentLifecycle:
    #: Work's presence rows; bound after Work's lease service is built.
    presence: WorkPresence | None = None

    def disconnected(self, owner: str, client_id: str) -> dict | None:
        """Account revoked an Agent's authorization: its presence rows go (02-21)."""

        if self.presence is None:
            return None
        return self.presence.forget_client(owner, client_id)


__all__ = ["AgentLifecycle"]
