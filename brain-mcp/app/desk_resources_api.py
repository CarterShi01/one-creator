"""MCP binding for Desk Authority-owned ``desk://`` Resources."""
from __future__ import annotations

import desk_resources
import resource_contract as RESOURCE
import oc_app_bridge


ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    if not hasattr(mcp, "resource"):
        raise ResourceSurfaceUnavailable(
            "FastMCP instance has no .resource(); Desk Resources cannot be registered.")
    if cockpit_principals is None:
        import surface as SURFACE
        cockpit_principals = SURFACE.cockpit_principals()
    visibility = RESOURCE.visibility(principal, role, cockpit_principals)
    # Identity remains resolved by the Brain host.  The resulting principal-
    # bound file authority is constructed by oc_app's Storage adapter.
    surface = resources or desk_resources.DeskResources(
        principal, desk_factory=oc_app_bridge.desk_factory, reader=oc_app_bridge.desk_read)

    def _read(uri):
        try:
            payload = surface.read(uri)
        except RESOURCE.ResourceNotFound:
            raise ValueError("resource not found: %s" % uri) from None
        blocks = payload.get("contents") or []
        return blocks[0].get("text", "") if blocks else ""

    @mcp.resource("desk://{principal}/{path}")
    async def central_desk_file(principal: str, path: str) -> str:
        return await io(_read, "desk://%s/%s" % (principal, path))

    return {"templates": len(desk_resources.templates()), "visibility": visibility}
