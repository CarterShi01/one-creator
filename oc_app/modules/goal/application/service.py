"""Concrete Goal façade assembled with an application-owned repository port."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from collections.abc import Callable

from oc_app.kernel import ContextConfig

from . import commands, queries
from .context import compile_goal_context
from .ports import GoalRepository


@dataclass(slots=True)
class GoalApplication:
    repository: GoalRepository
    clock: Callable[[], str] = lambda: datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    def list_areas(self) -> dict:
        return queries.list_areas(self.repository)

    def list_goals(self) -> dict:
        return queries.list_goals(self.repository)

    def get_area(self, slug: str) -> dict:
        return queries.get_area(self.repository, slug)

    def get_goal(self, slug: str) -> dict:
        return queries.get_goal(self.repository, slug)

    def current_focus(self) -> str:
        return queries.current_focus(self.repository)

    def object_shapes(self) -> str:
        return queries.object_shapes()

    def upsert_area(self, **command: Any) -> dict:
        return commands.upsert_area(self.repository, now=self.clock(), **command)

    def upsert_goal(self, **command: Any) -> dict:
        return commands.upsert_goal(self.repository, now=self.clock(), **command)

    def update_goal_context(
        self, *, slug: str, context: ContextConfig, expected_revision: int
    ) -> dict:
        return commands.update_goal_context(
            self.repository,
            slug=slug,
            context=context,
            expected_revision=expected_revision,
            now=self.clock(),
        )

    def update_focus(
        self,
        *,
        main_thread: str | None = None,
        week_top: list[str] | None = None,
        not_doing: list[str] | None = None,
    ) -> dict:
        return commands.update_focus(
            self.repository,
            main_thread=main_thread,
            week_top=week_top,
            not_doing=not_doing,
            now=self.clock(),
        )

    def compile_context(
        self, slug: str, *, receiver: str = "assistant", budget: int = 12
    ) -> dict:
        return compile_goal_context(
            self.repository.goal(slug), receiver=receiver, budget=budget
        )


__all__ = ["GoalApplication"]
