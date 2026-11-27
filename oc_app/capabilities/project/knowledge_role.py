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
)


class ProjectResourceRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="resource",
            description="Read and govern a Project's Resource tree and promotion queue.",
            instructions=(
                "Use this Role for durable Project Resources: read ordinary pages, memory and curated documents, "
                "and review pending knowledge candidates. Curated documents live in the six genre "
                "collections (product, design, adr, research, runbook, reference); an approved candidate "
                "is written to project://<project>/context/<genre>/<path>. New candidates are "
                "created by a Root Task's ProjectKnowledgePublication, not by copying arbitrary "
                "Task Context or transcripts. Archived Projects are read-only."
                + CHANGE_OPERATION_GUIDANCE
            ),
            tools=[
                ListKnowledgePromotions(), GetKnowledgePromotion(),
                DecideKnowledgePromotion(),
                SearchProjectResources(),
                ListProjectResources(), ReadProjectResource(),
                WriteProjectResource(), AppendProjectResource(),
            ],
        )


__all__ = ["ProjectResourceRole"]
