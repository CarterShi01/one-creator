"""Pure Goal decisions; no repository, clock, transport, or storage access."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from .entities import Area, ContextConfig, Focus, Goal, default_goal_context
from .errors import ConflictError, GoalDomainError


Managed = Area | Goal | Focus


def _managed(
    current: Managed | None, expected_revision: int | None, *, now: str
) -> dict[str, Any]:
    if current is not None and expected_revision is None:
        raise ConflictError("expected_revision is required for an existing object")
    return {
        "owner_ref": current.owner_ref if current else "principal://founder",
        "revision": 1 if current is None else int(expected_revision) + 1,
        "created_at": current.created_at if current else now,
        "updated_at": now,
    }


def require_balanced_active_areas(areas: Iterable[Area]) -> None:
    total = sum(area.budget for area in areas if area.status == "active")
    if total != 100:
        raise GoalDomainError(f"active area budgets total {total}, expected 100")


def decide_area_upsert(
    *,
    current: Area | None,
    all_areas: Iterable[Area],
    now: str,
    slug: str,
    why: str,
    title: str | None = None,
    standard: str | None = None,
    objects: list[str] | None = None,
    expected_revision: int | None = None,
) -> Area:
    values = current.model_dump(mode="json") if current else {
        "slug": slug,
        "title": title or slug,
        "why": why,
        "budget": 0,
        "standard": "TODO(创始人):这个域什么算健康",
        "status": "paused",
        "objects": ["Note"],
    }
    values.update(_managed(current, expected_revision, now=now))
    values["why"] = why
    for name, value in (("title", title), ("standard", standard), ("objects", objects)):
        if value is not None:
            values[name] = value
    candidate = Area.model_validate(values)
    require_balanced_active_areas(
        [*(area for area in all_areas if area.slug != slug), candidate]
    )
    return candidate


def decide_goal_upsert(
    *,
    current: Goal | None,
    all_areas: Iterable[Area],
    now: str,
    slug: str,
    why: str,
    area: str | None = None,
    title: str | None = None,
    horizon: str | None = None,
    success: list[str] | None = None,
    expected_revision: int | None = None,
) -> Goal:
    resolved_area = area or (current.area if current else None)
    active = {item.slug for item in all_areas if item.status == "active"}
    if not resolved_area:
        raise GoalDomainError(f"a goal needs an area (active areas: {sorted(active)})")
    if resolved_area not in active:
        raise GoalDomainError(
            f"area {resolved_area!r} is not active (allowed: {sorted(active)})"
        )
    values = current.model_dump(mode="json") if current else {
        "slug": slug,
        "area": resolved_area,
        "title": title or slug,
        "why": why,
        "horizon": "2099-Q4",
        "success": ["TODO(创始人):这个目标怎样算成功"],
        "status": "active",
        "context": default_goal_context().model_dump(mode="json"),
    }
    values.update(_managed(current, expected_revision, now=now))
    values.update({"why": why, "area": resolved_area})
    for name, value in (("title", title), ("horizon", horizon), ("success", success)):
        if value is not None:
            values[name] = value
    return Goal.model_validate(values)


def decide_context_update(
    current: Goal,
    *,
    context: ContextConfig | Mapping[str, Any],
    expected_revision: int,
    now: str,
) -> Goal:
    values = current.model_dump(mode="json")
    values.update(_managed(current, expected_revision, now=now))
    values["context"] = ContextConfig.model_validate(context).model_dump(mode="json")
    return Goal.model_validate(values)


def decide_focus_update(
    current: Focus,
    *,
    now: str,
    main_thread: str | None = None,
    week_top: list[str] | None = None,
    not_doing: list[str] | None = None,
) -> Focus:
    if main_thread is None and week_top is None and not_doing is None:
        raise GoalDomainError(
            "update-focus needs at least one field; pass an explicit empty list to clear a list"
        )
    values = current.model_dump(mode="json")
    values.update(_managed(current, current.revision, now=now))
    for name, value in (
        ("main_thread", main_thread),
        ("week_top", week_top),
        ("not_doing", not_doing),
    ):
        if value is not None:
            values[name] = value
    return Focus.model_validate(values)


__all__ = [
    "decide_area_upsert",
    "decide_context_update",
    "decide_focus_update",
    "decide_goal_upsert",
    "require_balanced_active_areas",
]
