"""Project persistence contract."""

from __future__ import annotations

from typing import Protocol

from .entities import Project


class ProjectDomainError(ValueError):
    pass


class ProjectRepository(Protocol):
    def projects(self) -> list[Project]: ...
    def project(self, slug: str) -> Project: ...
    def put(self, candidate: Project, *, expected_revision: int | None) -> bool: ...
    def next_revision(self, current: Project | None) -> dict: ...


__all__ = ["ProjectDomainError", "ProjectRepository"]
