"""Cross-platform rules and Windows-real filesystem tests for local content."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from storage.adapters.filesystem import UnsafePath
from storage.activation import (CONTEXT_FILES_SCOPE, MEMORY_WORK_SCOPE,
                                OBJECT_DB_SCOPE, OC_CORE_SCOPE, activate_scope,
                                read_activation, require_activation, revoke_scope)
from storage.api import StorageCatalog
from storage.files import FileConflict
from storage.providers.local.windows_files import WindowsFileStore, safe_windows_segment
from storage.runtime import StorageRuntime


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


@unittest.skipUnless(os.name == "nt", "real Windows filesystem semantics")
class WindowsActivationTest(unittest.TestCase):
    def test_runtime_file_capabilities_use_the_windows_driver(self) -> None:
        with tempfile.TemporaryDirectory(prefix="oc-windows-runtime-") as temporary:
            catalog = StorageCatalog(storage_root=str(Path(temporary) / "storage"))
            runtime = StorageRuntime.from_catalog(catalog, migrations=())
            self.assertIsInstance(runtime.files("team.operations"), WindowsFileStore)

    def test_activation_manifest_lifecycle_is_atomic_and_nonmutating_on_absence(self) -> None:
        with tempfile.TemporaryDirectory(prefix="oc-windows-activation-") as temporary:
            root = Path(temporary) / "storage"
            catalog = StorageCatalog(storage_root=str(root))
            self.assertEqual(read_activation(catalog), {})
            self.assertFalse(root.exists())
            for scope in (
                MEMORY_WORK_SCOPE, OC_CORE_SCOPE, OBJECT_DB_SCOPE, CONTEXT_FILES_SCOPE,
            ):
                activate_scope(
                    scope,
                    mode="fresh",
                    source_digest="sha256:" + scope,
                    value=catalog,
                )
            self.assertEqual(
                require_activation(OBJECT_DB_SCOPE, catalog)["source_digest"],
                "sha256:object-db",
            )
            self.assertTrue(
                revoke_scope(CONTEXT_FILES_SCOPE, reason="test", value=catalog)["revoked"]
            )
            path = catalog.location("storage.activation", purpose="admin").path
            self.assertTrue((path.parent / ".oc-storage" / "write.lock").is_file())


if __name__ == "__main__":
    unittest.main()
