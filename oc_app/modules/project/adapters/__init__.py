"""Project adapters, loaded lazily so declaration reads need no Storage."""

__all__ = ["ContentProjectContextStorage", "ObjectDbKnowledgePromotionRepository", "ObjectDbProjectRepository", "ProjectNotFoundError", "ProjectResourceSearch"]


def __getattr__(name: str):
    if name == "ObjectDbKnowledgePromotionRepository":
        from .objectdb_knowledge_promotion import ObjectDbKnowledgePromotionRepository
        return ObjectDbKnowledgePromotionRepository
    if name in {"ObjectDbProjectRepository", "ProjectNotFoundError"}:
        from .objectdb_repository import ObjectDbProjectRepository, ProjectNotFoundError
        return {"ObjectDbProjectRepository": ObjectDbProjectRepository, "ProjectNotFoundError": ProjectNotFoundError}[name]
    if name == "ProjectResourceSearch":
        from .resource_search import ProjectResourceSearch
        return ProjectResourceSearch
    if name == "ContentProjectContextStorage":
        from .content_storage import ContentProjectContextStorage
        return ContentProjectContextStorage
    raise AttributeError(name)
