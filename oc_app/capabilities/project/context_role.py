"""Project's policy-routed multi-genre Context Role."""

from contexture import Role, Tool

from oc_app.capabilities.context import (
    ListContext, ReadContext,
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


class ProposeKnowledge(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="propose-knowledge",
            description="Propose selected Task findings for Founder-reviewed Project knowledge.",
        )

    async def invoke(
        self, project: str, task_id: str, genre: str, path: str, title: str,
        body: str, source_refs: list[str], idempotency_key: str,
        expected_target_etag: str | None = None,
    ) -> dict:
        return self.channels.project_api.propose_knowledge(
            project=project, task_id=task_id, genre=genre, path=path,
            title=title, body=body, source_refs=source_refs,
            idempotency_key=idempotency_key,
            expected_target_etag=expected_target_etag,
        )


class ListKnowledgePromotions(Tool):
    def __init__(self) -> None:
        super().__init__(name="list-knowledge-promotions", description="List bounded knowledge promotion metadata.", read_only=True)

    async def invoke(self, project: str, state: str = "", task_id: str = "",
                     cursor: str = "", limit: int = 50) -> dict:
        return self.channels.project_api.list_knowledge_promotions(
            project=project, state=state, task_id=task_id,
            cursor=cursor, limit=limit,
        )


class GetKnowledgePromotion(Tool):
    def __init__(self) -> None:
        super().__init__(name="get-knowledge-promotion", description="Read one promotion and optionally its Task-scoped draft.", read_only=True)

    async def invoke(self, promotion_id: str, include_draft: bool = False) -> dict:
        return self.channels.project_api.get_knowledge_promotion(
            promotion_id, include_draft=include_draft,
        )


class DecideKnowledgePromotion(Tool):
    def __init__(self) -> None:
        super().__init__(name="decide-knowledge-promotion", description="Founder-only approval or rejection of one Project knowledge candidate.")

    async def invoke(self, promotion_id: str, decision: str,
                     expected_revision: int, note: str = "") -> dict:
        return self.channels.project_api.decide_knowledge_promotion(
            promotion_id, decision=decision,
            expected_revision=expected_revision, note=note,
        )


class RecordKnowledgeReceipt(Tool):
    def __init__(self) -> None:
        super().__init__(name="record-knowledge-receipt", description="Record the Git commit receipt for an approved Project knowledge manifest.")

    async def invoke(self, promotion_id: str, receipt: dict,
                     expected_revision: int) -> dict:
        return self.channels.project_api.record_knowledge_promotion_receipt(
            promotion_id, receipt=receipt, expected_revision=expected_revision,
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
                "Project documents are curated facts, so an Agent cannot write them directly. "
                "Use propose-knowledge with selected Task findings and their memory:// refs. The "
                "Founder decides the candidate. Desk approval writes atomically; project-git "
                "approval returns a manifest that must be applied in the confirmed workspace and "
                "closed with record-knowledge-receipt. Never copy a whole transcript or Task "
                "Context. Archived Projects are read-only."
            ),
            tools=[
                GetDocumentPolicy(), ResolveDocumentTarget(), UpdateDocumentPolicy(),
                ListKnowledgePromotions(), GetKnowledgePromotion(), ProposeKnowledge(),
                DecideKnowledgePromotion(), RecordKnowledgeReceipt(),
                ListContext("project_api"), ReadContext("project_api"),
            ],
        )


__all__ = ["ProjectContextRole"]
