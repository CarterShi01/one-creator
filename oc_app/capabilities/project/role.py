"""Contexture Project capability declaration."""

from contexture import Role, Tool

from automation.control.api import RuntimeWorkspaceLifecycleAPI
from oc_app.capabilities.access import services
from oc_app.modules.project.api import ProjectAPI, ProjectWorkspaceAPI

from .knowledge_role import ProjectKnowledgeRole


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
                "Create a Project with a required directory binding; follow `oc/project`. "
                "root_fingerprint, machine_ref, target_id and expected_state_digest are copied "
                "verbatim from `oc project inspect`; request_digest is the sha256 of the "
                "canonical JSON of the draft the user confirmed. The Project exists only after "
                "the returned ticket is applied with `oc project apply`."
            ),
        )

    async def invoke(self, slug: str, root_fingerprint: str, machine_ref: str,
                     target_id: str, expected_state_digest: str,
                     request_digest: str, description: str | None = None,
                     title: str | None = None, category: str | None = None,
                     area: str | None = None, division: str | None = None,
                     goals: list[str] | None = None, members: list[str] | None = None,
                     workflow_ref: str | None = None) -> dict:
        return _api(self).create_project_with_binding(
            slug=slug, description=description, title=title, category=category,
            area=area, division=division, goals=goals, members=members,
            root_fingerprint=root_fingerprint, machine_ref=machine_ref,
            target_id=target_id, expected_state_digest=expected_state_digest,
            request_digest=request_digest, workflow_ref=workflow_ref,
        )


class UpdateProject(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="update-project",
            description="Revise an existing Project declaration under CAS.",
        )

    async def invoke(self, slug: str, expected_revision: int,
                     description: str | None = None, title: str | None = None,
                     category: str | None = None, area: str | None = None,
                     division: str | None = None, goals: list[str] | None = None,
                     members: list[str] | None = None) -> dict:
        return _api(self).revise_project(
            slug=slug, expected_revision=expected_revision,
            description=description, title=title, category=category, area=area,
            division=division, goals=goals, members=members,
        )


class TransitionProject(Tool):
    def __init__(self, name: str, target: str, description: str) -> None:
        super().__init__(name=name, description=description)
        self._target = target

    async def invoke(self, slug: str, expected_revision: int) -> dict:
        return _api(self).transition_project(
            slug=slug, expected_revision=expected_revision, to=self._target
        )


class UpdateProjectFeatures(Tool):
    def __init__(self) -> None:
        super().__init__(name="update-project-components", description="Replace Project feature switches under CAS.")

    async def invoke(self, slug: str, components: dict, expected_revision: int) -> dict:
        return _api(self).replace_components(
            slug=slug, components=components, expected_revision=expected_revision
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
        super().__init__(name="project", description="Manage Project identity, owners, lifecycle and features; not outcomes or Tasks.",
                         instructions=("Projects point to active Areas and Goals. Read first; updates require the "
                                       "revision read. Enter the `knowledge` child Role to read curated "
                                       "documents, govern six-genre policy, or process promotion review and "
                                       "receipts. To create a Project or bind a directory to one, open the "
                                       "`oc/project` command and follow it: it runs `oc project inspect`, "
                                       "takes one confirmation, issues the ticket, and finishes with "
                                       "`oc project apply`. Never guess directory identity fields. "
                                       "New candidates originate in a Root Task Publication."),
                         children=[ProjectKnowledgeRole()],
                         tools=[ListProjects(), GetProject(), CreateProject(), UpdateProject(),
                                TransitionProject("pause-project", "paused", "Pause an active Project."),
                                TransitionProject("resume-project", "active", "Resume a paused Project."),
                                TransitionProject("archive-project", "archived", "Archive an active or paused Project."),
                                UpdateProjectFeatures(), IssueProjectBinding(),
                                ListProjectWorkspaces(), SelectProjectWorkspace(),
                                RevokeProjectWorkspace()])
