"""Project command handlers and cross-module Goal queries."""

from __future__ import annotations

from typing import Any

from oc_app.modules.goal.api import GoalAPI

from ..domain.policies import (
    decide_components_update,
    decide_transition,
    decide_upsert,
)
from ..domain import Project, ProjectDocumentPolicy
from .ports import ProjectRepository


def _active_goal_refs(goal_api: GoalAPI) -> tuple[set[str], set[str]]:
    active_areas = {
        str(area["slug"])
        for area in goal_api.list_areas()["areas"]
        if area.get("status") == "active"
    }
    active_goals = {
        str(goal["slug"])
        for goal in goal_api.list_goals()["goals"]
        if goal.get("status") == "active"
    }
    return active_areas, active_goals


def prepare_project(
    repository: ProjectRepository,
    goal_api: GoalAPI,
    *,
    slug: str,
    now: str,
    expected_revision: int | None = None,
    **changes: Any,
) -> Project:
    try:
        current = repository.project(slug)
    except KeyError:
        current = None
    active_areas, active_goals = _active_goal_refs(goal_api)
    return decide_upsert(
        current=current,
        active_areas=active_areas,
        active_goals=active_goals,
        now=now,
        slug=slug,
        expected_revision=expected_revision,
        changes=changes,
    )


def upsert_project(
    repository: ProjectRepository,
    goal_api: GoalAPI,
    *,
    slug: str,
    now: str,
    expected_revision: int | None = None,
    **changes: Any,
) -> dict:
    candidate = prepare_project(
        repository, goal_api, slug=slug, now=now,
        expected_revision=expected_revision, **changes,
    )
    created = repository.put(candidate, expected_revision=expected_revision)
    return {
        "ok": True,
        "storage": "storage://oc.object-db#project",
        "slug": candidate.slug,
        "created": created,
        "exposure": candidate.exposure,
        "revision": candidate.revision,
    }


def transition_project(
    repository: ProjectRepository,
    *,
    slug: str,
    expected_revision: int,
    to: str,
    now: str,
) -> dict:
    candidate = decide_transition(repository.project(slug), to=to, now=now)
    repository.put(candidate, expected_revision=expected_revision)
    return {
        "ok": True,
        "slug": slug,
        "status": candidate.status,
        "revision": candidate.revision,
    }


def replace_components(
    repository: ProjectRepository,
    *,
    slug: str,
    components: dict,
    expected_revision: int,
    now: str,
) -> dict:
    candidate = decide_components_update(
        repository.project(slug), components=components, now=now
    )
    repository.put(candidate, expected_revision=expected_revision)
    return {"ok": True, "slug": slug, "revision": candidate.revision}


def replace_document_policy(
    repository: ProjectRepository,
    *,
    slug: str,
    document_policy: dict,
    expected_revision: int,
    now: str,
) -> dict:
    current = repository.project(slug)
    policy = ProjectDocumentPolicy.model_validate(document_policy)
    candidate = current.model_copy(update={
        "document_policy": policy,
        "revision": current.revision + 1,
        "updated_at": now,
    })
    repository.put(candidate, expected_revision=expected_revision)
    return {
        "ok": True, "slug": slug, "revision": candidate.revision,
        "document_policy": policy.model_dump(mode="json"),
    }


__all__ = [
    "prepare_project",
    "replace_components",
    "replace_document_policy",
    "transition_project",
    "upsert_project",
]
