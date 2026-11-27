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


class ProjectContextCandidates(Tool):
    def __init__(self) -> None:
        super().__init__(name="context-candidates",
                         description="Discover bounded Project paths and classification without reading file bodies.",
                         read_only=True)

    async def invoke(self, project: str, query: str = "", limit: int = 32) -> dict:
        return services(self).project_api.context_candidates(
            f"project://{project}", query=query, limit=limit)


class ReadProjectResourceVersion(Tool):
    def __init__(self) -> None:
        super().__init__(name="read-version",
                         description="Read an authorized exact Project body etag; unavailable history never substitutes the latest body.",
                         read_only=True)

    async def invoke(self, project: str, ref: str, expected_etag: str | None = None,
                     byte_budget: int = 262_144) -> dict:
        return services(self).project_api.read_resource_version(
            f"project://{project}", ref=ref, expected_etag=expected_etag, byte_budget=byte_budget)


class ReadProjectResourceMetadata(Tool):
    def __init__(self) -> None:
        super().__init__(name="read-metadata",
                         description="Read Project-owned classification, provenance and exact-body curation evidence.",
                         read_only=True)

    async def invoke(self, project: str, ref: str) -> dict:
        return services(self).project_api.read_resource_metadata(f"project://{project}", ref=ref)


class UpdateProjectResourceMetadata(Tool):
    def __init__(self) -> None:
        super().__init__(name="update-metadata",
                         description="CAS-edit doc_type, tags or provenance; this never approves knowledge or changes file paths."
                         + PROJECT_WRITE_GUIDANCE)

    @committed_owner_result
    async def invoke(self, project: str, ref: str, expected_revision: int,
                     changes: dict[str, object]) -> dict:
        return services(self).project_api.update_resource_metadata(
            f"project://{project}", ref=ref, expected_revision=expected_revision, **changes)


class MakeProjectResourceDirectory(Tool):
    def __init__(self) -> None:
        super().__init__(name="mkdir", description="Create an ordinary directory at a safe Project-relative path."
                         + PROJECT_WRITE_GUIDANCE)

    @committed_owner_result
    async def invoke(self, project: str, path: str) -> dict:
        return services(self).project_api.mkdir_resource(f"project://{project}", path=path)


class MoveProjectResource(Tool):
    def __init__(self) -> None:
        super().__init__(name="move", description="Move a Project file or directory under CAS, preserving its metadata and history."
                         + PROJECT_WRITE_GUIDANCE)

    @committed_owner_result
    async def invoke(self, project: str, source: str, target: str, expected_etag: str) -> dict:
        return services(self).project_api.move_resource(
            f"project://{project}", source=source, target=target, expected_etag=expected_etag)


class TrashProjectResource(Tool):
    def __init__(self) -> None:
        super().__init__(name="trash", description="Recycle a Project file or directory under CAS; retained history and metadata support restoration."
                         + PROJECT_WRITE_GUIDANCE)

    @committed_owner_result
    async def invoke(self, project: str, path: str, expected_etag: str) -> dict:
        return services(self).project_api.trash_resource(
            f"project://{project}", path=path, expected_etag=expected_etag)


class ProjectResourceRecoveryStatus(Tool):
    def __init__(self) -> None:
        super().__init__(name="recovery-status", description="Inspect a pending Project body/metadata reconciliation key.",
                         read_only=True)

    async def invoke(self, project: str) -> dict:
        return services(self).project_api.resource_recovery_status(f"project://{project}")


class RepairProjectResourceMutation(Tool):
    def __init__(self) -> None:
        super().__init__(name="repair-mutation",
                         description="Reconcile the same interrupted Project mutation without repeating a body move or deletion.")

    @committed_owner_result
    async def invoke(self, project: str, recovery_id: str) -> dict:
        return services(self).project_api.repair_resource_mutation(
            f"project://{project}", recovery_id=recovery_id)


class PreviewProjectResourceLayout(Tool):
    def __init__(self) -> None:
        super().__init__(name="preview-layout-migration",
                         description="Preview exact physical legacy-document conversion, hashes, collisions and old-link mappings. Does not move files.",
                         read_only=True)

    async def invoke(self, project: str) -> dict:
        return services(self).project_api.preview_resource_layout_migration(f"project://{project}")


class ApplyProjectResourceLayout(Tool):
    def __init__(self) -> None:
        super().__init__(name="apply-layout-migration",
                         description="Apply or resume an exact approved Project layout preview; never change canonical Project refs.")

    @committed_owner_result
    async def invoke(self, project: str, plan: dict) -> dict:
        return services(self).project_api.apply_resource_layout_migration(f"project://{project}", plan=plan)


class ProposeKnowledge(Tool):
    def __init__(self) -> None:
        super().__init__(
            name="propose-knowledge",
            description="Propose versioned Work findings for a Project owner to review; explicit-task supports a selected step or a Task without a Project without changing its identity.",
        )

    async def invoke(
        self, project: str, task_id: str, path: str, title: str,
        body: str, source_refs: list[str], idempotency_key: str,
        genre: str = "", source_policy: str = "affair",
        expected_target_etag: str | None = None,
    ) -> dict:
        return services(self).project_api.propose_knowledge(
            project=project, task_id=task_id, genre=genre, path=path,
            title=title, body=body, source_refs=source_refs,
            idempotency_key=idempotency_key,
            expected_target_etag=expected_target_etag,
            source_policy=source_policy,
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
for _resource_tool in (
    ProjectContextCandidates, ReadProjectResourceVersion, ReadProjectResourceMetadata,
    UpdateProjectResourceMetadata, MakeProjectResourceDirectory, MoveProjectResource,
    TrashProjectResource, ProjectResourceRecoveryStatus, RepairProjectResourceMutation,
    PreviewProjectResourceLayout, ApplyProjectResourceLayout,
):
    _resource_tool.subjects = _PROJECT


__all__ = [
    "AppendProjectResource", "DecideKnowledgePromotion", "GetKnowledgePromotion",
    "ListKnowledgePromotions", "ProposeKnowledge",
    "ListProjectResources", "ReadProjectResource", "WriteProjectResource",
    "SearchProjectResources",
    "ProjectContextCandidates", "ReadProjectResourceVersion", "ReadProjectResourceMetadata",
    "UpdateProjectResourceMetadata", "MakeProjectResourceDirectory", "MoveProjectResource",
    "TrashProjectResource", "ProjectResourceRecoveryStatus", "RepairProjectResourceMutation",
    "PreviewProjectResourceLayout", "ApplyProjectResourceLayout",
]
