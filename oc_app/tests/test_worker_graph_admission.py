"""Explicit test-owned worker evidence; no deployed installation is asserted."""

import copy
import hashlib
import json
import unittest
from contextlib import contextmanager
from dataclasses import replace
from threading import RLock
from typing import cast
from unittest.mock import patch

from contexture.core.graph.references import ManagedReference

from automation.application import TaskAutomationApplication
from automation.repository import AutomationAttemptRepository
from hands.task_sessions.application import (
    SessionProvider,
    TaskSessionActor,
    TaskSessionApplication,
)
from hands.task_sessions.repository import TaskSessionRepository
from hands.task_sessions.version_admission import (
    VerifiedWorkerCapability,
    WorkerSelection,
    _digest,
    execution_subject,
)
from oc_app.modules.work.api import WorkAPI
from oc_app.tests.check_task_automation import Repository as AttemptRows
from oc_app.tests.check_task_automation import Work as BaseWork
from oc_app.tests.check_task_sessions import Provider, Repository

GENERATION = "00000000-0000-4000-8000-000000000001"


def profile_version(revision="1"):
    generation = GENERATION[:-1] + revision
    return {
        "graph_id": "oc.runtime.fixture", "node_id": "profile-id", "revision": revision,
        "definition_digest": "sha256:" + revision * 64,
        "manifest_digest": "sha256:" + "a" * 64,
        "generation_uuid": generation, "skill_node_ids": ["skill-id"],
        "reference": str(ManagedReference("oc.runtime.fixture", generation, "profile-id")),
    }


class ManagedWork(BaseWork):
    def __init__(self):
        super().__init__()
        self.prepared = 0
        self.install("1")

    def install(self, revision):
        allocation = {"assignments": [{
            "profile_ref": "profile://worker", "participation": "executor",
            "graph_version": profile_version(revision),
        }]}
        self.task["allocation"] = allocation
        self.task["allocation_digest"] = hashlib.sha256(json.dumps(
            allocation, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode()).hexdigest()

    def get_task(self, project, task_id):
        return copy.deepcopy(super().get_task(project, task_id))

    def prepare_context(self, project, task_id):
        self.prepared += 1
        return {"context_ref": self.task["context_ref"]}


class InstalledFixture:
    """An independent fixture installation inventory, never an author assertion."""

    def __init__(self, execution):
        self.worker = WorkerSelection("omnigent", "agent-1", "host-1")
        self.installed = _digest(execution_subject(execution)["profile_versions"])
        self.artifact = "sha256:" + "b" * 64
        self.revision = "1"
        self.allowed = True
        self.lock = RLock()
        self.checked = 0
        self.holds = 0

    def verify(self, worker, subject):
        self.checked += 1
        if (not self.allowed or worker != self.worker
                or _digest(subject["profile_versions"]) != self.installed):
            raise RuntimeError("unsupported: fixture worker does not have the exact installed graph")
        return VerifiedWorkerCapability(
            worker, _digest(subject), "sha256:" + "c" * 64, self.artifact, self.revision,
        )

    @contextmanager
    def hold(self, capability):
        with self.lock:
            if not self.allowed or capability.authority_revision != self.revision:
                raise RuntimeError("unsupported: worker evidence revoked")
            self.holds += 1
            yield
            if not self.allowed or capability.authority_revision != self.revision:
                raise RuntimeError("unsupported: worker evidence revoked")


def fixture():
    work, provider, rows = ManagedWork(), Provider(), Repository()
    source = InstalledFixture(work.task_execution("demo", "2"))
    actor = TaskSessionActor("alice", allowed_projects=("demo",),
                             permissions=frozenset({"runtime.workbench"}))
    app = TaskSessionApplication(
        cast(WorkAPI, work), cast(SessionProvider, provider), cast(TaskSessionRepository, rows),
        actor=lambda: actor, clock=lambda: "2026-11-07T00:00:00Z",
        execution_support=source, session_owner=lambda _actor, _session: True,
    )
    return work, provider, rows, source, app


def start(app, key="start"):
    return app.start("demo", "2", key, provider_agent_ref="agent-1",
                     provider_host_ref="host-1", workspace="/workspace", origin="automation")


def stored_policy(rows, binding_id) -> dict:
    binding = rows.get(binding_id)
    assert binding is not None
    assert isinstance(binding.collaboration_policy, dict)
    return binding.collaboration_policy


class WorkerGraphAdmissionTests(unittest.TestCase):
    def test_unconfigured_provider_still_refuses_before_effects(self):
        work, provider, rows, _source, app = fixture()
        app.execution_support = None
        with self.assertRaisesRegex(RuntimeError, "unsupported"):
            start(app)
        self.assertEqual((work.prepared, provider.created, len(rows.rows)), (0, 0, 0))

    def test_exact_trusted_support_freezes_versions_and_delivers_returned_refs(self):
        work, provider, rows, source, app = fixture()
        result = start(app)
        policy = result["binding"]["collaboration_policy"]
        self.assertEqual(policy["execution"], work.task_execution("demo", "2"))
        self.assertEqual(policy["worker_admission"]["agent_ref"], "agent-1")
        self.assertEqual(policy["worker_admission"]["artifact_digest"], source.artifact)
        assert provider.last_intent is not None
        self.assertIn(profile_version()["reference"], provider.last_intent.initial_message)
        self.assertEqual(len(rows.rows), 1)
        self.assertGreater(source.holds, 0)

    def test_wrong_worker_or_installed_version_refuses_before_preparation(self):
        for changed in ("worker", "version"):
            with self.subTest(changed=changed):
                work, provider, rows, source, app = fixture()
                if changed == "worker":
                    source.worker = WorkerSelection("omnigent", "different-agent", "host-1")
                else:
                    source.installed = "sha256:" + "0" * 64
                with self.assertRaisesRegex(RuntimeError, "unsupported"):
                    start(app)
                self.assertEqual((work.prepared, provider.created, len(rows.rows)), (0, 0, 0))

    def test_author_dict_cannot_replace_a_verified_capability(self):
        work, provider, _rows, source, app = fixture()
        with (patch.object(source, "verify", return_value={"supported": True}),
              self.assertRaisesRegex(RuntimeError, "unsupported")):
            start(app)
        self.assertEqual((work.prepared, provider.created), (0, 0))

    def test_pending_managed_binding_preserves_versions_before_activation(self):
        work, provider, rows, source, app = fixture()
        result = app.start("demo", "2", "pending", provider_agent_ref="agent-1",
                           provider_host_ref="host-1", workspace="/workspace",
                           dispatch_initial=False)
        self.assertEqual(result["binding"]["collaboration_state"], "pending")
        binding = rows.get(result["binding"]["binding_id"])
        assert binding is not None
        self.assertIsNotNone(stored_policy(rows, binding.binding_id)["worker_admission"])
        activated = app.activate(binding.binding_id)
        self.assertEqual(activated["binding"]["collaboration_state"], "active")
        self.assertEqual(provider.created, 1)
        self.assertEqual(work.prepared, 2)
        self.assertGreater(source.checked, 1)

    def test_revoked_evidence_refuses_continuation_without_delivery(self):
        _work, provider, _rows, source, app = fixture()
        binding_id = start(app)["binding"]["binding_id"]
        source.allowed = False
        count = len(provider.deliveries)
        with self.assertRaisesRegex(RuntimeError, "unsupported"):
            app.continue_automatic(binding_id, "continue", "new-delivery")
        self.assertEqual(len(provider.deliveries), count)

    def test_changed_allocation_requires_new_session_and_preserves_old_record(self):
        work, provider, rows, source, app = fixture()
        old = start(app)["binding"]
        frozen = copy.deepcopy(stored_policy(rows, old["binding_id"]))
        work.install("2")
        source.installed = _digest(execution_subject(work.task_execution("demo", "2"))["profile_versions"])
        with self.assertRaisesRegex(RuntimeError, "upgrade_required"):
            app.continue_automatic(old["binding_id"], "continue", "new-delivery")
        new = start(app, "new-reviewed-allocation")
        self.assertNotEqual(new["binding"]["binding_id"], old["binding_id"])
        self.assertEqual(stored_policy(rows, old["binding_id"]), frozen)
        self.assertEqual(provider.created, 2)

    def test_installed_artifact_change_does_not_rewrite_old_execution(self):
        _work, provider, rows, source, app = fixture()
        old = start(app)["binding"]
        frozen = copy.deepcopy(stored_policy(rows, old["binding_id"]))
        source.artifact = "sha256:" + "d" * 64
        with self.assertRaisesRegex(RuntimeError, "upgrade_required"):
            app.continue_automatic(old["binding_id"], "continue", "new-delivery")
        self.assertEqual(stored_policy(rows, old["binding_id"]), frozen)
        self.assertEqual(provider.created, 1)

    def test_provider_session_identity_mismatch_refuses_message(self):
        _work, provider, rows, _source, app = fixture()
        old = start(app)["binding"]
        key = old["provider_session_ref"]
        provider.sessions[key] = replace(provider.sessions[key], agent_ref="another-agent")
        count = len(provider.deliveries)
        with self.assertRaisesRegex(RuntimeError, "unsupported"):
            app.continue_automatic(old["binding_id"], "continue", "new-delivery")
        self.assertEqual(len(provider.deliveries), count)
        self.assertEqual(len(rows.rows), 1)

    def test_response_loss_after_creation_recovers_same_session(self):
        _work, provider, rows, _source, app = fixture()
        with (patch.object(provider, "ensure_initial_message", side_effect=OSError("lost response")),
              self.assertRaises(OSError)):
            start(app)
        self.assertEqual(len(rows.rows), 0)
        recovered = start(app)
        self.assertTrue(recovered["deduped"])
        self.assertEqual((provider.created, len(rows.rows)), (1, 1))

    def test_lifecycle_revision_change_does_not_upgrade_profile(self):
        work, provider, _rows, _source, app = fixture()
        original = start(app)["binding"]
        work.task["revision"] = "8"
        self.assertEqual(start(app)["binding"], original)
        self.assertEqual(provider.created, 1)

    def test_automatic_attempt_freezes_same_worker_as_session(self):
        work, provider, rows, source, sessions = fixture()
        attempts = AttemptRows()
        app = TaskAutomationApplication(
            cast(WorkAPI, work), sessions, cast(AutomationAttemptRepository, attempts),
            resource_resolver=lambda *_: {
                "runner_ref": "runner-1", "revision": 1, "machine_ref": "machine://beijing",
                "agent_ref": "agent://agent-1", "workspace": "/workspace",
                "resolved_assignee": "worker", "resolved_hand": "pi",
                "compatible_harnesses": ["pi"],
                "project_workspace": {
                    "revision": 1, "machine_ref": "machine://beijing", "workspace": "/workspace",
                },
            },
            workspace_resolver=lambda _: {
                "revision": 1, "machine_ref": "machine://beijing", "workspace": "/workspace",
            },
            host_resolver=lambda _: "host-1",
            agent_resolver=lambda _: {
                "ref": "agent-1", "harness": "pi", "availability": "ready",
            },
            host_probe=lambda _: {"ref": "host-1", "online": True, "configured_harnesses": ["pi"]},
        )
        plan = app.plan("demo", work.get_task("demo", "2"))
        self.assertIn("worker_admission", plan["dispatch_policy"])
        result = app.begin("demo", "2", "7", flow_run_ref="flow-1", idempotency_key="attempt")
        self.assertEqual(
            result["attempt"]["execution_policy"]["worker_admission"],
            result["binding"]["collaboration_policy"]["worker_admission"],
        )
        self.assertEqual(len(attempts.rows), 1)
        self.assertEqual(len(rows.rows), 1)
        self.assertEqual(provider.created, 1)
        self.assertGreater(source.holds, 1)

    def test_active_activation_rechecks_revoked_installation(self):
        _work, provider, _rows, source, app = fixture()
        old = start(app)["binding"]
        source.allowed = False
        count = len(provider.deliveries)
        with self.assertRaisesRegex(RuntimeError, "unsupported"):
            app.activate(old["binding_id"])
        self.assertEqual(len(provider.deliveries), count)

    def test_same_key_cannot_silently_select_another_managed_agent(self):
        _work, provider, _rows, _source, app = fixture()
        start(app)
        with self.assertRaisesRegex(RuntimeError, "idempotency_conflict"):
            app.start("demo", "2", "start", provider_agent_ref="another-agent",
                      provider_host_ref="host-1", workspace="/workspace")
        self.assertEqual(provider.created, 1)

    def test_managed_attach_without_evidence_refuses_before_session_lookup(self):
        work, provider, _rows, _source, app = fixture()
        app.execution_support = None
        with (patch.object(provider, "get_session", side_effect=AssertionError("too late")),
              self.assertRaisesRegex(RuntimeError, "unsupported")):
            app.attach("demo", "2", "existing", "attach")
        self.assertEqual(work.prepared, 0)
