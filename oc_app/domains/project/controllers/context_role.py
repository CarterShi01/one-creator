"""Project's `context` child Role — read the pack, edit the config under CAS."""

from __future__ import annotations

from contexture import Tool

from oc_app.context import ContextSpec, make_context_role

from ..use_cases import compile_project_context, replace_context


class UpdateProjectContext(Tool):
    def __init__(self) -> None:
        super().__init__(name="update-project-context", description="Replace Project Context policy under CAS.")

    async def invoke(self, slug: str, context: dict, expected_revision: int) -> dict:
        return replace_context(self.channels.project_repository, slug=slug, context=context,
                               expected_revision=expected_revision)


PROJECT_CONTEXT_SPEC = ContextSpec(
    domain="project",
    fetch=lambda channels, key: channels.project_repository.project(key),
    compile_fn=compile_project_context,
    write_tool=UpdateProjectContext,
)

ProjectContextRole = make_context_role(PROJECT_CONTEXT_SPEC)

__all__ = ["PROJECT_CONTEXT_SPEC", "ProjectContextRole", "UpdateProjectContext"]
