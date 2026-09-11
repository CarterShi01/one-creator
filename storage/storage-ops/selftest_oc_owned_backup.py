#!/usr/bin/env python3
"""Temporary Linux fixtures only: P1 recovery and adversarial failure cases."""

from __future__ import annotations

import copy
import errno
import json
import os
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from storage import owned_backup as owned
from storage import snapshot
from storage import sqlite_backup as sql

CLI = Path(__file__).with_name("backup_oc_owned.py")
ERRORS = (owned.OwnedBackupError, sql.SQLiteBackupError, snapshot.SnapshotError,
          OSError, ValueError, TypeError, KeyError, sqlite3.Error)


def fixture_db(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            PRAGMA foreign_keys=ON;
            CREATE TABLE project(id TEXT PRIMARY KEY, title TEXT NOT NULL, revision INTEGER);
            CREATE TABLE document(id TEXT PRIMARY KEY, project_id TEXT REFERENCES project(id),
                                  body_path TEXT NOT NULL);
            INSERT INTO project VALUES ('p1', 'local recovery fixture', 7);
            INSERT INTO document VALUES ('d1', 'p1', 'desk/notes/body.md');
            PRAGMA user_version=17;
        """)
    os.chmod(path, 0o640)


def resource(rid, kind, path):
    return {"id": rid, "kind": kind, "path": path, "datasets": [rid],
            "format_version": "fixture/1", "sensitivity": "restricted", "exclusions": []}


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="oc-owned-p1-", dir="/tmp")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.live = self.base / "live"
        self.live.mkdir(mode=0o700)
        fixture_db(self.live / "state/oc.db")
        (self.live / "desk/notes").mkdir(parents=True)
        (self.live / "desk/empty").mkdir()
        (self.live / "desk/.oc-storage/trash/item").mkdir(parents=True)
        (self.live / "desk/notes/body.md").write_text("# 临时正文\nrecovered body\n", encoding="utf-8")
        (self.live / "desk/.oc-storage/trash/item/metadata.json").write_text('{"id":"old"}')
        (self.live / "desk/.oc-storage/trash/item/body.md").write_text("trashed fixture")
        (self.live / "desk/.oc-storage/write.lock").write_bytes(b"")
        (self.live / "account").mkdir()
        (self.live / "account/credentials.json").write_text('{"fixture":"not-a-credential"}')
        (self.live / "empty-tree").mkdir(mode=0o750)
        os.chmod(self.live / "desk/notes", 0o750)
        os.chmod(self.live / "desk/notes/body.md", 0o440)
        self.sources = {"schema": owned.SOURCES_SCHEMA, "code_version": "fixture-only-2026-09-10",
                        "resources": [resource("db", "sqlite", "state/oc.db"),
                                      resource("desk", "tree", "desk"),
                                      resource("account", "tree", "account"),
                                      resource("empty", "tree", "empty-tree")],
                        "uncovered": [{"dataset": "account.session-secret",
                                       "reason": "secure injection/key escrow unverified"}]}
        self.sources["resources"][1]["exclusions"] = [
            {"path": ".oc-storage/write.lock", "reason": "process-local lock; recreate by owner"}]
        self.bundle = self.base / "export"

    def capture(self, **kwargs):
        return owned.create_owned_backup(self.live, self.sources, self.bundle,
                                         apply=True, source_stopped=True, **kwargs)

    def reject(self, call):
        with self.assertRaises(ERRORS):
            call()

    def assert_no_staging(self):
        self.assertEqual(list(self.base.glob(".oc-recovery-*")), [])

    def rewrite_outer(self, bundle=None):
        bundle = bundle or self.bundle
        path = bundle / "manifest.json"
        doc = json.loads(path.read_text())
        for material in doc["materials"]:
            r = material["resource"]
            mpath = bundle / "materials" / r["id"] / (
                "database.db.json" if r["kind"] == "sqlite" else "tree/snapshot.json")
            material["manifest_sha256"] = sql._hash(mpath)
        path.write_text(json.dumps(doc))

    def test_roundtrip_business_rows_body_references_modes_trash_empty(self):
        receipt = self.capture()
        self.assertTrue(receipt["ok"])
        restored = self.base / "restored"
        receipt = owned.restore_owned_backup(self.bundle, self.sources, restored, apply=True)
        with closing(sqlite3.connect((restored / "state/oc.db").as_uri() + "?mode=ro&immutable=1",
                                     uri=True)) as db:
            self.assertEqual(db.execute("SELECT title,revision FROM project").fetchone(),
                             ("local recovery fixture", 7))
            body_path = db.execute("SELECT body_path FROM document WHERE project_id='p1'").fetchone()[0]
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 17)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual((restored / body_path).read_text(), "# 临时正文\nrecovered body\n")
        self.assertTrue((restored / "desk/empty").is_dir())
        self.assertTrue((restored / "empty-tree").is_dir())
        self.assertEqual(list((restored / "empty-tree").iterdir()), [])
        self.assertTrue((restored / "desk/.oc-storage/trash/item/metadata.json").is_file())
        self.assertFalse((restored / "desk/.oc-storage/write.lock").exists())
        self.assertEqual(stat.S_IMODE((restored / "desk/notes").stat().st_mode), 0o750)
        self.assertEqual(stat.S_IMODE((restored / body_path).stat().st_mode), 0o440)
        self.assertEqual(stat.S_IMODE((restored / "state/oc.db").stat().st_mode), 0o640)
        self.assertEqual(stat.S_IMODE((restored / "empty-tree").stat().st_mode), 0o750)
        self.assertEqual(receipt["local_restore"], "passed")
        self.assertEqual(receipt["production_gate"], "blocked")
        self.assertEqual(receipt["remote_retrieval"], "not-run")
        self.assertFalse(receipt["complete_oc_recovery"])

    def test_explicit_apply_stop_and_no_default_target(self):
        for apply, stopped in ((False, False), (True, False), (False, True)):
            self.reject(lambda: owned.create_owned_backup(self.live, self.sources, self.bundle,
                                                         apply=apply, source_stopped=stopped))
        self.assertFalse(self.bundle.exists())
        self.assert_no_staging()

    def test_root_target_boundaries_and_existing_empty_target(self):
        for root, target in ((self.live, self.live / "export"), (self.live, self.live),
                             (self.live, self.base), (Path("/"), self.bundle)):
            self.reject(lambda: owned.create_owned_backup(root, self.sources, target,
                                                         apply=True, source_stopped=True))
        self.bundle.mkdir()
        self.reject(self.capture)
        self.assertEqual(list(self.bundle.iterdir()), [])

    def test_parent_child_duplicate_and_traversal_sources(self):
        for value in ("../outside", "/tmp", ".", "desk/../account", "desk\\notes", "C:drive"):
            source = copy.deepcopy(self.sources)
            source["resources"][1]["path"] = value
            self.reject(lambda: owned.validate_sources(source))
        for value in ("desk/notes", "desk", "state"):
            source = copy.deepcopy(self.sources)
            source["resources"].append(resource("extra", "tree", value))
            self.reject(lambda: owned.validate_sources(source))
        source = copy.deepcopy(self.sources)
        source["resources"][1]["datasets"] = ["db"]
        self.reject(lambda: owned.validate_sources(source))

    def test_no_live_root_or_provider_walk(self):
        forbidden = self.live / "providers"
        forbidden.mkdir()
        (forbidden / "never-read").write_text("fixture-provider-content")
        original = os.listdir
        def guarded(path):
            actual = Path(os.readlink(f"/proc/self/fd/{path}")) if isinstance(path, int) else Path(path)
            self.assertNotEqual(actual, self.live)
            self.assertFalse(actual == forbidden or forbidden in actual.parents)
            return original(path)
        with patch("os.listdir", side_effect=guarded):
            self.capture()

    def test_verify_mistaken_live_root_never_recurses(self):
        with patch.object(owned, "_inventory", side_effect=AssertionError("must not recurse")):
            self.reject(lambda: owned.verify_owned_backup(self.live, self.sources))
        (self.live / "manifest.json").write_text('{"schema":"not-a-recovery-bundle"}')
        with patch.object(owned, "_inventory", side_effect=AssertionError("must not recurse")):
            self.reject(lambda: owned.verify_owned_backup(self.live, self.sources))

    def test_multiple_databases_and_wal_consistency(self):
        fixture_db(self.live / "state/second.db")
        self.sources["resources"].append(resource("second", "sqlite", "state/second.db"))
        with closing(sqlite3.connect(self.live / "state/oc.db")) as writer:
            writer.execute("PRAGMA journal_mode=WAL")
            writer.execute("UPDATE project SET revision=8 WHERE id='p1'")
            writer.commit()
            self.capture()
        target = self.base / "restore"
        owned.restore_owned_backup(self.bundle, self.sources, target, apply=True)
        for name, expected in (("oc.db", 8), ("second.db", 7)):
            with closing(sql._readonly(target / "state" / name, sealed=True)) as db:
                self.assertEqual(db.execute("SELECT revision FROM project").fetchone()[0], expected)

    def test_exclusion_does_not_read_contents(self):
        source = self.sources["resources"][1]
        source["exclusions"].append({"path": "excluded", "reason": "separate owner recovery"})
        excluded = self.live / "desk/excluded"
        excluded.mkdir()
        (excluded / "outside-link").symlink_to(self.base)
        self.capture()
        self.assertFalse((self.bundle / "materials/desk/tree/payload/excluded").exists())

    def test_missing_specified_material_fails_before_publication(self):
        (self.live / "account/credentials.json").unlink()
        (self.live / "account").rmdir()
        self.reject(self.capture)
        self.assertFalse(self.bundle.exists())

    def test_symlink_source_ancestor_and_destination_ancestor(self):
        link = self.base / "linked-live"
        link.symlink_to(self.live, target_is_directory=True)
        self.reject(lambda: owned.create_owned_backup(link, self.sources, self.bundle,
                                                     apply=True, source_stopped=True))
        link2 = self.base / "dest-link"
        link2.symlink_to(self.base, target_is_directory=True)
        self.reject(lambda: owned.create_owned_backup(self.live, self.sources, link2 / "export",
                                                     apply=True, source_stopped=True))
        (self.live / "desk/escape").symlink_to(self.base)
        self.reject(self.capture)

    def test_hardlink_fifo_and_permissions_rejected(self):
        path = self.live / "desk/alias"
        os.link(self.live / "account/credentials.json", path)
        self.reject(self.capture)
        path.unlink()
        os.mkfifo(path)
        self.reject(self.capture)
        path.unlink()
        path.write_bytes(b"fixture")
        os.chmod(path, 0)
        self.reject(self.capture)
        os.chmod(path, 0o600)
        os.chmod(self.live / "desk", 0o000)
        self.reject(self.capture)
        os.chmod(self.live / "desk", 0o700)

    def test_streaming_large_file(self):
        large = self.live / "desk/large.bin"
        block = b"large-stream-fixture" * 65536
        with large.open("wb") as stream:
            for _ in range(16):
                stream.write(block)
        original = Path.read_bytes
        def no_read_bytes(path):
            self.assertNotEqual(path.name, "large.bin")
            return original(path)
        with patch.object(Path, "read_bytes", no_read_bytes):
            self.capture()
            owned.restore_owned_backup(self.bundle, self.sources, self.base / "restored", apply=True)
        self.assertEqual(sql._hash(large), sql._hash(self.base / "restored/desk/large.bin"))

    def test_readonly_directory_modes(self):
        directory = self.live / "desk/readonly"
        directory.mkdir()
        (directory / "body.md").write_text("read-only directory fixture")
        os.chmod(directory, 0o550)
        self.addCleanup(lambda: os.chmod(directory, 0o700))
        self.capture()
        self.addCleanup(lambda: os.chmod(self.bundle / "materials/desk/tree/payload/readonly", 0o700))
        target = self.base / "restored"
        owned.restore_owned_backup(self.bundle, self.sources, target, apply=True)
        self.assertEqual((target / "desk/readonly/body.md").read_text(), "read-only directory fixture")
        self.assertEqual(stat.S_IMODE((target / "desk/readonly").stat().st_mode), 0o550)
        self.addCleanup(lambda: os.chmod(target / "desk/readonly", 0o700))

    def test_trusted_receipt_anchor_detects_rehashed_manifest(self):
        receipt = self.capture()
        self.assertTrue(owned.verify_owned_backup(self.bundle, self.sources,
            expected_manifest_sha256=receipt["manifest_sha256"])["ok"])
        path = self.bundle / "manifest.json"
        doc = json.loads(path.read_text())
        doc["created_at"] = "2000-01-01T00:00:00+00:00"
        path.write_text(json.dumps(doc))
        self.reject(lambda: owned.verify_owned_backup(self.bundle, self.sources,
                    expected_manifest_sha256=receipt["manifest_sha256"]))
        self.reject(lambda: owned.restore_owned_backup(self.bundle, self.sources,
                    self.base / "never", apply=True, expected_manifest_sha256=receipt["manifest_sha256"]))
        self.assertFalse((self.base / "never").exists())

    def test_fsync_failure_before_and_after_publication(self):
        with patch.object(snapshot, "_fsync_dir", side_effect=OSError(errno.EIO, "fixture")):
            self.reject(self.capture)
        self.assertFalse(self.bundle.exists())
        self.assert_no_staging()
        original = owned._publish_directory
        def uncertain(staging, target):
            original(staging, target)
            raise OSError(errno.EIO, "post-rename durability acknowledgement failed")
        with patch.object(owned, "_publish_directory", side_effect=uncertain):
            self.reject(self.capture)
        # A valid but unacknowledged final artifact can remain after rename.
        # Retry does not overwrite it: operator can verify/quarantine it.
        self.assertTrue(owned.verify_owned_backup(self.bundle, self.sources)["ok"])
        self.reject(self.capture)
        self.assert_no_staging()

    def test_verify_is_read_only_and_private_permissions(self):
        self.capture()
        before = owned._inventory(self.bundle)
        original = sqlite3.connect
        def readonly(*args, **kwargs):
            self.assertIn("mode=ro", str(args[0]))
            self.assertIn("immutable=1", str(args[0]))
            return original(*args, **kwargs)
        with patch.object(sqlite3, "connect", side_effect=readonly):
            receipt = owned.verify_owned_backup(self.bundle, self.sources)
        self.assertEqual(before, owned._inventory(self.bundle))
        self.assertEqual(stat.S_IMODE(self.bundle.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((self.bundle / "manifest.json").stat().st_mode), 0o600)
        self.assertEqual(receipt["encryption"], "pending-external-encryption")
        self.assertNotIn("not-a-credential", json.dumps(receipt))
        os.chmod(self.bundle, 0o755)
        self.reject(lambda: owned.verify_owned_backup(self.bundle, self.sources))

    def test_missing_tampered_and_extra_material(self):
        self.capture()
        for relative, operation in (
            ("materials/db/database.db", "delete"),
            ("materials/account/tree/payload/credentials.json", "tamper"),
            ("materials/empty/tree/payload", "delete"),
            ("materials/desk/tree/snapshot.json", "delete"),
            ("unexpected", "extra"),
        ):
            target = self.base / "corrupt"
            shutil.copytree(self.bundle, target)
            path = target / relative
            if operation == "delete":
                path.rmdir() if path.is_dir() else path.unlink()
            else:
                path.write_text("altered fixture")
            self.reject(lambda: owned.verify_owned_backup(target, self.sources))
            self.reject(lambda: owned.restore_owned_backup(target, self.sources,
                                                          self.base / "never", apply=True))
            shutil.rmtree(target)
        self.assertFalse((self.base / "never").exists())

    def test_incomplete_manifest_even_if_self_consistent(self):
        self.capture()
        path = self.bundle / "manifest.json"
        doc = json.loads(path.read_text())
        doc["materials"].pop()
        path.write_text(json.dumps(doc))
        self.reject(lambda: owned.verify_owned_backup(self.bundle, self.sources))

    def test_unsafe_snapshot_manifest_and_payload_ancestor(self):
        self.capture()
        path = self.bundle / "materials/desk/tree/snapshot.json"
        original = path.read_text()
        for bad in ("../escape", "/absolute", "notes/../../escape", "C:drive"):
            doc = json.loads(original)
            next(e for e in doc["entries"] if e["kind"] == "file")["path"] = bad
            doc["payload_digest"] = snapshot._payload_digest(doc["entries"])
            path.write_text(json.dumps(doc))
            self.rewrite_outer()
            self.reject(lambda: owned.verify_owned_backup(self.bundle, self.sources))
        path.write_text(original)
        self.rewrite_outer()
        notes = self.bundle / "materials/desk/tree/payload/notes"
        shutil.rmtree(notes)
        notes.symlink_to(self.live / "desk/notes")
        self.reject(lambda: owned.verify_owned_backup(self.bundle, self.sources))

    def test_manifest_symlink_duplicate_json_and_version(self):
        self.capture()
        path = self.bundle / "manifest.json"
        original = path.read_text()
        path.unlink()
        reference = self.base / "outside.json"
        reference.write_text(original)
        path.symlink_to(reference)
        self.reject(lambda: owned.verify_owned_backup(self.bundle, self.sources))
        path.unlink()
        for payload in ('{"schema":1,"schema":2}', '[]', '{"schema":"future"}'):
            path.write_text(payload)
            self.reject(lambda: owned.verify_owned_backup(self.bundle, self.sources))

    def test_restore_rejects_existing_roots_and_overlap(self):
        self.capture()
        for target in (self.base / "empty", self.base / "nonempty"):
            target.mkdir()
            if target.name == "nonempty":
                fixture_db(target / "state/oc.db")
            self.reject(lambda: owned.restore_owned_backup(self.bundle, self.sources, target, apply=True))
        self.reject(lambda: owned.restore_owned_backup(self.bundle, self.sources,
                                                      self.bundle / "restore", apply=True))
        self.reject(lambda: owned.restore_owned_backup(self.bundle, self.sources,
                                                      self.base, apply=True))

    def test_export_race_never_replaces_empty_directory(self):
        original = owned._publish_directory
        def racer(staging, target):
            target.mkdir()
            return original(staging, target)
        with patch.object(owned, "_publish_directory", side_effect=racer):
            self.reject(self.capture)
        self.assertTrue(self.bundle.is_dir())
        self.assertEqual(list(self.bundle.iterdir()), [])
        self.assert_no_staging()

    def test_restore_race_preserves_competitor(self):
        self.capture()
        target = self.base / "restore"
        original = owned._publish_directory
        def racer(staging, destination):
            destination.mkdir()
            (destination / "racer").write_text("keep")
            return original(staging, destination)
        with patch.object(owned, "_publish_directory", side_effect=racer):
            self.reject(lambda: owned.restore_owned_backup(self.bundle, self.sources, target, apply=True))
        self.assertEqual((target / "racer").read_text(), "keep")
        self.assert_no_staging()

    def test_enospc_and_restore_fault_leave_no_final_partial_root(self):
        with patch.object(snapshot, "_copy_entry", side_effect=OSError(errno.ENOSPC, "fixture")):
            self.reject(self.capture)
        self.assertFalse(self.bundle.exists())
        self.assert_no_staging()
        self.capture()
        with patch.object(snapshot, "restore_snapshot", side_effect=OSError(errno.EIO, "fixture")):
            self.reject(lambda: owned.restore_owned_backup(self.bundle, self.sources,
                                                          self.base / "restore", apply=True))
        self.assertFalse((self.base / "restore").exists())
        self.assert_no_staging()
        self.assertTrue(owned.restore_owned_backup(self.bundle, self.sources,
                                                  self.base / "restore", apply=True)["ok"])

    def test_stopped_source_mutation_fails(self):
        original = snapshot.create_snapshot
        def mutate(*args, **kwargs):
            result = original(*args, **kwargs)
            (self.live / "desk/late-write").write_text("writer was not stopped")
            return result
        with patch.object(snapshot, "create_snapshot", side_effect=mutate):
            self.reject(self.capture)
        self.assertFalse(self.bundle.exists())
        self.assert_no_staging()

    def test_native_git_bytes_and_metadata_not_lfs_or_submodule_claim(self):
        native = self.live / "native"
        native.mkdir()
        subprocess.run(["git", "init", "--quiet", str(native)], check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        (native / "dirty.md").write_text("native uncommitted fixture")
        (native / "untracked.md").write_text("untracked fixture")
        # No commits, pushes, network or global Git configuration changes.
        subprocess.run(["git", "-C", str(native), "add", "dirty.md"], check=True)
        (native / "dirty.md").write_text("native dirty fixture")
        (native / "lfs-pointer").write_text(
            "version https://git-lfs.github.com/spec/v1\noid sha256:" + "a" * 64 + "\nsize 99\n")
        (native / ".gitmodules").write_text('[submodule "fixture"]\n path = absent-submodule\n')
        self.sources["resources"].append(resource("native", "tree", "native"))
        self.capture()
        target = self.base / "restore"
        owned.restore_owned_backup(self.bundle, self.sources, target, apply=True)
        for name in (".git/HEAD", ".git/index", ".git/config", "dirty.md", "untracked.md", "lfs-pointer"):
            self.assertEqual((native / name).read_bytes(), (target / "native" / name).read_bytes())
        doc = json.loads((self.bundle / "manifest.json").read_text())
        self.assertIn("unsupported-unverified", doc["coverage"]["git_closure"])
        doc["coverage"]["complete_oc_recovery"] = True
        (self.bundle / "manifest.json").write_text(json.dumps(doc))
        self.reject(lambda: owned.verify_owned_backup(self.bundle, self.sources))

    def test_cli_contract_roundtrip_and_redacted_errors(self):
        spec = self.base / "sources.json"
        spec.write_text(json.dumps(self.sources))
        def run(action, root, *extra):
            done = subprocess.run([sys.executable, "-B", str(CLI), action,
                                   "--root", str(root), "--sources", str(spec), *map(str, extra)],
                                  cwd=REPO, capture_output=True, text=True)
            return done, json.loads(done.stdout)
        bad, report = run("backup", self.live, "--target", self.bundle, "--apply")
        self.assertEqual(bad.returncode, 1)
        self.assertNotIn(str(self.live), bad.stdout)
        good, report = run("backup", self.live, "--target", self.bundle, "--apply", "--source-stopped")
        self.assertEqual(good.returncode, 0, good.stdout + good.stderr)
        self.assertEqual(report["schema"], owned.RECEIPT_SCHEMA)
        good, _ = run("verify", self.bundle)
        self.assertEqual(good.returncode, 0)
        bad, _ = run("verify", self.bundle, "--apply")
        self.assertEqual(bad.returncode, 1)
        good, report = run("restore", self.bundle, "--target", self.base / "restore", "--apply")
        self.assertEqual(good.returncode, 0, good.stdout + good.stderr)
        self.assertEqual(report["publication"], "denied-local-export-only")
        denied = subprocess.run([sys.executable, "-B", str(CLI), "backup", "--root", str(self.live),
                                 "--sources", str(spec), "--publish", "https://invalid.invalid"],
                                capture_output=True, text=True)
        self.assertNotEqual(denied.returncode, 0)


class SQLiteSafetyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="oc-sql-p1-", dir="/tmp")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.source = self.base / "source ?#%.db"
        fixture_db(self.source)
        self.backup = self.base / "backup.db"

    def reject(self, call):
        with self.assertRaises(ERRORS):
            call()

    def test_readonly_live_wal_and_uri_escaping(self):
        with closing(sqlite3.connect(self.source)) as writer:
            writer.execute("PRAGMA journal_mode=WAL")
            writer.execute("INSERT INTO project VALUES ('wal','committed in WAL',8)")
            writer.commit()
            original = sqlite3.connect
            observed = []
            def connect(*args, **kwargs):
                observed.append(str(args[0]))
                return original(*args, **kwargs)
            with patch.object(sqlite3, "connect", side_effect=connect):
                sql.create_backup(self.source, self.backup)
            self.assertTrue(any("mode=ro" in p and "immutable" not in p for p in observed))
            with closing(sql._readonly(self.backup, sealed=True)) as recovered:
                self.assertEqual(recovered.execute("SELECT title FROM project WHERE id='wal'").fetchone()[0],
                                 "committed in WAL")

    def test_symlinks_all_components_and_dangling_target(self):
        link = self.base / "link.db"
        link.symlink_to(self.source)
        self.reject(lambda: sql.create_backup(link, self.backup))
        link.unlink()
        link.symlink_to(self.base, target_is_directory=True)
        self.reject(lambda: sql.create_backup(link / self.source.name, self.backup))
        sql.create_backup(self.source, self.backup)
        target = self.base / "restore.db"
        target.symlink_to(self.base / "absent")
        self.reject(lambda: sql.restore_backup(self.backup, target))
        manifest = Path(str(self.backup) + ".json")
        outside = self.base / "outside.json"
        manifest.rename(outside)
        manifest.symlink_to(outside)
        self.reject(lambda: sql.verify_backup(self.backup))

    def test_source_never_created_and_read_only_file_supported(self):
        missing = self.base / "missing.db"
        self.reject(lambda: sql.create_backup(missing, self.backup))
        self.assertFalse(missing.exists())
        os.chmod(self.source, 0o440)
        sql.create_backup(self.source, self.backup)
        self.assertTrue(sql.verify_backup(self.backup)["ok"])

    def test_restore_existing_zero_db_and_sidecar_refused(self):
        sql.create_backup(self.source, self.backup)
        target = self.base / "restore.db"
        target.touch()
        self.reject(lambda: sql.restore_backup(self.backup, target))
        self.assertEqual(target.stat().st_size, 0)
        target.unlink()
        Path(str(target) + "-wal").touch()
        self.reject(lambda: sql.restore_backup(self.backup, target))
        self.assertFalse(target.exists())

    def test_restore_race_is_no_clobber(self):
        sql.create_backup(self.source, self.backup)
        target = self.base / "restore.db"
        original = os.link
        def racer(source, destination, **kwargs):
            if Path(destination).name == target.name:
                target.write_text("competitor")
            return original(source, destination, **kwargs)
        with patch.object(os, "link", side_effect=racer):
            self.reject(lambda: sql.restore_backup(self.backup, target))
        self.assertEqual(target.read_text(), "competitor")
        self.assertEqual(list(self.base.glob(".sqlite-restore-*")), [])

    def test_restore_sidecar_race_cleans_only_own_database(self):
        sql.create_backup(self.source, self.backup)
        target = self.base / "restore.db"
        sidecar = Path(str(target) + "-wal")
        original = os.link
        def racer(source, destination, **kwargs):
            if Path(destination).name == target.name:
                sidecar.write_text("competing sidecar")
            return original(source, destination, **kwargs)
        with patch.object(os, "link", side_effect=racer):
            self.reject(lambda: sql.restore_backup(self.backup, target))
        self.assertFalse(target.exists())
        self.assertEqual(sidecar.read_text(), "competing sidecar")

    def test_atomic_manifest_link_failure_has_no_partial_json(self):
        original = os.link
        def fail_manifest(source, destination, **kwargs):
            if Path(destination).name.endswith(".json"):
                raise OSError(errno.EIO, "injected manifest publication failure")
            return original(source, destination, **kwargs)
        with patch.object(os, "link", side_effect=fail_manifest):
            self.reject(lambda: sql.create_backup(self.source, self.backup))
        self.assertFalse(self.backup.exists())
        self.assertFalse(Path(str(self.backup) + ".json").exists())
        self.assertEqual(list(self.base.glob(".manifest-*")), [])

    def test_symlinked_live_wal_is_rejected(self):
        outside = self.base / "outside-wal"
        outside.write_bytes(b"must not read")
        Path(str(self.source) + "-wal").symlink_to(outside)
        self.reject(lambda: sql.create_backup(self.source, self.backup))
        self.assertFalse(self.backup.exists())

    def test_duplicate_manifest_keys_and_legacy_v1_compatibility(self):
        sql.create_backup(self.source, self.backup)
        path = Path(str(self.backup) + ".json")
        document = json.loads(path.read_text())
        for key in ("sqlite_schema_version", "sqlite_schema_sha256", "sqlite_engine_version"):
            document.pop(key)
        path.write_text(json.dumps(document))
        self.assertTrue(sql.verify_backup(self.backup)["ok"])
        path.write_text('{"schema":1,' + json.dumps(document)[1:])
        self.reject(lambda: sql.verify_backup(self.backup))

    def test_manifest_failure_atomic_cleanup_and_retry(self):
        with patch.object(sql, "_write_json", side_effect=OSError(errno.ENOSPC, "fixture")):
            self.reject(lambda: sql.create_backup(self.source, self.backup))
        self.assertFalse(self.backup.exists())
        self.assertFalse(Path(str(self.backup) + ".json").exists())
        self.assertEqual(list(self.base.glob(".sqlite-backup-*")), [])
        sql.create_backup(self.source, self.backup)
        self.assertTrue(sql.verify_backup(self.backup)["ok"])

    def test_restore_failure_leaves_no_target_and_connections_closed(self):
        sql.create_backup(self.source, self.backup)
        target = self.base / "restore.db"
        original = sql._metadata
        def fail_restored(path):
            if Path(path).name.startswith(".sqlite-restore-"):
                raise sql.SQLiteBackupError("injected restore failure")
            return original(path)
        before = len(os.listdir("/proc/self/fd"))
        with patch.object(sql, "_metadata", side_effect=fail_restored):
            self.reject(lambda: sql.restore_backup(self.backup, target))
        self.assertFalse(target.exists())
        self.assertEqual(list(self.base.glob(".sqlite-restore-*")), [])
        for _ in range(25):
            sql.verify_backup(self.backup)
        self.assertLessEqual(len(os.listdir("/proc/self/fd")), before + 1)

    def test_foreign_key_violation_and_incomplete_artifact_rejected(self):
        with closing(sqlite3.connect(self.source)) as db:
            db.execute("INSERT INTO document VALUES ('broken','absent','nowhere')")
            db.commit()
        self.reject(lambda: sql.create_backup(self.source, self.backup))
        self.assertFalse(self.backup.exists())
        shutil.copyfile(self.source, self.backup)
        self.reject(lambda: sql.verify_backup(self.backup))

    def test_schema_tamper_corrupt_json_and_sealed_sidecars(self):
        sql.create_backup(self.source, self.backup)
        manifest = Path(str(self.backup) + ".json")
        original = manifest.read_text()
        for value in ('[]', '{"schema":99}', original.replace('"sqlite_user_version": 17',
                                                               '"sqlite_user_version": 18')):
            manifest.write_text(value)
            self.reject(lambda: sql.verify_backup(self.backup))
        manifest.write_text(original)
        sidecar = Path(str(self.backup) + "-wal")
        sidecar.touch()
        self.reject(lambda: sql.verify_backup(self.backup))


if __name__ == "__main__":
    unittest.main(verbosity=2)