"""MCP protocol surface backed by the compiled Contexture runtime."""

from .application import McpSurface, build_mcp_surface

__all__ = ["McpSurface", "build_mcp_surface"]
