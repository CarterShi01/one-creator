"""Real owner commits and the Agent-facing Operation writing protocol."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

from contexture import Principal
from contexture.core.model.system_api import SystemAPI
from contexture.core.principal import bound
from contexture.server.application import compile_parts
from contexture.core.graph.canonical import canonical_json, thaw_json
from contexture.core.graph.errors import GraphError

from oc_app.bootstrap.owner_import import initialize_empty
from oc_app.bootstrap.storage import storage_runtime
from oc_app.bootstrap.graph_change_projection import record_team_definition_commit
from oc_app.capabilities.agent import AgentRole
from oc_app.capabilities.change_operation_guidance import CHANGE_OPERATION_GUIDANCE
from oc_app.capabilities.project import ProjectRole
from oc_app.capabilities.work import WorkRole
from oc_app.capabilities.team.management import DispatchDraftGraph
from oc_app.modules.project.adapters import ObjectDbProjectRepository
from oc_app.modules.project.adapters.content_storage import ContentProjectContextStorage
from oc_app.modules.project.application import ProjectApplication
from oc_app.modules.project.context_storage import ProjectContextStorage
from oc_app.modules.work.adapters.objectdb_store import ObjectDbWorkStore
from oc_app.modules.work.application import WorkActor, WorkApplication
from oc_app.platform.change_operations import ChangeOperations, OperationEvidenceError
from oc_app.platform.file_history import FileHistory
from oc_app.platform.owner_change_projection import record_owner_change
from oc_app.platform.operation_context import current_operation
from oc_app.platform.resource_changes import ChangePublisher
from oc_app.tests.content_fixture import content_fixture
from oc_app.tests import test_team_graph_authoring as native_fixture


NOW = "2026-11-26T11:00:00Z"


class MemoryJournalPort:
    """Explicit test-only storage port; it makes no FileJournal/durability claim.

    Production FileJournal correctly refuses source worktrees. These tests keep
    the real GraphOwner/admission/approval/replay implementation, while Operation
    history and business SQL still persist in their real local test stores.
    """

    durability = "test-memory"

    def __init__(self):
        self.values = []
        self.receipts = {}
        self.store_id = str(uuid4())

    @classmethod
    def open(cls, root, **kwargs):
        return cls()

    @property
    def watermark(self):
        return str(len(self.values))

    def records(self, *, after="0"):
        return deepcopy(self.values[int(after):])

    def get_receipt(self, actor_ref, idempotency_key):
        return deepcopy(self.receipts.get((actor_ref, idempotency_key)))

    def append(self, events, *, actor_ref, command_receipt=None, **options):
        receipt = thaw_json(command_receipt) if command_receipt is not None else None
        if receipt is not None:
            identity = (actor_ref, receipt["idempotency_key"])
            prior = self.receipts.get(identity)
            if prior is not None:
                if prior["request_digest"] != receipt["request_digest"]:
                    raise ValueError("fixture journal idempotency conflict")
                return deepcopy(self.values[int(prior["journal_seq"]) - 1])
        record = {
            "store_id": self.store_id, "journal_seq": str(len(self.values) + 1),
            "prev_record_hash": self.values[-1]["record_hash"] if self.values else None,
            "actor_ref": actor_ref, "events": thaw_json(events), **options,
        }
        if receipt is not None:
            record["command_receipt"] = receipt
            self.receipts[(actor_ref, receipt["idempotency_key"])] = receipt
        record["record_hash"] = "sha256:" + hashlib.sha256(canonical_json(record)).hexdigest()
        self.values.append(deepcopy(record))
        return deepcopy(record)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def close(self):
        pass


class OwnerMetadataTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path.cwd().resolve() / ".gen" / "change-owner-tests" / uuid4().hex
        self.directory.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self.directory)
        self.runtime = storage_runtime(self.directory / "owners.db")
        self.runtime.initialize()
        self.addCleanup(self.runtime.relational.close_pooled)
        content = self.enterContext(content_fixture(self.directory))
        self.content = content
        self.history = FileHistory(content.store, clock=lambda: NOW)
        self.publisher = ChangePublisher()
        self.addCleanup(self.publisher.close)
        self.events = []
        self.publisher.observe(self.events.append)
        self.principal = Principal(subject="alice", client_id="owner-agent", claims={"credential_kind": "hand"})
        self.readable = {"demo", "other", "third"}
        self.writable = {"demo", "other", "third"}
        self.project = ProjectApplication(
            ObjectDbProjectRepository(factory=self.runtime.relational),
            actor_ref=lambda: "principal://alice", clock=lambda: NOW, changes=self.publisher,
            access_authorize=self.project_access,
        )
        self.project.upsert_project(slug="demo", title="Demo")
        self.project.upsert_project(slug="other", title="Other")
        self.task_store = ObjectDbWorkStore(factory=self.runtime.relational)
        self.work = WorkApplication(
            self.task_store, actor=lambda: WorkActor("alice", founder=True),
            project_lookup=self.project.get_project, access_authorize=self.work_access,
            clock=lambda: NOW, changes=self.publisher, context_storage=content.tasks,
        )
        self.operations = ChangeOperations(history=self.history, tenant_id="test", project_api=self.project,
                                           authorize=self.authorize, clock=lambda: NOW,
                                           changes=self.publisher)
        self.project.record_change = self.operations.record_projection
        self.work.record_change = self.operations.record_projection
        self.events.clear()

    def project_access(self, slug, action):
        if slug not in (self.readable if action == "read" else self.writable):
            raise PermissionError("project access revoked")

    def work_access(self, project, action):
        if project is not None:
            self.project_access(project, action)

    def authorize(self, path, action):
        parts = path.split("/")
        if parts[0] == "projects" and len(parts) > 1:
            self.project.get_project(parts[1])
            if action == "write":
                self.project_access(parts[1], "update")
        elif parts[0] == "work" and len(parts) > 1 and parts[1].isdigit():
            self.work.authorize_lease_task(parts[1], write=action == "write")
        else:
            raise PermissionError("unsupported owner scope")

    def details(self, path):
        return [self.operations.operation(row["id"])
                for row in self.operations.operations(path)["operations"]]

    def versions(self, detail):
        mutation = detail["mutations"][0]
        before = json.loads(self.history.content(mutation["before"])) if mutation["before"] else None
        after = json.loads(self.history.content(mutation["after"])) if mutation["after"] else None
        return before, after

    def test_project_real_create_edit_transition_and_noop_have_exact_native_versions(self):
        with bound(self.principal):
            created = self.project.upsert_project(slug="third", title="Third", description="Business description")
            self.assertTrue(created["created"])
            revised = self.project.revise_project(slug="demo", expected_revision=1, title="Revised")
            self.project.pause_project(slug="demo", expected_revision=revised["revision"])
            records = self.details("projects/demo")
            self.assertEqual(len(records), 2)
            edits = [self.versions(row) for row in records]
            self.assertTrue(any(before["fields"]["title"] == "Demo" and after["fields"]["title"] == "Revised"
                                for before, after in edits))
            self.assertTrue(any(after["fields"]["status"] == "paused" for _, after in edits))
            latest = self.project.get_project("demo")
            self.project.revise_project(slug="demo", expected_revision=latest["revision"], title=latest["title"])
            self.assertEqual(len(self.details("projects/demo")), 2, "revision movement alone is not a report")
            with self.assertRaises(RuntimeError):
                self.project.revise_project(slug="demo", expected_revision=1, title="stale")
            self.assertEqual(len(self.details("projects/demo")), 2)
            before, after = self.versions(self.details("projects/third")[0])
            self.assertIsNone(before)
            self.assertEqual(after["version"]["revision"], 1)
            self.assertNotIn("owner_ref", after["fields"])

    def test_project_record_failure_is_committed_and_original_event_is_not_lost(self):
        self.project.record_change = lambda **kwargs: (_ for _ in ()).throw(OSError("projection unavailable"))
        with bound(self.principal), self.assertRaises(OperationEvidenceError) as raised:
            self.project.revise_project(slug="demo", expected_revision=1, title="Already committed")
        self.assertTrue(raised.exception.committed)
        self.assertEqual(self.project.get_project("demo")["title"], "Already committed")
        self.assertEqual(sum(event.resource == "project" for event in self.events), 1)

    def test_project_delayed_recorder_does_not_read_another_writers_after_state(self):
        entered, second_done = Event(), Event()
        record = self.operations.record_projection

        def delayed(**values):
            if json.loads(values["after"])["version"]["revision"] == 2:
                entered.set()
                if not second_done.wait(10):
                    raise TimeoutError("second writer did not finish")
            return record(**values)

        self.project.record_change = delayed
        self.operations.authorize = lambda path, action: self.project_access("demo", "read")

        def first():
            factory = storage_runtime(self.runtime.relational.path).relational
            try:
                project = ProjectApplication(
                    ObjectDbProjectRepository(factory=factory), actor_ref=lambda: "principal://alice",
                    clock=lambda: NOW, access_authorize=self.project_access, record_change=delayed,
                )
                with bound(self.principal):
                    return project.revise_project(slug="demo", expected_revision=1, title="Writer A")
            finally:
                factory.close_pooled()

        def second():
            if not entered.wait(10):
                raise TimeoutError("first writer did not commit")
            factory = storage_runtime(self.runtime.relational.path).relational
            try:
                project = ProjectApplication(
                    ObjectDbProjectRepository(factory=factory), actor_ref=lambda: "principal://alice",
                    clock=lambda: NOW, access_authorize=self.project_access, record_change=delayed,
                )
                with bound(self.principal):
                    return project.revise_project(slug="demo", expected_revision=2, description="Writer B")
            finally:
                factory.close_pooled()
                second_done.set()

        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = pool.submit(first), pool.submit(second)
            a.result(); b.result()
        with bound(self.principal):
            versions = {after["version"]["revision"]: (before, after)
                        for before, after in map(self.versions, self.details("projects/demo"))}
            self.assertEqual(versions[2][1]["fields"]["description"], "")
            self.assertEqual(versions[3][0]["fields"]["title"], "Writer A")
            self.assertIsNone(self.history.latest("projects/demo/project.json"),
                              "domain projections must not become restorable legacy file-history entries")
            ordered = sorted((row["mutations"][0]["version_order"] for row in self.details("projects/demo")))
            self.assertEqual(ordered, [2, 3])

    def test_work_real_create_content_state_dependencies_and_archive(self):
        with bound(self.principal):
            first = self.work.create_task("First", project="demo", description="Initial")["task"]
            second = self.work.create_task("Second", project="demo")["task"]
            self.work.update_task(first["id"], title="Updated", description="Changed")
            self.work.move_task(first["id"], "running")
            self.work.move_task(first["id"], "done")
            self.work.add_dependency(second["id"], first["id"])
            self.work.remove_dependency(second["id"], first["id"])
            self.work.archive_task(first["id"])
            versions = [self.versions(row) for row in self.details(f"work/{first['id']}")]
            self.assertEqual(len(versions), 5)
            self.assertTrue(any(before is None for before, _ in versions))
            self.assertTrue(any(after["fields"]["description"]["digest"] ==
                                "sha256:" + hashlib.sha256(b"Changed").hexdigest() for _, after in versions))
            self.assertTrue(all(b'"description":"Changed"' not in self.history.content(row["mutations"][0]["after"])
                                for row in self.details(f"work/{first['id']}")))
            self.assertTrue(any(after["fields"]["status"] == "archived" for _, after in versions))
            self.assertEqual(len(self.details(f"work/{second['id']}")), 3)
            self.assertTrue(all("execution" not in after["fields"] for _, after in versions))

    def test_work_noop_comment_and_delivery_metadata_do_not_create_reports(self):
        with bound(self.principal):
            task = self.work.create_task("Task", project="demo")["task"]
            self.work.update_task(task["id"], title=task["title"])
            self.work.add_comment(task["id"], "PRIVATE_COMMENT_NOT_FOR_METADATA_HISTORY")
            self.task_store.update_task(task["id"], title=None, description=None,
                                        metadata={"oc_materials_committed": "1"}, expected_revision=None)
            self.work.lease_transition(task["id"], "running")
            self.work.lease_transition(task["id"], "running")
            records = self.details(f"work/{task['id']}")
            self.assertEqual(len(records), 2, "only create and actual Task status transition are meaningful")
            for record in records:
                for mutation in record["mutations"]:
                    if mutation["after"]:
                        self.assertNotIn(b"PRIVATE_COMMENT", self.history.content(mutation["after"]))
            self.assertFalse(any("heartbeat" in entry["op"] for entry in self.history.entries()[0]))

    def test_work_record_failure_is_after_sql_commit_and_still_invalidates(self):
        with bound(self.principal):
            task = self.work.create_task("Before", project="demo")["task"]
            self.events.clear()
            self.work.record_change = lambda **kwargs: (_ for _ in ()).throw(OSError("projection unavailable"))
            with self.assertRaises(OperationEvidenceError) as raised:
                self.work.update_task(task["id"], title="SQL committed")
            self.assertTrue(raised.exception.committed)
            self.assertEqual(self.task_store.get_task(task["id"])["title"], "SQL committed")
            self.assertEqual(sum(event.resource == "work" for event in self.events), 1)

    def test_work_store_captures_transaction_before_even_when_application_read_was_stale(self):
        with bound(self.principal):
            task = self.work.create_task("Base", project="demo", description="Base")["task"]
        entered, second_done = Event(), Event()
        self.operations.authorize = lambda path, action: self.project_access("demo", "read")

        def thread_work(factory):
            project = ProjectApplication(ObjectDbProjectRepository(factory=factory),
                                         access_authorize=self.project_access)
            return WorkApplication(
                ObjectDbWorkStore(factory=factory), actor=lambda: WorkActor("alice", founder=True),
                project_lookup=project.get_project, access_authorize=self.work_access,
                record_change=self.operations.record_projection,
            )

        def first():
            factory = storage_runtime(self.runtime.relational.path).relational
            try:
                work = thread_work(factory)
                update = work.store.update_task

                def after_application_read(*args, **kwargs):
                    entered.set()
                    if not second_done.wait(10):
                        raise TimeoutError("second writer did not finish")
                    return update(*args, **kwargs)

                with patch.object(work.store, "update_task", side_effect=after_application_read), bound(self.principal):
                    work.update_task(task["id"], title="Writer A")
            finally:
                factory.close_pooled()

        def second():
            if not entered.wait(10):
                raise TimeoutError("first writer did not commit")
            factory = storage_runtime(self.runtime.relational.path).relational
            try:
                work = thread_work(factory)
                with bound(self.principal):
                    work.update_task(task["id"], description="Writer B")
            finally:
                factory.close_pooled()
                second_done.set()

        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = pool.submit(first), pool.submit(second)
            a.result(); b.result()
        with bound(self.principal):
            versions = [self.versions(row) for row in self.details(f"work/{task['id']}")]
            changed_b = next((before, after) for before, after in versions
                             if after["fields"]["description"]["digest"] ==
                             "sha256:" + hashlib.sha256(b"Writer B").hexdigest() and after["fields"]["title"] == "Base")
            self.assertEqual(changed_b[0]["fields"]["title"], "Base")
            changed_a = next((before, after) for before, after in versions
                             if after["fields"]["title"] == "Writer A")
            self.assertEqual(changed_a[0]["fields"]["description"]["digest"],
                             "sha256:" + hashlib.sha256(b"Writer B").hexdigest())

    def test_work_current_task_authority_hides_old_versions_after_project_revocation(self):
        with bound(self.principal):
            task = self.work.create_task("Task", project="demo")["task"]
            detail = self.details(f"work/{task['id']}")[0]
            self.readable.remove("demo")
            self.assertEqual(self.operations.operations("work")["operations"], [])
            with self.assertRaises(FileNotFoundError):
                self.operations.operation(detail["id"])
            with self.assertRaises(FileNotFoundError):
                self.operations.diff(detail["id"], detail["deltas"][0]["id"])

    def test_trusted_native_receipt_replay_and_repair_are_persistent_and_do_not_replay_business(self):
        with bound(self.principal):
            values = dict(actor="alice", path="projects/demo/project.json", resource_ref="project://demo",
                          before={"title": "Before"}, after={"title": "After"},
                          before_version={"revision": 8}, after_version={"revision": 9},
                          idempotency_key="native-project-9")
            first = record_owner_change(self.operations.record_projection, **values)
            again = record_owner_change(self.operations.record_projection, **values)
            self.assertEqual(first["id"], again["id"])
            self.assertEqual(len(self.details("projects/demo")), 1)
            with patch.object(self.history, "keep", side_effect=OSError("version storage unavailable")):
                with self.assertRaises(OperationEvidenceError):
                    record_owner_change(self.operations.record_projection, **{
                        **values, "after_version": {"revision": 10}, "idempotency_key": "native-project-10",
                    })
            incomplete = next(row for row in self.details("projects/demo") if row["status"] == "partial")
            self.assertEqual(incomplete["mutation_count"], 0)
            repaired = record_owner_change(self.operations.record_projection, **{
                **values, "after_version": {"revision": 10}, "idempotency_key": "native-project-10",
            })
            self.assertEqual(repaired["operation_id"], incomplete["id"])
            self.assertEqual(self.operations.operation(incomplete["id"])["mutation_count"], 1)
            self.assertEqual(len(self.details("projects/demo")), 2)
            self.assertEqual(self.project.get_project("demo")["title"], "Demo", "recording never writes business state")

    def test_borrowed_transactions_refuse_recording_before_mutating(self):
        with self.runtime.relational.uow() as uow:
            borrowed = ObjectDbWorkStore(factory=self.runtime.relational, connection=uow.connection)
            borrowed.set_task_change_recorder(lambda before, after: None)
            with self.assertRaises(ValueError):
                borrowed.create_task(project="demo", title="Not committed", description="",
                                     dependencies=[], metadata={})
        self.assertEqual(self.task_store.list_tasks(), [])

    def test_task_project_is_an_immutable_association_assertion_not_a_move(self):
        with bound(self.principal):
            task = self.work.create_task("Fixed Project", project="demo")["task"]
            with self.assertRaises(KeyError):
                self.work.update_task(task["id"], project="other", title="Must not migrate")
            with self.assertRaises(KeyError):
                self.work.move_task(task["id"], "running", project="other")
            with self.assertRaises(KeyError):
                self.work.archive_task(task["id"], project="other")
            self.task_store.update_task(
                task["id"], title=None, description=None, expected_revision=None,
                metadata={"project": "other", "oc_project": "other", "credential": "DO_NOT_KEEP"},
            )
            after = self.task_store.get_task(task["id"])
            self.assertEqual(after["project"], "demo")
            self.assertEqual(after["title"], "Fixed Project")
            self.assertEqual(len(self.details(f"work/{task['id']}")), 1)

    def test_native_transaction_and_recorder_fail_closed_on_project_identity_violation(self):
        from oc_app.modules.work.domain import WorkConflictError

        with bound(self.principal):
            task = self.work.create_task("Before", project="demo")["task"]
            document = self.task_store._task

            def illegal_document(connection, row):
                value = document(connection, row)
                return {**value, "project": "other"} if value["title"] == "Must roll back" else value

            with patch.object(self.task_store, "_task", side_effect=illegal_document):
                with self.assertRaises(WorkConflictError):
                    self.work.update_task(task["id"], title="Must roll back")
            self.assertEqual(self.task_store.get_task(task["id"])["title"], "Before")
            count = len(self.details(f"work/{task['id']}"))
            with self.assertRaises(OperationEvidenceError):
                self.work._record_native_task(task, {**task, "project": "other"})
            self.assertEqual(len(self.details(f"work/{task['id']}")), count)
    def enable_import_scope(self):
        self.readable.add("imported")
        self.writable.add("imported")
        authorize = self.authorize

        def importing(path, action):
            if path == "projects/imported" and action == "write":
                try:
                    self.project.get_project("imported")
                except KeyError:
                    # The trusted host checked Project.create; reads do not get
                    # this exception and actual creation still uses its owner.
                    return
            return authorize(path, action)

        self.operations.authorize = importing
        files = ContentProjectContextStorage(self.content.store, history=self.history)
        self.project.context_storage = ProjectContextStorage(
            authorize=lambda slug, write: self.project_context_actor(slug, write),
            context_factory=files.project_context, require_content_ready=self.content.store.require_ready,
        )

    def project_context_actor(self, slug, write):
        self.project_access(slug, "update" if write else "read")
        return "alice"

    def test_import_batch_joins_real_project_creation_files_pause_resume_and_nested_scope(self):
        self.enable_import_scope()
        create_checks = []
        self.project.authorize_create = lambda: create_checks.append("owner create authorized")
        with bound(self.principal):
            with self.assertRaises((KeyError, FileNotFoundError)):
                self.operations.begin("not a read bypass", ["projects/imported"])
            with self.operations.batch(intent="导入项目资料", scope=["projects/imported"],
                                       actor="principal://alice", source="account-import") as operation:
                self.assertEqual(current_operation().operation_id, operation["id"])
                created = self.project.upsert_project(slug="imported", title="Imported")
                paused = self.project.pause_project(slug="imported", expected_revision=created["revision"])
                with self.operations.batch(intent="导入内部写步骤", scope=["projects/imported/resources"], actor="alice") as nested:
                    self.assertEqual(nested["id"], operation["id"])
                    first = self.project.write_resource("project://imported", ref="resources/a.md", body="first")
                    self.project.write_resource("project://imported", ref="resources/a.md", body="last",
                                                expected_etag=first["etag"])
                    self.project.write_resource("project://imported", ref="resources/b.md", body="second file")
                self.project.resume_project(slug="imported", expected_revision=paused["revision"])
            self.assertIsNone(current_operation())
            self.assertEqual(operation["status"], "completed")
            records = self.details("projects/imported")
            self.assertEqual([row["id"] for row in records], [operation["id"]])
            self.assertEqual(records[0]["mutation_count"], 6)
            self.assertEqual(records[0]["resource_count"], 3)
            self.assertEqual(create_checks, ["owner create authorized"])
            self.assertEqual({row["operation_id"] for row in self.history.entries(prefix="projects/imported")[0]},
                             {operation["id"]})

    def test_import_batch_partial_failure_is_committed_and_keeps_real_evidence(self):
        self.enable_import_scope()
        with bound(self.principal):
            with self.assertRaises(OperationEvidenceError) as raised:
                with self.operations.batch(intent="部分导入", scope=["projects/imported"], actor="alice") as operation:
                    self.project.upsert_project(slug="imported", title="Imported")
                    self.project.write_resource("project://imported", ref="resources/a.md", body="saved")
                    raise ValueError("the next imported file failed validation")
            self.assertTrue(raised.exception.committed)
            self.assertEqual(operation["status"], "partial")
            detail = self.operations.operation(operation["id"])
            self.assertEqual(detail["mutation_count"], 2)
            self.assertEqual(self.project.read_resource("project://imported", ref="resources/a.md")["content"], "saved")

    def test_import_batch_failed_intent_does_not_grant_read_and_completed_noop_does_not_pollute_list(self):
        self.enable_import_scope()
        with bound(self.principal):
            with self.assertRaises(ValueError):
                with self.operations.batch(intent="未产生业务效果", scope=["projects/imported"], actor="alice") as failed:
                    raise ValueError("validation failed before creation")
            self.assertEqual(self.operations.journal.get(failed["id"])["status"], "failed")
            self.assertEqual(self.operations.operations("projects/imported")["operations"], [])
            with self.assertRaises(FileNotFoundError):
                self.operations.operation(failed["id"])
            with self.operations.batch(intent="幂等查单无新效果", scope=["projects/demo"], actor="alice"):
                pass
            self.assertEqual(self.operations.operations("projects/demo")["operations"], [])

    def test_batch_does_not_hold_store_lock_across_body_and_nested_scope_cannot_widen(self):
        acquired = Event()

        def read_lock():
            with self.content.store.locked(shared=True):
                acquired.set()

        with bound(self.principal), ThreadPoolExecutor(max_workers=1) as pool:
            with self.operations.batch(intent="同步批次", scope=["projects/demo"], actor="alice"):
                future = pool.submit(read_lock)
                self.assertTrue(acquired.wait(2), "batch must release the root lock before yielding")
                future.result()
                with self.assertRaises(PermissionError):
                    with self.operations.batch(intent="invalid widening", scope=["projects/other"], actor="alice"):
                        self.fail("widened batch body must not execute")

    def test_batch_intent_is_not_creation_authority_and_actor_cannot_be_spoofed(self):
        self.enable_import_scope()
        self.project.authorize_create = lambda: (_ for _ in ()).throw(PermissionError("create permission revoked"))
        with bound(self.principal):
            with self.assertRaises(PermissionError):
                with self.operations.batch(intent="not another identity", scope=["projects/demo"], actor="bob"):
                    self.fail("a different actor must not enter the batch")
            with self.assertRaises(PermissionError):
                with self.operations.batch(intent="intent is not authority", scope=["projects/imported"], actor="alice") as operation:
                    self.project.upsert_project(slug="imported", title="Must not exist")
            self.assertEqual(self.operations.journal.get(operation["id"])["status"], "failed")
            with self.assertRaises(KeyError):
                self.project.get_project("imported")

    def test_native_scope_mismatch_is_refused_before_project_or_task_mutation(self):
        with bound(self.principal):
            with self.operations.owner_scope(intent="只修改 Demo", scope=["projects/demo"], actor="alice"):
                with self.assertRaises(PermissionError):
                    self.project.revise_project(slug="other", expected_revision=1, title="Must not change")
                with self.assertRaises(PermissionError):
                    self.work.create_task("Must not exist", project="other")
            self.assertEqual(self.project.get_project("other")["title"], "Other")
            self.assertEqual(self.task_store.list_tasks(), [])

    def test_work_plan_is_one_actual_owner_batch_and_replay_adds_no_human_report(self):
        self.work.change_batch = self.operations.owner_scope
        tasks = [
            {"key": "prepare", "title": "Prepare", "outcome": "Prepared", "acceptance": ["Prepared"],
             "depends_on": [], "execution_mode": "manual"},
            {"key": "root", "title": "Deliver", "outcome": "Delivered", "acceptance": ["Delivered"],
             "depends_on": ["prepare"], "execution_mode": "manual"},
        ]
        with bound(self.principal):
            preview = self.work.validate_plan(tasks, project="demo", root_key="root")
            self.assertTrue(preview["valid"], preview["problems"])
            result = self.work.commit_plan(tasks, project="demo", root_key="root", plan_digest=preview["plan_digest"])
            self.assertTrue(result["ok"])
            reports = self.details("work")
            self.assertEqual(len(reports), 1)
            self.assertEqual(reports[0]["mutation_count"], 2)
            self.assertEqual(reports[0]["intent"], "创建任务计划")
            self.assertTrue(all(item["state"] == "committed" for item in reports[0]["mutations"]))
            self.work.commit_plan(tasks, project="demo", root_key="root", plan_digest=preview["plan_digest"])
            self.assertEqual(len(self.details("work")), 1)

    def test_project_work_plan_keeps_nonfounder_create_authority_without_tenant_or_project_update(self):
        self.work.actor = lambda: WorkActor("alice", founder=False, allowed_projects=("demo",))
        checks = []

        def work_project_only(project, action):
            checks.append((project, action))
            if project != "demo" or action not in {"create", "read"}:
                raise PermissionError("only this Project's Work create/read is granted")

        self.work.access_authorize = work_project_only
        self.project.access_authorize = lambda slug, action: (
            None if slug == "demo" and action == "read"
            else (_ for _ in ()).throw(PermissionError("Project update is not granted"))
        )
        self.work.change_batch = self.operations.owner_scope
        tasks = [{"key": "root", "title": "Member plan", "outcome": "Done",
                  "acceptance": ["Done"], "depends_on": [], "execution_mode": "manual"}]
        with bound(self.principal):
            preview = self.work.validate_plan(tasks, project="demo", root_key="root")
            self.assertTrue(preview["valid"], preview["problems"])
            result = self.work.commit_plan(tasks, project="demo", root_key="root", plan_digest=preview["plan_digest"])
            self.assertTrue(result["ok"])
            self.assertEqual(len(self.details("work")), 1)
            self.assertTrue(checks)
            self.assertTrue(all(project == "demo" for project, _ in checks))

    def test_batch_error_does_not_copy_account_message_body_into_project_history(self):
        with bound(self.principal):
            with self.assertRaises(OperationEvidenceError):
                with self.operations.owner_scope(intent="导入资料", scope=["projects/demo"], actor="alice") as operation:
                    self.project.revise_project(slug="demo", expected_revision=1, title="Committed title")
                    raise ValueError("PRIVATE_ACCOUNT_MESSAGE_BODY_AND_CREDENTIAL")
            self.assertNotIn("PRIVATE_ACCOUNT", json.dumps(self.operations.operation(operation["id"]), ensure_ascii=False))

    def test_created_project_access_failure_and_created_task_context_failure_are_explicitly_committed(self):
        self.readable.add("created")
        self.writable.add("created")
        self.project.on_project_created = lambda value: (_ for _ in ()).throw(OSError("access projection unavailable"))
        with bound(self.principal):
            with self.assertRaises(OperationEvidenceError) as raised:
                self.project.upsert_project(slug="created", title="Exists")
            self.assertTrue(raised.exception.committed)
            self.assertEqual(self.project.get_project("created")["title"], "Exists")
            self.assertEqual(len(self.details("projects/created")), 1)
            with patch.object(type(self.work._task_context), "write_managed", side_effect=OSError("context unavailable")):
                with self.assertRaises(OperationEvidenceError) as raised:
                    self.work.create_task("SQL exists", project="demo", acceptance=["Done"], brief="Task brief")
            self.assertTrue(raised.exception.committed)
            self.assertEqual(self.task_store.list_tasks()[0]["title"], "SQL exists")

    def test_real_mcp_preserves_committed_failure_flags_instead_of_sdk_redaction(self):
        api = SystemAPI(compile_parts(
            name="committed-owner-results", roots=(ProjectRole, WorkRole),
            channels=SimpleNamespace(project_api=self.project, work_api=self.work),
        ).disclosure)

        async def execute():
            self.project.record_change = lambda **kwargs: (_ for _ in ()).throw(OSError("history unavailable"))
            result = await api.invoke("project/update-project", {
                "slug": "demo", "expected_revision": 1, "title": "Already persisted",
            }, principal=self.principal)
            self.assertEqual((result["ok"], result["committed"], result["retry_safe"]), (False, True, False))
            self.assertEqual(self.project.get_project("demo")["title"], "Already persisted")
            self.work.record_change = lambda **kwargs: (_ for _ in ()).throw(OSError("history unavailable"))
            result = await api.invoke("work/create-task", {"title": "Persisted Task", "project": "demo"},
                                      principal=self.principal)
            self.assertEqual((result["ok"], result["committed"], result["retry_safe"]), (False, True, False))
            self.assertEqual(self.task_store.list_tasks()[0]["title"], "Persisted Task")

        asyncio.run(execute())

    def test_actual_mcp_roles_actions_and_old_write_descriptions_expose_explicit_protocol(self):
        project, agent = ProjectRole(), AgentRole()
        self.assertIn(CHANGE_OPERATION_GUIDANCE, project.instructions)
        self.assertIn(CHANGE_OPERATION_GUIDANCE, agent.instructions)
        resource = next(role for role in project.children if role.name == "resource")
        for tool in resource.tools:
            if tool.name in {"write", "append"}:
                self.assertIn("does not inherit", tool.description)
        api = SystemAPI(compile_parts(name="owner-guide-test", roots=(ProjectRole, AgentRole),
                                     channels=SimpleNamespace(project_api=self.project)).disclosure)

        async def execute():
            opened = await api.open("project")
            self.assertIn("account/begin-change-operation", opened["instructions"])
            action = await api.open_for_person("project/organize")
            self.assertIn("account/apply-change-operation", action["instructions"])
            self.assertIn("operation_id", action["instructions"])
            self.assertIn("MCP metadata", action["instructions"])
            self.assertIn("finish-change-operation", action["instructions"])

        asyncio.run(execute())


class NativeTeamMetadataTests(unittest.IsolatedAsyncioTestCase):
    # Reuse the repository's real GraphOwner fixture setup, not its test cases.
    make_owner = native_fixture.TeamGraphAuthoringTests.make_owner
    bind_authoring = native_fixture.TeamGraphAuthoringTests.bind_authoring
    create = native_fixture.TeamGraphAuthoringTests.create
    proposal = native_fixture.TeamGraphAuthoringTests.proposal
    review = native_fixture.TeamGraphAuthoringTests.review
    approve = native_fixture.TeamGraphAuthoringTests.approve

    def setUp(self):
        self.directory = Path.cwd().resolve() / ".gen" / "change-owner-tests" / uuid4().hex
        self.directory.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self.directory)

        @contextmanager
        def local_sql():
            runtime = storage_runtime(self.directory / "team.db")
            runtime.initialize()
            initialize_empty(dataset="team", factory=runtime.relational)
            try:
                yield runtime
            finally:
                runtime.relational.close_pooled()

        with (patch.object(native_fixture, "sql_fixture", local_sql),
              patch.object(native_fixture, "FileJournal", MemoryJournalPort)):
            native_fixture.TeamGraphAuthoringTests.setUp(self)
        self.team_readable = True
        content = self.enterContext(content_fixture(self.directory))
        self.file_history = FileHistory(content.store, clock=lambda: self.host.now)
        self.operations = ChangeOperations(history=self.file_history, tenant_id="tenant",
                                           authorize=self.authorize_history, clock=lambda: self.host.now)
        self.team.record_change = self.operations.record_projection
        self.principal = Principal(subject="actor", client_id="team-reviewer", claims={"credential_kind": "account_session"})

    def tearDown(self):
        native_fixture.TeamGraphAuthoringTests.tearDown(self)

    def authorize_history(self, path, action):
        if not path.startswith("team/") or not self.team_readable:
            raise PermissionError("Team definition read denied")
        self.team.require_tenant("read")

    def dispatch_definition(self, review):
        # A non-durable test port must NOT be admitted as a durable release.
        # Assert the real guard rather than pretending it is a FileJournal.
        with self.assertRaises(GraphError) as failure:
            self.team.dispatch_draft_graph(draft_id="draft-test")
        self.assertEqual(failure.exception.code, "journal_corrupt")
        self.assertEqual(self.team.get_draft("draft-test")["draft"]["graph"]["outbox"], "committed")
        return self.authoring.status(review)

    async def test_only_accepted_native_definition_creates_one_sanitized_diff(self):
        with bound(self.principal):
            review = self.review()
            self.assertEqual(self.operations.operations("team")["operations"], [])
            self.approve(review)
            self.assertEqual(self.operations.operations("team")["operations"], [], "approval is not native commit")
            result = self.dispatch_definition(review)
            self.assertTrue(result["committed"])
            reports = self.operations.operations("team")["operations"]
            self.assertEqual(len(reports), 1)
            detail = self.operations.operation(reports[0]["id"])
            self.assertEqual(detail["paths"], ["team/members/worker/definition.json"])
            self.assertEqual(detail["owner_history_ids"], ["team:2"])
            self.assertEqual(detail["history_ids"], [])
            self.assertEqual(self.file_history.entries()[0], [], "legacy Space version routes must not expose domain projections")
            mutation = detail["mutations"][0]
            before, after = (json.loads(self.file_history.content(mutation[side])) for side in ("before", "after"))
            self.assertEqual((before["version"]["revision"], after["version"]["revision"]), ("1", "2"))
            self.assertNotIn(b"New accepted program", self.file_history.content(mutation["after"]))
            self.assertNotIn("mcp_bindings", str(after))
            diff = self.operations.diff(detail["id"], detail["deltas"][0]["id"])
            self.assertEqual(diff["segments"][0]["kind"], "structured")
            self.assertTrue(any("new-skill-id" in field["path"] for field in diff["segments"][0]["fields"]))
            self.dispatch_definition(review)
            self.assertEqual(len(self.operations.operations("team")["operations"]), 1)

    async def test_team_proposal_does_not_enter_native_recorder_or_a_new_govern_gate(self):
        calls = []

        def create_read_only(action):
            calls.append(action)
            if action not in {"create", "read"}:
                raise PermissionError("no tenant govern/approve is granted")

        self.team.authorize = create_read_only
        self.team.record_change = lambda **kwargs: self.fail("proposal is not a native definition commit")
        # Existing owner requires team.govern as a capability even for its
        # proposal API; retain that rule, while tenant create != tenant govern.
        self.assertFalse(self.team.actor().founder)
        with bound(self.principal):
            created = self.create()
            self.assertTrue(created["ok"])
            self.assertEqual(self.owner.read(native_fixture.GRAPH).revision, "1")
            self.assertEqual(self.operations.operations("team")["operations"], [])
            self.assertEqual(calls, ["create"])

    async def test_native_commit_record_failure_is_explicit_and_receipt_replay_repairs_same_report(self):
        with bound(self.principal):
            review = self.review()
            self.approve(review)
            with patch.object(self.file_history, "keep", side_effect=OSError("projection objects unavailable")):
                with self.assertRaises(OperationEvidenceError) as raised:
                    self.team.dispatch_draft_graph(draft_id="draft-test")
            self.assertTrue(raised.exception.committed)
            self.assertEqual(self.owner.read(native_fixture.GRAPH).revision, "2")
            self.assertEqual(self.team.get_draft("draft-test")["draft"]["graph"]["outbox"], "pending")
            report = self.operations.operations("team")["operations"][0]
            self.assertEqual(report["status"], "partial")
            self.assertTrue(self.dispatch_definition(review)["committed"])
            reports = self.operations.operations("team")["operations"]
            self.assertEqual([item["id"] for item in reports], [report["id"]])
            self.assertEqual(self.operations.operation(report["id"])["mutation_count"], 1)
            self.assertEqual(self.owner.read(native_fixture.GRAPH).revision, "2")

    async def test_team_read_revocation_hides_native_paths_counts_and_old_versions(self):
        with bound(self.principal):
            review = self.review()
            self.approve(review)
            self.dispatch_definition(review)
            report = self.operations.operations("team")["operations"][0]
            self.team_readable = False
            self.assertEqual(self.operations.operations("team")["operations"], [])
            with self.assertRaises(FileNotFoundError):
                self.operations.operation(report["id"])

    async def test_public_team_accept_hook_uses_proven_native_receipt_and_exact_versions(self):
        with bound(self.principal):
            review = self.review()
            self.approve(review)
            receipt = self.authoring.commit(
                self.team.get_draft("draft-test")["draft"], review, approval_ref="graph-approval",
            )
            # Direct import/accept owners can call this public hook without
            # reaching NativeTeamAuthoring's private helpers.
            entry = record_team_definition_commit(
                self.operations.record_projection, owner=self.owner, graph_id=native_fixture.GRAPH,
                before_revision=str(review["preview"]["base_revision"]), receipt=receipt, actor="actor",
            )
            self.assertIsNotNone(entry)
            detail = self.operations.operation(entry["operation_id"])
            self.assertEqual(detail["mutation_count"], 1)
            again = record_team_definition_commit(
                self.operations.record_projection, owner=self.owner, graph_id=native_fixture.GRAPH,
                before_revision=str(review["preview"]["base_revision"]), receipt=receipt, actor="actor",
            )
            self.assertEqual(again["id"], entry["id"])
            self.assertEqual(len(self.operations.operations("team")["operations"]), 1)
            with self.assertRaises(OperationEvidenceError):
                record_team_definition_commit(
                    self.operations.record_projection, owner=self.owner, graph_id=native_fixture.GRAPH,
                    before_revision="1", receipt={**receipt, "request_digest": "sha256:" + "0" * 64}, actor="actor",
                )
            with self.assertRaises(OperationEvidenceError):
                record_team_definition_commit(
                    self.operations.record_projection, owner=self.owner, graph_id=native_fixture.GRAPH,
                    before_revision="2", receipt=receipt, actor="actor",
                )

    async def test_real_mcp_team_commit_failure_returns_explicit_partial_receipt(self):
        from contexture import Role

        class TeamWrites(Role):
            def __init__(self):
                super().__init__(name="team", description="Native Team write fixture", instructions="Use exact approvals.",
                                 tools=[DispatchDraftGraph()])

        api = SystemAPI(compile_parts(name="native-team-committed-receipt", roots=(TeamWrites,),
                                     channels=SimpleNamespace(team_api=self.team)).disclosure)
        with bound(self.principal):
            review = self.review()
            self.approve(review)
        with patch.object(self.file_history, "keep", side_effect=OSError("history unavailable")):
            result = await api.invoke("team/dispatch-draft-graph", {"draft_id": "draft-test"}, principal=self.principal)
        self.assertEqual((result["ok"], result["committed"], result["retry_safe"]), (False, True, False))
        self.assertEqual(self.owner.read(native_fixture.GRAPH).revision, "2")
        with bound(self.principal):
            self.assertEqual(result["operation_id"], self.operations.operations("team")["operations"][0]["id"])


if __name__ == "__main__":
    unittest.main()
