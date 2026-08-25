"""Write-side Goal use cases.

These functions coordinate one application action.  The repository remains the
authority for current-state, transaction, and CAS constraints.
"""

from __future__ import annotations

from typing import Any

from ..domain.entities import ContextConfig
from ..domain.policies import (
    decide_area_upsert,
    decide_context_update,
    decide_focus_update,
    decide_goal_upsert,
)
from .ports import GoalRepository, NotFoundError
from .queries import dump


def _optional(read):
    try:
        return read()
    except NotFoundError:
        return None


def upsert_area(repository: GoalRepository, *, now: str, **command: Any) -> dict:
    current = _optional(lambda: repository.area(str(command["slug"])))
    area = decide_area_upsert(
        current=current,
        all_areas=repository.sorted_areas(),
        now=now,
        **command,
    )
    created = repository.save_area(
        area, expected_revision=command.get("expected_revision")
    )
    return {"ok": True, "storage": "storage://oc.object-db#area", "slug": area.slug,
            "created": created, "budget": area.budget, "status": area.status, "revision": area.revision}


def upsert_goal(repository: GoalRepository, *, now: str, **command: Any) -> dict:
    current = _optional(lambda: repository.goal(str(command["slug"])))
    goal = decide_goal_upsert(
        current=current,
        all_areas=repository.sorted_areas(),
        now=now,
        **command,
    )
    created = repository.save_goal(
        goal, expected_revision=command.get("expected_revision")
    )
    return {"ok": True, "storage": "storage://oc.object-db#goal", "slug": goal.slug,
            "created": created, "area": goal.area, "status": goal.status, "revision": goal.revision}


def update_goal_context(repository: GoalRepository, *, slug: str, context: ContextConfig,
                        expected_revision: int, now: str) -> dict:
    goal = decide_context_update(
        repository.goal(slug),
        context=context,
        expected_revision=expected_revision,
        now=now,
    )
    repository.save_goal(goal, expected_revision=expected_revision)
    return {"ok": True, "slug": goal.slug, "revision": goal.revision}


def update_focus(repository: GoalRepository, *, main_thread: str | None = None,
                 week_top: list[str] | None = None, not_doing: list[str] | None = None,
                 now: str) -> dict:
    current = repository.focus()
    focus = decide_focus_update(
        current,
        now=now,
        main_thread=main_thread,
        week_top=week_top,
        not_doing=not_doing,
    )
    repository.save_focus(focus, expected_revision=current.revision)
    return {"ok": True, "revision": focus.revision, "focus": dump(focus)}
