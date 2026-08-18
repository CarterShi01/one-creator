"""Register WorkItem Authority-owned MCP Resources."""

import citizen_reflect as reflect
import resource_contract as RESOURCE
import workitem_resources

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    from project.workitem.manager import WorkItemManager
    del resources
    workitem_resources._manager()
    return reflect.register_resources(
        mcp, WorkItemManager, io=io, principal=principal, role=role,
        cockpit_principals=cockpit_principals)
