"""Project's policy-routed multi-genre Context Role."""

from contexture import Role, Tool

from oc_app.capabilities.context import (
    AppendContext, ListContext, ReadContext, WriteContext,
)


class GetDocumentPolicy(Tool):
    def __init__(self) -> None:
        super().__init__(name="document-policy", description="Read the Project's six-genre storage policy.", read_only=True)

    async def invoke(self, slug: str) -> dict:
        return self.channels.project_api.get_document_policy(slug=slug)


class ResolveDocumentTarget(Tool):
    def __init__(self) -> None:
        super().__init__(name="resolve-document", description="Resolve one stable Project document ref to Desk or the native project Git workspace.", read_only=True)

    async def invoke(self, slug: str, genre: str, path: str = "") -> dict:
        return self.channels.project_api.resolve_document_target(
            slug=slug, genre=genre, path=path,
        )


class UpdateDocumentPolicy(Tool):
    def __init__(self) -> None:
        super().__init__(name="update-document-policy", description="Replace the Project's complete six-genre storage policy under Project CAS.")

    async def invoke(self, slug: str, document_policy: dict,
                     expected_revision: int) -> dict:
        return self.channels.project_api.replace_document_policy(
            slug=slug, document_policy=document_policy,
            expected_revision=expected_revision,
        )


class ProjectContextRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="context",
            description="Maintain a Project's long-lived documents through its declared storage policy.",
            instructions=(
                "Read document-policy before writing a genre. Stable project:// refs do not change "
                "when storage changes. A Desk target is read and written with this Role's context "
                "tools. A project-git target must be edited with native filesystem tools inside the "
                "confirmed Project workspace and committed through Git; never mirror it into Desk. "
                "Only promote reviewed Task findings, keep their memory:// source refs, and never "
                "copy a whole transcript or Task Context. Archived Projects are read-only."
            ),
            tools=[
                GetDocumentPolicy(), ResolveDocumentTarget(), UpdateDocumentPolicy(),
                ListContext("project_api"), ReadContext("project_api"),
                WriteContext("project_api"), AppendContext("project_api"),
            ],
        )


__all__ = ["ProjectContextRole"]
