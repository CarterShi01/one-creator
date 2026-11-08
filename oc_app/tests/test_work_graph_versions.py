"""In-memory admission contracts; external I/O and Team DTOs are simulated."""

import unittest
from copy import deepcopy
from types import SimpleNamespace
from typing import Any

from automation.application import TaskAutomationApplication
from automation.domain import AutomationAttemptBinding
from hands.task_sessions.application import TaskSessionActor, TaskSessionApplication
from hands.task_sessions.domain import TaskSessionBinding
from hands.task_sessions.version_admission import require_supported_execution
from oc_app.modules.team.api.types import ProfileGraphVersion
from oc_app.modules.work.application import WorkActor, WorkApplication
from oc_app.tests.check_work_planning import IdempotentMemoryStore, Team


def version(revision="1"):
    return ProfileGraphVersion(
        graph_id="oc.runtime.fixture", node_id="profile-id", revision=revision,
        definition_digest="sha256:" + revision * 64,
        manifest_digest="sha256:" + revision * 64,
        generation_uuid="00000000-0000-4000-8000-00000000000" + revision,
        skill_node_ids=("skill-id",),
        reference="team/renamed-builder",
    ).to_dict()


def allocation():
    return {
        "state": "assigned",
        "assignments": [{
            "profile_ref": "team/builder", "responsibility": "Implement",
            "participation": "lead",
        }],
        "alternatives": ["team/architect"], "rationale": "Reviewed owner",
        "capability_gaps": [],
    }


def proposal(value=None):
    return [{
        "key": "root", "title": "Implement", "outcome": "Implemented",
        "acceptance": ["Tests pass"], "depends_on": [], "execution_mode": "automatic",
        "allocation": allocation() if value is None else value,
    }]


def application():
    team = Team()
    team.profiles = deepcopy(Team.profiles)
    team.profiles["builder"]["graph_version"] = version()
    store = IdempotentMemoryStore()
    app = WorkApplication(
        store, actor=lambda: WorkActor("actor", allowed_projects=("demo",)),
        project_lookup=lambda slug: {"slug": slug}, team=team,
    )
    return app, store, team


def published_task(app):
    task = app.create_task(
        "demo", "Implement", allocation=allocation(), execution_mode="automatic",
    )["task"]
    return app._publish_materials("demo", task)


def fail_call(*args, **kwargs):
    raise AssertionError("admission must finish before this effect or Provider read")


def port(value: object) -> Any:
    """Explicit observed-test ports, not production provider capability."""
    return value


class WorkGraphVersionTests(unittest.TestCase):
    def test_normalization_captures_trusted_coordinates_and_stable_business_ref(self):
        app, _, team = application()
        preview = app.validate_plan("demo", proposal(), root_key="root")
        self.assertTrue(preview["valid"], preview["problems"])
        row = preview["tasks"][0]["allocation"]["assignments"][0]
        self.assertEqual(row["profile_ref"], "team/builder")
        self.assertEqual(row["graph_version"], version())
        team.profiles["builder"]["graph_version"]["skill_node_ids"].append("extra")
        self.assertEqual(row["graph_version"]["skill_node_ids"], ["skill-id"])

    def test_author_version_is_not_authority(self):
        app, store, _ = application()
        supplied = allocation()
        supplied["assignments"][0]["graph_version"] = version("2")
        preview = app.validate_plan("demo", proposal(supplied), root_key="root")
        self.assertFalse(preview["valid"])
        self.assertIsNone(preview["plan_digest"])
        self.assertIn("upgrade_required", str(preview["problems"]))
        self.assertEqual(store.rows, {})

    def test_author_null_evidence_cannot_silently_become_static(self):
        app, store, team = application()
        del team.profiles["builder"]["graph_version"]
        supplied = allocation()
        supplied["assignments"][0]["graph_version"] = None
        preview = app.validate_plan("demo", proposal(supplied), root_key="root")
        self.assertFalse(preview["valid"])
        self.assertIsNone(preview["plan_digest"])
        self.assertIn("unsupported", str(preview["problems"]))
        self.assertEqual(store.rows, {})

    def test_missing_null_or_unknown_managed_coordinates_do_not_become_static(self):
        for invalid in (None, {}, {**version(), "unknown": "value"}):
            with self.subTest(invalid=invalid):
                app, _, team = application()
                team.profiles["builder"]["graph_version"] = invalid
                preview = app.validate_plan("demo", proposal(), root_key="root")
                self.assertFalse(preview["valid"])
                self.assertIsNone(preview["plan_digest"])

    def test_static_allocation_and_execution_wire_are_unchanged(self):
        app, _, team = application()
        del team.profiles["builder"]["graph_version"]
        preview = app.validate_plan("demo", proposal(), root_key="root")
        self.assertEqual(preview["tasks"][0]["allocation"], allocation())
        task = published_task(app)
        descriptor = app.task_execution("demo", task["id"])
        self.assertEqual(descriptor["schema_version"], "oc.task-execution-descriptor/1")
        self.assertNotIn("profile_versions", descriptor)
        self.assertNotIn("allocation_digest", descriptor)
        require_supported_execution(descriptor)

    def test_new_version_changes_digest_and_old_exact_commit_has_no_writes(self):
        app, store, team = application()
        first = app.validate_plan("demo", proposal(), root_key="root")
        frozen = deepcopy(first)
        team.profiles["builder"]["graph_version"] = version("2")
        second = app.validate_plan("demo", proposal(), root_key="root")
        self.assertNotEqual(first["plan_digest"], second["plan_digest"])
        with self.assertRaisesRegex(ValueError, "plan_digest"):
            app.commit_plan(
                "demo", proposal(), plan_digest=first["plan_digest"], root_key="root",
            )
        self.assertEqual(store.rows, {})
        self.assertEqual(first, frozen)

    def test_material_descriptor_pins_digest_and_detaches_coordinates(self):
        app, _, team = application()
        task = published_task(app)
        descriptor = app.task_execution("demo", task["id"])
        self.assertEqual(descriptor["schema_version"], "oc.task-execution-descriptor/2")
        self.assertEqual(descriptor["allocation_digest"], task["allocation_digest"])
        self.assertEqual(descriptor["profile_versions"][0]["graph_version"], version())
        team.profiles["builder"]["graph_version"] = version("2")
        self.assertEqual(descriptor["profile_versions"][0]["graph_version"], version())
        with self.assertRaisesRegex(RuntimeError, "upgrade_required"):
            app.task_execution("demo", task["id"])

    def test_old_material_publication_cannot_silently_adopt(self):
        app, store, team = application()
        task = app.create_task(
            "demo", "Implement", allocation=allocation(), execution_mode="automatic",
        )["task"]
        before = deepcopy(store.rows)
        team.profiles["builder"]["graph_version"] = version("2")
        with self.assertRaisesRegex(RuntimeError, "upgrade_required"):
            app._publish_materials("demo", task)
        self.assertEqual(store.rows, before)

    def test_upgrade_requires_reviewed_new_allocation_and_current_task_revision(self):
        app, store, team = application()
        task = published_task(app)
        before = deepcopy(store.rows)
        team.profiles["builder"]["graph_version"] = version("2")
        for supplied, revision in (
            (allocation(), None),
            (allocation(), task["revision"]),
            (allocation(), "stale"),
        ):
            with self.subTest(revision=revision):
                with self.assertRaisesRegex(ValueError, "upgrade_required"):
                    app.update_task(
                        "demo", task["id"], allocation=supplied,
                        expected_revision=revision,
                    )
                self.assertEqual(store.rows, before)
        reviewed = app.validate_plan("demo", proposal(), root_key="root")
        updated = app.update_task(
            "demo", task["id"], allocation=reviewed["tasks"][0]["allocation"],
            expected_revision=task["revision"],
        )["task"]
        self.assertNotEqual(updated["allocation_digest"], task["allocation_digest"])
        self.assertEqual(task["allocation"]["assignments"][0]["graph_version"], version())
        self.assertEqual(
            app.task_execution("demo", task["id"])["profile_versions"][0]["graph_version"],
            version("2"),
        )

    def test_missing_approved_pin_cannot_adopt_managed_profile(self):
        app, store, _ = application()
        task = published_task(app)
        del store.rows["demo"][task["id"]]["allocation"]["assignments"][0]["graph_version"]
        before = deepcopy(store.rows)
        with self.assertRaisesRegex(RuntimeError, "upgrade_required"):
            app.task_execution("demo", task["id"])
        self.assertEqual(store.rows, before)

    def test_corrupt_digest_is_rejected(self):
        app, store, _ = application()
        task = published_task(app)
        store.rows["demo"][task["id"]]["allocation_digest"] = "forged"
        with self.assertRaisesRegex(RuntimeError, "digest"):
            app.task_execution("demo", task["id"])

    def test_domain_permission_is_rechecked_independently(self):
        app, _, _ = application()
        task = published_task(app)

        def denied(project, action):
            raise PermissionError("Project action revoked")

        app.access_authorize = denied
        with self.assertRaisesRegex(PermissionError, "revoked"):
            app.task_execution("demo", task["id"])

    def test_automation_refuses_before_resource_provider_reservation_or_task_move(self):
        app, store, _ = application()
        task = published_task(app)
        before = deepcopy(store.rows)
        automation = TaskAutomationApplication(
            port(app), port(SimpleNamespace(start=fail_call)),
            port(SimpleNamespace(by_key=lambda key: None, reserve=fail_call)),
            resource_resolver=fail_call, host_probe=fail_call, agent_resolver=fail_call,
        )
        with self.assertRaisesRegex(RuntimeError, "unsupported"):
            automation.plan("demo", app.get_task("demo", task["id"]))
        with self.assertRaisesRegex(RuntimeError, "unsupported"):
            automation.begin(
                "demo", task["id"], task["revision"],
                flow_run_ref="flow", idempotency_key="key",
            )
        self.assertEqual(store.rows, before)

    def test_existing_unversioned_attempt_cannot_adopt_and_is_not_rewritten(self):
        app, store, _ = application()
        task = published_task(app)
        store.rows["demo"][task["id"]]["status"] = "running"
        old = AutomationAttemptBinding(
            attempt_id="pat_" + "a" * 32, project="demo", task_id=task["id"],
            task_revision=task["revision"], prefect_flow_run_ref="flow",
            task_session_binding_id="tsb_" + "b" * 32,
            idempotency_key="key", created_at="now", updated_at="now",
        )
        frozen = old.model_dump_json()
        automation = TaskAutomationApplication(
            port(app), port(SimpleNamespace(get=fail_call)),
            port(SimpleNamespace(by_key=lambda key: old)), resource_resolver=fail_call,
        )
        with self.assertRaisesRegex(RuntimeError, "unsupported"):
            automation.begin(
                "demo", task["id"], task["revision"],
                flow_run_ref="flow", idempotency_key="key",
            )
        self.assertEqual(old.model_dump_json(), frozen)
        self.assertIsNone(old.execution_policy)

    def test_task_session_refuses_before_context_or_provider_effects(self):
        app, store, _ = application()
        task = published_task(app)
        app.context_storage = SimpleNamespace(prepare=fail_call)
        before = deepcopy(store.rows)
        sessions = TaskSessionApplication(
            port(app),
            port(SimpleNamespace(name="observed-test-provider", create_session=fail_call)),
            port(SimpleNamespace(by_key=fail_call)),
            actor=lambda: TaskSessionActor(
                "actor", allowed_projects=("demo",),
                permissions=frozenset({"runtime.workbench"}),
            ),
        )
        with self.assertRaisesRegex(RuntimeError, "unsupported"):
            sessions.start(
                "demo", task["id"], "key", provider_agent_ref="agent",
                origin="automation",
            )
        self.assertEqual(store.rows, before)

    def test_frozen_session_evidence_cannot_become_static_on_continue(self):
        binding = TaskSessionBinding(
            binding_id="tsb_" + "a" * 32, project="demo", task_id="1",
            provider_session_ref="session", origin="automation",
            collaboration_policy={"execution": {
                "schema_version": "oc.task-execution-descriptor/2",
                "profile_versions": [{"graph_version": version()}],
            }},
            idempotency_key="key", created_by="actor", created_at="now",
        )
        before = binding.model_dump_json()
        sessions = TaskSessionApplication(
            port(SimpleNamespace(task_execution=fail_call)),
            port(SimpleNamespace(name="observed-test-provider", ensure_message=fail_call)),
            port(SimpleNamespace(get=lambda key: binding)),
            actor=lambda: TaskSessionActor(
                "actor", allowed_projects=("demo",),
                permissions=frozenset({"runtime.workbench"}),
            ),
        )
        with self.assertRaisesRegex(RuntimeError, "unsupported"):
            sessions.continue_automatic(binding.binding_id, "continue", "delivery")
        self.assertEqual(binding.model_dump_json(), before)

    def test_unknown_or_incomplete_managed_descriptor_is_not_static(self):
        for descriptor in (
            {"schema_version": "oc.task-execution-descriptor/999"},
            {"schema_version": "oc.task-execution-descriptor/2"},
            {"profile_versions": []},
        ):
            with (
                self.subTest(descriptor=descriptor),
                self.assertRaisesRegex(RuntimeError, "unsupported"),
            ):
                require_supported_execution(descriptor)

    def test_resume_return_retry_and_completion_refuse_before_effects(self):
        app, store, _ = application()
        task = published_task(app)
        store.rows["demo"][task["id"]]["status"] = "blocked"
        attempt = AutomationAttemptBinding(
            attempt_id="pat_" + "a" * 32, project="demo", task_id=task["id"],
            task_revision=task["revision"], prefect_flow_run_ref="flow",
            task_session_binding_id="tsb_" + "b" * 32, outcome="blocked",
            idempotency_key="key", created_at="now", updated_at="now",
        )
        before = deepcopy(store.rows)
        frozen = attempt.model_dump_json()
        repository = SimpleNamespace(
            get=lambda key: attempt, list=lambda *args, **kwargs: [attempt],
            update_control=fail_call, update_outcome=fail_call,
        )
        automation = TaskAutomationApplication(
            port(app), port(SimpleNamespace(get=fail_call)), port(repository),
            resume_flow=fail_call, resource_resolver=fail_call,
        )
        for action in (
            lambda: automation.resume(attempt.attempt_id),
            lambda: automation.complete(attempt.attempt_id),
            lambda: automation.retry(attempt.attempt_id, 1, task["revision"]),
        ):
            with self.assertRaisesRegex(RuntimeError, "unsupported"):
                action()
        human = attempt.model_copy(update={"control_mode": "human_control"})
        repository.get = lambda key: human
        with self.assertRaisesRegex(RuntimeError, "unsupported"):
            automation.return_control(human.attempt_id, 1)
        self.assertEqual(store.rows, before)
        self.assertEqual(attempt.model_dump_json(), frozen)


if __name__ == "__main__":
    unittest.main()
