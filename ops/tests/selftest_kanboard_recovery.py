#!/usr/bin/env python3
"""Executable evidence for the Kanboard Work recovery owner contract."""

from __future__ import annotations

from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from ops.recovery import orchestrator
from storage.owned_backup import (
    create_owned_backup,
    load_sources,
    restore_owned_backup,
    verify_owned_backup,
)


class KanboardRecoveryTests(unittest.TestCase):
    def test_recipe_is_required_and_code_reviewed(self) -> None:
        recipe_path = "storage/providers/kanboard/recovery.json"
        recipe = json.loads((ROOT / recipe_path).read_text(encoding="utf-8"))
        environment = yaml.safe_load(
            (ROOT / "ops/environments/core.yaml").read_text(encoding="utf-8"),
        )
        work = next(unit for unit in environment["units"] if unit["id"] == "automation/work")
        self.assertEqual(
            work["recovery"],
            {"recipe": recipe_path, "enabled": True, "required": True},
        )
        self.assertEqual(
            orchestrator.TRUSTED[recipe_path],
            ("kanboard-owned", "automation/work"),
        )
        self.assertEqual(recipe["entrypoint"], "storage/storage-ops/backup_oc_owned.py")
        self.assertEqual(
            orchestrator.OWNER_IDENTITIES["kanboard-owned"],
            ("kanboard-owned", "storage/providers/kanboard"),
        )

    def test_exact_work_database_and_attachment_restore(self) -> None:
        with tempfile.TemporaryDirectory(prefix="contextoctopus-kanboard-recovery-") as raw:
            root = Path(raw)
            os.chmod(root, 0o700)
            live = root / "live"
            live.mkdir(mode=0o700)
            files = live / "files"
            files.mkdir(mode=0o700)
            attachment = files / "42" / "brief.pdf"
            attachment.parent.mkdir(mode=0o700)
            attachment.write_bytes(b"fixture-work-attachment\x00\xff")
            database = live / "db.sqlite"
            with closing(sqlite3.connect(database)) as connection:
                connection.execute(
                    "CREATE TABLE projects (id INTEGER PRIMARY KEY, name TEXT NOT NULL)",
                )
                connection.execute(
                    "CREATE TABLE tasks (id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL, "
                    "title TEXT NOT NULL)",
                )
                connection.execute("INSERT INTO projects VALUES (7, 'Launch')")
                connection.execute("INSERT INTO tasks VALUES (42, 7, 'Ship private Instance')")
                connection.commit()

            sources = load_sources(ROOT / "storage/providers/kanboard/recovery-sources.json")
            bundle = root / "bundle"
            backup = create_owned_backup(
                live,
                sources,
                bundle,
                apply=True,
                source_stopped=True,
            )
            verified = verify_owned_backup(
                bundle,
                sources,
                expected_manifest_sha256=backup["manifest_sha256"],
            )
            restored = root / "restored"
            receipt = restore_owned_backup(
                bundle,
                sources,
                restored,
                apply=True,
                expected_manifest_sha256=verified["manifest_sha256"],
            )
            self.assertTrue(receipt["ok"])
            with closing(sqlite3.connect(restored / "db.sqlite")) as connection:
                task = connection.execute(
                    "SELECT project_id, title FROM tasks WHERE id = 42",
                ).fetchone()
            self.assertEqual(task, (7, "Ship private Instance"))
            self.assertEqual(
                (restored / "files/42/brief.pdf").read_bytes(),
                b"fixture-work-attachment\x00\xff",
            )
            self.assertEqual(
                {path.name for path in restored.iterdir()},
                {"db.sqlite", "files"},
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
