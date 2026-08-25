"""Project Intent persistence boundary."""

from __future__ import annotations

from typing import Protocol

from ..domain.entities import IntentNode


class ProjectIntentDomainError(ValueError):
    pass


class ProjectIntentRepository(Protocol):
    def nodes(self, project: str) -> list[IntentNode]: ...
    def node(self, ref: str) -> IntentNode: ...
    def put(self, node: IntentNode, *, expected_revision: int | None) -> bool: ...
    def max_ordinal(self, project: str, kind: str) -> int: ...


__all__ = ["ProjectIntentDomainError", "ProjectIntentRepository"]
