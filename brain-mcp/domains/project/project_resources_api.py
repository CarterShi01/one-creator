"""MCP binding for `project://` resources."""
from __future__ import annotations

import project_resources
import resource_contract as RESOURCE

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    if not hasattr(mcp, "resource"):
        raise ResourceSurfaceUnavailable(
            "FastMCP instance has no .resource(); project resources cannot be registered.")
    if cockpit_principals is None:
        import surface as SURFACE
        cockpit_principals = SURFACE.cockpit_principals()
    surface = resources or project_resources
    visibility = RESOURCE.visibility(principal, role, cockpit_principals)

    def _read(uri):
        try:
            payload = surface.read(uri, visibility=visibility)
        except RESOURCE.ResourceNotFound:
            raise ValueError("resource not found: %s" % uri)
        blocks = payload.get("contents") or []
        return blocks[0].get("text", "") if blocks else ""

    @mcp.resource("project://index")
    async def project_index() -> str:
        return await io(_read, "project://index")

    @mcp.resource("project://{project}")
    async def project_declaration(project: str) -> str:
        return await io(_read, "project://%s" % project)

    return {"templates": len(project_resources.templates()), "visibility": visibility}
