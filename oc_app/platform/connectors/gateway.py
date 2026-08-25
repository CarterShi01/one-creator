"""Reach third-party MCP servers through the shared connector gateway."""

from __future__ import annotations

import os
from typing import Any, Protocol


class Gateway(Protocol):
    """The transport contract needed by a Contexture Tool."""

    async def call(self, connector: str, operation: str,
                   arguments: dict[str, Any]) -> Any: ...


class UnreachableGateway:
    """Fail explicitly when the deployment has no usable gateway client."""

    def __init__(self, reason: str) -> None:
        self._reason = reason

    async def call(self, connector: str, operation: str,
                   arguments: dict[str, Any]) -> Any:
        raise RuntimeError(
            f"external capability {connector}:{operation} is unavailable — "
            f"{self._reason}. Set OC_GATEWAY_URL to the MCP gateway that fronts "
            "third-party connectors."
        )


def configured_gateway() -> Gateway:
    """Return the deployment gateway handle without assigning it to Team."""
    url = os.environ.get("OC_GATEWAY_URL", "").strip()
    if not url:
        return UnreachableGateway("OC_GATEWAY_URL is not set")
    return UnreachableGateway(
        f"a client for {url} is not wired yet; connector operations are declared "
        "but not yet routed"
    )


__all__ = ["Gateway", "UnreachableGateway", "configured_gateway"]
