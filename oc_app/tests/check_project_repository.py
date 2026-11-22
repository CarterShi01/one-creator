"""Repository-level Project tree row and CAS contract check."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.domain import Project


def make_project(**overrides: object) -> Project:
    value = {"slug": "one-creator", "title": "One Creator", "parent": "product",
             "types": ["goal"], "tags": ["category:product", "goal:ship"],
             "description": "The product used to create and operate projects.",
             "owner_ref": "principal://founder", "revision": 1,
             "created_at": "2026-08-22T00:00:00Z", "updated_at": "2026-08-22T00:00:00Z"}
    value.update(overrides)
    return Project.model_validate(value)


LEGACY_ROWS = {
    # Every retired field at once.
    "old": {"title": "Old", "area": "product", "category": "growth", "division": "gtm",
            "goals": ["ship", "learn"], "members": ["principal://x"], "board": "b",
            "components": {"version": 2}, "document_policy": {"adr": "x"},
            "tags": ["goal", "keep"], "description": "Old row."},
    # A parent already set wins over ``area``.
    "kept-parent": {"title": "Kept", "parent": "other", "area": "product", "tags": [],
                    "types": ["area"], "description": "Kept."},
    # Current rows are left exactly as they are.
    "current": {"title": "Current", "parent": None, "types": [], "tags": ["x"],
                "description": "Current."},
}


def check_legacy_field_migration() -> None:
    """project.v3 rewrites retired fields in place; row count unchanged; rerun is a no-op."""
    from oc_app.bootstrap.storage import registered_schemas
    from oc_app.modules.project.adapters.objectdb_repository import LEGACY_PROJECT_FIELDS_SQL
    from storage.runtime import StorageRuntime

    with tempfile.TemporaryDirectory(prefix="oc-app-project-v3-") as directory:
        path = Path(directory) / "oc.db"
        schemas = registered_schemas()
        boundary = next(i for i, m in enumerate(schemas) if m.migration_id == "project.v3")
        old = StorageRuntime(path=path, migrations=schemas[:boundary])
        old.initialize()
        with old.relational.transaction() as connection:
            for slug in ("product", "other"):
                connection.execute(
                    "INSERT INTO project VALUES(?, 'principal://owner', 'active', 'private', 1, 't', 't', ?)",
                    (slug, json.dumps({"title": slug, "description": slug})))
            for slug, doc in LEGACY_ROWS.items():
                connection.execute(
                    "INSERT INTO project VALUES(?, 'principal://owner', 'active', 'private', 1, 't', 't', ?)",
                    (slug, json.dumps(doc)))
        current_before = json.dumps(LEGACY_ROWS["current"])
        new = StorageRuntime(path=path, migrations=schemas[:boundary + 1])
        assert new.upgrade()["registered"] == 1
        repo = ObjectDbProjectRepository(factory=new.relational)
        assert len(repo.projects()) == 5
        moved = repo.project("old")
        assert moved.parent == "product" and moved.types == ["goal"]
        assert moved.tags == ["category:growth", "division:gtm", "goal:learn", "goal:ship", "keep"]
        kept = repo.project("kept-parent")
        assert kept.parent == "other" and kept.types == ["area"] and kept.tags == []
        with new.relational.transaction() as connection:
            docs = dict(connection.execute("SELECT slug, doc FROM project").fetchall())
            assert docs["current"] == current_before
            assert not {"area", "category", "division", "goals", "members", "components", "board",
                        "document_policy"} & set(json.loads(docs["old"]))
            for statement in LEGACY_PROJECT_FIELDS_SQL.split(";"):
                if statement.strip():
                    connection.execute(statement)
            assert dict(connection.execute("SELECT slug, doc FROM project").fetchall()) == docs


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-app-project-") as directory:
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(Path(directory) / "oc.db").initialize()
        repo = ObjectDbProjectRepository(Path(directory) / "oc.db")
        assert repo.put(make_project(), expected_revision=None)
        loaded = repo.project("one-creator")
        assert loaded.parent == "product" and loaded.types == ["goal"]
        assert loaded.tags == ["category:product", "goal:ship"]
        changed = make_project(revision=2, title="One Creator Platform", tags=["category:platform"])
        assert not repo.put(changed, expected_revision=1)
        assert repo.project("one-creator").tags == ["category:platform"]

    check_legacy_field_migration()
    print("oc_app Project repository: tree row mapping and CAS pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
