"""Root-owned contribution of selected results to Project knowledge."""

from contexture import PostProcess

from .knowledge_tools import (
    GetKnowledgePromotion,
    ListKnowledgePromotions,
    ProposeKnowledge,
)


class ProjectKnowledgePublication(PostProcess):
    def __init__(self) -> None:
        super().__init__(
            name="project-knowledge",
            description="Contribute selected Root findings to curated Project knowledge.",
            instructions=(
                "This is the Root Task's long-term knowledge decision, not a copy of its "
                "whole Context. Review the Root findings and select only conclusions that "
                "remain useful across future Tasks. A proposal must cite this Root Task's "
                "findings.md and may cite only sources in the same Root Context. Choose an appropriate "
                "ordinary Project path, optionally label its document category; rewrite the result "
                "as a standalone curated document and use a stable idempotency key. Once "
                "approved it is written into the Project's ordinary content tree; to replace "
                "an existing document, pass its current etag as expected_target_etag. If no "
                "result deserves long-term publication, report that decision and create no "
                "candidate. The owner's review may remain pending; "
                "report pending, rejected, or applied exactly as returned and never "
                "bypass approval or claim that a proposal is already published."
            ),
            tools=[
                ProposeKnowledge(), ListKnowledgePromotions(), GetKnowledgePromotion(),
            ],
        )


__all__ = ["ProjectKnowledgePublication"]
