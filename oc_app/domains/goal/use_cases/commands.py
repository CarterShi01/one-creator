"""Write-side Goal use cases.

These functions coordinate one application action.  The repository remains the
authority for current-state, transaction, and CAS constraints.
"""

from __future__ import annotations

from typing import Any

from ..models.entities import ContextConfig
from ..models.repository import GoalRepository
from .queries import dump


def upsert_area(repository: GoalRepository, **command: Any) -> dict:
    area, created = repository.upsert_area(**command)
    return {"ok": True, "storage": "storage://oc.object-db#area", "slug": area.slug,
            "created": created, "budget": area.budget, "status": area.status, "revision": area.revision}


def upsert_goal(repository: GoalRepository, **command: Any) -> dict:
    goal, created = repository.upsert_goal(**command)
    return {"ok": True, "storage": "storage://oc.object-db#goal", "slug": goal.slug,
            "created": created, "area": goal.area, "status": goal.status, "revision": goal.revision}


def update_goal_context(repository: GoalRepository, *, slug: str, context: ContextConfig,
                        expected_revision: int) -> dict:
    goal = repository.update_goal_context(slug=slug, context=context, expected_revision=expected_revision)
    return {"ok": True, "slug": goal.slug, "revision": goal.revision}


def update_focus(repository: GoalRepository, *, main_thread: str | None = None,
                 week_top: list[str] | None = None, not_doing: list[str] | None = None) -> dict:
    focus = repository.update_focus(main_thread=main_thread, week_top=week_top, not_doing=not_doing)
    return {"ok": True, "revision": focus.revision, "focus": dump(focus)}
