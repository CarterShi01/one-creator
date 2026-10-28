"""Repeated Copilot HITL waits use real Prefect orchestration, never live services."""
from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from prefect import flow
from prefect.client.orchestration import PrefectClient
from prefect.exceptions import Pause
from prefect.server.api.server import create_app
from prefect.server.database.dependencies import provide_database_interface, temporary_database_interface
from prefect.settings import (
    PREFECT_API_KEY, PREFECT_API_URL, PREFECT_SERVER_ANALYTICS_ENABLED,
    PREFECT_SERVER_DATABASE_CONNECTION_URL, temporary_settings,
)
from prefect.states import Running, Suspended

from automation import TaskAutomationApplication
from automation.policies.execution import human_wait_key
from automation.prefect_flows import TAG, _suspend_human_wait, execute_task, reconcile_human_waits
from oc_app.tests.check_task_automation import Repository, Sessions, Work


def session(*refs):
    return {"ref": "copilot-session", "harness": "copilot", "status": "running",
            "pending_elicitations": len(refs), "pending_elicitation_refs": list(refs)}


def context(state_id):
    return SimpleNamespace(flow_run=SimpleNamespace(
        id="00000000-0000-0000-0000-000000000128", state=SimpleNamespace(
            id=state_id, type="RUNNING"), run_count=1,
    ))


class HumanWaitPolicyTests(unittest.TestCase):
    def test_identity_is_order_independent_and_scoped(self):
        one = human_wait_key("pat-1", session("a", "b"), running_state_id="state-1")
        self.assertEqual(one, human_wait_key("pat-1", session("b", "a", "a"), running_state_id="state-1"))
        for attempt, observed, state in [
            ("pat-1", session("b"), "state-1"),
            ("pat-1", session("a", "b"), "state-2"),
            ("pat-2", session("a", "b"), "state-1"),
            ("pat-1", {**session("a", "b"), "ref": "other-session"}, "state-1"),
        ]:
            self.assertNotEqual(one, human_wait_key(attempt, observed, running_state_id=state))

    def test_missing_or_malformed_identity_fails_closed(self):
        for refs in [[], [""], [None], ["a", " "], "not-a-list"]:
            with self.subTest(refs=refs), self.assertRaises(RuntimeError):
                human_wait_key("pat-1", {**session(), "pending_elicitation_refs": refs}, running_state_id="state")
        for observed, state in [({**session("a"), "ref": ""}, "state"), (session("a"), "")]:
            with self.assertRaises(ValueError):
                human_wait_key("pat-1", observed, running_state_id=state)

    def test_duplicate_suspend_noop_does_not_fall_through(self):
        with patch("automation.prefect_flows.get_run_context", return_value=context("state-1")), patch(
            "automation.prefect_flows.suspend_flow_run", return_value=None
        ) as suspend:
            with self.assertRaisesRegex(RuntimeError, "without suspending"):
                _suspend_human_wait("pat-1", session("a"))
        suspend.assert_called_once()
        self.assertEqual(suspend.call_args.kwargs["key"], human_wait_key(
            "pat-1", session("a"), running_state_id="state-1"))

    def test_unknown_prefect_running_state_cannot_suspend(self):
        with patch("automation.prefect_flows.get_run_context", return_value=context(None)), patch(
            "automation.prefect_flows.suspend_flow_run"
        ) as suspend:
            with self.assertRaisesRegex(RuntimeError, "RUNNING state"):
                _suspend_human_wait("pat-1", session("a"))
        suspend.assert_not_called()

    def test_same_copilot_attempt_survives_two_waits_and_early_resume(self):
        work, sessions, repository = Work(), Sessions(), Repository()
        work.task["assignee"] = "copilot-operator"
        work.task["execution"]["hand"] = "copilot"
        sessions.status = "running"
        app = TaskAutomationApplication(
            work, sessions, repository, clock=lambda: "2026-10-28T00:00:00Z",
            resource_resolver=lambda project, assignee, hand: {
                "runner_ref": "copilot-runner", "revision": 1,
                "machine_ref": "machine://fixture", "agent_ref": "agent://copilot",
                "resolved_assignee": assignee, "resolved_hand": hand,
                "compatible_harnesses": ["copilot"],
                "project_workspace": {"revision": 1, "machine_ref": "machine://fixture",
                                      "workspace": "/neutral/fixture"},
            },
            host_resolver=lambda machine: "host-1",
            agent_resolver=lambda ref: {"ref": ref, "harness": "copilot"},
            host_probe=lambda ref: {"ref": ref, "online": True, "configured_harnesses": ["copilot"]},
        )
        app.messages = Mock()
        keys = []

        def suspend(**kwargs):
            keys.append(kwargs["key"])
            raise Pause()

        def execute(state):
            with patch("oc_app.bootstrap.storage.configure_storage", return_value=(None, SimpleNamespace(check=lambda: None))), patch(
                "automation.prefect_flows.build_automation_application", return_value=app
            ), patch("automation.prefect_flows.get_run_context", return_value=context(state)), patch(
                "automation.prefect_flows.suspend_flow_run", side_effect=suspend
            ), patch("automation.prefect_flows.time.sleep", side_effect=AssertionError("waiting must suspend, not spin")):
                return execute_task.fn("demo", "2", "7", "copilot-hitl-fixture")

        sessions.pending, sessions.pending_refs = 1, ["approval-1"]
        for state, refs in [("state-1", ["approval-1"]),
                            ("early-resume-state", ["approval-1"]),
                            ("state-2", ["approval-2"])]:
            sessions.pending_refs = refs
            with self.assertRaises(Pause):
                execute(state)
            self.assertEqual(work.task["status"], "blocked")
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(sessions.started, 1)
        self.assertEqual(len(repository.rows), 1)
        self.assertEqual(next(iter(repository.rows.values())).resolved_agent_harness, "copilot")
        sessions.pending, sessions.pending_refs, sessions.status = 0, [], "idle"
        sessions.total_tokens = 20
        work.evidence = True
        result = execute("completion-state")
        self.assertEqual(result["attempt"]["outcome"], "succeeded")
        self.assertEqual(result["task"]["status"], "done")
        self.assertEqual(sessions.started, 1)

    def test_reconciler_does_not_claim_rejected_resume_or_touch_running_ghost(self):
        self._check_reconcile("running", "REJECT", resumed=0, rejected=1)

    def test_reconciler_resolves_only_an_accepted_resume(self):
        self._check_reconcile("running", "ACCEPT", resumed=1, rejected=0)

    def test_reconciler_rechecks_takeover_before_resume(self):
        self._check_reconcile("human_control", "ACCEPT", resumed=0, rejected=0)

    def test_reconciler_keeps_pending_approval_paused(self):
        self._check_reconcile("waiting_human", "ACCEPT", resumed=0, rejected=0)

    def _check_reconcile(self, signal, status, *, resumed, rejected):
        run_id = uuid4()
        attempt = SimpleNamespace(attempt_id="attempt", task_session_binding_id="binding",
                                  control_mode="automation_control")
        repository = SimpleNamespace(by_flow_run=lambda ref: attempt, recent=lambda **kwargs: [])
        reporter = Mock()
        app = SimpleNamespace(repository=repository, messages=reporter,
                              observe=lambda ref: {"signal": signal, "session": session()})
        client = Mock()
        client.__enter__ = Mock(return_value=client)
        client.__exit__ = Mock(return_value=False)
        client.read_flow_runs.return_value = [SimpleNamespace(id=run_id, tags=[TAG])]
        client.resume_flow_run.return_value = SimpleNamespace(status=status)
        with patch("oc_app.bootstrap.storage.configure_storage", return_value=(None, SimpleNamespace(check=lambda: None))), patch(
            "automation.prefect_flows.build_automation_application", return_value=app
        ), patch("automation.prefect_flows.get_client", return_value=client):
            result = reconcile_human_waits.fn()
        self.assertEqual(result["resumed"], resumed)
        self.assertEqual(result["resume_rejected"], rejected)
        self.assertEqual(reporter.resolve_waiting.call_count, resumed)
        self.assertEqual(client.resume_flow_run.call_count, resumed + rejected)
        self.assertEqual(reporter.waiting.call_count, int(signal == "waiting_human"))
        filters = client.read_flow_runs.call_args.kwargs["flow_run_filter"]
        self.assertEqual([str(getattr(v, "value", v)) for v in filters.state.type.any_], [
            "SCHEDULED", "PENDING", "RUNNING", "PAUSED",
        ])
        client.set_flow_run_state.assert_not_called()

    def test_dependency_change_on_resume_does_not_observe_or_complete(self):
        app = Mock()
        app.begin.return_value = {"signal": "running", "task": {"status": "blocked"},
                                  "attempt": {"attempt_id": "attempt"}}
        app.resume.return_value = {"signal": "stale"}
        with patch("oc_app.bootstrap.storage.configure_storage", return_value=(None, SimpleNamespace(check=lambda: None))), patch(
            "automation.prefect_flows.build_automation_application", return_value=app
        ), patch("automation.prefect_flows.get_run_context", return_value=context("state")):
            self.assertEqual(execute_task.fn("demo", "2", "7", "key"), {"signal": "stale"})
        app.observe.assert_not_called()
        app.complete.assert_not_called()
        app.messages.resolve_waiting.assert_not_called()


@flow(name="oc-copilot-hitl-isolated-test")
def fixture_flow():
    pass


class RealPrefectWaitTests(unittest.TestCase):
    def test_real_state_machine_consumes_old_key_but_accepts_new_waits(self):
        asyncio.run(self._check_state_machine())

    async def _check_state_machine(self):
        # ASGI in-process + disposable SQLite: no TCP, external credentials,
        # worker launch, Copilot calls or production API access.
        with tempfile.TemporaryDirectory(prefix="oc-hitl-prefect-") as tmp, temporary_settings(updates={
            PREFECT_SERVER_DATABASE_CONNECTION_URL: "sqlite+aiosqlite:///" + str(Path(tmp) / "prefect.db"),
            PREFECT_API_URL: None, PREFECT_API_KEY: None, PREFECT_SERVER_ANALYTICS_ENABLED: False,
        }), temporary_database_interface():
            await provide_database_interface().create_db()
            api = create_app(ephemeral=True, webserver_only=True, ignore_cache=True)
            async with PrefectClient(api=api) as client:
                flow_id = await client.create_flow(fixture_flow)
                deployment_id = await client.create_deployment(flow_id=flow_id, name="test")
                run = await client.create_flow_run_from_deployment(deployment_id)
                started = await client.set_flow_run_state(run.id, Running())
                self.assertEqual(started.status.value, "ACCEPT")
                first = await client.read_flow_run(run.id)
                old_key = "oc-work-hitl-attempt"
                paused = await client.set_flow_run_state(run.id, Suspended(pause_key=old_key))
                self.assertTrue(paused.state.is_paused())
                resumed = await client.resume_flow_run(run.id)
                self.assertEqual(resumed.status.value, "ACCEPT")
                started = await client.set_flow_run_state(run.id, Running())
                self.assertEqual(started.status.value, "ACCEPT")
                second = await client.read_flow_run(run.id)
                self.assertEqual(first.run_count, second.run_count)
                self.assertNotEqual(first.state.id, second.state.id)
                rejected = await client.set_flow_run_state(run.id, Suspended(pause_key=old_key))
                self.assertTrue(rejected.state.is_running())
                self.assertEqual(str(rejected.status.value), "REJECT")
                keys = []
                for refs in [("approval-1",), ("approval-1",), ("approval-2",), ("approval-2", "approval-3"), ("approval-3",)]:
                    active = await client.read_flow_run(run.id)
                    key = human_wait_key("attempt", session(*refs), running_state_id=str(active.state.id))
                    keys.append(key)
                    result = await client.set_flow_run_state(run.id, Suspended(pause_key=key))
                    self.assertTrue(result.state.is_paused())
                    self.assertEqual(str(result.status.value), "ACCEPT")
                    resumed = await client.resume_flow_run(run.id)
                    self.assertEqual(resumed.status.value, "ACCEPT")
                    started = await client.set_flow_run_state(run.id, Running())
                    self.assertEqual(started.status.value, "ACCEPT")
                self.assertEqual(len(keys), len(set(keys)))


if __name__ == "__main__":
    unittest.main()
