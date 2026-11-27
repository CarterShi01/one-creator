"""Project command handlers over the single Project tree."""

from __future__ import annotations

from typing import Any

from ..domain.policies import decide_transition, decide_upsert
from ..domain import Project, ProjectDomainError
from .ports import ProjectRepository


def prepare_project(
    repository: ProjectRepository,
    *,
    slug: str,
    now: str,
    expected_revision: int | None = None,
    **changes: Any,
) -> Project:
    return prepare_project_change(
        repository, slug=slug, now=now, expected_revision=expected_revision, **changes,
    )[1]


def prepare_project_change(
    repository: ProjectRepository, *, slug: str, now: str,
    expected_revision: int | None = None, **changes: Any,
) -> tuple[Project | None, Project]:
    try:
        current = repository.project(slug)
    except KeyError:
        current = None
    candidate = decide_upsert(
        current=current,
        now=now,
        slug=slug,
        expected_revision=expected_revision,
        changes=changes,
    )
    _validate_parent(repository, candidate)
    return current, candidate


def _validate_parent(repository: ProjectRepository, candidate: Project) -> None:
    parent = candidate.parent
    visited = {candidate.slug}
    while parent is not None:
        if parent in visited:
            raise ProjectDomainError(f"Project parent cycle reaches {parent!r}")
        visited.add(parent)
        try:
            ancestor = repository.project(parent)
        except KeyError as error:
            raise ProjectDomainError(f"Project parent {parent!r} does not exist") from error
        if ancestor.status == "archived":
            raise ProjectDomainError(f"Project parent {parent!r} is archived")
        parent = ancestor.parent


def upsert_project(
    repository: ProjectRepository,
    *,
    slug: str,
    now: str,
    expected_revision: int | None = None,
    **changes: Any,
) -> dict:
    candidate = prepare_project(
        repository, slug=slug, now=now,
        expected_revision=expected_revision, **changes,
    )
    return persist_project(
        repository, candidate=candidate, expected_revision=expected_revision,
    )


def persist_project(
    repository: ProjectRepository,
    *,
    candidate: Project,
    expected_revision: int | None,
) -> dict:
    """Persist a prepared candidate after composition-layer validation."""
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
    return transition_project_change(
        repository, slug=slug, expected_revision=expected_revision, to=to, now=now,
    )[0]


def transition_project_change(
    repository: ProjectRepository, *, slug: str, expected_revision: int, to: str, now: str,
) -> tuple[dict, Project, Project]:
    current = repository.project(slug)
    candidate = decide_transition(current, to=to, now=now)
    repository.put(candidate, expected_revision=expected_revision)
    result = {
        "ok": True,
        "slug": slug,
        "status": candidate.status,
        "revision": candidate.revision,
    }
    return result, current, candidate


__all__ = [
    "persist_project",
    "prepare_project",
    "prepare_project_change",
    "transition_project",
    "transition_project_change",
    "upsert_project",
]
