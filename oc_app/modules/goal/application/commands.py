"""Write-side Goal use cases.

These functions coordinate one application action.  The repository remains the
authority for current-state, transaction, and CAS constraints.
"""

from __future__ import annotations

from typing import Any

from ..domain.policies import (
    decide_area_upsert,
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


def _idempotent_replay(current: Any, command: dict[str, Any], fields: tuple[str, ...]) -> bool:
    request_id = command.get("request_id")
    if current is None or request_id is None or current.last_request_id != request_id:
        return False
    mismatched = [
        name for name in fields
        if command.get(name) is not None and getattr(current, name) != command[name]
    ]
    if mismatched:
        raise ConflictError(
            f"request_id {request_id!r} was already used with different fields: {mismatched}"
        )
    return True


def upsert_area(repository: GoalRepository, *, now: str, **command: Any) -> dict:
    current = _optional(lambda: repository.area(str(command["slug"])))
    if _idempotent_replay(current, command, ("why", "title", "standard", "objects")):
        return {"ok": True, "storage": "storage://oc.object-db#area", "slug": current.slug,
                "created": False, "deduped": True, "budget": current.budget,
                "status": current.status, "revision": current.revision}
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
            "created": created, "deduped": False, "budget": area.budget,
            "status": area.status, "revision": area.revision}


def upsert_goal(repository: GoalRepository, *, now: str, **command: Any) -> dict:
    current = _optional(lambda: repository.goal(str(command["slug"])))
    if _idempotent_replay(current, command, ("why", "area", "title", "horizon", "success")):
        return {"ok": True, "storage": "storage://oc.object-db#goal", "slug": current.slug,
                "created": False, "deduped": True, "area": current.area,
                "status": current.status, "revision": current.revision}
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
            "created": created, "deduped": False, "area": goal.area,
            "status": goal.status, "revision": goal.revision}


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
