"""Is this connection the one a person named their router?"""

from __future__ import annotations

from dataclasses import dataclass

from .ports import AutomationRepository


@dataclass(frozen=True, slots=True)
class RouterConnections:
    repository: AutomationRepository

    def is_router_connection(self, principal_ref: str, client_id: str) -> bool:
        ref = principal_ref if principal_ref.startswith("principal://") else f"principal://{principal_ref}"
        return self.repository.seat_for_client(ref, client_id) is not None


__all__ = ["RouterConnections"]
