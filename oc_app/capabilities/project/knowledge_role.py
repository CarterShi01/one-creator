"""Project-wide knowledge reading, policy, review, and receipt governance."""

from contexture import Role

from .knowledge_tools import (
    AppendProjectResource,
    DecideKnowledgePromotion,
    GetDocumentPolicy,
    GetKnowledgePromotion,
    ListKnowledgePromotions,
    RecordKnowledgeReceipt,
    ResolveDocumentTarget,
    SearchProjectResources,
    IngestProjectAdr,
    ListProjectResources,
    ReadProjectResource,
    UpdateDocumentPolicy,
    WriteProjectResource,
)


class ProjectResourceRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="resource",
            description="Read and govern a Project's Resource tree and promotion queue.",
            instructions=(
                "Use this Role for durable Project Resources: read ordinary pages, memory and curated documents, "
                "inspect or change the six-genre storage policy, review pending candidates, "
                "and close approved Project Git manifests with matching receipts. Stable "
                "project:// refs do not change when routing changes. Project Resource is the central "
                "atomic target; project-git is edited with native filesystem and Git tools in "
                "the confirmed workspace and is never mirrored into Project Resource. New candidates are "
                "created by a Root Task's ProjectKnowledgePublication, not by copying arbitrary "
                "Task Context or transcripts. Archived Projects are read-only."
            ),
            tools=[
                GetDocumentPolicy(), ResolveDocumentTarget(), UpdateDocumentPolicy(),
                ListKnowledgePromotions(), GetKnowledgePromotion(),
                DecideKnowledgePromotion(), RecordKnowledgeReceipt(),
                SearchProjectResources(), IngestProjectAdr(),
                ListProjectResources(), ReadProjectResource(),
                WriteProjectResource(), AppendProjectResource(),
            ],
        )


__all__ = ["ProjectResourceRole"]
