"""Repository-level Project tree row and CAS contract check."""

from __future__ import annotations

import json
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
        # Existing databases may still carry former routing and feature hints.
        # They remain readable while every new write omits both fields.
        with repo.factory.transaction() as connection:
            row = connection.execute(
                "SELECT doc FROM project WHERE slug='one-creator'"
            ).fetchone()
            legacy = json.loads(row[0])
            legacy["board"] = "legacy-provider-board"
            legacy["components"] = {
                "version": 2,
                "overview": {"enabled": True},
                "intent": {"enabled": True},
                "tasks": {"enabled": True},
            }
            connection.execute(
                "UPDATE project SET doc=? WHERE slug='one-creator'",
                (json.dumps(legacy),),
            )
        loaded = repo.project("one-creator")
        assert loaded.parent == "product" and loaded.tags == ["category:product", "goal:ship"]
        assert not hasattr(loaded, "components")
        changed = make_project(revision=2, title="One Creator Platform", tags=["category:platform"])
        assert not repo.put(changed, expected_revision=1)
        assert repo.project("one-creator").tags == ["category:platform"]
        with repo.factory.read() as connection:
            persisted = json.loads(connection.execute(
                "SELECT doc FROM project WHERE slug='one-creator'"
            ).fetchone()[0])
        assert "board" not in persisted and "components" not in persisted
    print("oc_app Project repository: tree row mapping and CAS pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
