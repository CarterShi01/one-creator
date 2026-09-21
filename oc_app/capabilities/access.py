"""Typed access to OC execution dependencies from Contexture capabilities."""

from __future__ import annotations

from typing import Any


def runtime(subject: Any) -> Any:
    """Return the Contexture-injected application handle.

    Isolated capability tests historically pass their small fixture directly
    as ``channels``.  Accepting that shape here keeps those tests narrow while
    production always supplies :class:`OcApplicationRuntime`.
    """

    return getattr(subject, "channels", subject)


def services(subject: Any) -> Any:
    """Return direct in-process Application Services, never a transport."""

    handle = runtime(subject)
    return getattr(handle, "services", handle)


def agent_gateway(subject: Any) -> Any:
    """Return OC's one outbound MCP gateway channel."""

    handle = runtime(subject)
    if hasattr(handle, "agent_gateway"):
        return handle.agent_gateway
    # Compatibility for small pre-runtime fixtures; production never uses it.
    if hasattr(handle, "gateway"):
        return handle.gateway
    raise RuntimeError("the OC application runtime has no AgentGatewayChannel")


__all__ = ["agent_gateway", "runtime", "services"]
