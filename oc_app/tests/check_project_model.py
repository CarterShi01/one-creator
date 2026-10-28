"""Project entity compatibility checks that need no database or Contexture."""

from __future__ import annotations

from pydantic import ValidationError

from oc_app.modules.project.domain import Project


def payload() -> dict:
    return {"slug": "one-creator", "title": "One Creator",
            "parent": "product", "types": ["goal"],
            "tags": ["category:product"],
            "description": "The product used to create and operate projects.",
            "owner_ref": "principal://founder", "revision": 1,
            "created_at": "2026-08-22T00:00:00Z", "updated_at": "2026-08-22T00:00:00Z"}


def main() -> int:
    project = Project.model_validate(payload())
    assert not hasattr(project, "components") and not hasattr(project, "context")
    assert project.parent == "product" and project.types == ["goal"]
    assert project.tags == ["category:product"]
    duplicate = payload() | {"tags": ["goal", "goal"]}
    try:
        Project.model_validate(duplicate)
    except ValidationError:
        pass
    else:
        raise AssertionError("duplicate tags were accepted")
    duplicate_types = payload() | {"types": ["goal", "goal"]}
    try:
        Project.model_validate(duplicate_types)
    except ValidationError:
        pass
    else:
        raise AssertionError("duplicate Project Types were accepted")
    try:
        Project.model_validate(payload() | {"types": ["Goal"]})
    except ValidationError:
        pass
    else:
        raise AssertionError("Project Type accepted a non-Role token")
    print("oc_app Project: business defaults and membership invariant pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
