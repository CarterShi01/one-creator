"""MCP binding for `area://` and `goal://` resources."""
from __future__ import annotations

import goal_resources
import resource_contract as RESOURCE

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    if not hasattr(mcp, "resource"):
        raise ResourceSurfaceUnavailable(
            "FastMCP instance has no .resource(); goal resources cannot be registered.")
    if cockpit_principals is None:
        import surface as SURFACE
        cockpit_principals = SURFACE.cockpit_principals()
    surface = resources or goal_resources
    visibility = RESOURCE.visibility(principal, role, cockpit_principals)

    def _read(uri):
        try:
            payload = surface.read(uri, visibility=visibility)
        except RESOURCE.ResourceNotFound:
            raise ValueError("resource not found: %s" % uri)
        blocks = payload.get("contents") or []
        return blocks[0].get("text", "") if blocks else ""

    @mcp.resource("area://index")
    async def area_index() -> str:
        return await io(_read, "area://index")

    @mcp.resource("area://{area}")
    async def area_declaration(area: str) -> str:
        return await io(_read, "area://%s" % area)

    @mcp.resource("goal://index")
    async def goal_index() -> str:
        return await io(_read, "goal://index")

    @mcp.resource("goal://focus")
    async def goal_focus() -> str:
        return await io(_read, "goal://focus")

    @mcp.resource("goal://{goal}")
    async def goal_declaration(goal: str) -> str:
        return await io(_read, "goal://%s" % goal)

    return {"templates": len(goal_resources.templates()), "visibility": visibility}
