"""Project-wide knowledge reading, policy, review, and receipt governance."""

from contexture import Role

from oc_app.capabilities.context import ListContext, ReadContext

from .knowledge_tools import (
    DecideKnowledgePromotion,
    GetDocumentPolicy,
    GetKnowledgePromotion,
    ListKnowledgePromotions,
    RecordKnowledgeReceipt,
    ResolveDocumentTarget,
    UpdateDocumentPolicy,
)


class ProjectKnowledgeRole(Role):
    def __init__(self) -> None:
        super().__init__(
            name="knowledge",
            description="Govern a Project's curated documents and promotion queue.",
            instructions=(
                "Use this Role for knowledge that outlives one Task: read curated documents, "
                "inspect or change the six-genre storage policy, review pending candidates, "
                "and close approved Project Git manifests with matching receipts. Stable "
                "project:// refs do not change when routing changes. Desk is the central "
                "atomic target; project-git is edited with native filesystem and Git tools in "
                "the confirmed workspace and is never mirrored into Desk. New candidates are "
                "created by a Root Task's ProjectKnowledgePublication, not by copying arbitrary "
                "Task Context or transcripts. Archived Projects are read-only."
            ),
            tools=[
                GetDocumentPolicy(), ResolveDocumentTarget(), UpdateDocumentPolicy(),
                ListKnowledgePromotions(), GetKnowledgePromotion(),
                DecideKnowledgePromotion(), RecordKnowledgeReceipt(),
                ListContext("project_api"), ReadContext("project_api"),
            ],
        )


__all__ = ["ProjectKnowledgeRole"]
