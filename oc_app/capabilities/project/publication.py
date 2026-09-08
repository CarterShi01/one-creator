"""Root-owned contribution of selected results to Project knowledge."""

from contexture import Publication

from .knowledge_tools import (
    GetDocumentPolicy,
    GetKnowledgePromotion,
    ListKnowledgePromotions,
    ProposeKnowledge,
    RecordKnowledgeReceipt,
    ResolveDocumentTarget,
)


class ProjectKnowledgePublication(Publication):
    def __init__(self) -> None:
        super().__init__(
            name="project-knowledge",
            description="Contribute selected Root findings to curated Project knowledge.",
            instructions=(
                "This is the Root Task's long-term knowledge decision, not a copy of its "
                "whole Context. Review the Root findings and select only conclusions that "
                "remain useful across future Tasks. Read the Project document policy and "
                "resolve the target before proposing. A proposal must cite this Root Task's "
                "findings.md and may cite only sources in the same Root Context. Choose one "
                "of product, design, adr, research, runbook, or reference; rewrite the result "
                "as a standalone curated document and use a stable idempotency key. If no "
                "result deserves long-term publication, report that decision and create no "
                "candidate. Founder review and any Project Git receipt may remain pending; "
                "report pending, approved, rejected, or applied exactly as returned and never "
                "bypass approval or claim that a proposal is already published."
            ),
            tools=[
                GetDocumentPolicy(), ResolveDocumentTarget(), ProposeKnowledge(),
                ListKnowledgePromotions(), GetKnowledgePromotion(),
                RecordKnowledgeReceipt(),
            ],
        )


__all__ = ["ProjectKnowledgePublication"]
