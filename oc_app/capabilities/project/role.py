"""Contexture Project capability declaration."""

from contexture import Role, Tool

from automation.control.api import RuntimeWorkspaceLifecycleAPI
from oc_app.capabilities.access import services
from oc_app.modules.project.api import ProjectAPI, ProjectWorkspaceAPI

from .knowledge_role import ProjectResourceRole
from .type_role import ProjectTypesRole


def _api(tool: Tool) -> ProjectAPI:
    return services(tool).project_api


def _workspace_api(tool: Tool) -> ProjectWorkspaceAPI:
    return services(tool).project_workspace_api


def _runtime_api(tool: Tool) -> RuntimeWorkspaceLifecycleAPI:
    return services(tool).runtime_center_api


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


class IssueProjectBinding(Tool):
    def __init__(self) -> None:
        super().__init__(name="issue-project-binding", description=(
            "Bind an existing Project to a directory; follow `oc/project bind`. Identity fields "
            "come verbatim from `oc project inspect`; request_digest is the sha256 of the "
            "canonical JSON of the BIND preview the user confirmed. Returns a 10-minute "
            "ticket for `oc project apply`; never print the ticket."
        ))

    async def invoke(self, project_slug: str, root_fingerprint: str, machine_ref: str,
                     target_id: str, expected_state_digest: str, request_digest: str,
                     workflow_ref: str | None = None) -> dict:
        return _api(self).issue_binding(
            project_slug=project_slug, root_fingerprint=root_fingerprint,
            machine_ref=machine_ref, target_id=target_id,
            expected_state_digest=expected_state_digest, request_digest=request_digest,
            workflow_ref=workflow_ref,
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
                "Select one active bound Workspace as the Project automation route under CAS."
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
                "retire its route, and disable new Project automation."
            ),
        )

    async def invoke(self, project: str, workspace_ref: str,
                     expected_revision: int, reason: str) -> dict:
        return _runtime_api(self).revoke_project_workspace(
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
                                       "receipts. To create a Project or bind a directory to one, open the "
                                       "`oc/project` command and follow it: it runs `oc project inspect`, "
                                       "takes one confirmation, issues the ticket, and finishes with "
                                       "`oc project apply`. Never guess directory identity fields. "
                                       "New candidates originate in a Root Task Publication."),
                         children=[ProjectTypesRole(), ProjectResourceRole()],
                         tools=[ListProjects(), GetProject(), CreateProject(), UpdateProject(),
                                TransitionProject("pause-project", "paused", "Pause an active Project."),
                                TransitionProject("resume-project", "active", "Resume a paused Project."),
                                TransitionProject("archive-project", "archived", "Archive an active or paused Project."),
                                IssueProjectBinding(),
                                ListProjectWorkspaces(), SelectProjectWorkspace(),
                                RevokeProjectWorkspace()])
