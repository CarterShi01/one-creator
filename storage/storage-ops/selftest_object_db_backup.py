#!/usr/bin/env python3
"""Exercise consistent Object DB backup and empty-target restore."""

import os
import sqlite3
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from storage.api import StorageCatalog  # noqa: E402
from storage.sqlite_backup import (SQLiteBackupError, create_backup,  # noqa: E402
                                   restore_backup, verify_backup)
from oc_app.modules.project.adapters import ObjectDbProjectRepository  # noqa: E402
from oc_app.modules.project.domain import Project  # noqa: E402


def main():
    checks = []

    def check(label, condition):
        print(("  ✓ " if condition else "  ✗ ") + label)
        checks.append(bool(condition))

    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        catalog = StorageCatalog(storage_root=root / "storage")
        location = catalog.location("oc.object-db", purpose="admin")
        check("Object DB uses the global center path",
              location.relative_path == "state/oc.db")

        source = root / "source.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(source).initialize()
        with sqlite3.connect(source) as connection:
            connection.execute("CREATE TABLE sample(id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
            connection.execute("INSERT INTO sample(value) VALUES ('kept')")
            connection.execute("PRAGMA user_version=7")
        projects = ObjectDbProjectRepository(source)
        projects.put(Project.model_validate({
            "slug": "one-creator", "title": "One Creator", "category": "product",
            "area": "product", "description": "The current product authority.",
            "members": ["founder", "qa"], "owner_ref": "principal://founder",
            "revision": 1, "created_at": "2026-08-22T08:00:00Z",
            "updated_at": "2026-08-22T08:00:00Z",
        }), expected_revision=None)

        backup = root / "backup" / "object.db"
        created = create_backup(source, backup)
        verified = verify_backup(backup, created["manifest"])
        check("Backup checksum and integrity verify", verified["ok"])

        restored = root / "restore" / "object.db"
        restore_backup(backup, restored, created["manifest"])
        with sqlite3.connect(restored) as connection:
            value = connection.execute("SELECT value FROM sample").fetchone()[0]
            version = connection.execute("PRAGMA user_version").fetchone()[0]
        check("Restore preserves rows", value == "kept")
        check("Restore preserves schema version", version == 7)
        recovered = ObjectDbProjectRepository(restored).project("one-creator")
        check("Restore preserves a current oc_app Project aggregate",
              recovered.title == "One Creator" and recovered.members == ["founder", "qa"]
              and recovered.revision == 1)

        try:
            restore_backup(backup, restored, created["manifest"])
        except SQLiteBackupError:
            check("Restore refuses an existing target", True)
        else:
            check("Restore refuses an existing target", False)

    print("\nobject DB backup selftest: %d passed · %d failed" %
          (sum(checks), len(checks) - sum(checks)))
    return all(checks)


if __name__ == "__main__":
    raise SystemExit(0 if main() else 1)
