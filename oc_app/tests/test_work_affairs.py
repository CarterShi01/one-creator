"""Stable affairs are distinct from prerequisites, including after reload."""

from contextlib import contextmanager
import tempfile
import unittest
from pathlib import Path

from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.work.adapters.boundary_admin import apply_boundaries
from oc_app.modules.work.adapters.objectdb_store import ObjectDbWorkStore
from oc_app.modules.work.application import WorkActor, WorkApplication
from oc_app.modules.work.application.boundary_migration import (
    preview_boundaries, resolve_legacy_boundaries, validate_boundary_manifest,
)
from oc_app.modules.work.domain.graph import annotate_dag_membership, cycle_problem, ready_ids
from oc_app.tests.content_fixture import content_fixture


@contextmanager
def application():
    with tempfile.TemporaryDirectory(prefix="oc-stable-affairs-") as directory:
        runtime = storage_runtime(Path(directory) / "work.db")
        runtime.initialize()
        try:
            with content_fixture(directory) as content:
                store = ObjectDbWorkStore(factory=runtime.relational)
                yield WorkApplication(
                    store, actor=lambda: WorkActor("owner", founder=True),
                    project_lookup=lambda slug: {"slug": slug}, context_storage=content.tasks,
                )
        finally:
            runtime.relational.close_pooled()


def plan_tasks():
    allocation = {"state": "no_team_required", "assignments": [], "alternatives": [],
                  "rationale": "A general Agent can do this.", "capability_gaps": []}
    return [
        {"key": "research", "title": "Interview", "outcome": "Interview evidence",
         "acceptance": ["Sources recorded"], "allocation": allocation, "depends_on": []},
        {"key": "review", "title": "Review", "outcome": "Checked whole outcome",
         "acceptance": ["Result checked"], "allocation": allocation, "depends_on": ["research"]},
    ]


class StableAffairTests(unittest.TestCase):
    def test_independent_tasks_keep_identity_when_linked(self):
        with application() as app:
            first = app.create_task("Research")["task"]
            second = app.create_task("Product")["task"]
            third = app.create_task("Market")["task"]
            app.add_dependency(second["id"], first["id"], dependency_scope="affair")
            app.add_dependency(third["id"], first["id"], dependency_scope="affair")
            for task in (first, second, third):
                current = app.get_task(task["id"])
                self.assertEqual(current["dag"]["root_id"], task["id"])
            self.assertEqual(len(app.task_board(status="todo")["tasks"]), 2)
            self.assertEqual(app.task_dag(second["id"])["root_id"], second["id"])
            self.assertNotIn(first["id"], [row["id"] for row in app.task_dag(second["id"])["cards"]])

    def test_affair_gate_applies_to_members(self):
        with application() as app:
            before = app.create_task("Prerequisite")["task"]
            root = app.create_task("Outcome")["task"]
            member = app.create_task("Step", affair_root_id=root["id"])["task"]
            app.add_dependency(root["id"], member["id"])
            app.add_dependency(root["id"], before["id"], dependency_scope="affair")
            self.assertEqual(app.get_task(member["id"])["status"], "todo")
            with self.assertRaisesRegex(ValueError, "dependencies"):
                app.move_task(member["id"], "running")
            app.move_task(before["id"], "done")
            self.assertEqual(app.get_task(member["id"])["status"], "ready")
            app.move_task(member["id"], "running")
            self.assertEqual(app.task_board(status="running")["tasks"][0]["id"], root["id"])

    def test_effective_cycle_is_rejected(self):
        with application() as app:
            left = app.create_task("Left")["task"]
            member = app.create_task("Left step", affair_root_id=left["id"])["task"]
            right = app.create_task("Right")["task"]
            app.add_dependency(right["id"], member["id"])
            with self.assertRaisesRegex(ValueError, "cycle"):
                app.add_dependency(left["id"], right["id"], dependency_scope="affair")
            self.assertEqual(app.get_task(left["id"])["dependencies"], [])

    def test_scope_and_revision_are_enforced(self):
        with application() as app:
            root = app.create_task("Outcome", project="one")["task"]
            with self.assertRaises(ValueError):
                app.create_task("Foreign", project="two", affair_root_id=root["id"])
            child = app.create_task("Member", project="one", affair_root_id=root["id"])["task"]
            other = app.create_task("Other", project="one")["task"]
            with self.assertRaisesRegex(ValueError, "Roots"):
                app.add_dependency(child["id"], other["id"], dependency_scope="affair")
            with self.assertRaises(RuntimeError):
                app.add_dependency(root["id"], other["id"], expected_revision="0")

    def test_root_cannot_complete_before_member(self):
        with application() as app:
            root = app.create_task("Outcome")["task"]
            app.create_task("Step", affair_root_id=root["id"])
            with self.assertRaisesRegex(ValueError, "members"):
                app.move_task(root["id"], "done")

    def test_member_cannot_wait_for_its_final_integrator(self):
        with application() as app:
            root = app.create_task("Outcome")["task"]
            member = app.create_task("Step", affair_root_id=root["id"])["task"]
            with self.assertRaisesRegex(ValueError, "cycle"):
                app.add_dependency(member["id"], root["id"])

    def test_archive_preserves_a_complete_affair_together(self):
        with application() as app:
            root = app.create_task("Outcome")["task"]
            member = app.create_task("Step", affair_root_id=root["id"])["task"]
            app.add_dependency(root["id"], member["id"])
            with self.assertRaisesRegex(ValueError, "whole affair"):
                app.archive_task(member["id"])
            result = app.archive_task(root["id"])
            self.assertEqual(set(result["archived_tasks"]), {root["id"], member["id"]})
            self.assertEqual(app.list_tasks()["tasks"], [])
            self.assertEqual(len(app.task_dag(root["id"])["cards"]), 2)

    def test_lightweight_task_requires_contract_before_agent_execution(self):
        with application() as app:
            task = app.create_task("Record for later")["task"]
            with self.assertRaisesRegex(ValueError, "contract_required"):
                app.task_execution(task["id"])
            result = app.prepare_task(task["id"], ["A checked result exists"],
                                      expected_revision=task["revision"], brief="Use the selected evidence.")
            self.assertIsNone(result["task"]["plan_pending"])
            self.assertEqual(app.task_execution(task["id"])["dag_role"], "root")

    def test_affair_pause_does_not_destroy_member_state(self):
        with application() as app:
            root = app.create_task("Outcome")["task"]
            member = app.create_task("Step", affair_root_id=root["id"])["task"]
            app.set_affair_control(root["id"], "pause")
            self.assertEqual(app.list_tasks(ready=True)["tasks"], [])
            app.set_affair_control(root["id"], "resume")
            self.assertEqual(app.get_task(member["id"])["status"], "ready")

    def test_legacy_client_cannot_silently_change_affair_edge_scope(self):
        with application() as app:
            first = app.create_task("A")["task"]
            second = app.create_task("B")["task"]
            app.add_dependency(second["id"], first["id"], dependency_scope="affair")
            with self.assertRaisesRegex(ValueError, "contract_required"):
                app.add_dependency(second["id"], first["id"])
            with self.assertRaisesRegex(ValueError, "contract_required"):
                app.remove_dependency(second["id"], first["id"])

    def test_plan_is_idempotent_and_members_are_explicit(self):
        with application() as app:
            rows = plan_tasks()
            preview = app.validate_plan(rows, root_key="review")
            self.assertTrue(preview["valid"], preview["problems"])
            args = dict(tasks=rows, root_key="review", plan_digest=preview["plan_digest"])
            result = app.commit_plan(**args)
            root_id = result["root_id"]
            for task in result["graph"]["cards"]:
                self.assertEqual(task["affair_root_id"], root_id)
                self.assertIsNone(task["plan_pending"])
            retry = app.commit_plan(**args)
            self.assertEqual(retry["task_ids"], result["task_ids"])
            self.assertEqual(len(app.store.list_tasks()), 2)

    def test_split_keeps_original_identity_and_notes(self):
        with application() as app:
            root = app.create_task("Original", acceptance=["Done"], spec={
                "objective": "Original", "success_criteria": ["Done"],
            })["task"]
            app.append_context(root["ref"], destination="notes.md", body="Keep this note")
            rows = plan_tasks()
            args = {"root_key": "review", "target_task_id": root["id"],
                    "expected_revision": root["revision"]}
            preview = app.validate_plan(rows, **args)
            result = app.commit_plan(rows, plan_digest=preview["plan_digest"], **args)
            self.assertEqual(result["root_id"], root["id"])
            self.assertIn("Keep this note", app.read_context(root["ref"], ref="notes.md")["content"])

    def test_failed_plan_stays_pending_and_retries_same_identity(self):
        with application() as app:
            rows = plan_tasks()
            preview = app.validate_plan(rows, root_key="review")
            original = app._task_context.storage.write
            calls = []
            def failing(task_id, path, body, **kwargs):
                if path == "brief.md":
                    calls.append(task_id)
                    if len(calls) == 2:
                        raise RuntimeError("injected member write failure")
                return original(task_id, path, body, **kwargs)
            app._task_context.storage.write = failing
            args = dict(tasks=rows, root_key="review", plan_digest=preview["plan_digest"])
            with self.assertRaises(RuntimeError):
                app.commit_plan(**args)
            pending = app.store.list_tasks()
            self.assertTrue(pending)
            self.assertEqual(app.list_tasks(ready=True)["tasks"], [])
            root = next(row for row in pending if row["affair_root_id"] == row["id"])
            with self.assertRaisesRegex(ValueError, "pending"):
                app.move_task(root["id"], "running")
            app._task_context.storage.write = original
            result = app.commit_plan(**args)
            self.assertEqual(result["root_id"], root["id"])
            self.assertEqual(len(app.store.list_tasks()), 2)

    def test_input_rebase_is_cas_and_held_task_is_refused(self):
        with application() as app:
            app.input_reader = lambda binding, budget: {"etag": "1" * 64, "content": ""}
            root = app.create_task("Task")["task"]
            result = app.set_context_bindings(root["id"], [{"ref": "project://one/context/a.md"}],
                                               expected_revision=root["revision"])
            self.assertEqual(result["task"]["context_bindings"][0]["version"], {"etag": "1" * 64})
            with self.assertRaises(RuntimeError):
                app.set_context_bindings(root["id"], [], expected_revision=root["revision"])
            app.task_is_held = lambda identity: True
            with self.assertRaisesRegex(ValueError, "held"):
                app.set_context_bindings(root["id"], [], expected_revision=result["task"]["revision"])

    def test_unmigrated_identity_is_never_guessed(self):
        with self.assertRaisesRegex(RuntimeError, "boundary migration"):
            annotate_dag_membership([{"id": "1", "project": None, "dependencies": [], "status": "todo"}])


class BoundaryPreviewTests(unittest.TestCase):
    def test_offline_apply_validates_storage_inside_the_same_transaction(self):
        with application() as app:
            first = app.create_task("Old prerequisite")["task"]
            app.create_task("Old sink", dependencies=[first["id"]])
            with app.store._write() as connection:
                connection.execute("UPDATE work_task SET affair_root_id=NULL")
                tasks = app.store._all_tasks(connection)
            preview = preview_boundaries(tasks)
            result = apply_boundaries(app.store, preview, expected_digest=preview["digest"])
            self.assertEqual(result["tasks"], 2)
            self.assertEqual(app.store.factory.check()["status"], "ready")

    def test_preview_and_source_digest(self):
        tasks = [
            {"id": "1", "project": None, "dependencies": [], "status": "done"},
            {"id": "2", "project": None, "dependencies": ["1"], "status": "todo"},
        ]
        preview = preview_boundaries(tasks)
        self.assertEqual(preview["mappings"], {"1": "2", "2": "2"})
        self.assertEqual(preview["problems"], [])
        converted = validate_boundary_manifest(preview, tasks, preview["digest"])
        self.assertEqual(converted[0]["affair_root_id"], "2")
        tasks[0]["status"] = "todo"
        with self.assertRaisesRegex(ValueError, "source changed"):
            validate_boundary_manifest(preview, tasks, preview["digest"])

    def test_fanout_is_explicitly_ambiguous(self):
        tasks = [
            {"id": "1", "project": None, "dependencies": [], "status": "done"},
            {"id": "2", "project": None, "dependencies": ["1"], "status": "todo"},
            {"id": "3", "project": None, "dependencies": ["1"], "status": "todo"},
        ]
        preview = preview_boundaries(tasks)
        self.assertNotIn("1", preview["mappings"])
        self.assertEqual(preview["problems"][0]["reason"], "ambiguous_roots")


def _legacy(identity, deps=(), status="todo", project=None, affair=None):
    return {"id": identity, "project": project, "dependencies": list(deps), "status": status,
            "affair_root_id": affair}


class LegacyBoundaryAdoptionTests(unittest.TestCase):
    """Old rows settle themselves; nothing an upgrade can meet leaves Work unreadable."""

    def _settled(self, tasks):
        resolved = resolve_legacy_boundaries(tasks)
        converted = [{**task, "affair_root_id": resolved["mappings"].get(task["id"], task["affair_root_id"])}
                     for task in tasks]
        annotate_dag_membership(converted)
        annotate_dag_membership([task for task in converted if task["status"] != "archived"])
        return resolved

    def test_single_sink_chain_joins_its_sink(self):
        resolved = self._settled([_legacy("1", status="done"), _legacy("2", ["1"]), _legacy("3", ["2"])])
        self.assertEqual(resolved["mappings"], {"1": "3", "2": "3", "3": "3"})
        self.assertEqual((resolved["joined"], resolved["standalone"], resolved["fallback"]), (2, 1, False))

    def test_shared_prerequisite_stands_alone_and_keeps_its_dependants(self):
        resolved = self._settled([_legacy("1", status="done"), _legacy("2", ["1"]), _legacy("3", ["1"])])
        self.assertEqual(resolved["mappings"], {"1": "1", "2": "2", "3": "3"})

    def test_other_project_finished_or_archived_sink_never_adopts(self):
        resolved = self._settled([
            _legacy("1", project="a"), _legacy("2", ["1"], project="b"),
            _legacy("3"), _legacy("4", ["3"], status="done"),
            _legacy("5", status="done"), _legacy("6", ["5"], status="archived"),
        ])
        self.assertEqual(resolved["mappings"], {str(n): str(n) for n in range(1, 7)})

    def test_archived_chain_stays_together(self):
        resolved = self._settled([_legacy("1", status="archived"), _legacy("2", ["1"], status="archived")])
        self.assertEqual(resolved["mappings"], {"1": "2", "2": "2"})

    def test_existing_affairs_are_never_rewritten(self):
        resolved = self._settled([_legacy("1", affair="2"), _legacy("2", ["1"], affair="2"), _legacy("3")])
        self.assertEqual(resolved["mappings"], {"3": "3"})

    def test_nothing_to_do(self):
        self.assertEqual(resolve_legacy_boundaries([_legacy("1", affair="1")])["mappings"], {})

    def test_upgraded_application_reads_and_writes_without_an_operator(self):
        with application() as app:
            first = app.create_task("Old prerequisite")["task"]
            second = app.create_task("Old sink", dependencies=[first["id"]])["task"]
            with app.store._write() as connection:
                connection.execute("UPDATE work_task SET affair_root_id=NULL")
            self.assertEqual(len(app.list_tasks()["tasks"]), 2)
            app.task_board(status="todo")
            self.assertEqual(app.get_task(first["id"])["dag"]["root_id"], second["id"])
            with app.store._write() as connection:
                connection.execute("UPDATE work_task SET affair_root_id=NULL")
            created = app.create_task("New after upgrade")["task"]
            self.assertEqual(app.get_task(created["id"])["dag"]["root_id"], created["id"])
            with app.store._write() as connection:
                connection.execute("UPDATE work_task SET affair_root_id=NULL")
            app.update_task(first["id"], title="Renamed")
            self.assertEqual(app.get_task(first["id"])["title"], "Renamed")


if __name__ == "__main__":
    unittest.main()
