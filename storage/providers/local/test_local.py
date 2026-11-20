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


class NoReplaceRenameTest(unittest.TestCase):
    """Which system call moves a directory without replacing; macOS has no renameat2."""

    def test_each_system_uses_its_own_call_and_flag(self) -> None:
        from storage.files import _noreplace_rename

        class Libc:
            renameat2 = "linux call"
            renameatx_np = "macos call"

        self.assertEqual(_noreplace_rename(Libc, "linux"), ("linux call", 0x1))
        self.assertEqual(_noreplace_rename(Libc, "darwin"), ("macos call", 0x4))
        self.assertEqual(_noreplace_rename(object(), "darwin"), (None, 0x4))
        self.assertEqual(_noreplace_rename(object(), "linux"), (None, 0x1))

    def test_a_directory_is_never_moved_over_an_existing_one(self) -> None:
        import os
        import sys
        from storage.files import rename_noreplace_at

        if not sys.platform.startswith(("linux", "darwin")):
            self.skipTest("the no-replace rename is a Linux and macOS call")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root / "source").mkdir()
            (root / "source" / "note.md").write_text("kept", encoding="utf-8")
            (root / "taken").mkdir()
            descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                with self.assertRaises(FileExistsError):
                    rename_noreplace_at(descriptor, "source", descriptor, "taken")
                self.assertTrue((root / "source" / "note.md").exists())
                rename_noreplace_at(descriptor, "source", descriptor, "moved")
            finally:
                os.close(descriptor)
            self.assertEqual((root / "moved" / "note.md").read_text(encoding="utf-8"), "kept")
            self.assertFalse((root / "source").exists())


if __name__ == "__main__":
    unittest.main()
