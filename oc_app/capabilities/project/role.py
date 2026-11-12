"""Contexture Project capability declaration."""

from contexture import Role, Tool

from oc_app.capabilities.access import services
from oc_app.modules.project.api import ProjectAPI, ProjectWorkspaceAPI

from .actions import action_skills
from .knowledge_role import ProjectResourceRole
from .type_role import ProjectTypesRole


def _api(tool: Tool) -> ProjectAPI:
    return services(tool).project_api


def _workspace_api(tool: Tool) -> ProjectWorkspaceAPI:
    return services(tool).project_workspace_api


class ListProjects(Tool):
    def __init__(self) -> None:
        super().__init__(name="list-projects", description="List Project declarations.", read_only=True)

    async def invoke(self) -> dict:
        return _api(self).list_projects()


class GetProject(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-project", description="Read one Project declaration.", read_only=True)

    async def invoke(self, slug: str) -> dict:
        return _api(self).get_project(slug)


class CreateProject(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="create-project",
            description=(
                "Create one Project node after explicit review. A Project may be a durable "
                "container without a local workspace; bind one separately only when execution needs it."
            ),
        )

    async def invoke(self, slug: str, description: str | None = None,
                     title: str | None = None, parent: str | None = None,
                     types: list[str] | None = None,
                     tags: list[str] | None = None) -> dict:
        return _api(self).upsert_project(
            slug=slug, description=description, title=title, parent=parent,
            types=types, tags=tags,
        )


class UpdateProject(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="update-project",
            description="Revise an existing Project declaration under CAS.",
        )

    async def invoke(self, slug: str, expected_revision: int,
                     description: str | None = None, title: str | None = None,
                     parent: str | None = None, types: list[str] | None = None,
                     tags: list[str] | None = None) -> dict:
        return _api(self).revise_project(
            slug=slug, expected_revision=expected_revision,
            description=description, title=title, parent=parent,
            types=types, tags=tags,
        )


class TransitionProject(Tool):
    def __init__(self, name: str, target: str, description: str) -> None:
        super().__init__(name=name, description=description)
        self._target = target

    async def invoke(self, slug: str, expected_revision: int) -> dict:
        return _api(self).transition_project(
            slug=slug, expected_revision=expected_revision, to=self._target
        )


class ListProjectWorkspaces(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="list-project-workspaces",
            description=(
                "List observed, bound, stale, and revoked Workspace instances for one Project."
            ),
            read_only=True,
        )

    async def invoke(self, project: str, cursor: str | None = None,
                     limit: int = 50) -> dict:
        return _workspace_api(self).list_workspace_instances(
            project=project, cursor=cursor, limit=limit,
        )


class SelectProjectWorkspace(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="select-project-workspace",
            description=(
                "Select one active bound Workspace as the Project's default Workspace under CAS."
            ),
        )

    async def invoke(self, project: str, workspace_ref: str,
                     expected_revision: int | None = None) -> dict:
        return _workspace_api(self).select_workspace(
            project=project, workspace_ref=workspace_ref,
            expected_revision=expected_revision,
        )


class RevokeProjectWorkspace(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="revoke-project-workspace",
            description=(
                "Revoke a Project Workspace binding under CAS, retain audit history, "
                "and retire it as the Project's default Workspace."
            ),
        )

    async def invoke(self, project: str, workspace_ref: str,
                     expected_revision: int, reason: str) -> dict:
        return _workspace_api(self).revoke_workspace(
            project=project, workspace_ref=workspace_ref,
            expected_revision=expected_revision, reason=reason,
        )


class ProjectRole(Role):
    def __init__(self) -> None:
        super().__init__(name="project", description="Manage the Project tree, lifecycle, resources and workspace bindings; not Tasks.",
                         instructions=("Projects form one parent tree. Types are mandatory behavior contracts "
                                       "resolved through the `types` child Role; Tags are inert metadata. Resolve "
                                       "and open every Type Role before typed work, and fail closed if any Type "
                                       "is unresolved. Read first; updates require the revision read. Enter the "
                                       "`resource` child Role to read or write durable "
                                       "pages, inspect storage routing, or process promotion review and "
                                       "receipts. Create a Project only after the person confirms its slug, "
                                       "title and parent. "
                                       "New candidates originate in a Root Task Publication."),
                         children=[ProjectTypesRole(), ProjectResourceRole()],
                         skills=action_skills(),
                         tools=[ListProjects(), GetProject(), CreateProject(), UpdateProject(),
                                TransitionProject("pause-project", "paused", "Pause an active Project."),
                                TransitionProject("resume-project", "active", "Resume a paused Project."),
                                TransitionProject("archive-project", "archived", "Archive an active or paused Project."),
                                ListProjectWorkspaces(), SelectProjectWorkspace(),
                                RevokeProjectWorkspace()])
