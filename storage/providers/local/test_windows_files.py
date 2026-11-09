"""Cross-platform rules and Windows-real filesystem tests for local content."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from storage.adapters.filesystem import UnsafePath
from storage.files import FileConflict
from storage.providers.local.windows_files import WindowsFileStore, safe_windows_segment


class WindowsNameTest(unittest.TestCase):
    def test_windows_aliases_are_never_content_names(self) -> None:
        for value in ("CON", "con.txt", "LPT9.md", "body. ", "body.", "a:b", ".."):
            with self.subTest(value=value), self.assertRaises(UnsafePath):
                safe_windows_segment(value)
        self.assertEqual(safe_windows_segment("项目 brief.md"), "项目 brief.md")


@unittest.skipUnless(os.name == "nt", "real Windows filesystem semantics")
class WindowsFileStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "content"
        self.store = WindowsFileStore(self.root)
        self.store.initialize()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_crud_cas_move_and_directory_delete(self) -> None:
        self.store.mkdir("projects/demo")
        first = self.store.write("projects/demo/brief.md", "中文".encode(), create_only=True)
        self.assertEqual(self.store.read("projects/demo/brief.md")["data"], "中文".encode())
        with self.assertRaises(FileConflict):
            self.store.write("projects/demo/brief.md", b"bad", expected_etag="sha256:" + "0" * 64)
        second = self.store.write("projects/demo/brief.md", b"next", expected_etag=first["etag"])
        self.assertNotEqual(first["etag"], second["etag"])
        self.store.move("projects/demo/brief.md", "projects/demo/final.md")
        self.assertEqual(self.store.list("projects/demo")[0]["name"], "final.md")
        self.store.delete("projects/demo/final.md")
        self.store.delete("projects/demo")

    def test_reparse_root_or_child_is_rejected(self) -> None:
        outside = Path(self.temporary.name) / "outside"
        outside.mkdir()
        link = self.root / "escape"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError as error:
            created = subprocess.run(
                ["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(outside)],
                capture_output=True,
                text=True,
                check=False,
            )
            if created.returncode:
                self.skipTest(
                    "this Windows account cannot create a test symlink or junction: "
                    f"{error}; {created.stderr or created.stdout}"
                )
        with self.assertRaises(UnsafePath):
            self.store.list("escape")


if __name__ == "__main__":
    unittest.main()
