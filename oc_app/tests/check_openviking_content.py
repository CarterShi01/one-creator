"""P3 business integration against fake HTTP (NOT real-service evidence)."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
import hashlib
import json
import tempfile
import unittest
from unittest.mock import patch

from contexture import Principal
from contexture.core.principal import bound
from storage import (OpenVikingConfig, OpenVikingStore, OpenVikingNotReady,
                     OpenVikingUnknownOutcome, FileConflict, DeskConflict,
                     DeskQuotaExceeded, DeskAuditError, DeskNotFound, UnsafePath, FileStore,
                     FileTooLarge)
# Test fixture only; business adapters exclusively use Storage public imports.
from storage.providers.openviking.test_openviking import FakeOV, ROOT, FAKE_KEY
from oc_app.bootstrap.services import ApplicationServices
from oc_app.modules.desk.adapters.openviking import OpenVikingDeskFactory
from oc_app.modules.memory.adapters.openviking import OpenVikingMemoryRepository, OpenVikingTaskContextStorage
from oc_app.modules.memory.api import MemoryActor
from oc_app.modules.memory.application import MemoryApplication
from oc_app.modules.memory.domain import MemoryRef
from oc_app.modules.goal.context_storage import GoalContextStorage
from oc_app.modules.project.context_storage import ProjectContextStorage
from oc_app.modules.project.adapters.openviking import OpenVikingProjectContextStorage
from oc_app.modules.project.domain import default_document_policy
from oc_app.modules.work.application import WorkActor, WorkApplication
from oc_app.platform.context_storage import ContextTree
from oc_app.tests.check_work import MemoryStore


class ContentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.http = FakeOV()
        self.addCleanup(self.http.close)
        self.root = Path(self.temp.name)
        self.store = OpenVikingStore(OpenVikingConfig(self.http.endpoint, FAKE_KEY, ROOT,
                                                     self.root / "coord", timeout=2))
        self.events = []
        self.desks = OpenVikingDeskFactory(self.store, "custodian", audit=self.events.append)
        self.desk = self.desks.for_principal("alice")
        self.memory = OpenVikingMemoryRepository(self.store)
        self.tasks = OpenVikingTaskContextStorage(self.store)
        self.projects = OpenVikingProjectContextStorage(self.store)
        self.goals = GoalContextStorage(self.store)

    def active(self):
        self.store.initialize()
        return self.store

    def test_cold_configuration_and_remote_context(self):
        with patch.object(FileStore, "initialize", side_effect=AssertionError("activation")), \
                patch("http.client.HTTPConnection", side_effect=AssertionError("network")):
            app = ApplicationServices(storage_root=self.root / "cold", content_store=self.store,
                                      content_owner="custodian", principal="alice")
            self.assertIs(app.memory_api.task_context, app.work_api.context_storage)
            self.assertIs(app.content_store, self.store)
            self.assertIs(app.project_content_repository.store, self.store)
            self.assertIs(app.goal_api.context_storage.store, self.store)
            self.assertIsNone(self.tasks._tree("demo", "1").root)
        self.assertEqual(self.http.requests, [])
        self.assertFalse((self.root / "coord").exists())
        with self.assertRaises(OpenVikingNotReady):
            self.desk.list_metadata()
        with self.assertRaises(ValueError):
            ContextTree(None, ref_prefix="test://context")
        with self.assertRaises(ValueError):
            ContextTree(self.root, ref_prefix="test://context", files=FileStore(self.root / "other"))
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                OpenVikingConfig.from_env()
            unowned = ApplicationServices(storage_root=self.root, content_store=self.store,
                                          principal="alice", founder=True)
            with self.assertRaisesRegex(OpenVikingNotReady, "OC_DESK_OWNER"):
                unowned.desk_api.list_desk()
        with patch.dict("os.environ", {"OC_CONTENT_PROVIDER": "openviking"}, clear=True):
            # ApplicationServices is explicit injection, never hidden env discovery.
            cold = ApplicationServices(storage_root=self.root, principal="alice", founder=True)
            self.assertIsInstance(cold.content_store, OpenVikingStore)
            for operation in (cold.content_store.require_ready, cold.desk_api.list_desk,
                              cold.memory_api.list_metadata):
                with self.assertRaises(OpenVikingNotReady):
                    operation()
            with self.assertRaises(ValueError):
                OpenVikingConfig.from_env()

    def test_desk_cas_metadata_binary_and_tree_hash(self):
        self.active()
        self.desk.mkdir("folder")
        content = b"\x00\xff\r\ncontent"
        created = self.desk.write("folder/a.bin", content)
        self.assertEqual(created["ref"], "desk://alice/folder/a.bin")
        self.assertEqual(created["etag"], "sha256:" + hashlib.sha256(content).hexdigest())
        self.assertEqual(self.desk.root_ref, "desk://alice/")
        self.assertEqual(self.desk.read("folder/a.bin", byte_budget=2)["data"], content[:2])
        self.assertTrue(self.desk.read("folder/a.bin", byte_budget=2)["truncated"])
        start = len(self.http.requests)
        listing = self.desk.list_metadata("folder", limit=1)
        self.assertIsNone(listing["entries"][0]["etag"])
        self.assertFalse(any(row[1].endswith("download") for row in self.http.requests[start:]))
        before = self.desk.stat("folder")["etag"]
        with self.assertRaises(DeskConflict):
            self.desk.write("folder/a.bin", b"bad")
        with self.assertRaises(DeskConflict):
            self.desk.write("folder/a.bin", b"bad", expected_etag="sha256:bad")
        self.desk.write("folder/a.bin", b"new", expected_etag=created["etag"])
        after = self.desk.stat("folder")["etag"]
        self.assertNotEqual(before, after)
        moved = self.desk.move("folder", "moved", expected_etag=after)
        self.assertEqual(moved["etag"], after)
        self.desk.write("occupied", b"present")
        with self.assertRaises(DeskConflict):
            self.desk.move("moved/a.bin", "occupied", expected_etag=self.desk.stat("moved/a.bin")["etag"])
        for path in ("../escape", ".oc-meta/trash", "x/.hidden", "desk://other/x", "x%2Fy"):
            with self.subTest(path=path), self.assertRaises((UnsafePath, ValueError)):
                self.desk.write(path, b"escape")

    def test_quota_cap_and_audit_committed(self):
        self.active()
        small = OpenVikingDeskFactory(self.store, "custodian", quota_bytes=7).for_principal("alice")
        first = small.write("a", b"1234")
        with self.assertRaises(DeskQuotaExceeded):
            small.write("b", b"5678")
        small.write("a", b"1234567", expected_etag=first["etag"])
        self.assertEqual(self.desk.max_file_bytes, 8 * 1024**2)
        count = len(self.http.requests)
        with self.assertRaises(DeskQuotaExceeded):
            self.desk.write("oversized", b"x" * (8 * 1024**2 + 1))
        self.assertEqual(count, len(self.http.requests))
        def broken(_event):
            raise RuntimeError("audit unavailable")
        faulty = OpenVikingDeskFactory(self.store, "custodian", audit=broken).for_principal("member")
        with self.assertRaises(DeskAuditError) as failure:
            faulty.write("committed", b"retained")
        self.assertTrue(failure.exception.committed)
        self.assertEqual(failure.exception.envelope["principal"], "member")
        self.assertEqual(faulty.read("committed")["data"], b"retained")
        with self.assertRaises(DeskNotFound):
            self.desk.read("committed")

    def test_trash_persistent_directory_and_no_clobber(self):
        self.active()
        self.desk.write("directory/a", b"payload")
        old = self.desk.stat("directory")
        receipt = self.desk.trash("directory", expected_etag=old["etag"])
        self.assertEqual(self.desk.list_metadata()["entries"], [])
        other_desk = OpenVikingDeskFactory(
            OpenVikingStore(self.store.config), "custodian",
        ).for_principal("bob")
        with self.assertRaises(DeskNotFound):
            other_desk.restore(receipt["trash_id"])
        restored_desk = OpenVikingDeskFactory(
            OpenVikingStore(self.store.config), "custodian",
        ).for_principal("alice")
        restored = restored_desk.restore(receipt["trash_id"])
        self.assertEqual(restored["etag"], old["etag"])
        self.assertEqual(restored_desk.read("directory/a")["data"], b"payload")
        with self.assertRaises(DeskConflict):
            restored_desk.restore(receipt["trash_id"])
        again = self.desk.trash("directory/a", expected_etag=self.desk.stat("directory/a")["etag"])
        self.desk.write("directory/a", b"occupied")
        with self.assertRaises(DeskConflict):
            restored_desk.restore(again["trash_id"])
        meta_uri = ROOT + "/content/desks/alice/.oc-meta/trash/" + again["trash_id"] + "/meta.json"
        self.assertEqual(json.loads(self.http.nodes[meta_uri])["principal"], "alice")
        self.assertTrue(any("/payload" in uri for uri in self.http.nodes))
        for path in (self.root / "coord").rglob("*"):
            if path.is_file():
                self.assertNotIn(b"payload", path.read_bytes())

    def test_pending_unknown_blocks_every_business_writer(self):
        self.active()
        self.desk.mkdir("ready")
        self.http.fault = "disconnect"
        with self.assertRaises(OpenVikingUnknownOutcome):
            self.desk.write("ready/committed", b"maybe")
        self.assertEqual(self.desk.read("ready/committed")["data"], b"maybe")
        count = len([r for r in self.http.requests if r[0] == "POST"])
        for operation in (
            lambda: self.desk.write("ready/later", b"no"),
            lambda: self.memory.append(MemoryRef("global", "MEMORY.md"), "no"),
            lambda: self.tasks.write("demo", "1", "notes.md", "no", expected_etag=None),
            lambda: self.projects.project_context("member", "demo", "notes").write("a.md", "no"),
            lambda: self.projects.project_context("member", "demo", "resources").write("a.md", "no"),
            lambda: self.goals.write("ship", "a.md", "no", expected_etag=None),
        ):
            with self.assertRaises(OpenVikingUnknownOutcome):
                operation()
        self.assertEqual(count, len([r for r in self.http.requests if r[0] == "POST"]))

    def test_memory_permissions_budget_and_concurrent_dedup(self):
        self.active()
        app = MemoryApplication(self.memory, actor=lambda: MemoryActor("alice", allowed_projects=("demo",)),
                                task_context=self.tasks)
        appended = app.append("memory://project/demo", "hello", title="Title")
        document = app.read("memory://project/demo")
        self.assertRegex(document["body"], r"\n## Title \(\d{4}-\d\d-\d\d \d\d:\d\d\)\nhello\n")
        self.assertEqual(appended["appended_bytes"], document["bytes"])
        self.assertTrue(app.read("memory://project/demo", byte_budget=2)["truncated"])
        app.append("memory://global/USER.md", "你好吗")
        self.assertTrue(app.read("memory://global/USER.md", byte_budget=1)["truncated"])
        with self.assertRaises(PermissionError):
            app.read("memory://project/private")
        start = len(self.http.requests)
        self.assertEqual(self.memory.list_metadata(), [])
        rows = app.list_metadata()["entries"]
        self.assertEqual({r.get("slug") for r in rows if r["scope"] == "project"}, {"demo"})
        self.assertFalse(any(r[1].endswith("/ls") for r in self.http.requests[start:]))
        def append(_):
            return OpenVikingMemoryRepository(OpenVikingStore(self.store.config)).append_under_heading(
                MemoryRef("project", "demo"), "## ADR", "- unique")
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(append, range(3)))
        self.assertEqual(sum(not r["deduped"] for r in results), 1)
        self.assertEqual(app.read("memory://project/demo")["body"].count("- unique"), 1)

    def test_project_delegation_memory_source_and_prefix_restore(self):
        self.active()
        def context(principal, project, collection):
            if collection == "memory":
                return self.memory.project_context(principal, project, collection)
            if collection in ("notes", "resources"):
                return self.projects.project_context(principal, project, collection)
            return self.desks.project_context(principal, project, collection)
        archived = set()
        def authorize(slug, write):
            if slug != "demo" or (write and slug in archived):
                raise PermissionError("forbidden or archived")
            return "member"
        project = ProjectContextStorage(authorize=authorize, context_factory=context,
                                        require_content_ready=self.store.require_ready)
        first = project.write("demo", "design/spec.md", "first", expected_etag=None)
        second = project.write("demo", "design/spec.md", "second", expected_etag=None)
        self.assertNotEqual(first["etag"], second["etag"])
        shared = self.desks.for_principal("custodian")
        self.assertEqual(shared.read("projects/demo/documents/design/spec.md")["data"], b"second")
        self.assertEqual(self.events[-1]["principal"], "member")
        with self.assertRaises(RuntimeError):
            project.write("demo", "design/spec.md", "stale", expected_etag=first["etag"])
        trashed = project.trash("demo", "design/spec.md", expected_etag=second["etag"])
        with self.assertRaises(PermissionError):
            project.restore("demo", "adr", trashed["trash_id"])
        project.restore("demo", "design", trashed["trash_id"])
        project.write("demo", "memory/memory.md", "one source", expected_etag=None)
        self.assertEqual(self.memory.read(MemoryRef("project", "demo"), byte_budget=100)["body"], "one source")
        self.memory.append(MemoryRef("project", "demo"), "next")
        self.assertIn("next", project.read("demo", "memory/memory.md", byte_budget=1000)["content"])
        self.tasks.write("demo", "1", "notes.md", "task", expected_etag=None)
        self.assertNotIn("tasks", [row["name"] for row in project.list("demo", "memory")["entries"]])
        with self.assertRaises(PermissionError):
            project.write("demo", "memory/tasks/1/context/brief.md", "bypass", expected_etag=None)
        with self.assertRaises(PermissionError):
            project.read("private", "design/spec.md", byte_budget=10)
        archived.add("demo")
        self.assertEqual(project.read("demo", "design/spec.md", byte_budget=100)["content"], "second")
        with self.assertRaises(PermissionError):
            project.write("demo", "design/spec.md", "late", expected_etag=None)
        self.assertEqual(project.list("demo", "notes")["entries"], [])
        self.assertFalse((self.root / "local").exists())

    def test_task_work_memory_same_adapter_archive_and_managed(self):
        self.active()
        work = WorkApplication(MemoryStore(), actor=lambda: WorkActor("alice", allowed_projects=("demo",)),
                               project_lookup=lambda slug: {"slug": slug}, context_storage=self.tasks)
        task = work.create_task("demo", "Task")["task"]
        ref = f"kanban://demo/_work/{task['id']}"
        written = work.write_context(ref, ref="notes.md", body="initial")
        work.append_context(ref, destination="notes.md", body="next", expected_etag=written["etag"])
        memory = MemoryApplication(self.memory, actor=lambda: MemoryActor("alice", allowed_projects=("demo",)),
                                   task_context=self.tasks)
        self.assertIn("next", memory.read(written["ref"])["body"])
        with self.assertRaises(PermissionError):
            work.write_context(ref, ref="brief.md", body="bypass")
        with self.assertRaises(PermissionError):
            work.read_context(ref, ref="memory://project/demo/tasks/999/context/notes.md")
        with self.assertRaises((UnsafePath, ValueError)):
            self.tasks.write("demo", "1", ".oc-meta/private.md", "no", expected_etag=None)
        work.archive_task("demo", task["id"])
        self.assertIn("next", work.read_context(ref, ref="notes.md")["content"])
        with self.assertRaises(PermissionError):
            work.write_context(ref, ref="notes.md", body="late")

    def test_host_environment_cold_and_single_http_mcp_object(self):
        from oc_app.bootstrap.service import build_service_host
        from oc_app.hosts.service.main import options_from_environment
        environment = {
            "OC_STORAGE_ROOT": str(self.root / "host"),
            "OC_APP_HOST": "127.0.0.1", "OC_APP_PORT": "8932",
            "OC_APP_TOKEN_VERIFIER": "oc_app.bootstrap.authentication:EnvironmentTokenVerifier",
            "OC_APP_AUTH_ISSUER": "https://issuer.test", "OC_APP_AUTH_RESOURCE": "https://oc.test/mcp",
            "OC_APP_TOKENS_JSON": '{"fake-token":{"subject":"member"}}',
            "OC_CONTENT_PROVIDER": "openviking", "OC_DESK_OWNER": "custodian",
            "OC_OPENVIKING_URL": self.http.endpoint, "OC_OPENVIKING_API_KEY": FAKE_KEY,
            "OC_OPENVIKING_ROOT_URI": ROOT, "OC_OPENVIKING_COORDINATION_DIR": str(self.root / "coord"),
        }
        with patch.dict("os.environ", environment, clear=True), \
                patch.object(FileStore, "initialize", side_effect=AssertionError("activation")), \
                patch("http.client.HTTPConnection", side_effect=AssertionError("network")):
            host = build_service_host(options_from_environment())
            channels = host.compiled.index.channels
            self.assertIs(channels.services, host.http.module_routes.channels)
            self.assertIs(channels, host.server.index.channels)
            self.assertIs(
                channels.services.work_api.context_storage,
                channels.services.memory_api.task_context,
            )
            self.assertIsInstance(channels.services.memory_repository, OpenVikingMemoryRepository)
            self.assertIs(channels.services.memory_repository.store, channels.services.content_store)
        environment.pop("OC_DESK_OWNER")
        with patch.dict("os.environ", environment, clear=True):
            with self.assertRaisesRegex(ValueError, "OC_DESK_OWNER"):
                build_service_host(options_from_environment())
        self.assertEqual(self.http.requests, [])
        self.assertFalse((self.root / "host").exists())

    def test_composed_request_principals_project_policy_and_notebook_unchanged(self):
        self.active()
        app = ApplicationServices(storage_root=self.root / "app", content_store=self.store,
                                  content_owner="custodian")
        app.storage_runtime.initialize()
        policy = default_document_policy()
        project = SimpleNamespace(status="active", document_policy=policy)
        from oc_app.modules.notebook.adapters import MarkdownGitNotebook
        self.assertIsInstance(app.notebook_repository, MarkdownGitNotebook)
        with patch.object(app.project_repository, "project", return_value=project), \
                patch.object(app.notebook_repository, "read", side_effect=AssertionError("Notebook touched")):
            with bound(Principal(subject="member", claims={"projects": ["demo"]})):
                app.desk_api.write_desk("private", b"member-private")
                self.assertEqual(app.desk_api.read_desk("private")["data"], b"member-private")
                app.project_api.write_context("project://demo", ref="design/spec.md", body="delegated")
                app.project_api.write_context("project://demo", ref="memory/memory.md", body="single")
                self.assertEqual(app.memory_api.read("memory://project/demo")["body"], "single")
                with self.assertRaises(PermissionError):
                    app.memory_api.read("memory://project/other")
                project.status = "archived"
                self.assertEqual(app.project_api.read_context("project://demo", ref="design/spec.md")["content"], "delegated")
                with self.assertRaises(PermissionError):
                    app.project_api.write_context("project://demo", ref="design/spec.md", body="late")
            with bound(Principal(subject="founder", scopes=frozenset({"oc:founder"}))):
                with self.assertRaises(DeskNotFound):
                    app.desk_api.read_desk("private")
                self.assertEqual(
                    app.project_api.read_context(
                        "project://demo", ref="design/spec.md",
                    )["content"],
                    "delegated",
                )
                app.desk_api.write_desk("private", b"founder only")
        self.assertFalse(any("notebook" in key.lower() or "/goal" in key for key in self.http.nodes))
        self.assertFalse(app._storage_catalog.location("project.memory", project="demo", purpose="recovery").path.exists())
        self.assertFalse(app._storage_catalog.location("desk.files", purpose="recovery").path.exists())

    def test_trash_move_failure_keeps_provider_receipt_for_reconciliation(self):
        self.active()
        written = self.desk.write("original", b"body")
        move = self.desk.files.move
        def interrupted(*args, **kwargs):
            self.http.fault = "disconnect"
            return move(*args, **kwargs)
        with patch.object(self.desk.files, "move", side_effect=interrupted):
            with self.assertRaises(OpenVikingUnknownOutcome) as failure:
                self.desk.trash("original", expected_etag=written["etag"])
        trash_id = failure.exception.trash_id
        meta_uri = ROOT + f"/content/desks/alice/.oc-meta/trash/{trash_id}/meta.json"
        self.assertEqual(json.loads(self.http.nodes[meta_uri])["original_path"], "original")
        self.assertEqual(self.http.nodes[meta_uri.replace("meta.json", "payload")], b"body")
        reconstructed = OpenVikingDeskFactory(OpenVikingStore(self.store.config), "custodian").for_principal("alice")
        with self.assertRaises(OpenVikingUnknownOutcome):
            reconstructed.restore(trash_id)
        # No automatic deletion of pending: proving the original request ended
        # and clearing the provider block is an explicit operator responsibility.

    def test_restore_followup_failure_retains_restoring_receipt(self):
        self.active()
        written = self.desk.write("original", b"body")
        receipt = self.desk.trash("original", expected_etag=written["etag"])
        write = self.desk.files.write
        def interrupted(path, data, **kwargs):
            if json.loads(data).get("state") == "restored":
                raise RuntimeError("process interrupted after move")
            return write(path, data, **kwargs)
        with patch.object(self.desk.files, "write", side_effect=interrupted):
            with self.assertRaises(RuntimeError) as failure:
                self.desk.restore(receipt["trash_id"])
        self.assertTrue(failure.exception.committed)
        reconstructed = OpenVikingDeskFactory(OpenVikingStore(self.store.config), "custodian").for_principal("alice")
        self.assertEqual(reconstructed.read("original")["data"], b"body")
        with self.assertRaises(DeskConflict):
            reconstructed.restore(receipt["trash_id"])
        uri = ROOT + f"/content/desks/alice/.oc-meta/trash/{receipt['trash_id']}/meta.json"
        self.assertEqual(json.loads(self.http.nodes[uri])["state"], "restoring")

    def test_exact_8mib_and_append_budget_and_quota_includes_trash(self):
        self.active()
        payload = b"x" * (8 * 1024**2)
        row = self.desk.write("maximum", payload)
        self.assertEqual(row["size"], self.desk.max_file_bytes)
        self.assertEqual(self.desk.read("maximum", byte_budget=0)["etag"], row["etag"])
        self.store.write("content/memory/global/MEMORY.md", payload)
        with self.assertRaises(FileTooLarge):
            self.memory.append(MemoryRef("global", "MEMORY.md"), "overflow")
        self.store.write("content/memory/projects/demo/tasks/1/context/notes.md", b"x" * 4_194_304)
        with self.assertRaises(ValueError):
            self.tasks.append("demo", "1", "notes.md", "overflow", title=None, expected_etag=None)
        receipt = self.desk.trash("maximum", expected_etag=row["etag"])
        small = OpenVikingDeskFactory(self.store, "custodian", quota_bytes=len(payload) + 1024).for_principal("alice")
        with self.assertRaises(DeskQuotaExceeded):
            small.write("another", b"y" * 2048)
        self.assertIn(
            ROOT + f"/content/desks/alice/.oc-meta/trash/{receipt['trash_id']}/payload",
            self.http.nodes,
        )

    def test_cas_race_and_context_none_create_only_distinction(self):
        self.active()
        original = self.desk.write("race", b"initial")
        def competing(index):
            desk = OpenVikingDeskFactory(OpenVikingStore(self.store.config), "custodian").for_principal("alice")
            try:
                desk.write("race", str(index).encode(), expected_etag=original["etag"])
                return "ok"
            except DeskConflict:
                return "conflict"
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(competing, range(3)))
        self.assertEqual(results.count("ok"), 1)
        tree = self.desks.project_context("member", "demo", "design")
        tree.write("spec.md", "one")
        with self.assertRaises(FileConflict):
            tree._files.write("spec.md", b"create", create_only=True)
        tree.write("spec.md", "two")
        self.assertEqual(tree.read("spec.md")["content"], "two")

    def test_project_git_disabled_and_ref_scope_preserved(self):
        self.active()
        policy = default_document_policy()
        policy.design.location = "project-git"
        context = ProjectContextStorage(authorize=lambda slug, write: "member", policy=lambda slug: policy,
                                        context_factory=self.desks.project_context,
                                        require_content_ready=self.store.require_ready)
        start = len(self.http.requests)
        self.assertEqual(context.list("demo", "design")["kind"], "external-listing")
        with self.assertRaisesRegex(ValueError, "project Git"):
            context.write("demo", "design/spec.md", "no", expected_etag=None)
        policy.design.location = "desk"
        policy.design.enabled = False
        with self.assertRaises(PermissionError):
            context.read("demo", "design/spec.md", byte_budget=100)
        self.assertEqual(start, len(self.http.requests))

    def test_quota_does_not_hash_unrelated_bodies_and_traversal_is_bounded(self):
        self.active()
        self.desk.write("large-unrelated", b"large")
        start = len(self.http.requests)
        self.desk.write("new", b"new")
        downloads = [r[2].get("uri") for r in self.http.requests[start:] if r[1].endswith("/download")]
        self.assertNotIn(ROOT + "/content/desks/alice/large-unrelated", downloads)
        children = [dict(path=f"child{i}", name=f"child{i}", kind="file", size=0, etag=None)
                    for i in range(10000)]
        with patch.object(self.desk.files, "list", return_value=children):
            with self.assertRaises(DeskQuotaExceeded):
                self.desk.write("blocked", b"no")


if __name__ == "__main__":
    unittest.main(verbosity=2)
