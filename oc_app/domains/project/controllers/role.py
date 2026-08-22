"""Project responsibility boundary."""

from contexture import Role, Tool

from ..use_cases import replace_components, replace_context, transition_project, upsert_project


class ListProjects(Tool):
    def __init__(self) -> None:
        super().__init__(name="list-projects", description="List Project declarations.", read_only=True)

    async def invoke(self) -> dict:
        rows = self.channels.project_repository.projects()
        return {"count": len(rows), "projects": [row.model_dump(mode="json") for row in rows]}


class GetProject(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-project", description="Read one Project declaration.", read_only=True)

    async def invoke(self, slug: str) -> dict:
        return self.channels.project_repository.project(slug).model_dump(mode="json")


class UpsertProject(Tool):
    def __init__(self) -> None:
        super().__init__(name="upsert-project", description="Create or revise a Project under CAS.")

    async def invoke(self, slug: str, description: str | None = None, title: str | None = None,
                     category: str | None = None, area: str | None = None, division: str | None = None,
                     goals: list[str] | None = None, members: list[str] | None = None,
                     expected_revision: int | None = None) -> dict:
        return upsert_project(self.channels.project_repository, self.channels.goal_repository, slug=slug,
                              description=description, title=title, category=category, area=area,
                              division=division, goals=goals, members=members, expected_revision=expected_revision)


class TransitionProject(Tool):
    def __init__(self, name: str, target: str, description: str) -> None:
        super().__init__(name=name, description=description)
        self._target = target

    async def invoke(self, slug: str, expected_revision: int) -> dict:
        return transition_project(self.channels.project_repository, slug=slug,
                                  expected_revision=expected_revision, to=self._target)


class UpdateProjectComponents(Tool):
    def __init__(self) -> None:
        super().__init__(name="update-project-components", description="Replace Project capability components under CAS.")

    async def invoke(self, slug: str, components: dict, expected_revision: int) -> dict:
        from ..models.components import ComponentsConfig
        return replace_components(self.channels.project_repository, slug=slug,
                                  components=ComponentsConfig.model_validate(components), expected_revision=expected_revision)


class UpdateProjectContext(Tool):
    def __init__(self) -> None:
        super().__init__(name="update-project-context", description="Replace Project Context policy under CAS.")

    async def invoke(self, slug: str, context: dict, expected_revision: int) -> dict:
        return replace_context(self.channels.project_repository, slug=slug, context=context,
                               expected_revision=expected_revision)


class ProjectRole(Role):
    def __init__(self) -> None:
        super().__init__(name="project", description="Declare project identity, ownership, and capability scope.",
                         instructions="Projects point to active Areas and Goals. Read first; updates require the revision read.",
                         tools=[ListProjects(), GetProject(), UpsertProject(),
                                TransitionProject("pause-project", "paused", "Pause an active Project."),
                                TransitionProject("resume-project", "active", "Resume a paused Project."),
                                TransitionProject("archive-project", "archived", "Archive an active or paused Project."),
                                UpdateProjectComponents(), UpdateProjectContext()])
