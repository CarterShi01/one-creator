#!/usr/bin/env python3
"""P4 offline cutover and cross-entry policy contracts; Linux temporary data only."""

from __future__ import annotations

import tempfile
from pathlib import Path
import unittest
import os
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
import threading
from unittest import mock

from storage.api import StorageCatalog
from storage import context_cutover as cutover
from storage.activation import StorageActivationError
from storage.desk import DeskQuotaExceeded, DeskConflict, DeskAuditError
from storage.files import FileStore, FileDurabilityError
from storage.file_recovery import plan as recovery_plan
from oc_app.modules.project.context_storage import ProjectContextStorage, GENRES
from oc_app.modules.workspace.adapters import DeskFactory
from oc_app.modules.workspace.application import WorkspaceApplication
from oc_app.modules.workspace.api import WorkspaceActor


class CutoverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="oc-p4-", dir="/tmp")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.catalog = StorageCatalog(storage_root=self.root / "storage")
        self.source = self.root / "old"
        self.source.mkdir(mode=0o700)
        self.sources = {"legacy-desk": {"root": str(self.source), "prefix": ""}}
        self.events = []

    def seed(self, name="a.md", data=b"old"):
        FileStore(self.source).write(name, data)

    def plan(self, **kwargs):
        return cutover.plan(catalog=self.catalog, owner="founder", sources=self.sources, **kwargs)

    def apply(self, p):
        return cutover.apply(p, catalog=self.catalog, approved_plan_digest=p["digest"], writers_frozen=True)

    def activate(self, p):
        return cutover.activate(p, catalog=self.catalog, approved_plan_digest=p["digest"], writers_frozen=True)

    def services(self, **policy):
        factory = DeskFactory(self.catalog, audit=self.events.append, free_reserve_bytes=0, **policy)
        project = ProjectContextStorage(self.catalog, desks=factory,
                                        authorize=lambda slug, write: "member")
        workspace = WorkspaceApplication(factory, actor=lambda: WorkspaceActor("founder", (), True))
        return project, workspace

    def fresh(self):
        return cutover.initialize_fresh(self.catalog, owner="founder")

    def test_missing_activation_fails_closed_not_empty_or_legacy(self):
        project, workspace = self.services()
        self.seed()
        for action in (lambda: project.list("demo"), lambda: project.read("demo", "design/a.md", byte_budget=100),
                       lambda: project.write("demo", "design/a.md", "bad", expected_etag=None), workspace.list_desk):
            with self.assertRaises(StorageActivationError):
                action()
        self.assertFalse(cutover._target(self.catalog).exists())

    def test_plan_import_verify_activate_idempotent_and_preserves_source(self):
        self.seed()
        before = cutover.inventory(self.source)
        p = self.plan()
        self.assertEqual(p["counts"]["old-only"], 1)
        self.assertFalse(cutover._target(self.catalog).exists())
        with self.assertRaises((ValueError, FileNotFoundError)):
            self.activate(p)
        self.apply(p)
        self.apply(p)
        with self.assertRaises(ValueError):
            self.activate(p)
        cutover.verify(p, catalog=self.catalog)
        self.activate(p)
        self.activate(p)
        self.assertEqual(before, cutover.inventory(self.source))
        self.assertEqual(self.services()[1].read_desk("a.md")["data"], b"old")

    def test_four_classes_no_mtime_winner_nonempty_optin(self):
        self.seed("old.md")
        self.seed("equal.md")
        self.seed("conflict.md")
        target = FileStore(cutover._target(self.catalog))
        target.write("equal.md", b"old")
        target.write("conflict.md", b"different")
        target.write("new.md", b"new")
        p = self.plan(allow_nonempty=True)
        self.assertEqual(p["counts"], {"old-only": 1, "new-only": 1, "equal": 1, "conflict": 1})
        with self.assertRaisesRegex(ValueError, "conflicts"):
            self.apply(p)
        target.write("conflict.md", b"old")
        with self.assertRaisesRegex(ValueError, "nonempty"):
            self.apply(self.plan())
        p = self.plan(allow_nonempty=True)
        self.apply(p)
        cutover.verify(p, catalog=self.catalog)
        self.activate(p)
        self.assertEqual(target.read("new.md")["data"], b"new")

    def test_source_target_and_verified_drift_rejected(self):
        self.seed()
        p = self.plan()
        FileStore(self.source).write("a.md", b"drift")
        with self.assertRaisesRegex(ValueError, "source drift"):
            self.apply(p)
        p = self.plan()
        target = FileStore(cutover._target(self.catalog))
        target.write("intruder.md", b"unexpected")
        with self.assertRaisesRegex(ValueError, "target drift"):
            self.apply(p)
        p = self.plan(allow_nonempty=True)
        self.apply(p)
        cutover.verify(p, catalog=self.catalog)
        target.write("a.md", b"later")
        with self.assertRaises(ValueError):
            self.activate(p)

    def test_review_digest_permissions_symlinks_and_source_overlap(self):
        self.seed()
        p = self.plan()
        with self.assertRaises(ValueError):
            cutover.apply(p, catalog=self.catalog, approved_plan_digest="forged", writers_frozen=True)
        (self.source / "a.md").chmod(0o644)
        with self.assertRaisesRegex(ValueError, "private"):
            self.apply(self.plan())
        (self.source / "a.md").chmod(0o600)
        (self.source / "link").symlink_to(self.root)
        with self.assertRaises(ValueError):
            self.plan()
        sources = {"legacy-desk": {"root": str(cutover._target(self.catalog)), "prefix": ""}}
        with self.assertRaisesRegex(ValueError, "overlap"):
            cutover.plan(catalog=self.catalog, owner="founder", sources=sources)

    def test_project_legacy_migration_and_no_fallback_after_switch(self):
        docs = self.root / "docs"
        FileStore(docs).write("design/a.md", b"legacy")
        sources = {"project:demo": {"root": str(docs), "prefix": "projects/demo/documents"}}
        p = cutover.plan(catalog=self.catalog, owner="founder", sources=sources)
        self.apply(p)
        cutover.verify(p, catalog=self.catalog)
        self.activate(p)
        project, workspace = self.services()
        row = project.read("demo", "design/a.md", byte_budget=100)
        trash = project.trash("demo", "design/a.md", expected_etag=row["etag"])
        with self.assertRaises(FileNotFoundError):
            project.read("demo", "design/a.md", byte_budget=100)
        self.assertEqual(project.list("demo", "design")["entries"], [])
        self.assertTrue((docs / "design/a.md").exists())
        workspace.restore_desk(trash["trash_id"])
        self.assertEqual(project.read("demo", "design/a.md", byte_budget=100)["content"], "legacy")

    def test_cross_entry_quota_cas_trash_restore_and_real_actor_audit(self):
        self.fresh()
        project, workspace = self.services(quota_bytes=12, max_file_bytes=12)
        row = project.write("demo", "design/a.md", "12345678", expected_etag=None)
        path = "projects/demo/documents/design/a.md"
        self.assertEqual(workspace.read_desk(path)["etag"], "sha256:" + row["etag"])
        with self.assertRaises(DeskQuotaExceeded):
            workspace.write_desk("overflow.md", b"12345")
        workspace.write_desk(path, b"updated", "sha256:" + row["etag"])
        with self.assertRaisesRegex(RuntimeError, "etag mismatch"):
            project.write("demo", "design/a.md", "stale", expected_etag=row["etag"])
        current = project.read("demo", "design/a.md", byte_budget=100)
        removed = project.trash("demo", "design/a.md", expected_etag=current["etag"])
        with self.assertRaises(DeskQuotaExceeded):
            project.write("demo", "design/new.md", "123456", expected_etag=None)
        workspace.restore_desk(removed["trash_id"])
        removed = workspace.trash_desk(path, workspace.stat_desk(path)["etag"])
        with self.assertRaises(PermissionError):
            project.restore("other", "design", removed["trash_id"])
        project.restore("demo", "design", removed["trash_id"])
        self.assertTrue(any(e["op"] == "write" and e["principal"] == "member" for e in self.events))
        self.assertTrue(any(e["op"] == "restore" and e["principal"] == "founder" for e in self.events))

    def test_free_space_and_audit_failure_preserve_committed_semantics(self):
        self.fresh()
        project, _ = self.services()
        with mock.patch("storage.desk.os.statvfs", return_value=type("Disk", (), {"f_bavail": 0, "f_frsize": 1})()):
            with self.assertRaises(DeskQuotaExceeded):
                project.write("demo", "design/a.md", "denied", expected_etag=None)
        factory = DeskFactory(self.catalog, audit=lambda e: (_ for _ in ()).throw(OSError("audit down")))
        desk = factory.for_principal("member")
        with self.assertRaises(DeskAuditError) as error:
            desk.write("committed.md", b"yes")
        self.assertTrue(error.exception.committed)
        self.assertEqual(desk.read("committed.md")["data"], b"yes")

    def test_all_genres_notes_resources_append_native_etag(self):
        self.fresh()
        project, workspace = self.services()
        for genre in (*GENRES, "notes", "resources", "memory"):
            row = project.write("demo", genre + "/a.md", "one", expected_etag=None)
            project.append("demo", genre + "/a.md", "two", title="Heading", expected_etag=row["etag"])
            self.assertIn("## Heading", project.read("demo", genre + "/a.md", byte_budget=100)["content"])
        central = cutover._target(self.catalog) / "projects/demo/documents/design/a.md"
        prior = project.read("demo", "design/a.md", byte_budget=100)
        central.write_text("native editor")
        with self.assertRaisesRegex(RuntimeError, "etag mismatch"):
            project.write("demo", "design/a.md", "stale", expected_etag=prior["etag"])
        self.assertEqual(central.read_text(), "native editor")

    def test_trusted_authorization_not_request_founder_and_workspace_unchanged(self):
        self.fresh()
        project, workspace = self.services()
        project.write("demo", "design/member.md", "allowed", expected_etag=None)
        with self.assertRaises(PermissionError):
            ProjectContextStorage(self.catalog).list("demo")
        unauthorized = ProjectContextStorage(self.catalog, authorize=lambda s, w: (_ for _ in ()).throw(PermissionError("denied")))
        with self.assertRaises(PermissionError):
            unauthorized.write("demo", "design/no.md", "no", expected_etag=None)
        workspace.actor = lambda: WorkspaceActor("founder", (), False)
        with self.assertRaisesRegex(PermissionError, "founder-only"):
            workspace.list_desk()
        with self.assertRaises(ValueError):
            project.write("../escape", "design/no.md", "no", expected_etag=None)

    def test_recovery_is_readonly_meta_only_trash_staging_temp(self):
        self.fresh()
        _, workspace = self.services()
        desk = workspace._desk()
        desk.write("a.md", b"a")
        trash = desk.trash("a.md", expected_etag=desk.stat("a.md")["etag"])
        root = desk.root
        (root / ".oc-storage-tmp-interrupted").write_bytes(b"temp")
        (root / "staging").mkdir()
        (root / "staging/orphan").write_bytes(b"orphan")
        before = cutover.inventory(root, internal=True)
        report = recovery_plan(root)
        kinds = {row["kind"] for row in report["findings"]}
        self.assertTrue({"trash-restorable", "unpublished-temp", "staging-needs-owner-reference-check"} <= kinds)
        self.assertEqual(before, cutover.inventory(root, internal=True))
        payload = root / ".oc-storage/trash" / trash["trash_id"] / "payload"
        payload.rename(root / "a.md")
        self.assertIn("meta-only-original-present", {r["kind"] for r in recovery_plan(root)["findings"]})
        with self.assertRaisesRegex(ValueError, "trash|reserved"):
            cutover.plan(catalog=self.catalog, owner="founder", sources={}, fresh=True)

    def test_partial_import_resume_and_failed_durability_not_active(self):
        self.seed("a.md", b"a")
        self.seed("b.md", b"b")
        p = self.plan()
        real = FileStore.write
        def fail(files, path, *args, **kwargs):
            if path == "b.md":
                raise OSError("disk full")
            return real(files, path, *args, **kwargs)
        with mock.patch.object(FileStore, "write", fail), self.assertRaises(OSError):
            self.apply(p)
        with self.assertRaises(StorageActivationError):
            self.services()[1].list_desk()
        self.apply(p)
        cutover.verify(p, catalog=self.catalog)
        self.activate(p)

    def test_runtime_readonly_lock_requires_preprovisioned_identity(self):
        from storage.files import lock_at, FileLockUnavailable
        from storage.adapters.filesystem import DirectoryBoundary
        self.seed()
        with DirectoryBoundary(self.source).open_dir() as fd:
            with mock.patch("storage.files.os.fstatvfs", return_value=type("FS", (), {"f_flag": os.ST_RDONLY})()):
                with self.assertRaises(FileLockUnavailable):
                    with lock_at(fd, "write.lock", shared=True):
                        pass
                self.assertFalse((self.source / 'write.lock').exists())
        with FileStore(self.source).locked(shared=True):
            pass

    def test_cross_entry_concurrent_cas_one_winner(self):
        self.fresh()
        project, workspace = self.services()
        row = project.write("demo", "design/a.md", "initial", expected_etag=None)
        barrier = threading.Barrier(2)
        def writer(kind):
            barrier.wait(10)
            try:
                if kind == "project":
                    project.write("demo", "design/a.md", kind, expected_etag=row["etag"])
                else:
                    workspace.write_desk("projects/demo/documents/design/a.md", kind.encode(), "sha256:" + row["etag"])
                return "ok"
            except (RuntimeError, DeskConflict):
                return "conflict"
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(writer, ("project", "workspace"))), ["conflict", "ok"])

    def test_cli_four_stages_and_readonly_plan_source(self):
        self.seed()
        artifact = self.root / "control/plan.json"
        script = Path(__file__).with_name("migrate_context_storage.py")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("OC_", "HERMES_"))}
        env.update(PYTHONPATH=str(Path(__file__).resolve().parents[2]), HOME=str(self.root / "home"))
        base = [sys.executable, "-B", str(script)]
        shared = ["--storage-root", str(self.catalog.instance_root), "--plan", str(artifact)]
        before = cutover.inventory(self.source)
        def run(*args):
            return subprocess.run([*base, *args, *shared], env=env, capture_output=True, text=True)
        first = run("plan", "--owner", "founder", "--legacy-desk", str(self.source))
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertFalse(cutover._target(self.catalog).exists())
        self.assertEqual(before, cutover.inventory(self.source))
        self.assertEqual(artifact.stat().st_mode & 0o777, 0o600)
        approval = json.loads(first.stdout)["plan_digest"]
        self.assertNotIn(str(self.source), first.stdout)
        self.assertNotEqual(run("import").returncode, 0)
        flags = ["--approved-plan-digest", approval, "--writers-frozen"]
        for stage, extra in (("import", flags), ("verify", []), ("activate", flags)):
            result = run(stage, *extra)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotEqual(run("plan", "--owner", "founder", "--fresh").returncode, 0)

    def test_native_project_git_is_only_resolved_not_mirrored(self):
        from oc_app.modules.project.domain import default_document_policy, ProjectDocumentPolicy
        self.fresh()
        project, _ = self.services()
        policy = default_document_policy().model_dump()
        policy["design"]["location"] = "project-git"
        project._policy = lambda slug: ProjectDocumentPolicy.model_validate(policy)
        project._workspace = lambda slug: {"verification": "confirmed", "workspace": "/native/demo"}
        target = project.resolve("demo", "design", "a.md")
        self.assertEqual(target["relative_path"], "docs/design/a.md")
        self.assertTrue(target["available"])
        with self.assertRaisesRegex(ValueError, "native workspace path"):
            project.write("demo", "design/a.md", "no mirror", expected_etag=None)
        self.assertFalse((cutover._target(self.catalog) / "projects/demo").exists())

    def test_real_application_member_permissions_and_persistent_audit(self):
        from oc_app.bootstrap.services import ApplicationServices
        from oc_app.bootstrap.storage import storage_runtime
        self.fresh()
        runtime = storage_runtime(catalog=self.catalog)
        runtime.initialize()
        app = ApplicationServices(storage_catalog=self.catalog, sql_runtime=runtime,
                                  principal="member", founder=False)
        app.project_repository.project = lambda slug: type("Project", (), {
            "status": "active", "document_policy": __import__(
                "oc_app.modules.project.domain", fromlist=["default_document_policy"]
            ).default_document_policy()})()
        app.project_api.write_context("project://demo", ref="design/中文 name.md", body="member body")
        rows = app.audit_api.list_receipts()["records"]
        self.assertTrue(rows)
        self.assertTrue(all(row["actor"] == "member" for row in rows))
        self.assertNotIn("member body", json.dumps(rows))
        with self.assertRaisesRegex(PermissionError, "founder-only"):
            app.workspace_api.read_desk("projects/demo/documents/design/中文 name.md")

    def test_account_recovery_is_appended_after_frozen_twenty_sql_migrations(self):
        from oc_app.bootstrap.storage import registered_schemas
        migrations = registered_schemas()
        self.assertEqual(len(migrations), 21)
        self.assertEqual(migrations[-1].migration_id, "account.v2")
        self.assertEqual(migrations[-1].dependencies, ("usage.v1",))

    def test_frozen_twenty_upgrade_preserves_checksums_and_adds_recovery_tables(self):
        from storage.api import StorageRuntime
        from oc_app.bootstrap.storage import registered_schemas, storage_runtime
        path = self.root / "frozen-twenty.db"
        old = StorageRuntime(path=path, migrations=registered_schemas()[:20])
        old.initialize()
        with old.relational.read() as connection:
            before = dict(connection.execute(
                "SELECT migration_id,checksum FROM oc_storage_migration"
            ))
        current = storage_runtime(path)
        self.assertEqual(current.upgrade()["registered"], 1)
        with current.relational.read() as connection:
            after = dict(connection.execute(
                "SELECT migration_id,checksum FROM oc_storage_migration"
            ))
            tables = {row[0] for row in connection.execute(
                "SELECT name FROM sqlite_schema WHERE type='table'"
            )}
        self.assertEqual({key: after[key] for key in before}, before)
        self.assertTrue({
            "oc_account_password_reset_request",
            "oc_account_password_reset_grant",
            "oc_account_bootstrap_grant",
        } <= tables)

    def test_activated_missing_or_replaced_mount_not_recreated(self):
        self.fresh()
        project, workspace = self.services()
        root = cutover._target(self.catalog)
        root.rename(root.with_name("retained-desk"))
        with self.assertRaises(FileNotFoundError):
            workspace.list_desk()
        self.assertFalse(root.exists())
        root.mkdir(mode=0o700)
        with self.assertRaises(StorageActivationError):
            project.read("demo", "design/a.md", byte_budget=100)

    def test_durability_failure_recovery_plan_keeps_receipts(self):
        self.fresh()
        project, workspace = self.services()
        row = project.write("demo", "design/a.md", "body", expected_etag=None)
        desk = workspace._desk()
        path = "projects/demo/documents/design/a.md"
        with mock.patch.object(desk._fs, "fsync_dir", side_effect=OSError("sync failed")):
            with self.assertRaises(FileDurabilityError) as raised:
                desk.trash(path, expected_etag="sha256:" + row["etag"])
        self.assertTrue(raised.exception.committed)
        report = recovery_plan(desk.root)
        self.assertIn("trash-restorable", {r["kind"] for r in report["findings"]})
        trash_id = raised.exception.trash_id
        desk.restore(trash_id)
        self.assertEqual(project.read("demo", "design/a.md", byte_budget=100)["content"], "body")


def main() -> None:
    unittest.main()


if __name__ == "__main__":
    main()
