"""The Project owner's minimal business-metadata version projection."""

from ..domain import Project


def project_projection(project: Project | None) -> dict | None:
    if project is None:
        return None
    return {
        "slug": project.slug, "title": project.title, "description": project.description,
        "parent": project.parent, "types": sorted(project.types), "tags": sorted(project.tags),
        "status": project.status, "exposure": project.exposure,
    }


__all__ = ["project_projection"]
