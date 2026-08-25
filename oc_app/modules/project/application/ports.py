"""Project persistence contract."""

from __future__ import annotations

from typing import Protocol

from ..domain.entities import Project
from ..domain.errors import ProjectDomainError


class ProjectRepository(Protocol):
    def projects(self) -> list[Project]: ...
    def project(self, slug: str) -> Project: ...
    def put(self, candidate: Project, *, expected_revision: int | None) -> bool: ...


__all__ = ["ProjectDomainError", "ProjectRepository"]
