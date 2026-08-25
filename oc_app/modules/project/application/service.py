"""Concrete ProjectAPI implementation assembled with explicit ports."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from oc_app.modules.goal.api import GoalAPI

from . import commands
from .context import compile_project_context
from .ports import ProjectRepository


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(slots=True)
class ProjectApplication:
    repository: ProjectRepository
    goal_api: GoalAPI
    clock: Callable[[], str] = utc_now

    def list_projects(self) -> dict:
        rows = self.repository.projects()
        return {"count": len(rows), "projects": [row.model_dump(mode="json") for row in rows]}

    def get_project(self, slug: str) -> dict:
        return self.repository.project(slug).model_dump(mode="json")

    def upsert_project(
        self, *, slug: str, expected_revision: int | None = None, **changes: Any
    ) -> dict:
        return commands.upsert_project(
            self.repository,
            self.goal_api,
            slug=slug,
            expected_revision=expected_revision,
            now=self.clock(),
            **changes,
        )

    def transition_project(
        self, *, slug: str, expected_revision: int, to: str
    ) -> dict:
        return commands.transition_project(
            self.repository,
            slug=slug,
            expected_revision=expected_revision,
            to=to,
            now=self.clock(),
        )

    def replace_components(
        self, *, slug: str, components: dict, expected_revision: int
    ) -> dict:
        return commands.replace_components(
            self.repository,
            slug=slug,
            components=components,
            expected_revision=expected_revision,
            now=self.clock(),
        )

    def replace_context(
        self, *, slug: str, context: dict, expected_revision: int
    ) -> dict:
        return commands.replace_context(
            self.repository,
            slug=slug,
            context=context,
            expected_revision=expected_revision,
            now=self.clock(),
        )

    def compile_context(
        self, slug: str, *, receiver: str = "assistant", budget: int = 12
    ) -> dict:
        return compile_project_context(
            self.repository.project(slug), receiver=receiver, budget=budget
        )


__all__ = ["ProjectApplication", "utc_now"]
