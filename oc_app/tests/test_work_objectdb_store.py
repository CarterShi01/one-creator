"""The Object DB Work authority satisfies the Work contract natively."""

from __future__ import annotations

import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path

from oc_app.bootstrap.storage import registered_schemas, storage_runtime
from storage.api import StorageRuntime
from storage.relational import immediate_transaction
from oc_app.modules.work.adapters.objectdb_store import ObjectDbWorkStore
from oc_app.modules.work.domain import WorkConflictError
from oc_app.tests import check_work


class ObjectDbWorkStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self._directory = tempfile.TemporaryDirectory()
        path = Path(self._directory.name) / "oc.db"
        runtime = storage_runtime(path)
        runtime.initialize()
        self.runtime = runtime
        self.store = ObjectDbWorkStore(factory=runtime.relational)

    def tearDown(self) -> None:
        self.runtime.relational.close_pooled()
        self._directory.cleanup()

    def test_work_application_contract(self) -> None:
        check_work.check(self.store)

    def test_create_dedupe_dependencies_and_revision(self) -> None:
        first = self.store.create_task(project="demo", title="A", description="", dependencies=[],
                                       metadata={"oc_idempotency_key": "k1", "ignored": "x"})
        self.assertFalse(first["deduped"])
        task = first["task"]
        self.assertEqual(task["ref"], f"work://task/{task['id']}")
        self.assertEqual(task["context_ref"], f"work://task/{task['id']}/context")
        self.assertEqual(task["project"], "demo")
        self.assertEqual(task["status"], "todo")
        again = self.store.create_task(project="demo", title="A", description="", dependencies=[],
                                       metadata={"oc_idempotency_key": "k1"})
        self.assertTrue(again["deduped"])
        self.assertEqual(again["task"]["id"], task["id"])
        with self.assertRaises(RuntimeError):
            self.store.create_task(project="demo", title="B", description="",
                                   dependencies=["999"], metadata={})
        second = self.store.create_task(project="demo", title="B", description="",
                                        dependencies=[task["id"]], metadata={})["task"]
        self.assertEqual(second["dependencies"], [task["id"]])
        self.assertGreater(int(second["revision"]), int(task["revision"]))
        with self.assertRaises(WorkConflictError):
            self.store.move_task(task["id"], status="running", expected_revision="0")
        moved = self.store.move_task(task["id"], status="running",
                                     expected_revision=task["revision"])["task"]
        self.assertEqual(moved["status"], "running")
        self.assertGreater(int(moved["revision"]), int(second["revision"]))
        updated = self.store.update_task(task["id"], title="A2", description=None,
                                         metadata={"oc_assignee": "alice"},
                                         expected_revision=moved["revision"])["task"]
        self.assertEqual((updated["title"], updated["assignee"]), ("A2", "alice"))
        self.assertEqual(updated["idempotency_key"], "k1")
        unchanged = self.store.update_task(task["id"], title=None, description=None,
                                           metadata={}, expected_revision=None)["task"]
        self.assertEqual(unchanged["revision"], updated["revision"])
        cleared = self.store.replace_dependencies(second["id"], [])["task"]
        self.assertEqual(cleared["dependencies"], [])
        with self.assertRaises(ValueError):
            self.store.replace_dependencies(second["id"], [second["id"]])

    def test_tasks_without_a_project(self) -> None:
        loose = self.store.create_task(project=None, title="Loose", description="",
                                       dependencies=[], metadata={"oc_idempotency_key": "k"})
        task = loose["task"]
        self.assertIsNone(task["project"])
        self.assertEqual(task["ref"], f"work://task/{task['id']}")
        # Idempotency is per scope: the same key in a Project is another Task.
        again = self.store.create_task(project=None, title="Loose", description="",
                                       dependencies=[], metadata={"oc_idempotency_key": "k"})
        self.assertEqual((again["deduped"], again["task"]["id"]), (True, task["id"]))
        scoped = self.store.create_task(project="demo", title="Scoped", description="",
                                        dependencies=[task["id"]],
                                        metadata={"oc_idempotency_key": "k"})["task"]
        self.assertNotEqual(scoped["id"], task["id"])
        self.assertEqual(scoped["dependencies"], [task["id"]])
        self.assertEqual({row["id"]: row["project"] for row in self.store.list_tasks()},
                         {task["id"]: None, scoped["id"]: "demo"})

    def test_archive_and_comments(self) -> None:
        task = self.store.create_task(project="one", title="A", description="d",
                                      dependencies=[], metadata={})["task"]
        self.assertIsNone(self.store.get_task("999"))
        with self.assertRaises(KeyError):
            self.store.move_task("999", status="done", expected_revision=None)
        self.store.add_comment(task["id"], "hello", "alice")
        self.store.add_comment(task["id"], "world", "bob")
        comments = self.store.list_comments(task["id"])
        self.assertEqual([(c["author"], c["body"]) for c in comments],
                         [("alice", "hello"), ("bob", "world")])
        self.store.archive_task(task["id"])
        self.assertEqual(self.store.list_tasks(), [])
        archived = self.store.list_tasks(include_archived=True)
        self.assertEqual([row["status"] for row in archived], ["archived"])
        self.assertEqual(self.store.get_task(task["id"])["status"], "archived")
        with self.assertRaises(KeyError):
            self.store.list_comments("nope")


class WorkFirstClassMigrationTest(unittest.TestCase):
    """work.planning.v2 and work.tasks.v2 rebuild their tables and keep every row."""

    def test_upgrade_preserves_rows_and_relaxes_project(self) -> None:
        migrations = registered_schemas()
        boundary = next(index for index, migration in enumerate(migrations)
                        if migration.migration_id == "work.planning.v2")
        self.assertEqual([migration.migration_id for migration in migrations[boundary:]],
                         ["work.planning.v2", "work.tasks.v2", "automation.v1",
                          "retired.drop.v1", "retired.drop.v2", "retired.drop.v3",
                          "retired.drop.v4", "retired.drop.v5", "retired.drop.v6",
                          "account.v6", "retired.drop.v7", "retired.drop.v8", "project.v3", "retired.drop.v9",
                          "automation.v2", "account.sharing.v1", "work.affairs.v1"])
        with tempfile.TemporaryDirectory() as directory, ExitStack() as cleanup:
            path = Path(directory) / "oc.db"
            old = StorageRuntime(path=path, migrations=migrations[:boundary])
            cleanup.callback(old.relational.close_pooled)
            old.initialize()
            with old.relational.connect() as handle:
                with immediate_transaction(handle) as connection:
                    connection.execute("INSERT INTO work_board VALUES('demo', 't')")
                    for title in ("A", "B", "C"):
                        connection.execute(
                            "INSERT INTO work_task(project, title, description, status, active, "
                            "revision, idempotency_key, metadata, created_at, updated_at) "
                            "VALUES('demo', ?, '', 'todo', 1, 1, NULL, '{}', 't', 't')", (title,),
                        )
                    # The last Task id is never reused, even with no row left behind it.
                    connection.execute("UPDATE sqlite_sequence SET seq=10 WHERE name='work_task'")
                    connection.execute("INSERT INTO work_task_dependency VALUES(2, 1)")
                    connection.execute(
                        "INSERT INTO work_task_comment(task_id, author, body, created_at) "
                        "VALUES(1, 'alice', 'hi', 't')")
                    connection.execute(
                        "INSERT INTO work_task_lease VALUES('wl_1', 'demo', 1, 1, 'expired', NULL, "
                        "NULL, 'hash', 'holder', 't', 1, 't', 't', '{}')")
                    connection.execute(
                        "INSERT INTO work_task_lease_event(lease_id, project, task_id, kind, actor, "
                        "summary, doc, created_at) VALUES('wl_1', 'demo', 1, 'claimed', 'a', 's', "
                        "'{}', 't')")
                    connection.execute("INSERT INTO work_task_offer VALUES('demo', 2, 't')")
                    connection.execute(
                        "INSERT INTO work_plan_commit_receipt VALUES('plan:demo:d', 'demo', 'd', "
                        "'t', '{}')")
                    connection.execute(
                        "INSERT INTO work_plan_change_evidence(event_id, project, task_id, kind, "
                        "occurred_at, doc) VALUES('e1', 'demo', '1', 'task_archived', 't', '{}')")
            new = StorageRuntime(path=path, migrations=migrations)
            cleanup.callback(new.relational.close_pooled)
            self.assertEqual(new.upgrade()["registered"], len(migrations) - boundary)
            self.assertEqual(new.check()["status"], "ready")
            with new.relational.connect() as connection:
                def rows(sql):
                    return [tuple(row) for row in connection.execute(sql)]
                self.assertEqual(rows("SELECT task_id, project, title FROM work_task"),
                                 [(1, "demo", "A"), (2, "demo", "B"), (3, "demo", "C")])
                self.assertEqual(rows("SELECT * FROM work_task_dependency"), [(2, 1, "task")])
                self.assertEqual(rows("SELECT task_id, body FROM work_task_comment"), [(1, "hi")])
                self.assertEqual(rows("SELECT lease_id, project, task_id FROM work_task_lease"),
                                 [("wl_1", "demo", 1)])
                self.assertEqual(rows("SELECT lease_id, task_id FROM work_task_lease_event"),
                                 [("wl_1", 1)])
                self.assertEqual(rows("SELECT task_id, project FROM work_task_offer"),
                                 [(2, "demo")])
                # retired.drop.v9 drops the plan receipt and change evidence tables.
                self.assertEqual(rows("SELECT name FROM sqlite_schema WHERE name IN "
                                      "('work_plan_commit_receipt', 'work_plan_change_evidence')"), [])
            store = ObjectDbWorkStore(factory=new.relational)
            # An upgraded instance must stay usable without an operator step:
            # the first read settles the old rows by the old sink rule, even
            # while a lease is still open, and no revision moves.
            with new.relational.transaction() as connection:
                connection.execute("UPDATE work_task_lease SET is_open=1, state='active'")
                before = {row["task_id"]: row["revision"]
                          for row in connection.execute("SELECT task_id, revision FROM work_task")}
            listed = {task["id"]: task for task in store.list_tasks(include_archived=True)}
            self.assertEqual({key: task["affair_root_id"] for key, task in listed.items()},
                             {"1": "2", "2": "2", "3": "3"})
            with new.relational.connect() as connection:
                self.assertEqual({row["task_id"]: row["revision"]
                                  for row in connection.execute("SELECT task_id, revision FROM work_task")}, before)
            self.assertEqual(store.adopt_legacy_boundaries(), 0)
            with new.relational.transaction() as connection:
                connection.execute("UPDATE work_task_lease SET is_open=NULL, state='released'")
            created = store.create_task(project=None, title="D", description="",
                                        dependencies=["1"], metadata={})["task"]
            self.assertEqual((created["id"], created["project"]), ("11", None))
            self.assertEqual(store.get_task("2")["dependencies"], ["1"])
            new.relational.close_pooled()


if __name__ == "__main__":
    unittest.main()
