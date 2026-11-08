"""Parent-native registered SQL custody; external Session and evidence ports are fixtures."""

import copy
import tempfile
import unittest
from pathlib import Path
from typing import cast
from unittest.mock import patch

from automation.application import TaskAutomationApplication
from automation.repository import AutomationAttemptRepository
from hands.task_sessions.application import (
    SessionProvider,
    TaskSessionActor,
    TaskSessionApplication,
)
from hands.task_sessions.repository import TaskSessionRepository
from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.work.api import WorkAPI
from oc_app.tests.test_worker_graph_admission import (
    InstalledFixture,
    ManagedWork,
    Provider,
)


class NativeWorkerAdmissionTests(unittest.TestCase):
    def test_real_sql_frozen_attempt_and_binding_survive_reopen_and_refuse_upgrade(self):
        with tempfile.TemporaryDirectory(prefix="oc-worker-admission-", dir="/tmp") as temporary:
            database = Path(temporary) / "oc.db"
            storage = storage_runtime(database)
            storage.initialize()
            with storage.relational.transaction() as connection:
                self.assertEqual(connection.execute("PRAGMA foreign_keys").fetchone()[0], 1)
                connection.execute(
                    "INSERT INTO project("
                    "slug,owner_ref,status,exposure,revision,created_at,updated_at,doc) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    ("demo", "principal://alice", "active", "private", 1,
                     "2026-11-07T00:00:00Z", "2026-11-07T00:00:00Z", "{}"),
                )
            work, provider = ManagedWork(), Provider()
            source = InstalledFixture(work.task_execution("demo", "2"))
            actor = TaskSessionActor("alice", allowed_projects=("demo",),
                                     permissions=frozenset({"runtime.workbench"}))

            def sessions():
                return TaskSessionApplication(
                    cast(WorkAPI, work), cast(SessionProvider, provider),
                    TaskSessionRepository(factory=storage.relational),
                    actor=lambda: actor, execution_support=source,
                    clock=lambda: "2026-11-07T00:00:00Z",
                )

            app = sessions()
            attempts = AutomationAttemptRepository(factory=storage.relational)
            automation = TaskAutomationApplication(
                cast(WorkAPI, work), app, attempts,
                workspace_resolver=lambda _: {
                    "revision": 1, "machine_ref": "machine://beijing", "workspace": "/workspace",
                },
                host_resolver=lambda _: "host-1",
            )
            resource = {
                "runner_ref": "runner-1", "revision": 1, "machine_ref": "machine://beijing",
                "agent_ref": "agent://agent-1", "resolved_host_ref": "host-1",
                "resolved_agent_harness": "pi", "resolved_assignee": "worker", "resolved_hand": "pi",
                "project_workspace": {
                    "revision": 1, "machine_ref": "machine://beijing", "workspace": "/workspace",
                },
            }
            with patch.object(TaskAutomationApplication, "plan", return_value=resource):
                result = automation.begin("demo", "2", "7", flow_run_ref="flow-native",
                                          idempotency_key="native-attempt")
            original_attempt = copy.deepcopy(result["attempt"])
            original_binding = copy.deepcopy(result["binding"])
            reopened = sessions()
            loaded = reopened.repository.get(original_binding["binding_id"])
            assert loaded is not None
            self.assertEqual(loaded.model_dump(mode="json"), original_binding)
            persisted_attempt = AutomationAttemptRepository(factory=storage.relational).get(
                original_attempt["attempt_id"])
            assert persisted_attempt is not None
            self.assertEqual(persisted_attempt.model_dump(mode="json"), original_attempt)
            self.assertEqual(
                original_attempt["execution_policy"]["worker_admission"],
                original_binding["collaboration_policy"]["worker_admission"],
            )
            source.allowed = False
            count = len(provider.deliveries)
            with self.assertRaisesRegex(RuntimeError, "unsupported"):
                reopened.continue_automatic(loaded.binding_id, "continue", "after-restart")
            self.assertEqual(len(provider.deliveries), count)
            source.allowed = True
            source.artifact = "sha256:" + "d" * 64
            with self.assertRaisesRegex(RuntimeError, "upgrade_required"):
                reopened.continue_automatic(loaded.binding_id, "continue", "after-install")
            self.assertEqual(provider.created, 1)
            unchanged = reopened.repository.get(loaded.binding_id)
            assert unchanged is not None
            self.assertEqual(unchanged.model_dump(mode="json"), original_binding)
            with storage.relational.transaction() as connection:
                self.assertEqual(connection.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_pending_sql_binding_keeps_creation_evidence_on_activation(self):
        with tempfile.TemporaryDirectory(prefix="oc-worker-pending-", dir="/tmp") as temporary:
            storage = storage_runtime(Path(temporary) / "oc.db")
            storage.initialize()
            with storage.relational.transaction() as connection:
                connection.execute(
                    "INSERT INTO project("
                    "slug,owner_ref,status,exposure,revision,created_at,updated_at,doc) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    ("demo", "principal://alice", "active", "private", 1,
                     "2026-11-07T00:00:00Z", "2026-11-07T00:00:00Z", "{}"),
                )
            work, provider = ManagedWork(), Provider()
            source = InstalledFixture(work.task_execution("demo", "2"))
            app = TaskSessionApplication(
                cast(WorkAPI, work), cast(SessionProvider, provider),
                TaskSessionRepository(factory=storage.relational),
                actor=lambda: TaskSessionActor(
                    "alice", allowed_projects=("demo",),
                    permissions=frozenset({"runtime.workbench"})),
                execution_support=source,
            )
            pending = app.start("demo", "2", "pending", provider_agent_ref="agent-1",
                                provider_host_ref="host-1", workspace="/workspace",
                                dispatch_initial=False)
            old = pending["binding"]["collaboration_policy"]["worker_admission"]
            source.revision = "2"
            activated = app.activate(pending["binding"]["binding_id"])
            policy = activated["binding"]["collaboration_policy"]
            self.assertEqual(policy["worker_admission"], old)
            self.assertEqual(policy["activation_worker_admission"]["authority_revision"], "2")
            self.assertEqual(provider.created, 1)
