"""Project adapters, loaded lazily so declaration reads need no Storage."""

__all__ = ["ContentProjectContextStorage", "ContentTaskContextStorage", "ObjectDbKnowledgePromotionRepository", "ObjectDbProjectBindingRepository", "ObjectDbProjectRepository", "ObjectDbProjectWorkspaceRepository", "ProjectDocumentNotFound", "ProjectDocuments", "ProjectNotFoundError", "ProjectResourceSearch", "ProjectResources"]


def __getattr__(name: str):
    if name == "ObjectDbKnowledgePromotionRepository":
        from .objectdb_knowledge_promotion import ObjectDbKnowledgePromotionRepository
        return ObjectDbKnowledgePromotionRepository
    if name == "ObjectDbProjectBindingRepository":
        from .objectdb_binding_repository import ObjectDbProjectBindingRepository
        return ObjectDbProjectBindingRepository
    if name == "ObjectDbProjectWorkspaceRepository":
        from .objectdb_workspace_repository import ObjectDbProjectWorkspaceRepository
        return ObjectDbProjectWorkspaceRepository
    if name in {"ObjectDbProjectRepository", "ProjectNotFoundError"}:
        from .objectdb_repository import ObjectDbProjectRepository, ProjectNotFoundError
        return {"ObjectDbProjectRepository": ObjectDbProjectRepository, "ProjectNotFoundError": ProjectNotFoundError}[name]
    if name in {"ProjectDocumentNotFound", "ProjectDocuments"}:
        from .documents import ProjectDocumentNotFound, ProjectDocuments
        return {"ProjectDocumentNotFound": ProjectDocumentNotFound, "ProjectDocuments": ProjectDocuments}[name]
    if name == "ProjectResources":
        from .resources import ProjectResources
        return ProjectResources
    if name == "ProjectResourceSearch":
        from .resource_search import ProjectResourceSearch
        return ProjectResourceSearch
    if name == "ContentTaskContextStorage":
        from .task_context_storage import ContentTaskContextStorage
        return ContentTaskContextStorage
    if name == "ContentProjectContextStorage":
        from .content_storage import ContentProjectContextStorage
        return ContentProjectContextStorage
    raise AttributeError(name)
