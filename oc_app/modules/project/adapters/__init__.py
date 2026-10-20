"""Project adapters, loaded lazily so declaration reads need no Storage."""

__all__ = ["ObjectDbKnowledgePromotionRepository", "ObjectDbProjectBindingRepository", "ObjectDbProjectRepository", "ObjectDbProjectWorkspaceRepository", "OpenVikingProjectResourceRepository", "OpenVikingProjectResourceSearch", "OpenVikingTaskContextStorage", "ProjectDocumentNotFound", "ProjectDocuments", "ProjectNotFoundError", "ProjectResources"]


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
    if name == "OpenVikingProjectResourceSearch":
        from .resource_search import OpenVikingProjectResourceSearch
        return OpenVikingProjectResourceSearch
    if name in {"OpenVikingProjectResourceRepository", "OpenVikingTaskContextStorage"}:
        from .openviking_resources import (
            OpenVikingProjectResourceRepository, OpenVikingTaskContextStorage,
        )
        return {
            "OpenVikingProjectResourceRepository": OpenVikingProjectResourceRepository,
            "OpenVikingTaskContextStorage": OpenVikingTaskContextStorage,
        }[name]
    raise AttributeError(name)
