#!/usr/bin/env python3
"""P2c adversarial file contracts; isolated Linux /tmp fixtures only."""
from __future__ import annotations

import errno
import hashlib
import multiprocessing
import os
from pathlib import Path
import stat
import sys
import tempfile
import threading
import unittest
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from storage import (DirectoryBoundary, FileConflict, FileDurabilityError,
                     FileLockOrderError, FileStore, FileTooLarge, UnsafePath)
from storage.files import lock_at


def cas_worker(root, token, start, outcomes):
    start.wait(15)
    try:
        FileStore(root).write("body.md", str(os.getpid()).encode(), expected_etag=token)
        outcomes.put("ok")
    except FileConflict:
        outcomes.put("conflict")


def lock_worker(root, attempted, acquired):
    attempted.set()
    with FileStore(root).locked():
        acquired.set()


def crash_writer(root, phase):
    import storage.files as impl
    replace = impl.os.replace
    def crash(*args, **kwargs):
        if phase == "after":
            replace(*args, **kwargs)
        os._exit(73)
    with mock.patch.object(impl.os, "replace", side_effect=crash):
        FileStore(root).write("body.md", b"new-complete")


class FilesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="oc-p2c-files-", dir="/tmp")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "root"
        self.files = FileStore(self.root)
        self.files.write("body.md", b"old")

    def assert_old_clean(self):
        self.assertEqual(self.files.read("body.md")["data"], b"old")
        self.assertFalse(list(self.root.glob(".oc-storage-tmp-*")))

    def test_public_exports_and_cold_assembly(self):
        from storage.api import FileStore as exported
        from storage import StorageRuntime
        from storage.api import StorageCatalog
        self.assertIs(exported, FileStore)
        absent = Path(self.tmp.name) / "absent"
        catalog = StorageCatalog(storage_root=absent)
        runtime = StorageRuntime.from_catalog(catalog, migrations=[])
        with mock.patch("os.open", side_effect=AssertionError("cold file I/O")):
            self.assertIs(runtime.catalog, catalog)
            capability = runtime.files("desk.files", purpose="recovery")
        self.assertFalse(absent.exists())
        self.assertIsInstance(capability, FileStore)
        with self.assertRaises(ValueError):
            runtime.files("oc.object-db")
        from oc_app.bootstrap.storage import configure_storage
        selected, assembled = configure_storage(storage_root=absent)
        self.assertIs(assembled.catalog, selected)
        self.assertIsInstance(assembled.files("desk.files", purpose="recovery"), FileStore)
        self.assertFalse(absent.exists())

    def test_cas_and_mtime_compatibility(self):
        row = self.files.read("body.md")
        self.assertEqual(row["etag"], "sha256:" + hashlib.sha256(b"old").hexdigest())
        changed = self.files.write("body.md", b"new", expected_etag=row["etag"],
                                   expected_mtime_ns=row["mtime_ns"])
        self.assertEqual(changed["mtime_ns"], (self.root / "body.md").stat().st_mtime_ns)
        for kwargs in ({"expected_etag": row["etag"]}, {"expected_mtime_ns": row["mtime_ns"]}):
            with self.assertRaises(FileConflict):
                self.files.write("body.md", b"stale", **kwargs)
        with self.assertRaises(FileConflict):
            self.files.write("missing.md", b"x", expected_etag=row["etag"])
        with self.assertRaises(FileExistsError):
            self.files.write("body.md", b"x", create_only=True)

    def test_multiprocess_cas_one_winner(self):
        context = multiprocessing.get_context("spawn")
        start, outcomes = context.Event(), context.Queue()
        token = self.files.stat("body.md")["etag"]
        children = [context.Process(target=cas_worker, args=(str(self.root), token, start, outcomes))
                    for _ in range(3)]
        for child in children:
            child.start()
        start.set()
        for child in children:
            child.join(30)
            if child.is_alive():
                child.kill(); child.join()
                self.fail("CAS worker deadlock")
            self.assertEqual(child.exitcode, 0)
        self.assertEqual(sorted(outcomes.get(timeout=3) for _ in children),
                         ["conflict", "conflict", "ok"])
        outcomes.close()

    def test_reentrant_instances_and_threads(self):
        descriptors_before = len(os.listdir("/proc/self/fd"))
        with self.files.locked():
            with FileStore(self.root).locked():
                self.files.write("body.md", b"nested")
                self.assertEqual(self.files.read("body.md")["data"], b"nested")
        errors = []
        def append(index):
            try:
                other = FileStore(self.root)
                with other.locked():
                    row = other.read("body.md")
                    other.write("body.md", row["data"] + bytes([index]))
            except Exception as error:
                errors.append(error)
        threads = [threading.Thread(target=append, args=(index,)) for index in range(12)]
        for thread in threads: thread.start()
        for thread in threads: thread.join(15)
        self.assertFalse(errors)
        self.assertFalse(any(thread.is_alive() for thread in threads))
        self.assertEqual(len(self.files.read("body.md")["data"]), len(b"nested") + 12)
        self.assertEqual(len(os.listdir("/proc/self/fd")), descriptors_before)

    def test_shared_upgrade_and_resource_order(self):
        with self.files.locked(shared=True), self.assertRaises(FileLockOrderError):
            self.files.write("body.md", b"deadlock")
        boundary = DirectoryBoundary(self.root)
        with boundary.open_dir() as fd:
            with lock_at(fd, "b.lock"), self.assertRaises(FileLockOrderError):
                with lock_at(fd, "a.lock"): pass
            with lock_at(fd, "a.lock"), lock_at(fd, "b.lock"):
                pass

    def test_files_blocks_cross_process_capability_and_fork_reset(self):
        # fork while holding lock: child drops inherited fd/registry, must wait.
        context = multiprocessing.get_context("fork")
        attempted, acquired = context.Event(), context.Event()
        child = context.Process(target=lock_worker, args=(str(self.root), attempted, acquired))
        with self.files.locked():
            child.start()
            self.assertTrue(attempted.wait(5))
            self.assertFalse(acquired.wait(0.15))
        child.join(10)
        if child.is_alive():
            child.kill(); child.join()
            self.fail("fork inherited file lock")
        self.assertEqual(child.exitcode, 0)
        self.assertTrue(acquired.is_set())

    def test_reserved_absolute_cross_root_and_traversal(self):
        for path in ("../outside", "/tmp/outside", "C:/outside", "a/../b", "a\\b", ".oc-storage/x",
                     ".oc-context-lock-x", "a/.oc-storage-tmp-x", "a//b", "a/\x00"):
            with self.subTest(path=path), self.assertRaises(UnsafePath):
                self.files.write(path, b"x")
        with self.assertRaises(ValueError):
            FileStore(self.root, lock_root=Path(self.tmp.name) / "other")
        with self.assertRaises(UnsafePath):
            self.files.move("body.md", str(Path(self.tmp.name) / "escape.md"))

    def test_symlink_root_ancestor_parent_leaf(self):
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir()
        (outside / "body.md").write_bytes(b"outside")
        (self.root / "escape").symlink_to(outside, target_is_directory=True)
        (self.root / "leaf.md").symlink_to(outside / "body.md")
        for action in (lambda: self.files.read("leaf.md"),
                       lambda: self.files.write("leaf.md", b"x"),
                       lambda: self.files.write("escape/body.md", b"x"),
                       lambda: FileStore(self.root / "escape").write("body.md", b"x"),
                       lambda: FileStore(self.root / "escape" / "nested").write("body.md", b"x")):
            with self.assertRaises((UnsafePath, OSError)): action()
        self.assertEqual((outside / "body.md").read_bytes(), b"outside")
        self.assertFalse((outside / "nested").exists())

    def test_boundary_rejects_root_identity_replacement(self):
        boundary = DirectoryBoundary(self.root)
        self.root.rename(self.root.with_name("old-root"))
        self.root.mkdir()
        with self.assertRaises(UnsafePath):
            with boundary.open_dir(): pass

    def test_symlink_swap_after_open_is_fd_confined(self):
        self.files.mkdir("folder")
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir()
        (outside / "body.md").write_bytes(b"outside")
        real_replace = os.replace
        def swap(*args, **kwargs):
            (self.root / "folder").rename(self.root / "detached")
            (self.root / "folder").symlink_to(outside, target_is_directory=True)
            return real_replace(*args, **kwargs)
        # Existing file chooses replace, not create-only publication.
        self.files.write("folder/body.md", b"old")
        with mock.patch("storage.files.os.replace", side_effect=swap):
            self.files.write("folder/body.md", b"new")
        self.assertEqual((outside / "body.md").read_bytes(), b"outside")
        self.assertEqual((self.root / "detached/body.md").read_bytes(), b"new")
        with self.assertRaises(UnsafePath): self.files.read("folder/body.md")

    def test_leaf_swap_during_stream_fails_without_following(self):
        outside = Path(self.tmp.name) / "outside.md"
        outside.write_bytes(b"outside")
        def chunks():
            yield b"partial"
            (self.root / "body.md").unlink()
            (self.root / "body.md").symlink_to(outside)
            yield b"rest"
        with self.assertRaises(UnsafePath): self.files.write("body.md", chunks())
        self.assertEqual(outside.read_bytes(), b"outside")
        self.assertFalse(list(self.root.glob(".oc-storage-tmp-*")))

    def test_fifo_lock_and_body_fail_without_blocking(self):
        os.mkfifo(self.root / "pipe")
        with self.assertRaises(UnsafePath): self.files.read("pipe")
        with self.assertRaises(UnsafePath): self.files.write("pipe", b"x")
        os.mkfifo(self.root / "pipe.lock")
        with DirectoryBoundary(self.root).open_dir() as fd:
            with self.assertRaises(UnsafePath):
                with lock_at(fd, "pipe.lock"): pass
        lock = self.root / ".oc-storage/write.lock"
        lock.unlink()
        lock.symlink_to(self.root / "body.md")
        with self.assertRaises((UnsafePath, OSError)):
            self.files.write("body.md", b"unsafe")
        lock.unlink()
        os.link(self.root / "body.md", lock)
        with self.assertRaises(UnsafePath): self.files.write("body.md", b"unsafe")
        self.assertEqual((self.root / "body.md").read_bytes(), b"old")

    def test_stream_large_bounded_and_limit_cleanup(self):
        import tracemalloc
        tracemalloc.start()
        try:
            chunk = b"x" * 65536
            self.files.write("large.bin", (chunk for _ in range(256)), max_bytes=16 * 1024 * 1024)
            row = self.files.read("large.bin", byte_budget=17)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertEqual(row["size"], 16 * 1024 * 1024)
        self.assertEqual(row["data"], b"x" * 17)
        self.assertLess(peak, 6 * 1024 * 1024)
        with self.files.stream("large.bin") as stream:
            self.assertEqual(stream.read(3), b"xxx")
        with self.assertRaises(FileTooLarge):
            self.files.write("body.md", (chunk for _ in range(3)), max_bytes=65537)
        self.assert_old_clean()

    def test_short_writes_complete_and_zero_progress_fails(self):
        real_write = os.write
        with mock.patch("storage.files.os.write", side_effect=lambda fd, data: real_write(fd, data[:2])):
            self.files.write("short.md", b"abcdef")
        self.assertEqual(self.files.read("short.md")["data"], b"abcdef")
        with mock.patch("storage.files.os.write", return_value=0), self.assertRaises(OSError):
            self.files.write("body.md", b"new")
        self.assert_old_clean()

    def test_disk_full_permission_and_file_fsync_failure(self):
        for operation, code in (("write", errno.ENOSPC), ("fchmod", errno.EPERM),
                                ("fsync", errno.EIO), ("replace", errno.EACCES)):
            with self.subTest(operation=operation):
                with mock.patch("storage.files.os." + operation, side_effect=OSError(code, "injected")):
                    with self.assertRaises(OSError) as caught:
                        self.files.write("body.md", b"new")
                self.assertFalse(getattr(caught.exception, "committed", False))
                self.assert_old_clean()

    def test_real_permission_denied(self):
        if os.geteuid() == 0:
            self.skipTest("requires unprivileged UID")
        self.root.chmod(0o500)
        try:
            with self.assertRaises(PermissionError): self.files.write("body.md", b"new")
        finally:
            self.root.chmod(0o700)
        self.assert_old_clean()

    def test_mode_and_file_parent_fsync_order(self):
        (self.root / "body.md").chmod(0o640)
        events = []
        real_sync, real_replace, real_chmod = os.fsync, os.replace, os.fchmod
        def sync(fd):
            events.append("dir-sync" if stat.S_ISDIR(os.fstat(fd).st_mode) else "file-sync")
            return real_sync(fd)
        def replace(*args, **kwargs):
            events.append("replace")
            return real_replace(*args, **kwargs)
        def chmod(*args):
            events.append("chmod")
            return real_chmod(*args)
        with (mock.patch("storage.files.os.fsync", side_effect=sync),
              mock.patch("storage.files.os.replace", side_effect=replace),
              mock.patch("storage.files.os.fchmod", side_effect=chmod)):
            self.files.write("body.md", b"new")
        self.assertEqual(events, ["chmod", "file-sync", "replace", "dir-sync"])
        self.assertEqual(stat.S_IMODE((self.root / "body.md").stat().st_mode), 0o640)

    def test_parent_fsync_failure_reports_committed(self):
        real_sync = os.fsync
        def fail_directory(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode): raise OSError(errno.EIO, "directory fsync")
            return real_sync(fd)
        with mock.patch("storage.files.os.fsync", side_effect=fail_directory):
            with self.assertRaises(FileDurabilityError) as caught:
                self.files.write("body.md", b"new")
        self.assertTrue(caught.exception.committed)
        self.assertEqual(self.files.read("body.md")["data"], b"new")

    def test_process_crash_before_and_after_publication(self):
        context = multiprocessing.get_context("spawn")
        for phase, expected in (("before", b"old"), ("after", b"new-complete")):
            self.files.write("body.md", b"old")
            child = context.Process(target=crash_writer, args=(str(self.root), phase))
            child.start(); child.join(30)
            if child.is_alive(): child.kill(); child.join(); self.fail("crash worker hung")
            self.assertEqual(child.exitcode, 73)
            self.assertEqual(self.files.read("body.md")["data"], expected)
        self.assertTrue(list(self.root.glob(".oc-storage-tmp-*")))
        self.assertEqual([row["name"] for row in self.files.list()], ["body.md"])

    def test_move_no_clobber_mtime_and_delete_cas(self):
        row = self.files.stat("body.md")
        moved = self.files.move("body.md", "folder/moved.md", expected_etag=row["etag"])
        self.assertEqual(moved["mtime_ns"], row["mtime_ns"])
        self.assertEqual(moved["etag"], row["etag"])
        self.files.write("occupied.md", b"occupied")
        with self.assertRaises(FileExistsError): self.files.move("folder/moved.md", "occupied.md")
        with self.assertRaises(FileConflict): self.files.delete("folder/moved.md", expected_etag="stale")
        self.files.delete("folder/moved.md", expected_etag=row["etag"])
        self.assertFalse((self.root / "folder/moved.md").exists())
        self.assertEqual(self.files.read("occupied.md")["data"], b"occupied")

    def test_move_failure_preserves_recoverable_body(self):
        with mock.patch("storage.files.os.link", side_effect=OSError(errno.EXDEV, "cross device")):
            with self.assertRaises(OSError) as caught:
                self.files.move("body.md", "target.md")
        self.assertEqual(caught.exception.errno, errno.EXDEV)
        self.assertFalse((self.root / "target.md").exists())
        self.assert_old_clean()
        with mock.patch.object(DirectoryBoundary, "fsync_dir", side_effect=OSError(errno.EIO, "sync")):
            with self.assertRaises(FileDurabilityError):
                self.files.move("body.md", "target.md")
        self.assertEqual((self.root / "body.md").read_bytes(), b"old")
        self.assertEqual((self.root / "target.md").read_bytes(), b"old")

    def test_legacy_forwarders_share_implementation_and_reentrant_lock(self):
        import importlib.util
        import storage
        self.assertIsNone(importlib.util.find_spec("oc_app.platform.persistence.atomic_file"))
        self.assertFalse(hasattr(storage, "file_lock"))
        self.assertFalse(hasattr(storage, "write_text"))
        with self.files.locked(), FileStore(self.root).locked():
            self.files.write("legacy.txt", "中文\n".encode())
        self.assertEqual(self.files.read("legacy.txt")["data"], "中文\n".encode())

    def test_context_etag_and_notebook_native_mtime(self):
        from oc_app.platform.context_storage import ContextTree
        from oc_app.modules.notebook.adapters import MarkdownGitNotebook
        context = ContextTree(self.root, ref_prefix="context://fixture")
        written = context.write("body.md", "old")
        self.assertEqual(written["etag"], hashlib.sha256(b"old").hexdigest())
        notebook = MarkdownGitNotebook(str(self.root))
        before = notebook.read("body.md")
        notebook.edit("body.md", "old", "new", expected_mtime_ns=before["mtime_ns"])
        with self.assertRaises(FileConflict):
            notebook.edit("body.md", "new", "stale", expected_mtime_ns=before["mtime_ns"])
        link = self.root / "linked.md"
        link.symlink_to(self.root / "body.md")
        with self.assertRaises(UnsafePath): notebook.edit("linked.md", "new", "bad")
        with self.assertRaises(UnsafePath): context.write("linked.md", "bad")
        # Universal-newline shrinking must not make a truncated oversized read
        # look small enough to overwrite and silently discard its unread tail.
        oversized = b"unique\n" + b"\r\n" * 600_000
        self.files.write("oversized.md", oversized)
        with self.assertRaises(ValueError): notebook.edit("oversized.md", "unique", "changed")
        self.assertEqual((self.root / "oversized.md").read_bytes(), oversized)

    def test_windows_capability_fails_closed(self):
        with mock.patch("storage.adapters.filesystem.require_safe_filesystem",
                        side_effect=NotImplementedError("POSIX required")):
            with self.assertRaises(NotImplementedError): self.files.write("body.md", b"unsafe")
        self.assert_old_clean()

    def test_retired_mechanics_and_bounded_listing(self):
        import ast
        for relative in ("oc_app/platform/context_storage.py",
                         "oc_app/modules/notebook/adapters/markdown_git.py"):
            source = (REPO / relative).read_text()
            tree = ast.parse(source)
            calls = [ast.unparse(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)]
            for forbidden in ("os.replace", "os.fsync", "os.write", "tempfile.mkstemp", "fcntl.flock"):
                self.assertNotIn(forbidden, calls, relative)
        self.files.write("z.md", b"not opened")
        real_read = self.files.read
        def read(path, **kwargs):
            self.assertNotEqual(path, "z.md")
            return real_read(path, **kwargs)
        with mock.patch.object(self.files, "read", side_effect=read):
            self.assertEqual(len(self.files.list(limit=1, hash_content=True)), 1)

    def test_scope7_local_sources_require_explicit_recovery_purpose(self):
        from storage import StorageRuntime
        from storage.api import StorageCatalog
        from storage.model import StorageLocationError
        absent = Path(self.tmp.name) / "recovery-only"
        catalog = StorageCatalog(storage_root=absent)
        runtime = StorageRuntime.from_catalog(catalog, migrations=[])
        scopes = (("desk.files", {}), ("memory.global", {}),
                  ("project.memory", {"project": "demo"}),
                  ("memory.task-context", {"project": "demo"}),
                  ("project.notes", {"project": "demo"}),
                  ("project.resources", {"project": "demo"}),
                  ("goal.context", {"goal": "demo"}))
        for store_id, scope in scopes:
            with self.subTest(store_id=store_id):
                with self.assertRaises(StorageLocationError):
                    catalog.location(store_id, **scope)
                with self.assertRaises(StorageLocationError):
                    runtime.files(store_id, **scope)
                location = catalog.location(store_id, purpose="recovery", **scope)
                files = runtime.files(store_id, purpose="recovery", **scope)
                self.assertIsInstance(files, FileStore)
                self.assertEqual(files.root, location.path)
                self.assertFalse(location.custody.normal_read)
        self.assertFalse(absent.exists(), "recovery addressing must remain cold")

    def test_recovery_context_does_not_resolve_away_symlinks(self):
        from storage.api import StorageCatalog
        from storage import StorageRuntime
        from oc_app.platform.context_storage import ContextTree
        catalog = StorageCatalog(storage_root=Path(self.tmp.name))
        runtime = StorageRuntime.from_catalog(catalog, migrations=[])
        location = catalog.location("goal.context", goal="demo", purpose="recovery")
        location.path.parent.mkdir(parents=True)
        location.path.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(UnsafePath):
            files = runtime.files("goal.context", goal="demo", purpose="recovery")
            ContextTree(location.path, ref_prefix="context://fixture", files=files).write(
                "body.md", "unsafe", expected_etag=None)
        self.assert_old_clean()

if __name__ == "__main__":
    unittest.main(verbosity=2)