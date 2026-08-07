"""MCP binding for `notebook://` resources."""
from __future__ import annotations

import context_resources
import context_resources_api as CONTEXT_API
import notebook_resources

ResourceSurfaceUnavailable = CONTEXT_API.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    if not hasattr(mcp, "resource"):
        raise ResourceSurfaceUnavailable(
            "FastMCP instance has no .resource(); notebook resources cannot be registered.")
    if cockpit_principals is None:
        import surface as SURFACE
        cockpit_principals = SURFACE.cockpit_principals()
    surface = resources or notebook_resources
    visibility = CONTEXT_API._visibility(principal, role, cockpit_principals)

    def _read(uri):
        try:
            payload = surface.read(uri, visibility=visibility)
        except context_resources.ResourceNotFound:
            raise ValueError("resource not found: %s" % uri)
        blocks = payload.get("contents") or []
        return blocks[0].get("text", "") if blocks else ""

    @mcp.resource("notebook://{path}")
    async def notebook_document(path: str) -> str:
        return await io(_read, "notebook://%s" % path)

    return {"templates": len(notebook_resources.templates()), "visibility": visibility}
