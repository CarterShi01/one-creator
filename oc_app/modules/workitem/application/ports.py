"""Application-owned WorkItem persistence and orchestration ports."""

from __future__ import annotations

from typing import Protocol

from ..domain.entities import WorkItem


class WorkItemRepository(Protocol):
    def items(self, project: str | None = None) -> list[WorkItem]: ...
    def item(self, ref: str) -> WorkItem: ...
    def put(self, item: WorkItem, *, expected_revision: int | None) -> bool: ...


__all__ = ["WorkItemRepository"]
