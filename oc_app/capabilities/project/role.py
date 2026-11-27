"""Contexture Project capability declaration."""

from contexture import Role, Tool

from oc_app.capabilities.access import services
from oc_app.capabilities.change_operation_guidance import CHANGE_OPERATION_GUIDANCE
from oc_app.capabilities.change_operation_results import committed_owner_result
from oc_app.modules.project.api import ProjectAPI

from .actions import action_skills
from .knowledge_role import ProjectResourceRole
from .type_role import ProjectTypesRole
from contexture.usage import Subjects


def _api(tool: Tool) -> ProjectAPI:
    return services(tool).project_api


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
                "Create one Project node after explicit review."
            ),
        )

    @committed_owner_result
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

    @committed_owner_result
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

    @committed_owner_result
    async def invoke(self, slug: str, expected_revision: int) -> dict:
        return _api(self).transition_project(
            slug=slug, expected_revision=expected_revision, to=self._target
        )


class ProjectRole(Role):
    def __init__(self) -> None:
        super().__init__(name="project", description="Manage the Project tree, lifecycle and resources; not Tasks.",
                         instructions=("Projects form one parent tree. Types are mandatory behavior contracts "
                                       "resolved through the `types` child Role; Tags are inert metadata. Resolve "
                                       "and open every Type Role before typed work, and fail closed if any Type "
                                       "is unresolved. Read first; updates require the revision read. Enter the "
                                       "`resource` child Role to read or write durable "
                                       "pages or review knowledge promotions. Create a Project only after the person confirms its slug, "
                                       "title and parent. "
                                       "New candidates originate in a Root Task Publication."
                                       + CHANGE_OPERATION_GUIDANCE),
                         children=[ProjectTypesRole(), ProjectResourceRole()],
                         skills=action_skills(),
                         tools=[ListProjects(), GetProject(), CreateProject(), UpdateProject(),
                                TransitionProject("pause-project", "paused", "Pause an active Project."),
                                TransitionProject("resume-project", "active", "Resume a paused Project."),
                                TransitionProject("archive-project", "archived", "Archive an active or paused Project.")])

# Which business objects each call touches, for the usage ledger (Contexture ADR 026).
_PROJECT = Subjects.template("project://{slug}")
GetProject.subjects = _PROJECT
UpdateProject.subjects = _PROJECT
TransitionProject.subjects = _PROJECT
CreateProject.subjects = _PROJECT
