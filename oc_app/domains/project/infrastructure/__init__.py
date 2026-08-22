"""Project adapters, loaded lazily so declaration-only tools need no Storage."""

__all__ = ["ObjectDbProjectRepository", "ProjectDocumentNotFound", "ProjectDocuments", "ProjectNotFoundError", "ProjectResources"]


def __getattr__(name: str):
    if name in {"ObjectDbProjectRepository", "ProjectNotFoundError"}:
        from .objectdb_repository import ObjectDbProjectRepository, ProjectNotFoundError
        return {"ObjectDbProjectRepository": ObjectDbProjectRepository, "ProjectNotFoundError": ProjectNotFoundError}[name]
    if name in {"ProjectDocumentNotFound", "ProjectDocuments"}:
        from .documents import ProjectDocumentNotFound, ProjectDocuments
        return {"ProjectDocumentNotFound": ProjectDocumentNotFound, "ProjectDocuments": ProjectDocuments}[name]
    if name == "ProjectResources":
        from .resources import ProjectResources
        return ProjectResources
    raise AttributeError(name)
