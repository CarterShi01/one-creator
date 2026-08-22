"""Project writes, including cross-domain declaration checks."""

from __future__ import annotations

from typing import Any

from oc_app.domains.goal.models.repository import GoalRepository

from ..models.entities import Project
from ..models.components import ComponentsConfig
from ..models.repository import ProjectDomainError, ProjectRepository


def upsert_project(repository: ProjectRepository, goal_repository: GoalRepository, *, slug: str,
                   expected_revision: int | None = None, **changes: Any) -> dict:
    """Create or revise a Project without allowing judgment fields to drift.

    ``exposure`` and ``status`` deliberately are not accepted: their legacy
    write paths are distinct one-way/transition operations.  Area and Goal
    references are validated here because they cross peer domain boundaries.
    """

    try:
        current = repository.project(slug)
    except KeyError:
        current = None
    if current is not None and expected_revision is None:
        raise ProjectDomainError("expected_revision is required for an existing project")
    values = current.model_dump(mode="json") if current else {
        "slug": slug, "title": slug, "category": "lab", "description": "TODO(founder): describe this project",
        "area": changes.get("area"),
    }
    values.update(repository.next_revision(current))
    for name in ("title", "category", "area", "division", "goals", "members", "description"):
        if name in changes and changes[name] is not None:
            values[name] = changes[name]
    if not values.get("area"):
        raise ProjectDomainError("a Project requires one active Area")
    active_areas = {area.slug for area in goal_repository.sorted_areas() if area.status == "active"}
    if values["area"] not in active_areas:
        raise ProjectDomainError(f"area {values['area']!r} is not active")
    active_goals = {goal.slug for goal in goal_repository.sorted_goals() if goal.status == "active"}
    missing = sorted(set(values.get("goals") or []) - active_goals)
    if missing:
        raise ProjectDomainError(f"Project goals are not active: {missing}")
    candidate = Project.model_validate(values)
    created = repository.put(candidate, expected_revision=expected_revision)
    return {"ok": True, "storage": "storage://oc.object-db#project", "slug": candidate.slug,
            "created": created, "exposure": candidate.exposure, "revision": candidate.revision}


def transition_project(repository: ProjectRepository, *, slug: str, expected_revision: int, to: str) -> dict:
    """Apply Project's one-way lifecycle graph under the same CAS boundary."""

    current = repository.project(slug)
    allowed = {"active": {"paused", "archived"}, "paused": {"active", "archived"}, "archived": set()}
    if to not in allowed.get(current.status, set()):
        raise ProjectDomainError(f"Project cannot transition from {current.status!r} to {to!r}")
    values = current.model_dump(mode="json")
    values.update(repository.next_revision(current))
    values["status"] = to
    candidate = Project.model_validate(values)
    repository.put(candidate, expected_revision=expected_revision)
    return {"ok": True, "slug": slug, "status": candidate.status, "revision": candidate.revision}


def replace_components(repository: ProjectRepository, *, slug: str, components: ComponentsConfig,
                       expected_revision: int) -> dict:
    return _replace_field(repository, slug=slug, field="components", value=components.model_dump(mode="json"),
                          expected_revision=expected_revision)


def replace_context(repository: ProjectRepository, *, slug: str, context: Any, expected_revision: int) -> dict:
    # Validate here, before reconstructing the full Project, for a precise
    # boundary and to keep the public operation's contract explicit.
    from oc_app.models.context import ContextConfig
    return _replace_field(repository, slug=slug, field="context", value=ContextConfig.model_validate(context).model_dump(mode="json"),
                          expected_revision=expected_revision)


def _replace_field(repository: ProjectRepository, *, slug: str, field: str, value: Any,
                   expected_revision: int) -> dict:
    current = repository.project(slug)
    values = current.model_dump(mode="json")
    values.update(repository.next_revision(current))
    values[field] = value
    candidate = Project.model_validate(values)
    repository.put(candidate, expected_revision=expected_revision)
    return {"ok": True, "slug": slug, "revision": candidate.revision}
