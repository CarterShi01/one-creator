"""Parent-native Journal/SQL proof; Kanboard, content and Session I/O are simulated."""

import json
import sqlite3
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import contexture
from contexture.application.managed import GraphOwner
from contexture.application.managed_releases import (
    PROJECTION_NAME,
    ReleaseIntentCoordinator,
    release_projection,
)
from contexture.application.managed_runtime import ManagedRuntime
from contexture.application.managed_serving import LocalServingCoordinator
from contexture.core.graph.policy import AdmissionDecision
from contexture.server.managed_journal import FileJournal

from automation.application import TaskAutomationApplication
from automation.domain import AutomationAttemptBinding
from automation.repository import AutomationAttemptRepository
from hands.task_sessions.application import TaskSessionActor, TaskSessionApplication
from hands.task_sessions.domain import TaskSessionBinding
from hands.task_sessions.repository import TaskSessionRepository
from oc_app.bootstrap.graph_native import NativeGraphProvider
from oc_app.bootstrap.graph_team import CatalogEvidence
from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.work.adapters import ObjectDbPlanReceiptRepository
from oc_app.modules.work.application import WorkActor, WorkApplication
from oc_app.platform.http.operations import execute_operation, operation_scope
from oc_app.tests.check_work_planning import IdempotentMemoryStore
from oc_app.tests.content_fixture import content_fixture
from oc_app.tests.test_graph_bootstrap import LATER
from oc_app.tests.test_graph_native import GENERATION_ONE, GENERATION_TWO
from oc_app.tests.test_graph_team import fixture
from oc_app.tests.test_work_graph_versions import port


class NativeWorkGraphVersionTests(unittest.IsolatedAsyncioTestCase):
    async def test_journal_two_generations_exact_work_review_and_frozen_sql_refusal(self):
        _, bridge, initial, catalog, evidence, host, team = fixture()
        current = lambda: CatalogEvidence(
            evidence.value.context, evidence.value.selection,
        )
        schema = json.loads((
            Path(contexture.__file__).parent.parent
            / "spec/managed/schemas/managed.schema.json"
        ).read_text())

        class Authority:
            async def verify(self, request):
                return AdmissionDecision(
                    True, host.current().authority_revision,
                    frozenset(request.current_index.definition.nodes),
                )

        with (
            tempfile.TemporaryDirectory(prefix="oc-work-version-native-") as directory,
            content_fixture(directory) as content,
            FileJournal.open(Path(directory) / "journal", schema=schema) as journal,
        ):
            database = Path(directory) / "object.db"
            storage = storage_runtime(database)
            storage.initialize()
            with storage.relational.transaction() as connection:
                self.assertEqual(connection.execute("PRAGMA foreign_keys").fetchone()[0], 1)
                connection.execute(
                    "INSERT INTO project("
                    "slug,owner_ref,status,exposure,revision,created_at,updated_at,doc) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    (
                        "project", "principal://actor", "active", "private", 1,
                        "2026-11-07T00:00:00Z", "2026-11-07T00:00:00Z", "{}",
                    ),
                )
            attempts = AutomationAttemptRepository(database)
            bindings = TaskSessionRepository(database)
            receipts = ObjectDbPlanReceiptRepository(database)
            store = IdempotentMemoryStore()
            work = WorkApplication(
                store, actor=lambda: WorkActor("actor", allowed_projects=("project",)),
                project_lookup=lambda slug: {"slug": slug},
                context_storage=content.tasks, team=team, plan_receipts=receipts,
                clock=lambda: "2026-11-07T00:00:00Z",
            )
            calls = []

            def forbidden(*args, **kwargs):
                calls.append((args, kwargs))
                raise AssertionError("Provider admission was too late")

            sessions = TaskSessionApplication(
                port(work), port(SimpleNamespace(
                    name="observed-test-provider", find_session_by_intent=forbidden,
                    create_session=forbidden, ensure_initial_message=forbidden,
                    get_session=forbidden, get_session_usage=forbidden,
                )), bindings,
                actor=lambda: TaskSessionActor(
                    "actor", allowed_projects=("project",),
                    permissions=frozenset({"runtime.workbench"}),
                ),
            )
            automation = TaskAutomationApplication(
                port(work), sessions, attempts, resource_resolver=forbidden,
                agent_resolver=forbidden, host_probe=forbidden,
            )
            owner = GraphOwner(
                journal, identities=host, admission=host, authority_fence=host,
                approvals=host, clock=lambda: "2026-11-06T00:00:00Z",
                projections={PROJECTION_NAME: release_projection()},
            )
            owner.commit_bootstrap(owner.preview_bootstrap({
                "schema": "contexture.bootstrap/v1",
                "graph_id": "oc.runtime.team-fixture", "expected_revision": "0",
                "seed": {"inline": initial.plan.definition.as_json()},
                "approval_ref": "approved", "idempotency_key": "work-version-seed",
                "reason": "Explicit approved fixture", "correlation_id": "work-version",
            }, expires_at=LATER))
            provider = NativeGraphProvider(graph_id="oc.runtime.team-fixture", bridge=bridge)
            intents = ReleaseIntentCoordinator(owner, manifests=provider)

            def release(epoch):
                snapshot = owner.read("oc.runtime.team-fixture")
                plan = provider.compile(snapshot)
                return intents.request({
                    "schema": "contexture.release-request/v1",
                    "graph_id": "oc.runtime.team-fixture", "target_id": "service",
                    "revision": snapshot.revision,
                    "definition_digest": snapshot.definition_digest,
                    "manifest_digest": plan.manifest.manifest_digest,
                    "expected_desired_epoch": str(epoch),
                    "idempotency_key": "work-version-release-" + str(epoch),
                    "policy": "exact", "reason": "Approved fixture release",
                    "approval_ref": "approved",
                })

            tasks = [{
                "key": "root", "title": "Implement", "outcome": "Implemented",
                "acceptance": ["Tests pass"], "depends_on": [],
                "execution_mode": "automatic",
                "allocation": {
                    "state": "assigned", "rationale": "Reviewed owner",
                    "assignments": [{
                        "profile_ref": "team/worker", "responsibility": "Implement",
                        "participation": "lead",
                    }],
                    "alternatives": [], "capability_gaps": [],
                },
            }]
            async with bridge.channels.lifespan():
                coordinator = LocalServingCoordinator(
                    owner, graph_id="oc.runtime.team-fixture", target_id="service",
                    instance_id="work-version-fixture", boot_id=GENERATION_TWO,
                    provider=provider,
                )
                runtime = ManagedRuntime(
                    coordinator, contexts=host, authority=Authority(),
                    adapters=bridge.execution,
                )
                try:
                    release(0)
                    await coordinator.prepare(
                        attempt_id=GENERATION_ONE, generation_id=GENERATION_ONE,
                    )
                    principal = evidence.value.principal
                    async with catalog.request(runtime, current=current):
                        with operation_scope(principal, catalog.to_thread):
                            first = await execute_operation(
                                principal, lambda: work.validate_plan(
                                    "project", tasks, root_key="root",
                                ),
                            )
                            self.assertTrue(first["valid"], first["problems"])
                            committed = await execute_operation(
                                principal, lambda: work.commit_plan(
                                    "project", tasks, root_key="root",
                                    plan_digest=first["plan_digest"],
                                ),
                            )
                            retried = await execute_operation(
                                principal, lambda: work.commit_plan(
                                    "project", tasks, root_key="root",
                                    plan_digest=first["plan_digest"],
                                ),
                            )
                            self.assertEqual(committed["task_ids"], retried["task_ids"])
                            task_id = committed["root_id"]
                            frozen = await execute_operation(
                                principal, lambda: work.task_execution("project", task_id),
                            )
                            frozen_version = frozen["profile_versions"][0]["graph_version"]
                            self.assertEqual(frozen_version["revision"], "1")
                            self.assertEqual(frozen_version["generation_uuid"], GENERATION_ONE)
                            self.assertEqual(frozen_version["skill_node_ids"], ["skill-id"])
                            with self.assertRaisesRegex(RuntimeError, "unsupported"):
                                await execute_operation(
                                    principal, lambda: automation.begin(
                                        "project", task_id, "1",
                                        flow_run_ref="new-flow", idempotency_key="new-key",
                                    ),
                                )
                            self.assertEqual(attempts.recent(), [])
                            self.assertEqual(bindings.active(), [])

                        old_binding = TaskSessionBinding(
                            binding_id="tsb_" + "b" * 32, project="project",
                            task_id=task_id, provider_session_ref="old-session",
                            origin="automation", idempotency_key="old-key",
                            created_by="actor", created_at="2026-11-06T00:00:00Z",
                        )
                        bindings.put(old_binding)
                        old_attempt = attempts.reserve(AutomationAttemptBinding(
                            attempt_id="pat_" + "a" * 32, project="project",
                            task_id=task_id, task_revision="1",
                            prefect_flow_run_ref="old-flow",
                            task_session_binding_id=old_binding.binding_id,
                            idempotency_key="old-key", created_at="old", updated_at="old",
                        ))
                        with storage.relational.transaction() as connection:
                            self.assertEqual(
                                connection.execute("PRAGMA foreign_key_check").fetchall(), [],
                            )
                        with sqlite3.connect(database) as connection:
                            old_documents = connection.execute(
                                "SELECT doc FROM automation_attempt_binding"
                            ).fetchall(), connection.execute(
                                "SELECT doc FROM task_session_binding"
                            ).fetchall()
                        owner.commit(owner.preview({
                            "schema": "contexture.transaction/v1",
                            "graph_id": "oc.runtime.team-fixture", "base_revision": "1",
                            "idempotency_key": "work-version-rename",
                            "reason": "Approved rename and Skill attachment",
                            "approval_ref": "approved", "correlation_id": "work-version",
                            "commands": [
                                {"op": "rename_node", "node_id": "profile-id",
                                 "new_name": "renamed-worker"},
                                {"op": "create_node", "node": {
                                    "node_id": "extra-id", "kind": "skill", "name": "extra",
                                    "description": "Accepted new Skill",
                                    "instruction_template": {"parts": [
                                        {"kind": "Text", "text": "New reviewed instruction"},
                                    ]},
                                }},
                                {"op": "attach_node", "node_id": "extra-id", "target": {
                                    "parent_id": "profile-id", "slot": "skills", "position": 1,
                                }},
                            ],
                        }, expires_at=LATER))
                        release(1)
                        await coordinator.prepare(
                            attempt_id=GENERATION_TWO, generation_id=GENERATION_TWO,
                        )
                        evidence.value = replace(
                            evidence.value, selection=evidence.value.selection | {"extra-id"},
                        )
                        with operation_scope(principal, catalog.to_thread):
                            retained = await execute_operation(
                                principal, lambda: work.task_execution("project", task_id),
                            )
                            self.assertEqual(retained, frozen)

                    async with catalog.request(runtime, current=current):
                        with operation_scope(principal, catalog.to_thread):
                            with self.assertRaisesRegex(ValueError, "plan_digest"):
                                await execute_operation(
                                    principal, lambda: work.commit_plan(
                                        "project", tasks, root_key="root",
                                        plan_digest=first["plan_digest"],
                                    ),
                                )
                            with self.assertRaisesRegex(RuntimeError, "upgrade_required"):
                                await execute_operation(
                                    principal, lambda: automation.begin(
                                        "project", task_id, "1", flow_run_ref="old-flow",
                                        idempotency_key=old_attempt.idempotency_key,
                                    ),
                                )
                            second = await execute_operation(
                                principal, lambda: work.validate_plan(
                                    "project", tasks, root_key="root",
                                ),
                            )
                            self.assertNotEqual(second["plan_digest"], first["plan_digest"])
                            new_commit = await execute_operation(
                                principal, lambda: work.commit_plan(
                                    "project", tasks, root_key="root",
                                    plan_digest=second["plan_digest"],
                                ),
                            )
                            new_id = new_commit["root_id"]
                            self.assertNotEqual(new_id, task_id)
                            new_material = await execute_operation(
                                principal, lambda: work.task_execution("project", new_id),
                            )
                            new_version = new_material["profile_versions"][0]["graph_version"]
                            self.assertEqual(new_version["revision"], "2")
                            self.assertEqual(new_version["generation_uuid"], GENERATION_TWO)
                            self.assertEqual(
                                set(new_version["skill_node_ids"]), {"skill-id", "extra-id"},
                            )
                            self.assertEqual(
                                second["tasks"][0]["allocation"]["assignments"][0]["profile_ref"],
                                "team/worker",
                            )
                            with self.assertRaisesRegex(RuntimeError, "unsupported"):
                                await execute_operation(
                                    principal, lambda: sessions.start(
                                        "project", new_id, "new-session",
                                        provider_agent_ref="agent", origin="automation",
                                    ),
                                )
                    with sqlite3.connect(database) as connection:
                        after_documents = connection.execute(
                            "SELECT doc FROM automation_attempt_binding"
                        ).fetchall(), connection.execute(
                            "SELECT doc FROM task_session_binding"
                        ).fetchall()
                    self.assertEqual(after_documents, old_documents)
                    self.assertEqual(frozen["profile_versions"][0]["graph_version"], frozen_version)
                    self.assertEqual(calls, [])
                finally:
                    await coordinator.shutdown()
                    owner.close()


if __name__ == "__main__":
    unittest.main()
