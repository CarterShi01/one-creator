"""Repository-level Project row/CAS/membership contract check."""

from __future__ import annotations

import tempfile
from pathlib import Path

from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project


def make_project(**overrides: object) -> Project:
    value = {"slug": "one-creator", "title": "One Creator", "category": "product", "area": "product",
             "description": "The product used to create and operate projects.", "members": ["partner", "founder"],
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
        assert loaded.members == ["founder", "partner"] and loaded.components.has("intent")
        changed = make_project(revision=2, title="One Creator Platform", members=[])
        assert not repo.put(changed, expected_revision=1)
        assert repo.project("one-creator").members == []
    print("oc_app Project repository: row mapping, member projection, and CAS pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
