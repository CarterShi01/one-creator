"""MCP binding for `board://` resources."""
from __future__ import annotations

import board_resources
import context_resources
import context_resources_api as CONTEXT_API

ResourceSurfaceUnavailable = CONTEXT_API.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    if not hasattr(mcp, "resource"):
        raise ResourceSurfaceUnavailable(
            "FastMCP instance has no .resource(); board resources cannot be registered.")
    if cockpit_principals is None:
        import surface as SURFACE
        cockpit_principals = SURFACE.cockpit_principals()
    surface = resources or board_resources
    visibility = CONTEXT_API._visibility(principal, role, cockpit_principals)

    def _read(uri):
        try:
            payload = surface.read(uri, visibility=visibility)
        except context_resources.ResourceNotFound:
            raise ValueError("resource not found: %s" % uri)
        blocks = payload.get("contents") or []
        return blocks[0].get("text", "") if blocks else ""

    @mcp.resource("board://{project}/mine")
    async def board_mine(project: str) -> str:
        return await io(_read, "board://%s/mine" % project)

    return {"templates": len(board_resources.templates()), "visibility": visibility}
