"""Project entity compatibility checks that need no database or Contexture."""

from __future__ import annotations

from pydantic import ValidationError

from oc_app.modules.project.domain import Project


def payload() -> dict:
    return {"slug": "one-creator", "title": "One Creator", "category": "product",
            "area": "product", "description": "The product used to create and operate projects.",
            "owner_ref": "principal://founder", "revision": 1,
            "created_at": "2026-08-22T00:00:00Z", "updated_at": "2026-08-22T00:00:00Z"}


def main() -> int:
    project = Project.model_validate(payload())
    assert project.components.has("workitem")
    assert project.components.version == 2 and not hasattr(project, "context")
    assert project.goals is None and project.members is None
    duplicate = payload() | {"members": ["founder", "founder"]}
    try:
        Project.model_validate(duplicate)
    except ValidationError:
        pass
    else:
        raise AssertionError("duplicate members were accepted")
    print("oc_app Project: business defaults and membership invariant pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
