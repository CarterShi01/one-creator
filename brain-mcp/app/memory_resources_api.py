"""MCP binding for Memory Authority-owned ``memory://`` Resources."""
from __future__ import annotations

import _repo
import projects_registry as projects
import resource_contract as RESOURCE
import oc_app_bridge


ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def _default_surface(*, principal, role, visibility):
    del principal, role
    declarations = projects.declarations()
    founder = visibility == "founder"
    # Membership is not part of the MCP registration context. Until that scope
    # is carried by the connection, non-founder discovery stays empty rather
    # than guessing from project exposure.
    allowed = tuple(sorted(declarations)) if founder else ()
    # The Brain facade remains responsible for deriving visibility.  Once it
    # has done so, the resource is served by the new oc_app Memory use case and
    # Storage adapter, not the legacy MemoryManager.
    return oc_app_bridge.memory_resources(allowed_projects=allowed, founder=founder)


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    if not hasattr(mcp, "resource"):
        raise ResourceSurfaceUnavailable(
            "FastMCP instance has no .resource(); Memory Resources cannot be registered.")
    if cockpit_principals is None:
        import surface as SURFACE
        cockpit_principals = SURFACE.cockpit_principals()
    visibility = RESOURCE.visibility(principal, role, cockpit_principals)
    surface = resources or _default_surface(
        principal=principal, role=role, visibility=visibility)

    def _read(uri):
        try:
            payload = surface.read(uri)
        except (LookupError, PermissionError, ValueError):
            # Invalid, absent, and unauthorized refs deliberately share one
            # external shape. Infrastructure faults still propagate loudly.
            raise ValueError("resource not found: %s" % uri) from None
        blocks = payload.get("contents") or []
        return blocks[0].get("text", "") if blocks else ""

    @mcp.resource("memory://project/{project}")
    async def project_memory(project: str) -> str:
        return await io(_read, "memory://project/%s" % project)

    @mcp.resource("memory://global/{name}")
    async def global_memory(name: str) -> str:
        return await io(_read, "memory://global/%s" % name)

    return {"templates": len(oc_app_bridge.memory_templates()),
            "visibility": visibility}
