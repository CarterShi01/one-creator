"""Contract checks for the Prefect/Task/Session thin automation seam."""

from __future__ import annotations

import hashlib
import os
import tempfile

from automation import TaskAutomationApplication
from automation.policies import recovery_message
from automation.prefect_flows import (
    MAINTENANCE_TAGS, TAG, attempt_key, configured_projects, deployments, dispatch_ready,
    execute_task, reap_stale_maintenance_runs,
    reconcile_control_transitions, reconcile_human_waits,
    worker_healthcheck,
)
from automation.domain import AutomationAttemptBinding
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from oc_app.modules.work.policies import task_execution_descriptor


class Work:
    def __init__(self) -> None:
        self.task = {
            "id": "2", "ref": "kanban://demo/_work/2", "project": "demo",
            "title": "Implement", "description": "Do it", "status": "ready",
            "assignee": "automation-operator",
            "dependencies": ["1"], "revision": "7",
            "context_ref": "project://demo/work/tasks/2/context",
            "dag": {"role": "task", "root_id": "9", "root_ids": ["9"]},
            "execution": {
                "mode": "automatic", "hand": "pi", "materials_committed": True,
            },
        }
        self.comments = []
        self.evidence = False
        self.acceptance_passed = True

    def get_task(self, project, task_id):
        assert project == "demo" and str(task_id) == "2"
        return dict(self.task)

    def task_execution(self, project, task_id):
        return task_execution_descriptor(self.get_task(project, task_id))

    def move_task(self, project, task_id, status, expected_revision=None):
        assert expected_revision == self.task["revision"]
        self.task["status"] = "ready" if status == "todo" else status
        self.task["revision"] = str(int(self.task["revision"]) + 1)
        return {"ok": True, "task": dict(self.task)}

    def add_comment(self, project, task_id, body):
        self.comments.append(body)
        return {"ok": True}

    def context_view(self, project, task_id, byte_budget=262_144):
        self.get_task(project, task_id)
        return {"documents": [
            {"name": "findings.md", "content": "Implemented and tested." if self.evidence else ""},
            {"name": "acceptance.md", "content": (
                "All checks pass.\n\nOC-ACCEPTANCE: PASS"
                if self.evidence and self.acceptance_passed
                else "AC1: blocked by a read-only workspace" if self.evidence else ""
            )},
        ]}


class Sessions:
    def __init__(self) -> None:
        self.started = 0
        self.status = "running"
        self.pending = 0
        self.pending_refs = []
        self.total_tokens = 0
        self.binding = None
        self.continuation_state = "posted"

    def start(self, project, task_id, key, **options):
        assert options["origin"] == "automation"
        assert options["attempt_ref"].startswith("pat_")
        self.started += 1
        self.binding = {
            "binding_id": "tsb-2", "project": project, "task_id": task_id,
            "provider_session_ref": "session-2", "idempotency_key": key,
            "collaboration_policy": {
                "policy_id": "oc.hands.task-session-collaboration", "version": 2,
                "execution_ref": "work/task-execution",
                "execution": {"execution_ref": "work/task-execution"},
            },
        }
        return {"deduped": False, "binding": self.binding,
                "session": self._session()}

    def get(self, binding_id):
        assert binding_id == "tsb-2"
        return {
            "binding": self.binding,
            "session": self._session(),
            "usage": {"total_tokens": self.total_tokens, "output_tokens": 0,
                      "total_cost_usd": None},
        }

    def continue_automatic(self, binding_id, message, delivery_key):
        assert binding_id == "tsb-2"
        assert "work/task-execution" in message and len(delivery_key) == 64
        return {"binding": self.binding, "delivery_state": self.continuation_state}

    def _session(self):
        return {"ref": "session-2", "status": self.status,
                "pending_elicitations": self.pending,
                "pending_elicitation_refs": list(self.pending_refs)}


class Repository:
    def __init__(self) -> None:
        self.rows = {}

    def get(self, attempt_id):
        return self.rows.get(attempt_id)

    def by_key(self, key):
        return next((row for row in self.rows.values()
                     if row.idempotency_key == key), None)

    def reserve(self, attempt):
        current = self.by_key(attempt.idempotency_key)
        if current:
            return current
        self.rows[attempt.attempt_id] = attempt
        return attempt

    def bind_session(self, attempt, binding_id, updated_at):
        value = attempt.model_copy(update={
            "task_session_binding_id": binding_id, "updated_at": updated_at,
        })
        self.rows[value.attempt_id] = value
        return value

    def list(self, project, task_id, *, limit=100):
        return [row for row in self.rows.values()
                if row.project == project and row.task_id == task_id][:limit]

    def recent(self, projects=None, *, limit=100):
        rows = list(self.rows.values())
        if projects is not None:
            rows = [row for row in rows if row.project in projects]
        return rows[:limit]

    def update_control(self, attempt, *, mode, expected_revision, updated_at):
        if attempt.control_revision != expected_revision:
            raise RuntimeError("conflict")
        value = attempt.model_copy(update={
            "control_mode": mode, "control_revision": expected_revision + 1,
            "updated_at": updated_at,
        })
        self.rows[value.attempt_id] = value
        return value

    def update_outcome(self, attempt_id, *, outcome, reason, updated_at,
                       completed_at=None):
        current = self.rows[attempt_id]
        value = current.model_copy(update={
            "outcome": outcome, "outcome_reason": reason,
            "completed_at": completed_at, "updated_at": updated_at,
        })
        self.rows[attempt_id] = value
        return value


def check() -> None:
    healthy = worker_healthcheck(
        provider=SimpleNamespace(name="omnigent", list_hosts=lambda: [object()]),
        prefect_probe=lambda url, timeout: 200,
    )
    assert healthy == {"status": "ready", "provider": "omnigent", "hosts": 1}
    try:
        worker_healthcheck(
            provider=SimpleNamespace(name="omnigent", list_hosts=lambda: []),
            prefect_probe=lambda url, timeout: 503,
        )
    except RuntimeError as error:
        assert "Prefect" in str(error)
    else:
        raise AssertionError("worker health accepted an unhealthy Prefect API")
    work, sessions, repository = Work(), Sessions(), Repository()
    controls = []
    host_state = {
        "ref": "host-1", "online": True, "configured_harnesses": ["pi"],
    }
    app = TaskAutomationApplication(
        work, sessions, repository, clock=lambda: "2026-08-30T00:00:00Z",
        resource_resolver=lambda project, assignee, hand: {
            "runner_ref": "beijing-pi", "revision": 3,
            "machine_ref": "machine://beijing", "hand": hand,
            "agent_ref": "agent://worker",
            "resolved_assignee": assignee, "resolved_hand": "pi",
            "compatible_harnesses": ["pi"],
            "project_workspace": {
                "project": project, "machine_ref": "machine://beijing",
                "workspace": "/srv/demo", "verification": "confirmed",
                "root_fingerprint": "a" * 64, "revision": 2,
                "created_by": "founder", "updated_by": "founder",
                "created_at": "now", "updated_at": "now",
            },
        },
        agent_resolver=lambda agent_ref: {"ref": agent_ref, "harness": "pi"},
        host_resolver=lambda machine_ref: "host-1",
        host_probe=lambda host_ref: {**host_state, "ref": host_ref},
        resume_flow=lambda flow: controls.append(("resume", flow)),
    )
    def suspend_flow(flow, attempt):
        controls.append(("suspend", flow, attempt))
        app.confirm_takeover(attempt)

    app.suspend_flow = suspend_flow
    key = attempt_key("demo", "2", "7")
    begun = app.begin(
        "demo", "2", "7", flow_run_ref="flow-1", idempotency_key=key
    )
    attempt_id = begun["attempt"]["attempt_id"]
    assert begun["signal"] == "running" and work.task["status"] == "running"
    assert sessions.started == 1 and begun["attempt"]["task_session_binding_id"] == "tsb-2"
    assert begun["attempt"]["runner_ref"] == "beijing-pi"
    assert begun["attempt"]["runner_revision"] == 3
    assert begun["attempt"]["project_workspace_revision"] == 2
    assert begun["attempt"]["resolved_machine_ref"] == "machine://beijing"
    assert begun["attempt"]["resolved_agent_ref"] == "worker"
    assert begun["attempt"]["resolved_host_ref"] == "host-1"
    assert begun["attempt"]["resolved_assignee"] == "automation-operator"
    assert begun["attempt"]["resolved_hand"] == "pi"
    assert begun["attempt"]["resolved_agent_harness"] == "pi"
    assert begun["attempt"]["dispatch_policy"] == {
        "policy_id": "oc.automation.dispatch-admission", "version": 1,
        "allowed": True, "machine_ref": "machine://beijing",
        "workspace_digest": hashlib.sha256(b"/srv/demo").hexdigest(),
        "host_ref": "host-1", "agent_harness": "pi",
    }
    assert begun["attempt"]["execution_policy"] == {
        "policy_id": "oc.automation.task-turn", "version": 1,
    }

    # A Prefect retry adopts both joins; it does not create a second Session.
    repeated = app.begin(
        "demo", "2", "7", flow_run_ref="flow-1", idempotency_key=key
    )
    assert repeated["signal"] == "running" and sessions.started == 1
    assert app.attempts("demo", "2")["count"] == 1

    sessions.pending = 1
    sessions.pending_refs = ["elicit-1"]
    assert app.observe(attempt_id)["signal"] == "waiting_human"
    app.block(attempt_id, "input required")
    assert work.task["status"] == "blocked" and len(work.comments) == 1
    sessions.pending = 0
    sessions.pending_refs = []
    sessions.status = "running"
    resumed = app.resume(attempt_id)
    assert resumed["signal"] == "running" and work.task["status"] == "running"

    takeover = app.request_takeover(attempt_id, 1)
    assert takeover["attempt"]["control_mode"] == "human_control"
    assert app.observe(attempt_id)["signal"] == "human_control"
    returned = app.return_control(attempt_id, takeover["attempt"]["control_revision"])
    assert returned["attempt"]["control_mode"] == "automation_control"
    assert [row[0] for row in controls] == ["suspend", "resume"]

    # A stale Task revision is rejected before Prefect receives a terminal
    # cancellation, even when the Attempt control revision is current.
    app.cancel_flow = lambda flow, attempt: controls.append(("cancel", flow, attempt))
    try:
        app.stop(
            attempt_id, returned["attempt"]["control_revision"],
            expected_task_revision="stale",
        )
    except RuntimeError as error:
        assert "Task revision conflict" in str(error)
    else:
        raise AssertionError("automatic stop accepted a stale Task revision")
    assert [row[0] for row in controls] == ["suspend", "resume"]

    sessions.status = "idle"
    assert app.observe(attempt_id)["signal"] == "running"
    sessions.automatic_delivery_state = lambda binding_id, **kwargs: {
        "kind": "initial", "delivery_key": "d" * 64, "state": "pending",
    }
    assert app.observe(attempt_id)["signal"] == "running"
    sessions.automatic_delivery_state = lambda binding_id, **kwargs: {
        "kind": "initial", "delivery_key": "d" * 64, "state": "failed",
    }
    assert app.observe(attempt_id)["signal"] == "failed"
    sessions.automatic_delivery_state = lambda binding_id, **kwargs: {
        "kind": "initial", "delivery_key": "d" * 64, "state": "responded",
    }
    native_complete = app.observe(attempt_id)
    assert native_complete["signal"] == "turn_complete"
    assert native_complete["usage"]["total_tokens"] == 0
    sessions.total_tokens = 12
    assert app.observe(attempt_id)["signal"] == "turn_complete"
    incomplete = app.complete(attempt_id)
    assert incomplete["signal"] == "continuing"
    assert incomplete["missing"] == ["执行发现", "验收通过结论"]
    assert work.task["status"] == "running"
    recovery_text = recovery_message(
        incomplete["missing"], execution_ref="work/task-execution",
    )
    assert "do not call move-task" in recovery_text
    assert "do not make done/blocked status" in recovery_text
    assert "OC-ACCEPTANCE: PASS" in recovery_text
    sessions.continuation_state = "responded"
    incomplete = app.complete(attempt_id)
    assert incomplete["signal"] == "blocked"
    assert incomplete["attempt"]["outcome"] == "blocked"
    assert work.task["status"] == "blocked"
    work.task["status"] = "running"
    work.evidence = True
    work.acceptance_passed = False
    sessions.continuation_state = "responded"
    partial = app.complete(attempt_id)
    assert partial["signal"] == "blocked"
    assert partial["missing"] == ["验收通过结论"]
    work.task["status"] = "running"
    work.acceptance_passed = True
    completed = app.complete(attempt_id)
    assert completed["task"]["status"] == "done" and len(work.comments) == 4
    assert completed["attempt"]["outcome"] == "succeeded"
    assert completed["context"]["allowed"] is True
    assert completed["context"]["checks"] == {
        "findings_published": True, "acceptance_passed": True,
    }
    assert completed["context"]["policy_id"] == "oc.work.task-collaboration"

    # Once Prefect accepts a stop, an unavailable Work leg is represented by
    # the blocked Attempt and repaired by the existing automation reconciler.
    repair_work, repair_sessions, repair_repository = Work(), Sessions(), Repository()
    repaired_sessions: list[str] = []
    repair_app = TaskAutomationApplication(
        repair_work, repair_sessions, repair_repository,
        clock=lambda: "2026-08-30T00:00:00Z",
        resource_resolver=lambda project, assignee, hand: {
            "runner_ref": "beijing-pi", "revision": 3,
            "machine_ref": "machine://beijing", "agent_ref": "agent://worker",
            "resolved_assignee": assignee, "resolved_hand": hand,
            "compatible_harnesses": ["pi"],
            "project_workspace": {
                "project": project, "machine_ref": "machine://beijing",
                "workspace": "/srv/demo", "verification": "confirmed",
                "root_fingerprint": "a" * 64, "revision": 2,
            },
            "resolved_host_ref": "host-1", "resolved_agent_harness": "pi",
        },
        agent_resolver=lambda ref: {"ref": ref, "harness": "pi"},
        host_resolver=lambda machine: "host-1",
        host_probe=lambda ref: {"ref": ref, "online": True,
                                "configured_harnesses": ["pi"]},
        cancel_flow=lambda flow, attempt: controls.append(("cancel", flow, attempt)),
        session_stopper=lambda ref: repaired_sessions.append(ref),
    )
    repair_begun = repair_app.begin(
        "demo", "2", "7", flow_run_ref="flow-repair",
        idempotency_key=attempt_key("demo", "2", "7"),
    )
    repair_attempt = repair_begun["attempt"]
    original_move = repair_work.move_task
    repair_work.move_task = lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("down"))
    stopped = repair_app.stop(
        repair_attempt["attempt_id"], repair_attempt["control_revision"],
        expected_task_revision=repair_work.task["revision"], reason="operator stop",
    )
    assert stopped["partial"] is True
    assert stopped["attempt"]["outcome"] == "blocked"
    assert stopped["attempt"]["control_mode"] == "human_control"
    repair_work.move_task = original_move
    repaired = repair_app.reconcile_operator_stop(repair_attempt["attempt_id"])
    assert repaired["task"]["status"] == "blocked"
    assert repaired["session_state"] == "stop_accepted"
    assert repaired_sessions == ["session-2"]
    retried = repair_app.retry(
        repair_attempt["attempt_id"],
        repaired["attempt"]["control_revision"], repair_work.task["revision"],
        reason="retry after repaired stop",
    )
    assert retried["task"]["status"] == "ready"
    assert retried["previous_attempt"]["control_mode"] == "automation_control"
    assert retried["previous_attempt"]["control_revision"] == 4
    assert repair_app.reconcile_operator_stop(repair_attempt["attempt_id"]) == {
        "reconciled": False, "reason": "not_operator_stopped",
    }
    assert repair_work.task["status"] == "ready"

    host_state["online"] = False
    try:
        app.plan("demo", work.task)
    except RuntimeError as error:
        assert "not online" in str(error)
    else:
        raise AssertionError("dispatcher accepted an offline Omnigent Host")

    assert configured_projects("a,b,a") == ("a", "b")
    assert attempt_key("a", "1", "9") == "oc-work-v2:a:1:9"
    declared = deployments(projects=("demo",))
    assert [row.name for row in declared] == [
        "execute-task", "scan-ready", "resume-human-waits",
    ]
    assert declared[1].concurrency_options.collision_strategy.value == "CANCEL_NEW"
    assert declared[2].concurrency_options.collision_strategy.value == "CANCEL_NEW"
    assert dispatch_ready.timeout_seconds == 120
    assert reconcile_human_waits.timeout_seconds == 120

    retired = []
    old = datetime(2026, 8, 29, 23, 50, tzinfo=timezone.utc)
    recent = datetime(2026, 8, 29, 23, 59, tzinfo=timezone.utc)
    rows = [
        SimpleNamespace(
            id="00000000-0000-0000-0000-000000000010",
            tags=[TAG, "oc-work-reconciler"], start_time=old,
            expected_start_time=old,
        ),
        SimpleNamespace(
            id="00000000-0000-0000-0000-000000000011",
            tags=[TAG, "oc-work-dispatcher"], start_time=recent,
            expected_start_time=recent,
        ),
        SimpleNamespace(
            id="00000000-0000-0000-0000-000000000012",
            tags=[TAG, "oc-project:demo"], start_time=old,
            expected_start_time=old,
        ),
    ]

    class PrefectClient:
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def read_flow_runs(self, **_): return rows
        def set_flow_run_state(self, ref, state, force=False):
            retired.append((str(ref), state.type.value, force))

    with patch("automation.prefect_flows.get_client", return_value=PrefectClient()):
        recovery = reap_stale_maintenance_runs(
            now=datetime(2026, 8, 30, 0, 0, tzinfo=timezone.utc),
        )
    assert MAINTENANCE_TAGS == {"oc-work-dispatcher", "oc-work-reconciler"}
    assert recovery == {"checked": 3, "cancelled": 2}
    assert retired == [
        ("00000000-0000-0000-0000-000000000010", "CANCELLED", True),
        ("00000000-0000-0000-0000-000000000011", "CANCELLED", True),
    ]

    # Durable transitional modes close both crash windows: the reconciler can
    # finish a takeover after Prefect was paused and finish a return after
    # Prefect was resumed, without inventing another owner or execution fact.
    transition_repository = Repository()
    transition_rows = (
        AutomationAttemptBinding(
            attempt_id="pat_" + "a" * 32, project="demo", task_id="2",
            task_revision="7",
            prefect_flow_run_ref="00000000-0000-0000-0000-000000000021",
            control_mode="takeover_requested", control_revision=2,
            idempotency_key="transition-takeover", created_at="now", updated_at="now",
        ),
        AutomationAttemptBinding(
            attempt_id="pat_" + "b" * 32, project="demo", task_id="2",
            task_revision="7",
            prefect_flow_run_ref="00000000-0000-0000-0000-000000000022",
            control_mode="return_requested", control_revision=4,
            idempotency_key="transition-return", created_at="now", updated_at="now",
        ),
        AutomationAttemptBinding(
            attempt_id="pat_" + "c" * 32, project="demo", task_id="2",
            task_revision="7",
            prefect_flow_run_ref="00000000-0000-0000-0000-000000000023",
            control_mode="takeover_requested", control_revision=6,
            idempotency_key="transition-stop", created_at="now", updated_at="now",
        ),
    )
    transition_repository.rows = {row.attempt_id: row for row in transition_rows}

    class TransitionClient:
        states = {
            transition_rows[0].prefect_flow_run_ref: "PAUSED",
            transition_rows[1].prefect_flow_run_ref: "RUNNING",
            transition_rows[2].prefect_flow_run_ref: "CANCELLED",
        }

        def read_flow_run(self, ref):
            return SimpleNamespace(state=SimpleNamespace(type=self.states[str(ref)]))

        def set_flow_run_state(self, *_args, **_kwargs):
            raise AssertionError("already-paused takeover must not pause twice")

        def resume_flow_run(self, *_args, **_kwargs):
            raise AssertionError("already-running return must not resume twice")

    transitions = reconcile_control_transitions(
        transition_repository, TransitionClient(),
    )
    assert transitions == {
        "checked": 3, "repaired": 3, "rolled_back": 0, "errors": 0,
    }
    assert transition_repository.rows[transition_rows[0].attempt_id].control_mode == "human_control"
    assert transition_repository.rows[transition_rows[1].attempt_id].control_mode == "automation_control"
    recovered_stop = transition_repository.rows[transition_rows[2].attempt_id]
    assert recovered_stop.control_mode == "human_control"
    assert recovered_stop.outcome == "blocked"

    class TransientFailureApp:
        def __init__(self):
            self.observations = iter((
                {"signal": "failed", "session": {"status": "failed"}},
                {"signal": "turn_complete", "session": {"status": "idle"}},
            ))
            self.blocked = False

        def begin(self, *args, **kwargs):
            return {"signal": "running", "task": {"status": "running"},
                    "attempt": {"attempt_id": "pat_transient"}}

        def observe(self, attempt_id):
            assert attempt_id == "pat_transient"
            return next(self.observations)

        def complete(self, attempt_id):
            return {"signal": "done", "attempt": {"attempt_id": attempt_id}}

        def block(self, attempt_id, reason):
            self.blocked = True
            return {"signal": "blocked"}

    transient = TransientFailureApp()
    context = SimpleNamespace(flow_run=SimpleNamespace(id="flow-transient"))
    # The real flow checks storage before invoking the mocked provider seam.
    # Explicitly initialize/activate only this disposable fixture, never relax
    # production startup or let the test resolve an ambient production root.
    from oc_app.bootstrap.storage import activate_sql_storage, configure_storage
    with tempfile.TemporaryDirectory(prefix="oc-task-automation-") as temporary:
        catalog, runtime = configure_storage(storage_root=temporary)
        runtime.initialize()
        activate_sql_storage(
            catalog=catalog, runtime=runtime, mode="fresh",
            source_digest="check-task-automation-fixture",
        )
        with (
            patch.dict(os.environ, {"OC_STORAGE_ROOT": temporary}),
            patch("automation.prefect_flows.build_automation_application", return_value=transient) as build,
            patch("automation.prefect_flows.get_run_context", return_value=context),
            patch("automation.prefect_flows.time.sleep", return_value=None),
            patch("automation.prefect_flows.time.monotonic", side_effect=(0.0, 1.0)),
        ):
            recovered = execute_task.fn(
                "demo", "2", "7", "transient-key", failed_grace_seconds=15,
            )
        build.assert_called_once()
        injected = build.call_args.kwargs
        assert injected["sql_runtime"].catalog is injected["storage_catalog"]
        assert injected["sql_runtime"].relational.path == runtime.relational.path
    assert recovered["signal"] == "done" and transient.blocked is False


def main() -> int:
    check()
    print("Task automation: idempotent Prefect attempt, Session join, HITL and completion pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
