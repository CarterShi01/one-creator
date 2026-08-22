"""Register Project Authority-owned MCP Resources during the oc_app cutover."""
from __future__ import annotations

import json
import object_scope
import oc_app_bridge
import project_resources
import resource_contract as RESOURCE

ResourceSurfaceUnavailable = RESOURCE.ResourceSurfaceUnavailable


def register(mcp, *, io, principal, role, resources=None, cockpit_principals=None):
    if not hasattr(mcp, "resource"):
        raise ResourceSurfaceUnavailable("FastMCP instance has no .resource(); Project resources cannot be registered.")
    del resources
    if cockpit_principals is None:
        import surface
        cockpit_principals = surface.cockpit_principals()
    visibility = RESOURCE.visibility(principal, role, cockpit_principals)

    def migrated():
        return oc_app_bridge.project_resources(
            project_record=lambda row: project_resources._project_record(row, visibility=visibility),
            visible_projects=lambda: object_scope.visible_projects(principal))

    documents = project_resources.ProjectDocumentResources()

    def migrated_documents():
        return oc_app_bridge.project_documents(project_root=documents._root)

    @mcp.resource("project://index")
    async def index():
        return await io(lambda: json.dumps(migrated().index(), ensure_ascii=False, indent=2))

    @mcp.resource("project://{project}")
    async def project(project: str):
        try:
            return await io(lambda: json.dumps(migrated().project(project), ensure_ascii=False, indent=2))
        except KeyError as error:
            raise ValueError("resource not found: project://%s" % project) from error

    @mcp.resource("project://{project}/context")
    async def project_context(project: str):
        if project not in set(object_scope.visible_projects(principal)):
            raise ValueError("resource not found: project://%s/context" % project)
        from oc_app.domains.project.infrastructure import ProjectNotFoundError
        try:
            return await io(lambda: json.dumps(oc_app_bridge.project_context(project),
                                               ensure_ascii=False, indent=2))
        except ProjectNotFoundError as error:
            raise ValueError("resource not found: project://%s/context" % project) from error

    @mcp.resource("project://{project}/session")
    async def project_session(project: str):
        if project not in set(object_scope.visible_projects(principal)):
            raise ValueError("resource not found: project://%s/session" % project)
        from oc_app.domains.project.infrastructure import ProjectNotFoundError
        try:
            return await io(lambda: json.dumps(oc_app_bridge.project_session(
                project, project_record=lambda row: project_resources._project_record(
                    row, visibility=visibility)), ensure_ascii=False, indent=2))
        except ProjectNotFoundError as error:
            raise ValueError("resource not found: project://%s/session" % project) from error

    @mcp.resource("repo://{project}/{path}")
    async def project_document(project: str, path: str):
        if project not in set(object_scope.visible_projects(principal)):
            raise ValueError("resource not found: repo://%s/%s" % (project, path))
        from oc_app.domains.project.infrastructure import ProjectDocumentNotFound
        try:
            return await io(lambda: migrated_documents().read_text(project, path))
        except ProjectDocumentNotFound as error:
            raise ValueError("resource not found: repo://%s/%s" % (project, path)) from error

    return {"templates": 5, "visibility": visibility,
            "cutover": ("project://index", "project://{project}",
                        "project://{project}/context", "project://{project}/session",
                        "repo://{project}/{path}")}
