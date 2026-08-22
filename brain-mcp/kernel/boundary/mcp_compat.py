"""Brain's narrow compatibility seam for the MCP 2 SDK.

Contexture and Brain share the repository environment.  Contexture is built on
MCP 2's ``MCPServer``; Brain historically imported MCP 1's ``FastMCP``.  The
business-facing Brain registration API is deliberately kept stable here while
the wire server is the current SDK object.  No domain module may import an SDK
version-specific server path directly.
"""
from __future__ import annotations

from typing import Any

try:
    from mcp.server.mcpserver import Context, MCPServer
except ModuleNotFoundError:  # offline pure-logic selftests intentionally omit the SDK
    Context = object
    MCPServer = None


class FastMCP(MCPServer if MCPServer is not None else object):
    """MCP 2 server with the small construction shape Brain already owns.

    MCP 2 moved host/port from construction to its serving methods.  Brain's
    composition root owns these values, so retain them as explicit defaults for
    HTTP serving while delegating all tool/resource registration to MCPServer.
    """

    def __init__(self, name: str, *, host: str = "127.0.0.1", port: int = 8000,
                 **kwargs: Any) -> None:
        if MCPServer is None:
            raise RuntimeError("MCP SDK is required to construct the Brain wire server")
        super().__init__(name=name, **kwargs)
        self.host = host
        self.port = port

    def streamable_http_app(self, **kwargs: Any):
        kwargs.setdefault("host", self.host)
        return super().streamable_http_app(**kwargs)

    def run(self, transport: str = "stdio", **kwargs: Any) -> None:
        if transport == "streamable-http":
            kwargs.setdefault("host", self.host)
            kwargs.setdefault("port", self.port)
        super().run(transport=transport, **kwargs)


__all__ = ["Context", "FastMCP"]
