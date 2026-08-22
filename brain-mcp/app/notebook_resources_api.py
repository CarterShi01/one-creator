"""MCP binding for `notebook://` resources."""
from __future__ import annotations

import notebook_resources
import resource_contract as RESOURCE
import oc_app_bridge

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    if not hasattr(mcp, "resource"):
        raise ResourceSurfaceUnavailable(
            "FastMCP instance has no .resource(); notebook resources cannot be registered.")
    if cockpit_principals is None:
        import surface as SURFACE
        cockpit_principals = SURFACE.cockpit_principals()
    # The host still owns visibility and URI registration.  The default read
    # implementation is the migrated oc_app adapter; injected legacy surfaces
    # remain accepted for the existing contract tests during transition.
    surface = resources or oc_app_bridge.notebook_resources()
    visibility = RESOURCE.visibility(principal, role, cockpit_principals)

    def _read(uri):
        try:
            payload = surface.read(uri, visibility=visibility)
        except (RESOURCE.ResourceNotFound, FileNotFoundError, ValueError):
            raise ValueError("resource not found: %s" % uri) from None
        blocks = payload.get("contents") or []
        return blocks[0].get("text", "") if blocks else ""

    @mcp.resource("notebook://{path}")
    async def notebook_document(path: str) -> str:
        return await io(_read, "notebook://%s" % path)

    return {"templates": len(oc_app_bridge.notebook_templates()), "visibility": visibility}
