"""Callable Project contract for capabilities and peer modules."""

from __future__ import annotations

from typing import Protocol


class ProjectAPI(Protocol):
    def list_projects(self) -> dict: ...

    def get_project(self, slug: str) -> dict: ...

    def upsert_project(self, *, slug: str, expected_revision: int | None = None, **changes: object) -> dict: ...

    def transition_project(self, *, slug: str, expected_revision: int, to: str) -> dict: ...

    def replace_components(self, *, slug: str, components: dict, expected_revision: int) -> dict: ...

    def replace_context(self, *, slug: str, context: dict, expected_revision: int) -> dict: ...

    def compile_context(self, slug: str, *, receiver: str = "assistant", budget: int = 12) -> dict: ...


__all__ = ["ProjectAPI"]
