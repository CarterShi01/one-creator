"""Acceptance tests for the model-free Personal content provider."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from storage.api import content_store_from_env
from storage.files import FileConflict, FileTooLarge
from storage.providers.local import LocalContentConfig, LocalContentStore


class LocalContentStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="oc-local-content-")
        self.root = Path(self.temporary.name) / "content"
        self.store = LocalContentStore(LocalContentConfig(self.root))
        self.store.initialize()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_default_selection_uses_storage_root_without_model_input(self) -> None:
        selected = content_store_from_env({"OC_STORAGE_ROOT": self.temporary.name})
        self.assertIsInstance(selected, LocalContentStore)
        self.assertEqual(selected.config.root, Path(self.temporary.name) / "content")

    def test_scoped_file_lifecycle_and_text_search(self) -> None:
        files = self.store.scope("content/projects/demo")
        written = files.write("documents/brief.md", "章鱼 product launch".encode())
        self.assertEqual(written["path"], "documents/brief.md")
        self.assertEqual(files.read("documents/brief.md")["data"], "章鱼 product launch".encode())

        hits = files.find("PRODUCT")
        self.assertEqual(len(hits), 1)
        self.assertEqual(
            hits[0]["uri"],
            "local://content/content/projects/demo/documents/brief.md",
        )
        moved = files.move(
            "documents/brief.md", "documents/launch.md", expected_etag=written["etag"],
        )
        self.assertEqual(moved["path"], "documents/launch.md")
        with self.assertRaises(FileNotFoundError):
            files.stat("documents/brief.md")
        with self.assertRaises(FileConflict):
            files.delete("documents/launch.md", expected_etag="sha256:" + "0" * 64)
        files.delete("documents/launch.md", expected_etag=moved["etag"])

    def test_directory_move_and_recursive_delete_are_bounded(self) -> None:
        files = self.store.scope("content/projects/demo")
        files.write("source/a.md", b"a")
        files.write("source/nested/b.md", b"b")
        moved = files.move("source", "archive")
        self.assertEqual(moved["kind"], "directory")
        self.assertEqual(files.read("archive/nested/b.md")["data"], b"b")
        files.delete("archive", recursive=True)
        with self.assertRaises(FileNotFoundError):
            files.stat("archive")

    def test_file_limit_is_enforced_before_write(self) -> None:
        limited = LocalContentStore(LocalContentConfig(self.root, max_file_bytes=4))
        with self.assertRaises(FileTooLarge):
            limited.write("too-large.txt", b"12345")
        self.assertFalse((self.root / "too-large.txt").exists())


if __name__ == "__main__":
    unittest.main()
