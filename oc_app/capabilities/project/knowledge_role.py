"""Project-wide knowledge reading and promotion review."""

from contexture import Role

from oc_app.capabilities.change_operation_guidance import CHANGE_OPERATION_GUIDANCE

from .knowledge_tools import (
    AppendProjectResource,
    DecideKnowledgePromotion,
    GetKnowledgePromotion,
    ListKnowledgePromotions,
    SearchProjectResources,
    ListProjectResources,
    ReadProjectResource,
    WriteProjectResource,
    ProposeKnowledge,
    ProjectContextCandidates, ReadProjectResourceVersion,
    ReadProjectResourceMetadata, UpdateProjectResourceMetadata,
    MakeProjectResourceDirectory, MoveProjectResource, TrashProjectResource,
    ProjectResourceRecoveryStatus, RepairProjectResourceMutation,
    PreviewProjectResourceLayout, ApplyProjectResourceLayout,
)


class ProjectResourceRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="resource",
            description="Read and govern a Project's Resource tree and promotion queue.",
            instructions=(
                "Use this Role for durable Project Resources: read ordinary pages, memory and curated documents, "
                "and review pending knowledge candidates. Document categories are optional metadata, "
                "not a closed directory or trust model. A candidate identifies its target path and "
                "exact Work source versions. Default publication comes from the Project's affair Root; "
                "explicit-task may retain a selected result from another authorized Task without moving it. "
                "Creating a candidate does not approve it. Archived Projects are read-only."
                + CHANGE_OPERATION_GUIDANCE
            ),
            tools=[
                ListKnowledgePromotions(), GetKnowledgePromotion(), ProposeKnowledge(),
                DecideKnowledgePromotion(),
                SearchProjectResources(),
                ListProjectResources(), ReadProjectResource(),
                WriteProjectResource(), AppendProjectResource(),
                ProjectContextCandidates(), ReadProjectResourceVersion(),
                ReadProjectResourceMetadata(), UpdateProjectResourceMetadata(),
                MakeProjectResourceDirectory(), MoveProjectResource(), TrashProjectResource(),
                ProjectResourceRecoveryStatus(), RepairProjectResourceMutation(),
                PreviewProjectResourceLayout(), ApplyProjectResourceLayout(),
            ],
        )


__all__ = ["ProjectResourceRole"]
