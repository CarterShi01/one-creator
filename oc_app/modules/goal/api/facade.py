"""The only callable Goal contract exposed to capabilities and peer modules."""

from __future__ import annotations

from typing import Protocol

from oc_app.kernel import ContextConfig


class GoalAPI(Protocol):
    def list_areas(self) -> dict: ...

    def list_goals(self) -> dict: ...

    def get_area(self, slug: str) -> dict: ...

    def get_goal(self, slug: str) -> dict: ...

    def current_focus(self) -> str: ...

    def object_shapes(self) -> str: ...

    def upsert_area(self, **command: object) -> dict: ...

    def upsert_goal(self, **command: object) -> dict: ...

    def update_goal_context(
        self, *, slug: str, context: ContextConfig, expected_revision: int
    ) -> dict: ...

    def update_focus(
        self,
        *,
        main_thread: str | None = None,
        week_top: list[str] | None = None,
        not_doing: list[str] | None = None,
    ) -> dict: ...

    def compile_context(
        self, slug: str, *, receiver: str = "assistant", budget: int = 12
    ) -> dict: ...


__all__ = ["GoalAPI"]
