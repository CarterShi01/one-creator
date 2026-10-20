"""Project command handlers over the single Project tree."""

from __future__ import annotations

from typing import Any

from ..domain.policies import (
    decide_components_update,
    decide_transition,
    decide_upsert,
)
from ..domain import Project, ProjectDocumentPolicy, ProjectDomainError
from .ports import ProjectRepository


def prepare_project(
    repository: ProjectRepository,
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
    candidate = decide_upsert(
        current=current,
        now=now,
        slug=slug,
        expected_revision=expected_revision,
        changes=changes,
    )
    _validate_parent(repository, candidate)
    return candidate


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
