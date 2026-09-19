"""No managed-content local implementation or runtime fallback may return."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from storage import OpenVikingConfig, OpenVikingNotReady, OpenVikingStore, StorageLocationError
from storage.api import StorageCatalog
from oc_app.bootstrap.services import ApplicationServices
from oc_app.modules.project.context_storage import ProjectContextStorage


class RetirementTests(unittest.TestCase):
    def test_old_engines_and_writers_are_deleted(self):
        root = Path(__file__).resolve().parents[2]
        deleted = (
            "storage/desk.py", "storage/context_cutover.py",
            "storage/storage-ops/migrate_context_storage.py",
            "oc_app/modules/desk/adapters/desk.py",
            "oc_app/modules/memory/adapters/markdown_repository.py",
            "oc_app/modules/memory/adapters/task_context.py",
            "oc_app/modules/project/desk_context.py",
        )
        for path in deleted:
            with self.subTest(path=path):
                self.assertFalse((root / path).exists())
        import storage
        from oc_app.modules.desk import adapters as desks
        from oc_app.modules.memory import adapters as memory
        self.assertFalse(hasattr(storage, "Desk"))
        self.assertFalse(hasattr(desks, "DeskFactory"))
        self.assertFalse(hasattr(memory, "MarkdownMemoryRepository"))
        self.assertFalse(hasattr(memory, "TaskContextStorage"))

    def test_cold_missing_configuration_has_no_body_io(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "uncreated"
            with patch("socket.socket", side_effect=AssertionError("network")), \
                    patch("sqlite3.connect", side_effect=AssertionError("DB")), \
                    patch("storage.FileStore.initialize", side_effect=AssertionError("initialization")):
                app = ApplicationServices(storage_root=root, principal="founder", founder=True,
                                          allowed_projects=("demo",), content_owner="founder")
                self.assertIsNone(app.content_store.config)
                self.assertIs(app.work_api.context_storage, app.memory_api.task_context)
                self.assertIs(app.goal_api.context_storage.store, app.content_store)
                self.assertIs(app.project_content_repository.store, app.content_store)
                project = ProjectContextStorage(
                    authorize=lambda slug, write: "founder",
                    context_factory=app.project_content_repository.project_context,
                    require_content_ready=app.content_store.require_ready,
                )
                operations = (
                    app.desk_api.list_desk, app.memory_api.list_metadata,
                    lambda: app.desk_api.write_desk("a.txt", b"body"),
                    lambda: app.memory_api.append("memory://project/demo", "body"),
                    lambda: app.work_api.context_storage.write("demo", "1", "notes.md", "body", expected_etag=None),
                    lambda: app.content_store.scope("content/desk").find("topic"),
                    lambda: project.list("demo", "notes"),
                    lambda: project.write("demo", "resources/a.txt", "body", expected_etag=None),
                    lambda: app.goal_api.context_storage.list("demo"),
                    lambda: app.goal_api.context_storage.write("demo", "a.txt", "body", expected_etag=None),
                    app.content_store.initialize,
                )
                for operation in operations:
                    with self.assertRaises(OpenVikingNotReady):
                        operation()
            self.assertFalse(root.exists())

    def test_legacy_body_locations_are_not_runtime_capabilities(self):
        with tempfile.TemporaryDirectory() as temporary:
            catalog = StorageCatalog(storage_root=temporary)
            for sid in ("desk.files", "memory.global", "project.memory", "memory.task-context",
                        "project.notes", "project.resources", "goal.context"):
                scope = ({"goal": "demo"} if sid == "goal.context" else
                         {"project": "demo"} if sid.startswith("project.") or sid == "memory.task-context" else {})
                with self.assertRaises(StorageLocationError):
                    catalog.location(sid, **scope)
                self.assertFalse(catalog.location(sid, purpose="recovery", **scope).path.exists())

    def test_automation_uses_same_provider_and_rejects_missing_config(self):
        from automation.runtime import build_automation_application
        from oc_app.tests.content_fixture import content_fixture
        with tempfile.TemporaryDirectory() as temporary, content_fixture(temporary) as content:
            worker = build_automation_application(storage_root=temporary, content_store=content.store)
            self.assertIs(worker.work.context_storage.store, content.store)
            worker.work.context_storage.write("demo", "1", "notes.md", "remote only", expected_etag=None)
            self.assertEqual(content.store.read("content/memory/projects/demo/tasks/1/context/notes.md")["data"], b"remote only")
            with patch.dict("os.environ", {}, clear=True), self.assertRaisesRegex(ValueError, "incomplete"):
                build_automation_application(storage_root=temporary)
            with self.assertRaisesRegex(ValueError, "retired"):
                OpenVikingConfig.from_env({"OC_CONTENT_PROVIDER": "local"})

    def test_e2e_seed_uses_shared_remote_task_body(self):
        from e2e.system.seed import seed, FIXTURE_USER, FIXTURE_PROJECT
        from oc_app.tests.content_fixture import content_fixture
        with tempfile.TemporaryDirectory() as temporary, content_fixture(temporary, owner=FIXTURE_USER) as content:
            root = Path(temporary)
            with patch.dict("os.environ", {**content.environment, "OC_NOTEBOOK_DIR": str(root / "vault")}, clear=True):
                seed(root)
            body = content.tasks.read(FIXTURE_PROJECT, "9001", "findings.md", byte_budget=10000)
            self.assertIn("一手来源", body["content"])
            catalog = StorageCatalog(storage_root=root)
            for sid in ("desk.files", "memory.global", "project.memory", "memory.task-context"):
                scope = {"project": FIXTURE_PROJECT} if sid in ("project.memory", "memory.task-context") else {}
                self.assertFalse(catalog.location(sid, purpose="recovery", **scope).path.exists())


if __name__ == "__main__":
    unittest.main()