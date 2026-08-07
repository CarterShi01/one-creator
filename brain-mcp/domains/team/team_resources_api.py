"""MCP binding for `team://` resources."""
from __future__ import annotations

import context_resources
import context_resources_api as CONTEXT_API
import team_resources

ResourceSurfaceUnavailable = CONTEXT_API.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    if not hasattr(mcp, "resource"):
        raise ResourceSurfaceUnavailable(
            "FastMCP instance has no .resource(); team resources cannot be registered.")
    if cockpit_principals is None:
        import surface as SURFACE
        cockpit_principals = SURFACE.cockpit_principals()
    surface = resources or team_resources
    visibility = CONTEXT_API._visibility(principal, role, cockpit_principals)

    def _read(uri):
        try:
            payload = surface.read(uri, visibility=visibility)
        except context_resources.ResourceNotFound:
            raise ValueError("resource not found: %s" % uri)
        blocks = payload.get("contents") or []
        return blocks[0].get("text", "") if blocks else ""

    @mcp.resource("team://surface/{project}")
    async def team_surface_project(project: str) -> str:
        return await io(_read, "team://surface/%s" % project)

    @mcp.resource("team://surface/{project}/{scope}")
    async def team_surface_project_scope(project: str, scope: str) -> str:
        return await io(_read, "team://surface/%s/%s" % (project, scope))

    @mcp.resource("team://roster")
    async def team_roster_all() -> str:
        return await io(_read, "team://roster")

    @mcp.resource("team://roster/{role}")
    async def team_roster_role(role: str) -> str:
        return await io(_read, "team://roster/%s" % role)

    @mcp.resource("team://resources/{project}/{hand}")
    async def team_project_resources(project: str, hand: str) -> str:
        return await io(_read, "team://resources/%s/%s" % (project, hand))

    return {"templates": len(team_resources.templates()), "visibility": visibility}
