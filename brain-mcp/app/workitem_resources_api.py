"""MCP bindings for WorkItem resources during the ``oc_app`` cutover."""

import json

import board_resources
import object_scope
import oc_app_bridge
import resource_contract as RESOURCE
import workitem_resources
import workitem_resources

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    if not hasattr(mcp, "resource"):
        raise ResourceSurfaceUnavailable("FastMCP instance has no .resource(); WorkItem resources cannot be registered.")
    del role, resources, cockpit_principals
    surface = workitem_resources.WorkItemBodyResources(
        authorize=lambda project: object_scope.require_project(principal, project))

    def encode(value):
        return json.dumps(value, ensure_ascii=False, indent=2)

    def not_found(uri, error):
        raise ValueError("resource not found: " + uri) from error

    @mcp.resource("workitem://{project}/{workitem}/context")
    async def workitem_context(project: str, workitem: str):
        try:
            object_scope.require_project(principal, project)
            return await io(lambda: encode(oc_app_bridge.workitem_context(project, workitem)))
        except (KeyError, ValueError) as error:
            return not_found("workitem://%s/%s/context" % (project, workitem), error)

    @mcp.resource("board://{project}/mine")
    async def board_mine(project: str):
        try:
            payload = board_resources.read("board://%s/mine" % project, visibility="scoped")
        except RESOURCE.ResourceNotFound as error:
            return not_found("board://%s/mine" % project, error)
        return (payload.get("contents") or [{}])[0].get("text", "")

    @mcp.resource("work://{project}/{path}")
    async def work_unit(project: str, path: str):
        from oc_app.domains.workitem.infrastructure import WorkUnitNotFound
        try:
            adapter = oc_app_bridge.work_unit_resources(authorize=surface.authorize, resolve=surface._resolve)
            return await io(lambda: adapter.read(project, path))
        except WorkUnitNotFound as error:
            return not_found("work://%s/%s" % (project, path), error)

    @mcp.resource("artifact://{workitem}/{artifact}")
    async def artifact(workitem: str, artifact: str):
        from oc_app.domains.workitem.infrastructure import ArtifactNotFound
        try:
            from oc_app.domains.workitem.models import artifact_index_errors
            adapter = oc_app_bridge.artifact_resources(
                find_workitem=surface._store().get_by_id, authorize=surface.authorize, resolve=surface._resolve,
                valid_index=lambda document: not artifact_index_errors(document))
            return await io(lambda: encode(adapter.read(workitem, artifact)))
        except ArtifactNotFound as error:
            return not_found("artifact://%s/%s" % (workitem, artifact), error)

    return {"templates": 4, "visibility": "scoped",
            "cutover": ("workitem://{project}/{workitem}/context", "work://{project}/{path}",
                        "artifact://{workitem}/{artifact}")}
