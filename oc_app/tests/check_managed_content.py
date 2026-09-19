"""Project/Goal managed text over FakeOV HTTP; not live-provider evidence."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from storage import OpenVikingConfig, OpenVikingNotReady, OpenVikingStore, UnsafePath
from storage.api import StorageCatalog
from storage.providers.openviking.test_openviking import FAKE_KEY, ROOT, FakeOV
from oc_app.bootstrap.services import ApplicationServices
from oc_app.modules.goal.context_storage import GoalContextStorage
from oc_app.modules.project.adapters.openviking import OpenVikingProjectContextStorage
from oc_app.modules.project.context_storage import ProjectContextStorage
from oc_app.modules.project.domain import default_document_policy


class ManagedContentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.http = FakeOV()
        self.addCleanup(self.http.close)
        self.store = OpenVikingStore(OpenVikingConfig(
            self.http.endpoint, FAKE_KEY, ROOT, self.root / "coord"))
        self.store.initialize()
        self.app = ApplicationServices(
            storage_root=self.root / "app", content_store=self.store, principal="member")
        self.project = SimpleNamespace(status="active", document_policy=default_document_policy())
        self.goal = SimpleNamespace(status="active")
        self.enterContext(patch.object(self.app.project_repository, "project", return_value=self.project))
        self.enterContext(patch.object(self.app.goal_repository, "goal", return_value=self.goal))

    def routes(self):
        return (
            (self.app.project_api, "project://demo", "notes/nested/summary.md",
             "content/projects/demo/notes/nested/summary.md"),
            (self.app.project_api, "project://demo", "resources/nested/summary.md",
             "content/projects/demo/resources/nested/summary.md"),
            (self.app.goal_api, "goal://ship", "nested/summary.md",
             "content/goals/ship/context/nested/summary.md"),
        )

    def test_remote_source_refs_listing_cas_append_and_no_legacy_tree(self):
        self.assertIs(self.app.project_content_repository.store, self.store)
        self.assertIs(self.app.goal_api.context_storage.store, self.store)
        self.assertIs(self.app.memory_repository.store, self.store)
        for api, subject, path, remote in self.routes():
            with self.subTest(subject=subject, path=path):
                first = api.write_context(subject, ref=path, body="初稿\n")
                public_ref = f"{subject}/context/{path}"
                self.assertEqual(first["ref"], public_ref)
                self.assertEqual(self.http.nodes[ROOT + "/" + remote], "初稿\n".encode())
                self.assertEqual(api.read_context(subject, ref=public_ref)["etag"], first["etag"])
                self.assertTrue(api.read_context(subject, ref=path, byte_budget=1)["truncated"])
                listing = api.list_context(subject, path=path.rpartition("/")[0])
                self.assertEqual(listing["entries"][0]["ref"], public_ref)
                self.assertEqual(listing["entries"][0]["etag"], first["etag"])
                second = api.write_context(subject, ref=public_ref, body="replacement")
                for operation in (
                    lambda: api.write_context(subject, ref=path, body="stale", expected_etag=first["etag"]),
                    lambda: api.append_context(subject, destination=path, body="stale", expected_etag=first["etag"]),
                ):
                    before = len(self.http.requests)
                    with self.assertRaisesRegex(RuntimeError, "etag mismatch"):
                        operation()
                    self.assertFalse(any(r[0] != "GET" for r in self.http.requests[before:]))
                appended = api.append_context(subject, destination=public_ref, body="next", title="Evidence",
                                              expected_etag=second["etag"])
                expected = "replacement\n\n## Evidence\n\nnext\n"
                self.assertEqual(api.read_context(subject, ref=path)["content"], expected)
                self.assertEqual(appended["ref"], public_ref)
                # A provider-side update is immediately authoritative, not a mirror.
                self.store.write(remote, b"provider source", expected_etag="sha256:" + appended["etag"])
                self.assertEqual(api.read_context(subject, ref=path)["content"], "provider source")
                self.store.delete(remote, expected_etag=self.store.stat(remote)["etag"])
                with self.assertRaises(FileNotFoundError):
                    api.read_context(subject, ref=path)
        catalog = StorageCatalog(storage_root=self.root / "app")
        for sid, scope in (("project.notes", {"project": "demo"}),
                           ("project.resources", {"project": "demo"}),
                           ("goal.context", {"goal": "ship"})):
            self.assertFalse(catalog.location(sid, purpose="recovery", **scope).path.exists())
        self.assertFalse((self.root / "app").exists())
        self.assertFalse(any("/content/desk" in uri or "notebook" in uri for uri in self.http.nodes))

    def test_authorization_archive_and_terminal_gates_precede_remote_io(self):
        for api, subject, path, _remote in self.routes():
            api.write_context(subject, ref=path, body="readable")
            gate = "_authorize_project_context" if subject.startswith("project:") else "_authorize_goal_context"
            # Applications captured their authorization callbacks at composition.
            with patch.object(api, "context_authorize", side_effect=PermissionError("denied")):
                before = len(self.http.requests)
                for operation in (
                    lambda: api.list_context(subject),
                    lambda: api.read_context(subject, ref=path),
                    lambda: api.write_context(subject, ref=path, body="no"),
                    lambda: api.append_context(subject, destination=path, body="no"),
                ):
                    with self.assertRaises(PermissionError):
                        operation()
                self.assertEqual(len(self.http.requests), before, gate)
        self.project.status = "archived"
        self.goal.status = "done"
        for api, subject, path, _remote in self.routes():
            self.assertEqual(api.read_context(subject, ref=path)["content"], "readable")
            self.assertTrue(api.list_context(subject, path=path.rpartition("/")[0])["entries"])
            before = len(self.http.requests)
            for operation in (
                lambda: api.write_context(subject, ref=path, body="late"),
                lambda: api.append_context(subject, destination=path, body="late"),
            ):
                with self.assertRaisesRegex(PermissionError, "read-only"):
                    operation()
            self.assertEqual(len(self.http.requests), before)

    def test_direct_project_authorization_and_namespace_validation(self):
        def authorize(slug, write):
            if slug != "demo":
                raise PermissionError("project denied")
            return "member"
        project = ProjectContextStorage(
            authorize=authorize, context_factory=self.app.project_content_repository.project_context,
            require_content_ready=self.store.require_ready)
        before = len(self.http.requests)
        for collection in ("notes", "resources"):
            with self.assertRaises(PermissionError):
                project.list("private", collection)
            with self.assertRaises(PermissionError):
                project.write("private", collection + "/x.md", "no", expected_etag=None)
        for slug in ("../escape", "demo/other", ".oc-meta"):
            with self.assertRaises(ValueError):
                self.app.goal_api.context_storage.list(slug)
            with self.assertRaises(ValueError):
                self.app.project_content_repository.project_context("member", slug, "notes")
        with self.assertRaises(ValueError):
            self.app.project_content_repository.project_context("member", "demo", "design")
        self.assertEqual(len(self.http.requests), before)

    def test_hidden_paths_cross_refs_and_binary_api_remain_forbidden(self):
        for api, subject, path, remote in self.routes():
            collection = path.split("/")[0] + "/" if subject.startswith("project:") else ""
            branch = remote.removesuffix("nested/summary.md")
            api.write_context(subject, ref=collection + "visible.md", body="visible")
            self.store.write(branch + ".oc-meta/private.md", b"owner only")
            # Simulate real provider-derived documents, not public owner writes.
            self.http.put(ROOT + "/" + branch + ".abstract.md", b"derived")
            names = [r["name"] for r in api.list_context(subject, path=collection.rstrip("/"))["entries"]]
            self.assertEqual(names, ["visible.md"])
            before = len(self.http.requests)
            for unsafe in (".oc-meta/private.md", "nested/.oc-meta/private.md", ".abstract.md",
                           "nested/.overview.md", "../escape.md", "x%2Fy.md"):
                bad = collection + unsafe
                for operation in (
                    lambda: api.list_context(subject, path=bad),
                    lambda: api.read_context(subject, ref=bad),
                    lambda: api.write_context(subject, ref=bad, body="no"),
                    lambda: api.append_context(subject, destination=bad, body="no"),
                ):
                    with self.subTest(subject=subject, path=bad), self.assertRaises((UnsafePath, ValueError)):
                        operation()
            for foreign in ("project://other/context/notes/a.md", "goal://other/context/a.md",
                            "viking://resources/other/a.md"):
                with self.assertRaises(PermissionError):
                    api.read_context(subject, ref=foreign)
                with self.assertRaises(PermissionError):
                    api.write_context(subject, ref=foreign, body="no")
            with self.assertRaises(ValueError):
                api.write_context(subject, ref=collection + "attachment.bin", body="no")
            with self.assertRaises(ValueError):
                api.write_context(subject, ref=path, body=b"not text")
            with self.assertRaises(ValueError):
                api.write_context(subject, ref=path, body="x" * 1_048_577)
            with self.assertRaises(ValueError):
                api.read_context(subject, ref=path, byte_budget=1_048_577)
            self.assertEqual(len(self.http.requests), before)
            self.store.write(branch + "attachment.bin", b"\x00\xff\r\n")
            with self.assertRaises(ValueError):
                api.read_context(subject, ref=collection + "attachment.bin")
            self.assertEqual(self.store.read(branch + "attachment.bin")["data"], b"\x00\xff\r\n")

    def test_existing_local_bodies_are_never_a_fallback(self):
        catalog = StorageCatalog(storage_root=self.root / "app")
        for api, subject, path, _remote in self.routes():
            if subject.startswith("project:"):
                collection, _, local_path = path.partition("/")
                location = catalog.location(f"project.{collection}", project="demo", purpose="recovery")
            else:
                local_path = path
                location = catalog.location("goal.context", goal="ship", purpose="recovery")
            legacy = location.path / local_path
            legacy.parent.mkdir(parents=True, exist_ok=True)
            legacy.write_text("legacy evidence", encoding="utf-8")
            with self.assertRaises(FileNotFoundError):
                api.read_context(subject, ref=path)
            api.write_context(subject, ref=path, body="remote new")
            self.assertEqual(api.read_context(subject, ref=path)["content"], "remote new")
            self.assertEqual(legacy.read_text(encoding="utf-8"), "legacy evidence")

    def test_independent_owner_handles_serialize_cas_and_append(self):
        for _api, subject, path, remote in self.routes():
            def tree():
                store = OpenVikingStore(self.store.config)
                if subject.startswith("project:"):
                    return OpenVikingProjectContextStorage(store).project_context(
                        "member", "demo", path.split("/")[0])
                return GoalContextStorage(store)._tree("ship")
            relative = "nested/summary.md"
            original = tree().write(relative, "initial")
            def compete(index):
                try:
                    tree().write(relative, str(index), expected_etag=original["etag"])
                    return "ok"
                except RuntimeError as error:
                    if "etag mismatch" not in str(error):
                        raise
                    return "conflict"
            with ThreadPoolExecutor(max_workers=3) as pool:
                self.assertEqual(list(pool.map(compete, range(3))).count("ok"), 1)
                list(pool.map(lambda i: tree().append(relative, f"entry-{i}"), range(6)))
            result = self.store.read(remote)["data"].decode()
            for index in range(6):
                self.assertEqual(result.count(f"entry-{index}"), 1)

    def test_native_project_git_and_notebook_are_not_managed_content(self):
        policy = self.project.document_policy
        policy.design.location = "project-git"
        before = len(self.http.requests)
        with patch.object(self.app.notebook_repository, "read", side_effect=AssertionError("Notebook")), \
                patch.object(type(self.app.project_workspace_api), "get_workspace", return_value={
                    "workspace": {"workspace": "/native/demo", "verification": "confirmed"}}):
            target = self.app.project_context_storage.resolve("demo", "design", "system.md")
            self.assertEqual(target["relative_path"], "docs/design/system.md")
            self.assertEqual(target["workspace"], "/native/demo")
            self.assertEqual(self.app.project_api.list_context("project://demo", path="design")["kind"],
                             "external-listing")
            with self.assertRaisesRegex(ValueError, "native workspace"):
                self.app.project_api.write_context("project://demo", ref="design/system.md", body="no mirror")
        self.assertEqual(len(self.http.requests), before)
        self.assertFalse((self.root / "app").exists())


class ColdManagedContentTests(unittest.TestCase):
    def test_cold_assembly_missing_config_and_activation_never_initialize(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "absent"
            config = OpenVikingConfig("http://127.0.0.1:1", FAKE_KEY, ROOT, root / "coord")
            with patch("socket.socket", side_effect=AssertionError("network")), \
                    patch("sqlite3.connect", side_effect=AssertionError("DB")), \
                    patch("storage.FileStore.initialize", side_effect=AssertionError("initialization")), \
                    patch.object(Path, "mkdir", side_effect=AssertionError("mkdir")):
                for store in (OpenVikingStore(), OpenVikingStore(config)):
                    app = ApplicationServices(storage_root=root, content_store=store, principal="member")
                    projects = app.project_content_repository
                    self.assertIs(app.goal_api.context_storage.store, store)
                    self.assertIsNone(projects.project_context("member", "demo", "notes").root)
                    project = ProjectContextStorage(
                        authorize=lambda slug, write: "member", context_factory=projects.project_context,
                        require_content_ready=store.require_ready)
                    for operation in (
                        lambda: project.list("demo", "notes"),
                        lambda: project.read("demo", "resources/x.md", byte_budget=10),
                        lambda: project.write("demo", "notes/x.md", "no", expected_etag=None),
                        lambda: app.goal_api.context_storage.list("ship"),
                        lambda: app.goal_api.context_storage.write("ship", "x.md", "no", expected_etag=None),
                    ):
                        with self.assertRaises(OpenVikingNotReady):
                            operation()
                with self.assertRaises(OpenVikingNotReady):
                    GoalContextStorage().list("ship")
                with self.assertRaises(OpenVikingNotReady):
                    ProjectContextStorage(authorize=lambda slug, write: "member").list("demo", "notes")
                policy = default_document_policy()
                policy.design.location = "project-git"
                native = ProjectContextStorage(authorize=lambda slug, write: "member", policy=lambda slug: policy)
                self.assertEqual(native.resolve("demo", "design", "system.md")["location"], "project-git")
                with self.assertRaises(ValueError):
                    ProjectContextStorage(context_factory=lambda *args: None)
                missing = ProjectContextStorage(
                    authorize=lambda slug, write: "member", context_factory=lambda *args: None,
                    require_content_ready=lambda: None)
                with self.assertRaises(OpenVikingNotReady):
                    missing.list("demo", "notes")
                for constructor in (GoalContextStorage, OpenVikingProjectContextStorage):
                    with self.assertRaises(ValueError):
                        constructor(OpenVikingStore().scope("content/desk"))
            self.assertFalse(root.exists())

if __name__ == "__main__":
    unittest.main(verbosity=2)