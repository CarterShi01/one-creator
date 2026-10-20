"""Repository-level Project tree row and CAS contract check."""

from __future__ import annotations

import tempfile
from pathlib import Path

from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project


def make_project(**overrides: object) -> Project:
    value = {"slug": "one-creator", "title": "One Creator", "parent": "product",
             "tags": ["category:product", "goal:ship"],
             "description": "The product used to create and operate projects.",
             "owner_ref": "principal://founder", "revision": 1,
             "created_at": "2026-08-22T00:00:00Z", "updated_at": "2026-08-22T00:00:00Z"}
    value.update(overrides)
    return Project.model_validate(value)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-project-") as directory:
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(Path(directory) / "oc.db").initialize()
        repo = ObjectDbProjectRepository(Path(directory) / "oc.db")
        assert repo.put(make_project(), expected_revision=None)
        loaded = repo.project("one-creator")
        assert loaded.parent == "product" and loaded.tags == ["category:product", "goal:ship"]
        assert loaded.components.has("intent")
        changed = make_project(revision=2, title="One Creator Platform", tags=["category:platform"])
        assert not repo.put(changed, expected_revision=1)
        assert repo.project("one-creator").tags == ["category:platform"]
    print("oc_app Project repository: tree row mapping and CAS pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
