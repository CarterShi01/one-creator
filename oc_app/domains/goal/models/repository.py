"""Goal persistence contract, stated without SQLite or Contexture dependencies."""

from __future__ import annotations

from typing import Any, Mapping, Protocol

from .entities import Area, ContextConfig, Focus, Goal


class GoalDomainError(ValueError):
    """A Goal operation violates a business contract."""


class NotFoundError(GoalDomainError):
    """A requested Goal declaration does not exist."""


class ConflictError(GoalDomainError):
    """A compare-and-set expectation does not match current truth."""


class GoalRepository(Protocol):
    def sorted_areas(self) -> list[Area]: ...
    def sorted_goals(self) -> list[Goal]: ...
    def area(self, slug: str) -> Area: ...
    def goal(self, slug: str) -> Goal: ...
    def focus(self) -> Focus: ...
    def upsert_area(self, *, slug: str, why: str, title: str | None = None,
                    standard: str | None = None, objects: list[str] | None = None,
                    expected_revision: int | None = None) -> tuple[Area, bool]: ...
    def upsert_goal(self, *, slug: str, why: str, area: str | None = None,
                    title: str | None = None, horizon: str | None = None,
                    success: list[str] | None = None,
                    expected_revision: int | None = None) -> tuple[Goal, bool]: ...
    def update_goal_context(self, *, slug: str, context: ContextConfig | Mapping[str, Any],
                            expected_revision: int) -> Goal: ...
    def update_focus(self, *, main_thread: str | None = None, week_top: list[str] | None = None,
                     not_doing: list[str] | None = None) -> Focus: ...


__all__ = ["ConflictError", "GoalDomainError", "GoalRepository", "NotFoundError"]
