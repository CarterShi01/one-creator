"""Project declaration Resource presentation.

URI dispatch belongs here; authenticated scope and outbound field projection are
explicit host ports supplied by Brain.  This keeps the Project repository as
the sole declaration reader without relocating security policy into the model.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..models.repository import ProjectRepository


ProjectProjector = Callable[[dict[str, Any]], dict[str, Any]]
VisibleProjects = Callable[[], list[str]]


class ProjectResources:
    def __init__(self, repository: ProjectRepository, *, project_record: ProjectProjector,
                 visible_projects: VisibleProjects) -> None:
        self._repository = repository
        self._project_record = project_record
        self._visible_projects = visible_projects

    def index(self) -> dict[str, Any]:
        allowed = set(self._visible_projects())
        records = [self._project_record(project.model_dump(mode="json"))
                   for project in self._repository.projects() if project.slug in allowed]
        return {"count": len(records), "projects": records}

    def project(self, slug: str) -> dict[str, Any]:
        if slug not in set(self._visible_projects()):
            raise KeyError(f"project://{slug}")
        try:
            row = self._repository.project(slug).model_dump(mode="json")
        except KeyError as error:
            raise KeyError(f"project://{slug}") from error
        return self._project_record(row)


__all__ = ["ProjectResources"]
