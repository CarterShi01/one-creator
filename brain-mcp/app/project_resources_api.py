"""Register Project Authority-owned MCP Resources."""
from __future__ import annotations

import citizen_reflect as reflect
import project_resources
import resource_contract as RESOURCE

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    from project.manager import ProjectManager
    del resources
    project_resources._manager()
    return reflect.register_resources(
        mcp, ProjectManager, io=io, principal=principal, role=role,
        cockpit_principals=cockpit_principals)
