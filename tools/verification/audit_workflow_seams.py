"""Offline characterization of the two-workflow integration baseline.

Runs application code against in-memory providers and temporary Context storage.
It never builds the production composition or connects to external authorities.
Exit 1 means an intended workflow invariant was violated, not a test crash.
These probes are a review baseline, not a replacement for live acceptance tests.
"""

from __future__ import annotations

import json
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from automation.application import TaskAutomationApplication
from automation.domain import AutomationAttemptBinding
from automation import prefect_flows
from hands.task_sessions import TaskSessionActor, TaskSessionApplication
from oc_app.modules.work.application import WorkActor, WorkApplication
from oc_app.tests.content_fixture import content_fixture
from oc_app.tests.check_task_automation import Repository, Sessions, Work
from oc_app.tests.check_task_sessions import (
    Provider as SessionProvider,
    Repository as SessionRepository,
    Work as SessionWork,
)
from oc_app.tests.check_work_planning import IdempotentMemoryStore, Team


def automation_app():
    work, sessions, repository = Work(), Sessions(), Repository()
    work.task["status"] = "running"
    sessions.binding = {"binding_id": "tsb-2"}
    attempt = AutomationAttemptBinding(
        attempt_id="pat_" + "a" * 32,
        project="demo", task_id="2", task_revision="7",
        prefect_flow_run_ref="00000000-0000-0000-0000-000000000001",
        idempotency_key="audit-only", created_at="audit", updated_at="audit",
    )
    # Existing test doubles use a short binding id; no production DB is involved.
    attempt = repository.reserve(attempt.model_copy(update={
        "task_session_binding_id": "tsb-2",
    }))
    app = TaskAutomationApplication(work, sessions, repository, clock=lambda: "audit")
    return app, work, sessions, repository, attempt


def check_idle_is_not_delivery():
    app, _, sessions, _, attempt = automation_app()
    sessions.status = "idle"
    sessions.total_tokens = 12
    observed = app.observe(attempt.attempt_id)["signal"]
    return {
        "id": "completion-needs-delivery-evidence",
        "violated": observed == "done",
        "expected": "idle plus usage alone must not establish business acceptance",
        "observed": {"signal": observed, "acceptance_evidence_supplied": False},
    }


def check_completion_after_takeover():
    app, work, _, repository, attempt = automation_app()
    # Reproduce the interleaving: observe done -> takeover succeeds -> complete.
    repository.update_control(
        attempt, mode="human_control", expected_revision=1, updated_at="audit",
    )
    try:
        app.complete(attempt.attempt_id)
    except (RuntimeError, PermissionError):
        pass
    return {
        "id": "completion-rechecks-control",
        "violated": work.task["status"] == "done",
        "expected": "a completion racing after takeover must not complete the Task",
        "observed": {"task_status": work.task["status"],
                     "control_mode": repository.get(attempt.attempt_id).control_mode},
    }


def check_reconciler_preserves_takeover():
    app, _, _, repository, attempt = automation_app()
    repository.update_control(
        attempt, mode="human_control", expected_revision=1, updated_at="audit",
    )
    run = SimpleNamespace(id=attempt.prefect_flow_run_ref, tags=[prefect_flows.TAG])
    resumed = []

    class Client:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read_flow_runs(self, **_):
            return [run]

        def resume_flow_run(self, ref):
            resumed.append(str(ref))

    # The reconciler has two reads: paused Flow joins use by_flow_run(), then
    # the separate Message maintenance pass scans recent Attempts.  This
    # probe owns only the first seam, so expose the complete repository port
    # while giving the unrelated maintenance pass an empty, valid result.
    lookup = SimpleNamespace(
        by_flow_run=lambda _: repository.get(attempt.attempt_id),
        recent=lambda *_, **__: [],
    )
    runtime = SimpleNamespace(check=lambda: {"status": "ready"})
    with patch.object(prefect_flows, "get_client", return_value=Client()), \
            patch.object(app, "repository", lookup), \
            patch.object(prefect_flows, "build_automation_application", return_value=app), \
            patch("oc_app.bootstrap.storage.configure_storage",
                  return_value=(SimpleNamespace(), runtime)):
        result = prefect_flows.reconcile_human_waits.fn()
    return {
        "id": "reconciler-preserves-human-control",
        "violated": bool(resumed),
        "expected": "the HITL reconciler must skip human-controlled attempts",
        "observed": {"resume_calls": len(resumed), "result": result},
    }


def check_recovery_after_create_before_message():
    class CrashBeforeMessage(SessionProvider):
        crashed = False

        def ensure_initial_message(self, session_ref, message, delivery_key):
            if not self.crashed:
                self.crashed = True
                raise TimeoutError("injected crash after Session creation, before message POST")
            return super().ensure_initial_message(session_ref, message, delivery_key)

    provider, repository = CrashBeforeMessage(), SessionRepository()
    app = TaskSessionApplication(
        SessionWork(), provider, repository,
        actor=lambda: TaskSessionActor(
            "audit", allowed_projects=("demo",),
            permissions=frozenset({"runtime.workbench"}),
        ),
    )
    try:
        app.start("demo", "2", "audit-message", provider_agent_ref="agent-1")
    except TimeoutError:
        pass
    recovered = app.start("demo", "2", "audit-message", provider_agent_ref="agent-1")
    return {
        "id": "recover-initial-message-delivery",
        "violated": not (
            recovered["deduped"] and provider.created == 1
            and len(provider.deliveries) == 1
        ),
        "expected": "recover the Session and reconcile whether its initial message was delivered",
        "observed": {"session_creates": provider.created,
                     "binding_recovered": recovered["deduped"],
                     "deliveries": len(provider.deliveries)},
    }


def check_brief_before_dispatch():
    observations = []
    with (tempfile.TemporaryDirectory(prefix="oc-workflow-audit-") as directory,
          content_fixture(directory) as content):
        class WatchingStore(IdempotentMemoryStore):
            def create_task(self, project, **kwargs):
                result = super().create_task(project, **kwargs)
                task_id = result["task"]["id"]
                ready = application.ready_tasks(project)["tasks"]
                entries = application.list_context(
                    f"kanban://{project}/_work/{task_id}",
                )["entries"]
                observations.append({
                    "ready_automatic": any(
                        row["id"] == task_id and row["execution"]["mode"] == "automatic"
                        for row in ready
                    ),
                    "brief_exists": any(row["name"] == "brief.md" for row in entries),
                })
                return result

        application = WorkApplication(
            WatchingStore(), actor=lambda: WorkActor("audit", founder=True),
            project_lookup=lambda slug: {"slug": slug}, team=Team(),
            context_storage=content.tasks,
        )
        tasks = [{"key": "build", "title": "Build", "outcome": "Deliver result",
                  "acceptance": ["Verification evidence exists"],
                  "assignee": "builder", "execution_mode": "automatic"}]
        preview = application.validate_plan("demo", tasks, root_key="build")
        application.commit_plan(
            "demo", tasks, root_key="build", plan_digest=preview["plan_digest"],
        )
    return {
        "id": "publish-brief-before-dispatch",
        "violated": any(row["ready_automatic"] and not row["brief_exists"]
                        for row in observations),
        "expected": "no dispatchable automatic Task before its execution brief exists",
        "observed": observations,
    }


def main() -> int:
    checks = [probe() for probe in (
        check_idle_is_not_delivery,
        check_completion_after_takeover,
        check_reconciler_preserves_takeover,
        check_recovery_after_create_before_message,
        check_brief_before_dispatch,
    )]
    print(json.dumps({
        "schema": "oc.workflow-seam-audit/1", "mode": "offline-characterization",
        "scope": "real application code; in-memory providers; temporary Context storage",
        "violations": sum(row["violated"] for row in checks), "checks": checks,
    }, ensure_ascii=False, indent=2))
    return int(any(row["violated"] for row in checks))


if __name__ == "__main__":
    raise SystemExit(main())
