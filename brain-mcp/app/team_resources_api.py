"""MCP binding for ``team://`` resources through the migrated Team use cases."""
from __future__ import annotations

import json

import oc_app_bridge
import resource_contract as RESOURCE

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    if not hasattr(mcp, "resource"):
        raise ResourceSurfaceUnavailable("FastMCP instance has no .resource(); Team resources cannot be registered.")
    del principal, role, resources, cockpit_principals

    def encode(value):
        return json.dumps(value, ensure_ascii=False, indent=2)

    @mcp.resource("team://roster")
    async def roster():
        return await io(lambda: encode(oc_app_bridge.team_roster()))

    @mcp.resource("team://surface/{project}")
    async def surface(project: str):
        return await io(lambda: encode(oc_app_bridge.team_surface(project)))

    @mcp.resource("team://surface/{project}/{scope}")
    async def surface_scoped(project: str, scope: str):
        return await io(lambda: encode(oc_app_bridge.team_surface(project, scope)))

    @mcp.resource("team://roster/{role}")
    async def team_role(role: str):
        payload = await io(lambda: oc_app_bridge.team_roster(role=role))
        if payload.get("error"):
            raise ValueError("resource not found: team://roster/%s" % role)
        return encode(payload)

    @mcp.resource("team://resources/{project}/{hand}")
    async def resource_candidates(project: str, hand: str):
        return await io(lambda: encode(oc_app_bridge.team_resources(project, hand)))

    return {"templates": 5, "visibility": "scoped"}
