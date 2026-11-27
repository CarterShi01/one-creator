"""Reusable Project knowledge governance and publication Tools."""

from contexture import Tool

from oc_app.capabilities.access import services
from oc_app.capabilities.change_operation_guidance import PROJECT_WRITE_GUIDANCE
from oc_app.capabilities.change_operation_results import committed_owner_result
from contexture.usage import Subjects


class ListProjectResources(Tool):
    def __init__(self) -> None:
        super().__init__(name="list", description="List one Project Resource directory without reading bodies.", read_only=True)

    async def invoke(self, project: str, path: str = "", limit: int = 200) -> dict:
        return services(self).project_api.list_resources(
            f"project://{project}", path=path, limit=limit,
        )


class ReadProjectResource(Tool):
    def __init__(self) -> None:
        super().__init__(name="read", description="Read one selected Project Resource.", read_only=True)

    async def invoke(
        self, project: str, ref: str, byte_budget: int = 262_144,
        tail_bytes: int = 0,
    ) -> dict:
        return services(self).project_api.read_resource(
            f"project://{project}", ref=ref, byte_budget=byte_budget,
            tail_bytes=tail_bytes,
        )


class WriteProjectResource(Tool):
    def __init__(self) -> None:
        super().__init__(name="write", description="Create one Project Resource; replacing an existing one requires the expected_etag read from it." + PROJECT_WRITE_GUIDANCE)

    @committed_owner_result
    async def invoke(self, project: str, ref: str, body: str,
                     expected_etag: str | None = None) -> dict:
        return services(self).project_api.write_resource(
            f"project://{project}", ref=ref, body=body,
            expected_etag=expected_etag,
        )


class AppendProjectResource(Tool):
    def __init__(self) -> None:
        super().__init__(name="append", description="Append one durable entry to a Project Resource." + PROJECT_WRITE_GUIDANCE)

    @committed_owner_result
    async def invoke(self, project: str, destination: str, body: str,
                     title: str | None = None,
                     expected_etag: str | None = None) -> dict:
        return services(self).project_api.append_resource(
            f"project://{project}", destination=destination, body=body,
            title=title, expected_etag=expected_etag,
        )


class ProposeKnowledge(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="propose-knowledge",
            description="Propose selected Root Task findings as a Project knowledge candidate for the owner to review.",
        )

    async def invoke(
        self, project: str, task_id: str, genre: str, path: str, title: str,
        body: str, source_refs: list[str], idempotency_key: str,
        expected_target_etag: str | None = None,
    ) -> dict:
        return services(self).project_api.propose_knowledge(
            project=project, task_id=task_id, genre=genre, path=path,
            title=title, body=body, source_refs=source_refs,
            idempotency_key=idempotency_key,
            expected_target_etag=expected_target_etag,
        )


class ListKnowledgePromotions(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="list-knowledge-promotions",
            description="List bounded knowledge promotion metadata.",
            read_only=True,
        )

    async def invoke(
        self, project: str, state: str = "", task_id: str = "",
        cursor: str = "", limit: int = 50,
    ) -> dict:
        return services(self).project_api.list_knowledge_promotions(
            project=project, state=state, task_id=task_id,
            cursor=cursor, limit=limit,
        )


class GetKnowledgePromotion(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="get-knowledge-promotion",
            description="Read one promotion and optionally its Root-scoped draft.",
            read_only=True,
        )

    async def invoke(self, promotion_id: str, include_draft: bool = False) -> dict:
        return services(self).project_api.get_knowledge_promotion(
            promotion_id, include_draft=include_draft,
        )


class DecideKnowledgePromotion(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="decide-knowledge-promotion",
            description="Approve or reject one Project knowledge candidate (the owner decides).",
        )

    async def invoke(
        self, promotion_id: str, decision: str, expected_revision: int,
        note: str = "",
    ) -> dict:
        return services(self).project_api.decide_knowledge_promotion(
            promotion_id, decision=decision,
            expected_revision=expected_revision, note=note,
        )


class SearchProjectResources(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="search",
            description="Semantic-search Resource text in authorized Projects.",
            read_only=True,
        )

    async def invoke(self, query: str, project: str | None = None,
                     tag: str | None = None, limit: int = 20) -> dict:
        return services(self).project_api.search_resources(
            query, project=project, tag=tag, limit=limit,
        )

# Which business objects each call touches, for the usage ledger (Contexture ADR 026).
_PROJECT = Subjects.template("project://{project}")
ListProjectResources.subjects = _PROJECT
ReadProjectResource.subjects = _PROJECT
WriteProjectResource.subjects = _PROJECT
AppendProjectResource.subjects = _PROJECT
SearchProjectResources.subjects = _PROJECT
ProposeKnowledge.subjects = _PROJECT


__all__ = [
    "AppendProjectResource", "DecideKnowledgePromotion", "GetKnowledgePromotion",
    "ListKnowledgePromotions", "ProposeKnowledge",
    "ListProjectResources", "ReadProjectResource", "WriteProjectResource",
    "SearchProjectResources",
]
