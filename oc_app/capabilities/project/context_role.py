"""Project progressive-disclosure Context child Role."""

from __future__ import annotations

from contexture import Role, Tool

from oc_app.modules.project.api import ProjectAPI


def _api(tool: Tool) -> ProjectAPI:
    return tool.channels.project_api


class ReadProjectContext(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="project-context",
            description=(
                "Compile the Project's bounded ContextPack for a receiver and budget. "
                "Returns references, not their bodies."
            ),
            read_only=True,
        )

    async def invoke(
        self, key: str, receiver: str = "assistant", budget: int = 12
    ) -> dict:
        return _api(self).compile_context(
            key, receiver=receiver, budget=budget
        )


class UpdateProjectContext(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="update-project-context",
            description="Replace Project Context policy under CAS.",
        )

    async def invoke(self, slug: str, context: dict, expected_revision: int) -> dict:
        return _api(self).replace_context(
            slug=slug, context=context, expected_revision=expected_revision
        )


class ProjectContextRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="context",
            description="Manage a Project's bounded progressive-disclosure context.",
            instructions=(
                "Read the pack before acting. Edit configuration only under the Project's "
                "revision; context never broadens authorization."
            ),
            tools=[ReadProjectContext(), UpdateProjectContext()],
        )


__all__ = ["ProjectContextRole", "ReadProjectContext", "UpdateProjectContext"]
