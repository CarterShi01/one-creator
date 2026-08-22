"""WorkItem persistence contract."""

from __future__ import annotations

from typing import Protocol

from .entities import WorkItem


class WorkItemDomainError(ValueError):
    pass


class WorkItemRepository(Protocol):
    def items(self, project: str | None = None) -> list[WorkItem]: ...
    def item(self, ref: str) -> WorkItem: ...
    def put(self, item: WorkItem, *, expected_revision: int | None) -> bool: ...


__all__ = ["WorkItemDomainError", "WorkItemRepository"]
