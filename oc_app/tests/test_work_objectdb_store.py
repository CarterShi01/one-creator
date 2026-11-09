"""The Object DB Work authority satisfies the Work contract natively."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.work.adapters.objectdb_store import ObjectDbWorkStore
from oc_app.modules.work.domain import WorkConflictError
from oc_app.tests import check_work


class ObjectDbWorkStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self._directory = tempfile.TemporaryDirectory()
        path = Path(self._directory.name) / "oc.db"
        runtime = storage_runtime(path)
        runtime.initialize()
        self.store = ObjectDbWorkStore(factory=runtime.relational)

    def tearDown(self) -> None:
        self._directory.cleanup()

    def test_work_application_contract(self) -> None:
        check_work.check(self.store)

    def test_create_dedupe_dependencies_and_revision(self) -> None:
        first = self.store.create_task("demo", title="A", description="", dependencies=[],
                                       metadata={"oc_idempotency_key": "k1", "ignored": "x"})
        self.assertFalse(first["deduped"])
        task = first["task"]
        self.assertEqual(task["ref"], f"kanban://demo/_work/{task['id']}")
        self.assertEqual(task["status"], "todo")
        again = self.store.create_task("demo", title="A", description="", dependencies=[],
                                       metadata={"oc_idempotency_key": "k1"})
        self.assertTrue(again["deduped"])
        self.assertEqual(again["task"]["id"], task["id"])
        with self.assertRaises(RuntimeError):
            self.store.create_task("demo", title="B", description="", dependencies=["999"],
                                   metadata={})
        second = self.store.create_task("demo", title="B", description="",
                                        dependencies=[task["id"]], metadata={})["task"]
        self.assertEqual(second["dependencies"], [task["id"]])
        self.assertGreater(int(second["revision"]), int(task["revision"]))
        with self.assertRaises(WorkConflictError):
            self.store.move_task("demo", task["id"], status="running", expected_revision="0")
        moved = self.store.move_task("demo", task["id"], status="running",
                                     expected_revision=task["revision"])["task"]
        self.assertEqual(moved["status"], "running")
        self.assertGreater(int(moved["revision"]), int(second["revision"]))
        updated = self.store.update_task("demo", task["id"], title="A2", description=None,
                                         metadata={"oc_assignee": "alice"},
                                         expected_revision=moved["revision"])["task"]
        self.assertEqual((updated["title"], updated["assignee"]), ("A2", "alice"))
        self.assertEqual(updated["idempotency_key"], "k1")
        unchanged = self.store.update_task("demo", task["id"], title=None, description=None,
                                           metadata={}, expected_revision=None)["task"]
        self.assertEqual(unchanged["revision"], updated["revision"])
        cleared = self.store.replace_dependencies("demo", second["id"], [])["task"]
        self.assertEqual(cleared["dependencies"], [])
        with self.assertRaises(ValueError):
            self.store.replace_dependencies("demo", second["id"], [second["id"]])

    def test_project_isolation_archive_and_comments(self) -> None:
        task = self.store.create_task("one", title="A", description="d", dependencies=[],
                                      metadata={})["task"]
        self.assertIsNone(self.store.get_task("two", task["id"]))
        with self.assertRaises(KeyError):
            self.store.move_task("two", task["id"], status="done", expected_revision=None)
        self.store.add_comment("one", task["id"], "hello", "alice")
        self.store.add_comment("one", task["id"], "world", "bob")
        comments = self.store.list_comments("one", task["id"])
        self.assertEqual([(c["author"], c["body"]) for c in comments],
                         [("alice", "hello"), ("bob", "world")])
        self.store.archive_task("one", task["id"])
        self.assertEqual(self.store.list_tasks("one"), [])
        archived = self.store.list_tasks("one", include_archived=True)
        self.assertEqual([row["status"] for row in archived], ["archived"])
        self.assertEqual(self.store.get_task("one", task["id"])["status"], "archived")
        with self.assertRaises(KeyError):
            self.store.list_comments("one", "nope")


if __name__ == "__main__":
    unittest.main()
