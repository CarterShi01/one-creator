"""Frozen tree inventory and recovery survive retirement of local Desk writers."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from storage.tree_inventory import digest, inventory
from storage.file_recovery import plan
from storage.files import FileStore


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="oc-inventory-", dir="/tmp")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "tree"
        self.root.mkdir(mode=0o700)

    def test_digest_canonical_missing_and_nofollow(self):
        self.assertEqual(digest({"b": 1, "a": "中文"}), digest({"a": "中文", "b": 1}))
        with self.assertRaises(ValueError): digest({"bad": float("nan")})
        self.assertFalse(inventory(self.root / "absent")["exists"])
        with self.assertRaises(ValueError): inventory(Path("relative"))
        (self.root / "link").symlink_to(self.root.parent, target_is_directory=True)
        with self.assertRaises(ValueError): inventory(self.root, internal=True)

    def test_frozen_recovery_is_readonly_and_reports_historical_material(self):
        FileStore(self.root).write("kept", b"kept")
        trash = self.root / ".oc-storage/trash" / ("a" * 32)
        trash.mkdir(parents=True)
        (trash / "payload").write_bytes(b"old")
        (trash / "meta.json").write_text(json.dumps({
            "original_path": "old.md", "etag": "sha256:" + hashlib.sha256(b"old").hexdigest(),
        }))
        (self.root / ".oc-storage-tmp-interrupted").write_bytes(b"temp")
        (self.root / "staging").mkdir()
        (self.root / "staging/orphan").write_bytes(b"orphan")
        before = inventory(self.root, internal=True)
        with (patch("os.mkdir", side_effect=AssertionError("recovery mkdir")),
              patch("os.unlink", side_effect=AssertionError("recovery unlink")),
              patch("os.rename", side_effect=AssertionError("recovery rename")),
              patch("os.replace", side_effect=AssertionError("recovery replace")),
              patch.object(FileStore, "locked", side_effect=AssertionError("recovery lock"))):
            report = plan(self.root)
        self.assertEqual(before, inventory(self.root, internal=True))
        self.assertFalse(report["automatic_gc"])
        self.assertEqual(report["snapshot_digest"], digest(before))
        self.assertTrue({"trash-restorable", "unpublished-temp", "staging-needs-owner-reference-check"}
                        <= {row["kind"] for row in report["findings"]})
        (trash / "payload").rename(self.root / "old.md")
        self.assertIn("meta-only-original-present", {r["kind"] for r in plan(self.root)["findings"]})

    def test_recovery_detects_double_name_and_source_drift(self):
        (self.root / "one").write_bytes(b"one")
        os.link(self.root / "one", self.root / "two")
        self.assertIn("move-double-name-needs-review", {r["kind"] for r in plan(self.root)["findings"]})
        with self.assertRaisesRegex(ValueError, "hardlink"):
            inventory(self.root)
        before = inventory(self.root, internal=True)
        with patch("storage.file_recovery.inventory", side_effect=[before, dict(before, entries={})]):
            with self.assertRaisesRegex(ValueError, "drift"):
                plan(self.root)


if __name__ == "__main__":
    unittest.main(verbosity=2)