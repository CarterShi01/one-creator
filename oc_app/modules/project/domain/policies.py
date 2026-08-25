"""Pure Project lifecycle and reference decisions."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from oc_app.kernel import ContextConfig

from .components import ComponentsConfig
from .entities import Project
from .errors import ProjectDomainError


def next_revision(current: Project | None, *, now: str) -> dict[str, Any]:
    return {
        "owner_ref": current.owner_ref if current else "principal://founder",
        "revision": current.revision + 1 if current else 1,
        "created_at": current.created_at if current else now,
        "updated_at": now,
    }


def decide_upsert(
    *,
    current: Project | None,
    active_areas: Iterable[str],
    active_goals: Iterable[str],
    now: str,
    slug: str,
    expected_revision: int | None,
    changes: Mapping[str, Any],
) -> Project:
    if current is not None and expected_revision is None:
        raise ProjectDomainError("expected_revision is required for an existing project")
    values = current.model_dump(mode="json") if current else {
        "slug": slug,
        "title": slug,
        "category": "lab",
        "description": "TODO(founder): describe this project",
        "area": changes.get("area"),
    }
    values.update(next_revision(current, now=now))
    for name in (
        "title", "category", "area", "division", "goals", "members", "description",
    ):
        if changes.get(name) is not None:
            values[name] = changes[name]
    if not values.get("area"):
        raise ProjectDomainError("a Project requires one active Area")
    if values["area"] not in set(active_areas):
        raise ProjectDomainError(f"area {values['area']!r} is not active")
    missing = sorted(set(values.get("goals") or []) - set(active_goals))
    if missing:
        raise ProjectDomainError(f"Project goals are not active: {missing}")
    return Project.model_validate(values)


def decide_transition(current: Project, *, to: str, now: str) -> Project:
    allowed = {
        "active": {"paused", "archived"},
        "paused": {"active", "archived"},
        "archived": set(),
    }
    if to not in allowed.get(current.status, set()):
        raise ProjectDomainError(
            f"Project cannot transition from {current.status!r} to {to!r}"
        )
    values = current.model_dump(mode="json")
    values.update(next_revision(current, now=now))
    values["status"] = to
    return Project.model_validate(values)


def decide_components_update(
    current: Project, *, components: Mapping[str, Any], now: str
) -> Project:
    return _replace(
        current,
        field="components",
        value=ComponentsConfig.model_validate(components).model_dump(mode="json"),
        now=now,
    )


def decide_context_update(
    current: Project, *, context: Mapping[str, Any], now: str
) -> Project:
    return _replace(
        current,
        field="context",
        value=ContextConfig.model_validate(context).model_dump(mode="json"),
        now=now,
    )


def _replace(current: Project, *, field: str, value: Any, now: str) -> Project:
    values = current.model_dump(mode="json")
    values.update(next_revision(current, now=now))
    values[field] = value
    return Project.model_validate(values)


__all__ = [
    "decide_components_update",
    "decide_context_update",
    "decide_transition",
    "decide_upsert",
    "next_revision",
]
