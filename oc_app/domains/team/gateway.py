"""Reaching third-party MCP servers through one gateway.

Every external capability a profile holds goes out through this one handle, so a
credential for a third-party service is custodied at the gateway instead of
being distributed to every hand. The gateway narrows per profile on its own
route; the tool that calls it narrows by existing at all. Neither layer is load
bearing alone, and that is the point.

The handle is opened once, before the first request, by `Channels`. A gateway
that cannot be reached therefore fails in front of whoever started the server
rather than in front of the first caller who needed it.
"""
from __future__ import annotations

import os
from typing import Any, Protocol


class Gateway(Protocol):
    """What a Tool needs from the outside world, and nothing more."""

    async def call(self, connector: str, operation: str,
                   arguments: dict[str, Any]) -> Any: ...


class UnreachableGateway:
    """The stand-in used when no gateway address is configured.

    It refuses rather than pretending: a profile whose external tools silently
    returned nothing would look equipped while being unable to act, which is
    worse than being told the capability is not wired up here.
    """

    def __init__(self, reason: str) -> None:
        self._reason = reason

    async def call(self, connector: str, operation: str,
                   arguments: dict[str, Any]) -> Any:
        raise RuntimeError(
            f"external capability {connector}:{operation} is unavailable — "
            f"{self._reason}. Set OC_GATEWAY_URL to the MCP gateway that fronts "
            "third-party connectors."
        )


def configured() -> Gateway:
    """The gateway named by the environment, or a handle that says why not."""
    url = os.environ.get("OC_GATEWAY_URL", "").strip()
    if not url:
        return UnreachableGateway("OC_GATEWAY_URL is not set")
    return UnreachableGateway(
        f"a client for {url} is not wired yet; connector operations are declared "
        "but not yet routed"
    )


__all__ = ["Gateway", "UnreachableGateway", "configured"]
