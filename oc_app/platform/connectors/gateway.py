"""Compatibility facade for the shared AgentGateway Channel."""

from __future__ import annotations

from typing import Any, Protocol

from .agent_gateway import (
    AgentGatewayChannel, ExternalToolStatusRegistry, configured_channel,
)


class Gateway(Protocol):
    """The transport contract needed by a Contexture Tool."""

    async def call(self, connector: str, operation: str,
                   arguments: dict[str, Any], *, read_only: bool = False) -> Any: ...


def configured_gateway(*, bindings,
                       registry: ExternalToolStatusRegistry | None = None) -> AgentGatewayChannel:
    """Build the one lifecycle-aware client manager from Team declarations."""

    return configured_channel(
        bindings=bindings,
        registry=registry,
    )


__all__ = ["AgentGatewayChannel", "Gateway", "configured_gateway"]
