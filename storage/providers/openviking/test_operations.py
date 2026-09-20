"""Operator/required deployment contracts, isolated temporary roots and HTTP."""

from contextlib import redirect_stdout, redirect_stderr
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import yaml

from storage.files import FileStore
from .config import OpenVikingConfig
from .store import OpenVikingStore
from .errors import OpenVikingNotReady, OpenVikingUnknownOutcome
from .operations import (BASE_BRANCHES, SOURCE_IDS, OperationBlocked, configuration, inventory, main, status,
                         reconcile, transfer, validate_server_config)
from .test_openviking import FAKE_KEY, ROOT, FakeOV


class OperationsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.http = FakeOV()
        self.addCleanup(self.http.close)
        self.config = OpenVikingConfig(self.http.endpoint, FAKE_KEY, ROOT,
                                      self.root / "providers/openviking/coordination", timeout=2)
        self.env = {"OC_CONTENT_PROVIDER": "openviking", "OC_OPENVIKING_URL": self.http.endpoint,
                    "OC_OPENVIKING_API_KEY": FAKE_KEY, "OC_OPENVIKING_ROOT_URI": ROOT,
                    "OC_OPENVIKING_COORDINATION_DIR": str(self.config.coordination_dir)}

    def source(self, relative, data=b"body", *, lock_root=None):
        path = self.root / relative
        files = FileStore(self.root / lock_root if lock_root else path.parent)
        files.write(path.relative_to(files.root).as_posix(), data)

    def cli(self, *args, env=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main([*args, "--storage-root", str(self.root)], environ=self.env if env is None else env)
        return code, out.getvalue(), err.getvalue()

    def test_default_plan_is_cold_metadata_only(self):
        self.source("durable/git/desk/a.bin", b"\x00\xff")
        for source in ("durable/git/projects/demo/notes/a", "durable/git/projects/demo/resources/a",
                   "durable/git/goals/ship-release/a"):
            self.source(source, b"\x00\xff")
        before = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))
        with patch.object(FileStore, "read", side_effect=AssertionError("no body reads")), \
                patch.object(OpenVikingStore, "initialize", side_effect=AssertionError("no activation")):
            code, out, _ = self.cli(env={})
        plan = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(plan["source_counts"]["desk.files"], {"files": 1, "bytes": 2})
        for sid in ("project.notes", "project.resources", "goal.context"):
            self.assertEqual(plan["source_counts"][sid], {"files": 1, "bytes": 2})
        self.assertFalse(plan["remote_contacted"])
        self.assertEqual(self.http.requests, [])
        self.assertEqual(before, sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*")))

    def test_explicit_fresh_initializes_remote_without_local_sources(self):
        self.assertEqual(self.cli("status")[0], 0)
        self.assertFalse(Path(self.config.coordination_dir).exists())
        self.assertEqual(self.http.requests, [])
        code, out, _ = self.cli("migrate", "--mode", "fresh")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["content_provider"], "openviking")
        self.assertEqual(status(self.config)["binding"], "active")
        self.assertEqual(self.env["OC_CONTENT_PROVIDER"], "openviking")
        self.assertFalse((self.root / "durable").exists())
        for branch in BASE_BRANCHES:
            self.assertIn(ROOT + "/" + branch, self.http.nodes)

    def test_fresh_refuses_nonempty_before_network(self):
        self.source("durable/git/global/memory/preferences.md")
        self.assertEqual(self.cli("migrate", "--mode", "fresh")[0], 2)
        self.assertEqual(self.http.requests, [])
        self.assertFalse(Path(self.config.coordination_dir).exists())

    def test_copy_all_four_types_and_resume_verify_no_excluded_trees(self):
        fixtures = {
            "durable/git/desk/a.bin": ("content/desk/a.bin", b"\x00\xff\r\n"),
            "durable/git/global/memory/preferences.md": ("content/memory/global/preferences.md", b"global"),
            "durable/git/projects/demo/memory/memory.md": ("content/memory/projects/demo/memory.md", b"project"),
            "durable/git/projects/demo/tasks/t1/context/plan.md": ("content/memory/projects/demo/tasks/t1/context/plan.md", b"task"),
        }
        for source, (_, data) in fixtures.items():
            self.source(source, data)
        # Sentinel links must never be followed, enumerated or imported.
        for excluded in ("notebook", "durable/git/projects/demo/docs",
                         "durable/git/projects/demo/tasks/t1/not-context"):
            path = self.root / excluded
            path.parent.mkdir(parents=True, exist_ok=True)
            path.symlink_to("/unreadable-notebook-git-sentinel")
        result = transfer(self.root, self.config, mode="copy")
        self.assertEqual(result["verified"], 4)
        self.assertEqual(result["copied"], 4)
        for source, (target, data) in fixtures.items():
            self.assertEqual(self.http.nodes[ROOT + "/" + target], data)
            self.assertEqual((self.root / source).read_bytes(), data)
        writes = sum(r[1].endswith("batch-write") for r in self.http.requests)
        self.assertEqual(transfer(self.root, self.config, mode="copy")["same_hash"], 4)
        self.assertEqual(transfer(self.root, self.config, verify_only=True)["verified"], 4)
        self.assertEqual(sum(r[1].endswith("batch-write") for r in self.http.requests), writes)
        self.assertEqual(self.cli("verify")[0], 0)

    def test_seven_source_binary_empty_directories_resume_and_verify(self):
        fixtures = {
            "desk.files": ("durable/git/desk", "content/desk"),
            "memory.global": ("durable/git/global/memory", "content/memory/global"),
            "project.memory": ("durable/git/projects/demo/memory", "content/memory/projects/demo"),
            "memory.task-context": ("durable/git/projects/demo/tasks/t1/context", "content/memory/projects/demo/tasks/t1/context"),
            "project.notes": ("durable/git/projects/demo/notes", "content/projects/demo/notes"),
            "project.resources": ("durable/git/projects/demo/resources", "content/projects/demo/resources"),
            "goal.context": ("durable/git/goals/ship-release", "content/goals/ship-release/context"),
        }
        payload = bytes(range(256)) + b"\x00\xff\r\nraw\r\n"
        for source, _ in fixtures.values():
            self.source(source + "/nested/body.bin", payload, lock_root=source)
            self.source(source + "/zero.bin", b"", lock_root=source)
            (self.root / source / "empty/deep").mkdir(parents=True)
        for excluded in ("notebook", "durable/git/projects/demo/docs",
                         "durable/git/projects/demo/tasks/t1/not-context"):
            (self.root / excluded).symlink_to("/must-not-scan-native-tree")
        before = {p.relative_to(self.root).as_posix(): (p.lstat().st_mode, p.lstat().st_mtime_ns)
                  for p in (self.root / "durable").rglob("*")}
        plan = inventory(self.root)
        self.assertFalse(plan["blocked"])
        self.assertEqual(set(plan["source_counts"]), set(fixtures))
        self.assertEqual(len(plan["directories"]), len(set(plan["directories"])))
        for sid in fixtures:
            self.assertEqual(plan["source_counts"][sid], {"files": 2, "bytes": len(payload)})
        initialize, write = FileStore.initialize, FileStore.write

        def remote_only(method):
            def checked(files, *args, **kwargs):
                self.assertTrue(files.root.is_relative_to(Path(self.config.coordination_dir)))
                return method(files, *args, **kwargs)
            return checked

        with patch.object(FileStore, "initialize", remote_only(initialize)), \
                patch.object(FileStore, "write", remote_only(write)):
            result = transfer(self.root, self.config, mode="copy")
            self.assertEqual(result["copied"], 14)
            self.assertFalse(result["source_deleted"])
            writes = sum(r[1].endswith("batch-write") for r in self.http.requests)
            self.assertEqual(transfer(self.root, self.config, mode="copy")["same_hash"], 14)
            self.assertEqual(transfer(self.root, self.config, verify_only=True)["verified"], 14)
            self.assertEqual(sum(r[1].endswith("batch-write") for r in self.http.requests), writes)
        self.assertEqual(inventory(self.root), plan)
        after = {p.relative_to(self.root).as_posix(): (p.lstat().st_mode, p.lstat().st_mtime_ns)
                 for p in (self.root / "durable").rglob("*")}
        self.assertEqual(before, after)
        for source, target in fixtures.values():
            self.assertEqual((self.root / source / "nested/body.bin").read_bytes(), payload)
            self.assertEqual(self.http.nodes[ROOT + "/" + target + "/nested/body.bin"], payload)
            self.assertEqual(self.http.nodes[ROOT + "/" + target + "/zero.bin"], b"")
            self.assertIsNone(self.http.nodes[ROOT + "/" + target + "/empty/deep"])

    def test_new_empty_scope_roots_are_not_fresh_or_lost(self):
        scopes = {"durable/git/projects/demo/notes": "content/projects/demo/notes",
                  "durable/git/projects/demo/resources": "content/projects/demo/resources",
                  "durable/git/goals/ship-release": "content/goals/ship-release/context"}
        for source in scopes:
            (self.root / source).mkdir(parents=True)
        self.assertEqual(set(inventory(self.root)["directories"]), set(scopes.values()))
        with self.assertRaises(OperationBlocked):
            transfer(self.root, self.config, mode="fresh")
        self.assertEqual(self.http.requests, [])
        self.assertEqual(transfer(self.root, self.config, mode="copy")["verified"], 0)
        self.assertEqual(transfer(self.root, self.config, verify_only=True)["verified"], 0)
        for source, target in scopes.items():
            self.assertIsNone(self.http.nodes[ROOT + "/" + target])
            self.assertEqual(list((self.root / source).iterdir()), [])
        del self.http.nodes[ROOT + "/content/goals/ship-release/context"]
        with self.assertRaises(OperationBlocked):
            transfer(self.root, self.config, verify_only=True)

    def test_collision_never_overwrites_and_verify_detects_bad_hash(self):
        self.source("durable/git/desk/a", b"source")
        transfer(self.root, self.config, mode="copy")
        self.http.put(ROOT + "/content/desk/a", b"other")
        for args in ({"mode": "copy"}, {"verify_only": True}):
            with self.assertRaises(OperationBlocked):
                transfer(self.root, self.config, **args)
        self.assertEqual(self.http.nodes[ROOT + "/content/desk/a"], b"other")

    def test_unknown_stays_pending_and_cli_redacts(self):
        transfer(self.root, self.config, mode="fresh")
        self.source("durable/git/desk/a")
        self.http.fault = "corrupt"
        code, out, err = self.cli("migrate", "--mode", "copy")
        self.assertEqual(code, 2)
        self.assertNotIn(FAKE_KEY, out + err)
        self.assertIn("OpenVikingUnknownOutcome", err)
        self.assertTrue(status(self.config)["pending"])
        with self.assertRaises(OpenVikingUnknownOutcome):
            transfer(self.root, self.config, mode="copy")
        self.assertTrue(status(self.config)["pending"])

    def test_unsafe_symlink_hidden_trash_and_namespace_collision_block(self):
        self.source("durable/git/desk/a")
        (self.root / "durable/git/desk/link").symlink_to("/etc/passwd")
        (self.root / "durable/git/desk/.git").mkdir()
        (self.root / "durable/git/desk/.oc-storage/trash").mkdir()
        (self.root / "durable/git/desk/.oc-storage/trash/retained").mkdir()
        self.source("durable/git/projects/demo/memory/tasks/t1/context/a")
        plan = inventory(self.root)
        self.assertGreaterEqual(len(plan["blocked"]), 4)
        self.assertEqual(self.cli("migrate", "--mode", "copy")[0], 2)
        self.assertEqual(self.http.requests, [])

    def test_explicit_approval_preserves_legacy_metadata_without_import_or_delete(self):
        self.source("durable/git/desk/body", b"desk")
        desk = self.root / "durable/git/desk/.oc-storage"
        (desk / "trash/deleted").mkdir(parents=True)
        (desk / "trash/deleted/body").write_bytes(b"recovery-only")
        (desk / "context-import.json").write_text('{"state":"complete"}')
        context = self.root / "durable/git/projects/demo/tasks/t1/context"
        self.source(context.relative_to(self.root).as_posix() + "/body", b"task")
        (context / ".oc-context-lock-approved").touch()
        (context / ".oc-context-lock-nonempty").write_bytes(b"must-still-block")
        self.assertTrue(inventory(self.root)["blocked"])
        approved = inventory(self.root, preserve_recovery_only=True)
        self.assertEqual(len(approved["blocked"]), 1)
        self.assertTrue(approved["approved_recovery_only_preserved"])
        self.assertEqual(approved["blocked"][0]["path"],
                         "durable/git/projects/demo/tasks/t1/context/.oc-context-lock-nonempty")
        (context / ".oc-context-lock-nonempty").unlink()
        before = {p.relative_to(self.root).as_posix(): (p.lstat().st_mode, p.lstat().st_size)
                  for p in (self.root / "durable").rglob("*")}
        result = transfer(self.root, self.config, mode="copy", preserve_recovery_only=True)
        self.assertEqual(result["verified"], 2)
        self.assertGreaterEqual(len(result["skipped"]), 4)
        after = {p.relative_to(self.root).as_posix(): (p.lstat().st_mode, p.lstat().st_size)
                 for p in (self.root / "durable").rglob("*")}
        self.assertEqual(before, after)
        self.assertNotIn(ROOT + "/content/desk/.oc-storage", self.http.nodes)
        self.assertNotIn(ROOT + "/content/memory/projects/demo/tasks/t1/context/.oc-context-lock-approved",
                         self.http.nodes)

    def test_unsafe_ancestor_and_noncanonical_name(self):
        (self.root / "durable").symlink_to("/tmp")
        self.assertEqual(self.cli()[0], 2)
        (self.root / "durable").unlink()
        path = self.root / "durable/git/desk"
        path.mkdir(parents=True)
        (path / "bad%name").write_bytes(b"bad")
        self.assertTrue(inventory(self.root)["blocked"])

    def test_missing_bases_are_empty_but_missing_or_unsafe_root_is_not(self):
        self.assertEqual(inventory(self.root)["files"], [])
        self.assertEqual(set(inventory(self.root)["source_counts"]), set(SOURCE_IDS))
        with self.assertRaises(FileNotFoundError):
            inventory(self.root / "missing-root")
        root_link = self.root / "root-link"
        root_link.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            inventory(root_link)
        for base in ("durable/git/projects", "durable/git/goals"):
            path = self.root / base
            path.parent.mkdir(parents=True, exist_ok=True)
            for kind in ("symlink", "file"):
                with self.subTest(base=base, kind=kind):
                    if kind == "symlink":
                        path.symlink_to("/nonexistent-unsafe-scope-root")
                    else:
                        path.write_bytes(b"not a directory")
                    self.assertEqual(self.cli("migrate", "--mode", "fresh")[0], 2)
                    self.assertEqual(self.http.requests, [])
                    path.unlink()

    def test_missing_child_during_metadata_read_is_not_empty_success(self):
        self.source("durable/git/projects/demo/notes/vanishing")
        original = os.stat

        def vanished(path, *args, **kwargs):
            if path == "vanishing" and kwargs.get("dir_fd") is not None:
                raise FileNotFoundError("source changed")
            return original(path, *args, **kwargs)

        with patch("os.stat", side_effect=vanished):
            with self.assertRaises(OperationBlocked):
                inventory(self.root)
        self.assertEqual(self.http.requests, [])

    def test_new_sources_keep_hidden_relations_links_special_and_size_gates(self):
        sources = {"project.notes": "durable/git/projects/demo/notes",
                   "project.resources": "durable/git/projects/demo/resources",
                   "goal.context": "durable/git/goals/ship-release"}
        for source in sources.values():
            self.source(source + "/body")
            path = self.root / source
            (path / ".relations").write_bytes(b"owner-review-required")
            (path / ".oc-storage/trash").mkdir()
            (path / ".oc-storage/trash/retained").write_bytes(b"keep")
            (path / "link").symlink_to("/must-not-follow")
            os.link(path / "body", path / "hardlink")
            os.mkfifo(path / "special")
            with (path / "large").open("wb") as stream:
                stream.truncate(8 * 1024 * 1024 + 1)
        plan = inventory(self.root)
        for sid in sources:
            reasons = {row["reason"] for row in plan["blocked"] if row["store_id"] == sid}
            self.assertEqual(reasons, {"hidden-git-or-internal-not-migrated",
                                      "internal-or-trash-state-requires-owner-review",
                                      "symlink-or-special-file", "hardlink-or-over-8MiB"})
        with self.assertRaises(OperationBlocked):
            transfer(self.root, self.config, mode="copy")
        self.assertEqual(self.http.requests, [])

    def test_new_source_roots_nofollow_and_scoped_case_rules_unchanged(self):
        for source in ("durable/git/projects/demo/notes", "durable/git/projects/demo/resources",
                       "durable/git/goals/ship-release"):
            path = self.root / source
            path.parent.mkdir(parents=True, exist_ok=True)
            path.symlink_to("/must-not-follow")
            self.assertEqual(self.cli("plan")[0], 2)
            path.unlink()
        self.source("durable/git/projects/demo/tasks/Task-A/context/Case.BIN", b"case")
        self.source("durable/git/projects/demo/notes/Case.MD", b"case")
        self.source("durable/git/goals/ship-release/Case.MD", b"case")
        self.assertFalse(inventory(self.root)["blocked"])
        for base in ("durable/git/projects", "durable/git/goals"):
            (self.root / base / "UpperCase").mkdir()
        reasons = {row["reason"] for row in inventory(self.root)["blocked"]}
        self.assertEqual(reasons, {"invalid-project-name", "invalid-goal-name"})
        self.assertEqual(self.http.requests, [])

    def test_new_sources_require_existing_read_locks_and_never_overwrite(self):
        for source in ("durable/git/projects/demo/notes", "durable/git/projects/demo/resources",
                       "durable/git/goals/ship-release"):
            path = self.root / source
            path.mkdir(parents=True)
            (path / "body").write_bytes(b"source")
        self.assertFalse(inventory(self.root)["blocked"])
        self.assertEqual(self.cli("migrate", "--mode", "copy")[0], 2)
        self.assertEqual(self.http.requests, [])
        for row in inventory(self.root)["files"]:
            self.assertFalse((self.root / row["lock_root"] / ".oc-storage").exists())
            FileStore(self.root / row["lock_root"]).initialize()
        self.assertEqual(transfer(self.root, self.config, mode="copy")["copied"], 3)
        for row in inventory(self.root)["files"]:
            target = ROOT + "/" + row["target"]
            self.http.put(target, b"collision")
            for args in ({"mode": "copy"}, {"verify_only": True}):
                with self.assertRaises(OperationBlocked):
                    transfer(self.root, self.config, **args)
            self.assertEqual(self.http.nodes[target], b"collision")
            self.assertEqual((self.root / row["source"]).read_bytes(), b"source")
            self.http.put(target, b"source")

    def test_hash_plan_missing_source_lock_does_not_initialize(self):
        directory = self.root / "durable/git/desk"
        directory.mkdir(parents=True)
        (directory / "a").write_bytes(b"body")
        self.assertEqual(self.cli("plan")[0], 0)
        self.assertEqual(self.cli("plan", "--hashes")[0], 2)
        self.assertEqual(self.cli("migrate", "--mode", "copy")[0], 2)
        self.assertFalse((directory / ".oc-storage").exists())
        self.assertEqual(self.http.requests, [])

    def test_new_sources_share_inventory_bound_and_source_freeze_checks(self):
        self.source("durable/git/projects/demo/resources/body", b"original")
        self.source("durable/git/goals/ship-release/body", b"original")
        with patch("storage.providers.openviking.operations.MAX_ENTRIES", 1):
            with self.assertRaises(OperationBlocked):
                transfer(self.root, self.config, mode="copy")
        self.assertEqual(self.http.requests, [])
        original = OpenVikingStore.write

        def drift(store, path, data, **kwargs):
            result = original(store, path, data, **kwargs)
            if path == "content/goals/ship-release/context/body":
                (self.root / "durable/git/goals/ship-release/body").write_bytes(b"changed-source")
            return result

        with patch.object(OpenVikingStore, "write", drift):
            with self.assertRaises(OperationBlocked):
                transfer(self.root, self.config, mode="copy")
        self.assertEqual(self.http.nodes[ROOT + "/content/goals/ship-release/context/body"], b"original")
        with self.assertRaises(OperationBlocked):
            transfer(self.root, self.config, mode="copy")

    def test_oversize_hardlink_and_empty_remote_verification(self):
        self.source("durable/git/desk/a")
        path = self.root / "durable/git/desk/a"
        os.link(path, path.with_name("hardlink"))
        with path.with_name("large").open("wb") as stream:
            stream.truncate(8 * 1024 * 1024 + 1)
        self.assertEqual(len(inventory(self.root)["blocked"]), 3)
        with self.assertRaises(OperationBlocked):
            transfer(self.root, self.config, mode="copy")
        self.assertEqual(self.http.requests, [])

    def test_verify_empty_requires_base_branches(self):
        OpenVikingStore(self.config).initialize()
        self.assertEqual(self.cli("verify")[0], 2)
        transfer(self.root, self.config, mode="fresh")
        self.assertEqual(self.cli("verify")[0], 0)

    def test_modes_are_exclusive_config_explicit_and_no_secrets(self):
        for flags in (("--mode", "fresh", "--mode", "copy"), ()):
            with self.assertRaises(SystemExit):
                self.cli("migrate", *flags)
        self.assertEqual(self.cli("status", env={})[0], 2)
        env = dict(self.env, OC_OPENVIKING_URL="http://openviking:1933")
        with self.assertRaises(ValueError):
            configuration(self.root, env)
        env = dict(self.env, OC_OPENVIKING_COORDINATION_DIR=str(self.root / "other"))
        with self.assertRaises(OperationBlocked):
            configuration(self.root, env)

    def test_cli_does_not_override_local_or_incomplete_environment(self):
        for provider in ("local", "", "unknown"):
            env = dict(self.env, OC_CONTENT_PROVIDER=provider)
            with self.subTest(provider=provider):
                for command in (("status", "--online"), ("migrate", "--mode", "fresh"),
                                ("verify",), ("reconcile",)):
                    self.assertEqual(self.cli(*command, env=env)[0], 2)
                self.assertEqual(env["OC_CONTENT_PROVIDER"], provider)
        for name in ("URL", "API_KEY", "ROOT_URI", "COORDINATION_DIR"):
            env = dict(self.env)
            del env["OC_OPENVIKING_" + name]
            self.assertEqual(self.cli("migrate", "--mode", "fresh", env=env)[0], 2)
        self.assertEqual(self.http.requests, [])
        self.assertFalse(Path(self.config.coordination_dir).exists())

    def test_default_provider_is_openviking_without_mutating_environment(self):
        env = dict(self.env)
        del env["OC_CONTENT_PROVIDER"]
        self.assertEqual(configuration(self.root, env).endpoint, self.http.endpoint)
        self.assertNotIn("OC_CONTENT_PROVIDER", env)
        self.assertEqual(self.http.requests, [])

    def test_copy_never_initializes_or_writes_legacy_sources(self):
        self.source("durable/git/desk/a", b"preserved")
        before = {p.relative_to(self.root).as_posix(): (p.stat().st_mode, p.stat().st_mtime_ns)
                  for p in (self.root / "durable").rglob("*")}
        initialize, write = FileStore.initialize, FileStore.write

        def remote_initialize(files, *args, **kwargs):
            self.assertTrue(files.root.is_relative_to(Path(self.config.coordination_dir)))
            return initialize(files, *args, **kwargs)

        def remote_write(files, *args, **kwargs):
            self.assertTrue(files.root.is_relative_to(Path(self.config.coordination_dir)))
            return write(files, *args, **kwargs)

        with patch.object(FileStore, "initialize", remote_initialize), patch.object(FileStore, "write", remote_write):
            self.assertEqual(transfer(self.root, self.config, mode="copy")["verified"], 1)
        after = {p.relative_to(self.root).as_posix(): (p.stat().st_mode, p.stat().st_mtime_ns)
                 for p in (self.root / "durable").rglob("*")}
        self.assertEqual(before, after)

    def test_explicit_write_interval_throttles_only_new_remote_writes(self):
        self.source("durable/git/desk/a", b"a")
        self.source("durable/git/desk/b", b"b")
        with patch("storage.providers.openviking.operations.time.sleep") as sleep:
            result = transfer(self.root, self.config, mode="copy", write_interval_seconds=0.25)
            self.assertEqual(result["copied"], 2)
            self.assertEqual(sleep.call_count, 2)
            sleep.assert_called_with(0.25)
        with patch("storage.providers.openviking.operations.time.sleep") as sleep:
            result = transfer(self.root, self.config, mode="copy", write_interval_seconds=0.25)
            self.assertEqual(result["same_hash"], 2)
            sleep.assert_not_called()

    def test_public_ready_unwrapped_and_no_auth_no_redirect(self):
        original = self.http.handle
        seen = []
        def handler(request):
            if request.path == "/ready":
                seen.append(request.headers.get("X-API-Key"))
                self.http.response(request, raw=b'{"status":"ready","secret":"must-not-print"}')
            else:
                original(request)
        self.http.handle = handler
        code, out, _ = self.cli("status", "--online")
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["health"]["ready"])
        self.assertFalse(json.loads(out)["authenticated_root_ready"])
        self.assertEqual(seen, [None])
        self.assertNotIn("must-not-print", out)

    def pending_write(self, *, fault="500", before=None):
        store = OpenVikingStore(self.config)
        store.initialize()
        if before is not None:
            store.write("target", before)
        self.http.fault = fault
        with self.assertRaises(OpenVikingUnknownOutcome):
            store.write("target", b"desired-private-body")
        return store

    def evidence(self, preview, **changes):
        proof = {key: preview[key] for key in ("pending_id", "identity_sha256", "receipt_sha256", "expected_outcome")}
        proof.update(writers_stopped=True, old_request_terminated=True, provider_restarted=True)
        proof.update(changes)
        path = self.root / "evidence.json"
        path.write_text(json.dumps(proof))
        path.chmod(0o600)
        return path

    def acknowledge(self, preview, evidence):
        return self.cli("reconcile", "--acknowledge", "--pending-id", preview["pending_id"],
                        "--evidence", str(evidence))

    def test_reconcile_500_commit_read_only_then_explicit_evidence_no_replay(self):
        store = self.pending_write(before=b"original-private-body")
        original_pending = store._coord.read("pending.json")["data"]
        mutations = sum(r[0] != "GET" for r in self.http.requests)
        code, out, err = self.cli("reconcile")
        self.assertEqual(code, 0, err)
        preview = json.loads(out)
        self.assertTrue(preview["aftercheck"]["matches"])
        self.assertFalse(preview["acknowledged"])
        self.assertEqual(preview["before"], [{"kind": "file", "size": len(b"original-private-body"),
                         "sha256": hashlib.sha256(b"original-private-body").hexdigest()}])
        self.assertEqual(store._coord.read("pending.json")["data"], original_pending)
        with self.assertRaises(OpenVikingUnknownOutcome):
            store.write("no-auto", b"blocked")
        code, acknowledged, err = self.acknowledge(preview, self.evidence(preview, private_note="evidence-never-print"))
        self.assertEqual(code, 0, err)
        self.assertTrue(json.loads(acknowledged)["acknowledged"])
        self.assertFalse(status(self.config)["pending"])
        self.assertEqual(sum(r[0] != "GET" for r in self.http.requests), mutations)
        for secret in (FAKE_KEY, "desired-private-body", "original-private-body", "evidence-never-print"):
            self.assertNotIn(secret, out + acknowledged + err)
        store.write("next", b"explicit-new-operation")

    def test_reconcile_corrupt_and_known_before_do_not_accept_arbitrary_contents(self):
        store = self.pending_write(fault="corrupt", before=b"before")
        preview = reconcile(self.config)
        self.assertFalse(preview["aftercheck"]["matches"])
        path = self.evidence(preview)
        for current in (b"wrong", b"before", b"unrelated"):
            self.http.put(ROOT + "/target", current)
            self.assertEqual(self.acknowledge(preview, path)[0], 2)
            self.assertTrue(status(self.config)["pending"])
        path = self.evidence(preview, expected_outcome=preview["aftercheck"]["current"])
        self.assertEqual(self.acknowledge(preview, path)[0], 2)
        with self.assertRaises(OpenVikingUnknownOutcome):
            store.delete("target")

    def test_reconcile_evidence_wrong_id_identity_expected_receipt_or_attestation_refused_before_http(self):
        self.pending_write()
        preview = reconcile(self.config)
        changes = ({"pending_id": "0" * 32}, {"identity_sha256": "0" * 64},
                   {"receipt_sha256": "0" * 64}, {"expected_outcome": [{"kind": "absent"}]},
                   {"writers_stopped": False}, {"old_request_terminated": False},
                   {"provider_restarted": False}, {"old_request_terminated": "true"})
        for change in changes:
            with self.subTest(change=change):
                path = self.evidence(preview, **change)
                count = len(self.http.requests)
                self.assertEqual(self.acknowledge(preview, path)[0], 2)
                self.assertEqual(len(self.http.requests), count)
                self.assertTrue(status(self.config)["pending"])
        path = self.evidence(preview)
        count = len(self.http.requests)
        self.assertEqual(self.cli("reconcile", "--acknowledge", "--pending-id", "wrong-id", "--evidence", str(path))[0], 2)
        self.assertEqual(len(self.http.requests), count)

    def test_reconcile_changed_key_root_endpoint_or_pending_identity_no_http(self):
        store = self.pending_write()
        count = len(self.http.requests)
        _fake_api_key = "other-account-fake-api-key"
        for config in (replace(self.config, api_key=_fake_api_key), replace(self.config, root_uri=ROOT + "-other"),
                       replace(self.config, endpoint="http://127.0.0.1:1")):
            with self.assertRaises(OperationBlocked):
                reconcile(config)
        pending = store._record("pending.json")
        pending["identity"]["credential_sha256"] = "0" * 64
        store._save("pending.json", pending)
        self.assertEqual(self.cli("reconcile")[0], 2)
        self.assertEqual(len(self.http.requests), count)

    def test_reconcile_missing_unsafe_or_public_evidence_is_never_printed(self):
        self.pending_write()
        preview = reconcile(self.config)
        path = self.evidence(preview)
        count = len(self.http.requests)
        path.chmod(0o644)
        self.assertEqual(self.acknowledge(preview, path)[0], 2)
        path.chmod(0o600)
        link = self.root / "link.json"
        link.symlink_to(path)
        self.assertEqual(self.acknowledge(preview, link)[0], 2)
        link.unlink()
        os.link(path, link)
        self.assertEqual(self.acknowledge(preview, path)[0], 2)
        link.unlink()
        for data in (b"private-invalid-json-secret", b"[1]", b"x" * 32769, b"{}"):
            path.write_bytes(data)
            code, out, err = self.acknowledge(preview, path)
            self.assertEqual(code, 2)
            self.assertNotIn("private-invalid-json-secret", out + err)
        path.unlink()
        self.assertEqual(self.acknowledge(preview, path)[0], 2)
        self.assertEqual(len(self.http.requests), count)
        self.assertTrue(status(self.config)["pending"])

    def test_reconcile_initialize_unknown_without_binding_requires_subsequent_activation(self):
        store = OpenVikingStore(self.config)
        self.http.fault = "500"
        with self.assertRaises(OpenVikingUnknownOutcome):
            store.initialize()
        preview = reconcile(self.config)
        self.assertEqual(preview["operation"], "initialize")
        mutations = sum(r[0] != "GET" for r in self.http.requests)
        self.assertEqual(self.acknowledge(preview, self.evidence(preview))[0], 0)
        with self.assertRaises(OpenVikingNotReady):
            store.require_ready()
        self.assertFalse((Path(self.config.coordination_dir) / "binding.json").exists())
        store.initialize()
        store.require_ready()
        self.assertEqual(sum(r[0] != "GET" for r in self.http.requests), mutations)

    def test_reconcile_move_directory_manifest_delete_and_mkdir(self):
        store = OpenVikingStore(self.config)
        store.initialize()
        store.write("source/nested/file", b"binary\x00\xff")
        store.write("source/.oc-meta/receipt", b"owner-receipt-body")
        for operation in ("move", "delete", "mkdir"):
            with self.subTest(operation=operation):
                self.http.fault = "500"
                with self.assertRaises(OpenVikingUnknownOutcome):
                    if operation == "move":
                        store.move("source", "target")
                    elif operation == "delete":
                        store.delete("target", recursive=True)
                    else:
                        store.scope("scoped").mkdir("directory")
                preview = reconcile(self.config)
                self.assertEqual(preview["operation"], operation)
                if operation == "move":
                    self.assertEqual(preview["expected_outcome"][1]["nodes"], 5)
                    self.assertEqual(preview["expected_outcome"][1]["size"], len(b"binary\x00\xffowner-receipt-body"))
                    path = self.evidence(preview)
                    self.http.put(ROOT + "/target/extra", b"unexpected")
                    self.assertEqual(self.acknowledge(preview, path)[0], 2)
                    del self.http.nodes[ROOT + "/target/extra"]
                    self.http.put(ROOT + "/source", None)
                    self.assertEqual(self.acknowledge(preview, path)[0], 2)
                    del self.http.nodes[ROOT + "/source"]
                count = sum(r[0] != "GET" for r in self.http.requests)
                self.assertEqual(self.acknowledge(preview, self.evidence(preview))[0], 0)
                self.assertEqual(sum(r[0] != "GET" for r in self.http.requests), count)

    def test_reconcile_scoped_write_paths_are_root_relative(self):
        store = OpenVikingStore(self.config)
        store.initialize()
        scoped = store.scope("content/desk").scope("alice")
        scoped.mkdir("folder")
        self.http.fault = "500"
        with self.assertRaises(OpenVikingUnknownOutcome):
            scoped.write("folder/file", b"scoped")
        preview = reconcile(self.config)
        self.assertEqual(preview["paths"], ["content/desk/alice/folder/file"])
        self.assertTrue(preview["aftercheck"]["matches"])
        self.assertEqual(self.acknowledge(preview, self.evidence(preview))[0], 0)

    def test_reconcile_readback_io_failure_and_missing_root_remain_blocked(self):
        self.pending_write()
        preview = reconcile(self.config)
        path = self.evidence(preview)
        original = self.http.handle
        def handler(request):
            if request.path.startswith("/api/v1/content/download"):
                self.http.response(request, status=500, raw=b"upstream-private-body")
            else:
                original(request)
        self.http.handle = handler
        current = reconcile(self.config)
        self.assertEqual(current["aftercheck"], {"matches": False, "error": "readback-failed"})
        code, out, err = self.acknowledge(preview, path)
        self.assertEqual(code, 2)
        self.assertNotIn("upstream-private-body", out + err)
        self.http.handle = original
        del self.http.nodes[ROOT]
        self.assertEqual(self.acknowledge(preview, path)[0], 2)
        self.assertTrue(status(self.config)["pending"])

    def test_reconcile_delete_download_404_is_not_absence(self):
        store = OpenVikingStore(self.config)
        store.initialize()
        store.write("target", b"before")
        self.http.fault = "500"
        with self.assertRaises(OpenVikingUnknownOutcome):
            store.delete("target")
        preview = reconcile(self.config)
        self.http.put(ROOT + "/target", b"reappeared")
        original = self.http.handle
        def handler(request):
            if request.path.startswith("/api/v1/content/download"):
                self.http.response(request, status=404)
            else:
                original(request)
        self.http.handle = handler
        self.assertEqual(self.acknowledge(preview, self.evidence(preview))[0], 2)
        self.assertTrue(status(self.config)["pending"])

    def test_reconcile_exclusive_lock_covers_readback_and_pending_deletion(self):
        store = self.pending_write()
        preview = reconcile(self.config)
        path = self.evidence(preview)
        started, entered, checked = threading.Event(), threading.Event(), threading.Event()
        original = OpenVikingStore._aftercheck
        def other():
            started.set()
            with OpenVikingStore(self.config)._coord.locked():
                entered.set()
                self.assertFalse(status(self.config)["pending"])
        with ThreadPoolExecutor(max_workers=1) as pool:
            futures = []
            def check(instance, pending):
                futures.append(pool.submit(other))
                self.assertTrue(started.wait(2))
                self.assertFalse(entered.is_set())
                result = original(instance, pending)
                checked.set()
                return result
            original_delete = FileStore.delete
            def delete(instance, name, *args, **kwargs):
                if instance.root == store._coord.root and name == "pending.json":
                    self.assertTrue(checked.is_set())
                    self.assertFalse(entered.is_set())
                return original_delete(instance, name, *args, **kwargs)
            with patch.object(OpenVikingStore, "_aftercheck", new=check), patch.object(FileStore, "delete", new=delete):
                reconcile(self.config, acknowledge=True, pending_id=preview["pending_id"], evidence=path)
            futures[0].result(timeout=2)
        self.assertTrue(entered.is_set())

    def test_reconcile_no_implicit_initialize_legacy_receipt_and_flags(self):
        with patch.object(FileStore, "initialize", side_effect=AssertionError("no initialization")):
            self.assertEqual(self.cli("reconcile")[0], 2)
        self.assertFalse(Path(self.config.coordination_dir).exists())
        for flags in (("--acknowledge",), ("--pending-id", "id"), ("--evidence", "/private/file"),
                      ("--acknowledge", "--pending-id", "id")):
            with self.assertRaises(SystemExit):
                self.cli("reconcile", *flags)
        store = OpenVikingStore(self.config)
        store.initialize()
        self.assertFalse(reconcile(self.config)["pending"])
        store._save("pending.json", {"state": "unknown"})
        count = len(self.http.requests)
        self.assertEqual(self.cli("reconcile")[0], 2)
        self.assertEqual(len(self.http.requests), count)
        self.assertTrue(status(self.config)["pending"])

    def test_reconcile_tampered_receipt_is_rejected_without_remote_readback(self):
        store = self.pending_write()
        pending = store._record("pending.json")
        pending["after"][0]["sha256"] = "0" * 64
        store._save("pending.json", pending)
        count = len(self.http.requests)
        self.assertEqual(self.cli("reconcile")[0], 2)
        self.assertEqual(len(self.http.requests), count)
        self.assertTrue(status(self.config)["pending"])

    def test_online_root_authentication_separate_from_local_binding_and_public_ready(self):
        store = OpenVikingStore(self.config)
        store.initialize()
        original = self.http.handle
        def handler(request):
            if request.path == "/ready":
                self.http.response(request, raw=b'{"status":"ready"}')
            elif request.headers.get("X-API-Key") != FAKE_KEY:
                self.http.response(request, status=401, raw=b"credential-private-failure")
            else:
                original(request)
        self.http.handle = handler
        count = len(self.http.requests)
        store.require_ready()
        self.assertNotIn("authenticated_root_ready", status(self.config))
        self.assertEqual(len(self.http.requests), count)
        self.assertTrue(status(self.config, online=True)["authenticated_root_ready"])
        _fake_api_key = "different-account-fake-key"
        state = status(replace(self.config, api_key=_fake_api_key), online=True)
        self.assertTrue(state["health"]["ready"])
        self.assertFalse(state["authenticated_root_ready"])
        self.assertEqual(state["binding"], "not-ready")
        self.assertTrue(state["writes_blocked"])

    def test_server_template_requires_rendering_and_private_file(self):
        template = json.loads(Path(__file__).with_name("config.example.json").read_text())
        path = self.root / "server.json"
        path.write_text(json.dumps(template))
        path.chmod(0o600)
        home = self.root / "providers/openviking/home"
        home.mkdir(parents=True, mode=0o700)
        env = {"OC_OPENVIKING_CONFIG_FILE": str(path), "OC_STORAGE_ROOT": str(self.root),
               "OC_OPENVIKING_UID": str(os.getuid()), "OC_OPENVIKING_GID": str(os.getgid())}
        with self.assertRaises(OperationBlocked):
            validate_server_config(env)
        raw = json.dumps(template)
        import re
        raw = re.sub(r"REPLACE_[A-Z_0-9]+", "isolated-test-value", raw)
        rendered = json.loads(raw)
        rendered["embedding"]["dense"]["api_base"] = "http://127.0.0.1:9999/v1"
        rendered["vlm"]["api_base"] = "http://127.0.0.1:9999/v1"
        path.write_text(json.dumps(rendered))
        self.assertTrue(validate_server_config(env)["valid"])
        path.chmod(0o644)
        with self.assertRaises(OperationBlocked):
            validate_server_config(env)


class DeclarationTests(unittest.TestCase):
    def test_required_independent_project_and_ungated_probe(self):
        from ops.deploy.oc import build_plan
        repo = Path(__file__).resolve().parents[3]
        default = build_plan("core", [])
        complete = build_plan("core", ["all"])
        for plan in (default, complete):
            self.assertEqual([p.id for p in plan.projects].count("openviking"), 1)
            self.assertIn("${OC_OPENVIKING_CONFIG_FILE}", plan.required_files)
            self.assertIn("${OC_STORAGE_ROOT}/providers/openviking/home", plan.required_paths)
            self.assertTrue({"OC_OPENVIKING_URL", "OC_OPENVIKING_API_KEY", "OC_OPENVIKING_ROOT_URI",
                             "OC_OPENVIKING_CONFIG_FILE", "OC_OPENVIKING_UID", "OC_OPENVIKING_GID",
                             "OC_DESK_OWNER"}.issubset(plan.required_env))
        core = yaml.safe_load((repo / "ops/environments/core.yaml").read_text())
        self.assertNotIn("openviking", core["deployment"]["optional_features"])
        self.assertFalse(any("openviking" in str(u) for u in core["units"]))
        probe = next(p for p in core["deployment"]["functional_probes"] if p["id"] == "openviking-ready")
        self.assertNotIn("feature", probe)
        catalog = yaml.safe_load((repo / "ops/startup-catalog.yaml").read_text())
        entry = next(i for i in catalog["items"] if i["id"] == "openviking-runtime")
        self.assertEqual(entry["disposition"], "managed-required")
        runtime = yaml.safe_load(Path(__file__).with_name("runtime.yaml").read_text())
        self.assertEqual(runtime["status"], "required")
        compose = yaml.safe_load(Path(__file__).with_name("compose.yaml").read_text())
        service = compose["services"]["openviking"]
        self.assertIn("@sha256:b982", service["image"])
        self.assertEqual(service["command"], ["--without-bot"])
        self.assertIn("127.0.0.1", service["ports"][0])
        self.assertTrue(all(v["bind"]["create_host_path"] is False for v in service["volumes"]))

    def test_app_and_automation_share_explicit_remote_configuration(self):
        repo = Path(__file__).resolve().parents[3]
        configurations = []
        for path, service in (("oc_app/runtime/compose.yaml", "oc-app"),
                              ("automation/runtime/compose.yaml", "oc-work-automation")):
            compose = yaml.safe_load((repo / path).read_text())
            env = dict(item.split("=", 1) for item in compose["services"][service]["environment"])
            self.assertEqual(env["OC_CONTENT_PROVIDER"], "openviking")
            for key in ("OC_OPENVIKING_URL", "OC_OPENVIKING_API_KEY", "OC_OPENVIKING_ROOT_URI", "OC_DESK_OWNER"):
                self.assertTrue(env[key].startswith("${" + key + ":?"))
            configurations.append({key: value for key, value in env.items()
                                   if key.startswith("OC_OPENVIKING_") or key == "OC_DESK_OWNER"})
        self.assertEqual(*configurations)

    def test_legacy_stores_are_recovery_only_remote_bodies_not_git_backup(self):
        from storage.api import StorageCatalog
        from .operations import SOURCE_IDS
        repo = Path(__file__).resolve().parents[3]
        layout = yaml.safe_load((repo / "storage/core/layout.yaml").read_text())
        self.assertEqual(len(layout["stores"]), 34)
        catalog = StorageCatalog(storage_root=Path("/nonexistent-oc-declaration-test"))
        expected = {"desk.files": "durable/git/desk", "memory.global": "durable/git/global/memory",
                    "project.memory": "durable/git/projects/{project}/memory",
                    "memory.task-context": "durable/git/projects/{project}/tasks",
                    "project.notes": "durable/git/projects/{project}/notes",
                    "project.resources": "durable/git/projects/{project}/resources",
                    "goal.context": "durable/git/goals/{goal}"}
        self.assertEqual(set(SOURCE_IDS), set(expected))
        self.assertEqual(BASE_BRANCHES, ("content/desk", "content/memory/global", "content/memory/projects",
                                        "content/projects", "content/goals"))
        for row in layout["stores"]:
            if row["id"] in SOURCE_IDS:
                self.assertEqual(row["custody"]["role"], "recovery")
                self.assertEqual(row["custody"]["durability"], "recoverable")
                self.assertIs(row["custody"]["normal_read"], False)
                self.assertEqual(catalog.spec(row["id"]).path, expected[row["id"]])
        raw = (repo / "storage/core/oc-owned-resources.json").read_text()
        resources = json.loads(raw)
        remote_datasets = {"files.desk", "files.global-memory", "files.project-memory", "files.task-context",
                           "files.project-notes-resources", "files.goal-context"}
        declared = {row["dataset_id"]: row for row in resources["datasets"]}
        self.assertTrue(remote_datasets.issubset(declared))
        for row in resources["datasets"]:
            if row["dataset_id"] in remote_datasets:
                self.assertEqual(row["authority_kind"], "authority")
                self.assertEqual(row["media"], "provider-native")
                self.assertEqual(row["backup_recipe"], "provider-native")
                self.assertFalse(row["store_ids"])
                self.assertTrue(all(ref.startswith("external:openviking-") for ref in row["resource_ids"]))
                if row["dataset_id"] not in {"files.project-notes-resources", "files.goal-context"}:
                    self.assertTrue(all(path.endswith("/adapters/openviking.py") for path in row["writers"]))
            if set(row["store_ids"]) & set(SOURCE_IDS):
                self.assertIn(row["authority_kind"], ("legacy-content", "recovery"))
                self.assertEqual(row["writers"], [])
        self.assertEqual(set(declared["legacy.local-content"]["store_ids"]), set(SOURCE_IDS))
        self.assertEqual(declared["files.project-notes-resources"]["default_logical_resources"],
                         ["OC_OPENVIKING_ROOT_URI/content/projects/{project}/notes",
                          "OC_OPENVIKING_ROOT_URI/content/projects/{project}/resources"])
        self.assertEqual(declared["files.goal-context"]["default_logical_resources"],
                         ["OC_OPENVIKING_ROOT_URI/content/goals/{goal}/context"])
        recipe = resources["backup_recipes"]["provider-native"]
        self.assertEqual(recipe["status"], "partial")
        self.assertIn("storage/providers/openviking/recovery.json", recipe["source_refs"])
        self.assertIn("supplementary packs/raw", recipe["gap"])
        self.assertIn("not production clearance", recipe["gap"])
        for deleted in ("storage/desk.py", "storage/context_cutover.py", "migrate_context_storage.py",
                        "adapters/markdown_repository.py", "adapters/task_context.py", "adapters/desk.py"):
            self.assertNotIn(deleted, raw)

    def test_capability_content_refs_are_remote_not_legacy_local_authority(self):
        repo = Path(__file__).resolve().parents[3]
        for owner in ("project", "goal"):
            raw = (repo / "oc_app/capabilities" / owner / "domain.yaml").read_text()
            declaration = yaml.safe_load(raw)
            for sid in SOURCE_IDS:
                self.assertNotIn("storage://" + sid, raw)
            paths = declaration["truth"]["paths"]
            expected = (["provider://openviking/content/projects/{project}/notes",
                         "provider://openviking/content/projects/{project}/resources"] if owner == "project" else
                        ["provider://openviking/content/goals/{goal}/context"])
            self.assertTrue(set(expected).issubset(paths))
            mutation = next(row for row in declaration["mutations"] if row["name"] == owner + "_context_write")
            self.assertTrue(set(expected).issubset(mutation["writes"]))


if __name__ == "__main__":
    unittest.main()
