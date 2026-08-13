"""Register reflected WorkItem Resources on the MCP surface."""

import citizen_reflect as reflect
import workitem_resources  # noqa: F401 -- context index provider
import resource_contract as RESOURCE

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    from workitem.manager import WorkItemManager
    return reflect.register_resources(
        mcp, WorkItemManager, io=io, principal=principal, role=role,
        cockpit_principals=cockpit_principals)
