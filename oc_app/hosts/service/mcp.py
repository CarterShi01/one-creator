"""Build the MCP wire surface from an already compiled Contexture app."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from contexture.server import ContextureOptions, HeaderRootSelector


@dataclass(frozen=True, slots=True)
class McpSurface:
    server: Any
    application: Any
    transport: dict[str, Any]


def build_mcp_surface(compiled: Any, options: ContextureOptions) -> McpSurface:
    # One canonical OC Index serves all Hermes instances. Each client may
    # attenuate the complete root trees it can see through Contexture-Roots.
    server = compiled.server(root_selector=HeaderRootSelector())
    wire = server.build(auth=options.auth)
    transport = options.transport_kwargs()
    transport.pop("port", None)  # The outer ASGI server owns the listener.
    return McpSurface(
        server=server,
        application=wire.streamable_http_app(**transport),
        transport=transport,
    )


__all__ = ["McpSurface", "build_mcp_surface"]
