"""Prefect deployments for automatic Kanboard Tasks.

The dispatcher sees only derived-ready automatic Tasks.  One flow run owns
one Task turn, Omnigent owns the Session, and all Task lifecycle writes go
straight back to Kanboard. Task Context is read progressively by the Agent.
"""

from __future__ import annotations

import argparse
import os
import time
from datetime import datetime, timedelta, timezone
from uuid import UUID

from prefect import flow, serve
from prefect.client.orchestration import get_client
from prefect.client.schemas.filters import (
    FlowRunFilter, FlowRunFilterState, FlowRunFilterStateType, FlowRunFilterTags,
)
from prefect.client.schemas.objects import (
    ConcurrencyLimitConfig, ConcurrencyLimitStrategy,
)
from prefect.context import get_run_context
from prefect.deployments import run_deployment
from prefect.flow_runs import suspend_flow_run
from prefect.states import Cancelled

from .policies.execution import human_wait_key
from .repository import AutomationAttemptRepository
from .runtime import build_automation_application, build_automation_control_application


TASK_DEPLOYMENT = "oc-work-task/execute-task"
TAG = "oc-work-v2"
MAINTENANCE_TAGS = frozenset(("oc-work-dispatcher", "oc-work-reconciler"))


def _messages(app):
    reporter = getattr(app, "messages", None)
    if reporter is None:
        raise RuntimeError("Automation Message reporter is unavailable")
    return reporter


def _suspend_human_wait(attempt_id: str, session: dict) -> None:
    """Suspend this execution; a silent duplicate-key no-op is not a pause."""
    run = get_run_context().flow_run
    state = getattr(run, "state", None)
    state_type = getattr(getattr(state, "type", None), "value", getattr(state, "type", None))
    state_id = getattr(state, "id", None)
    if state_type != "RUNNING" or not state_id:
        raise RuntimeError("HITL suspension requires the current Prefect RUNNING state")
    suspend_flow_run(timeout=None, key=human_wait_key(
        attempt_id, session, running_state_id=str(state_id),
    ))
    # Real Prefect suspensions exit via Pause (BaseException). Returning means
    # the orchestrator did not suspend this execution, e.g. a consumed key.
    # Fail into the existing bounded retry path; never keep polling a blocked
    # Attempt as a ghost RUNNING flow or create a replacement Session here.
    raise RuntimeError("Prefect returned without suspending the active human wait")


def configured_projects(value: str | None = None) -> tuple[str, ...]:
    raw = value if value is not None else os.environ.get("OC_AUTOMATION_PROJECTS", "")
    projects = tuple(dict.fromkeys(part.strip() for part in raw.split(",") if part.strip()))
    if any("/" in project for project in projects):
        raise ValueError("OC_AUTOMATION_PROJECTS must contain Project slugs")
    return projects


def _prefect_health_status(url: str, timeout: float) -> int:
    from urllib.request import urlopen

    with urlopen(url, timeout=timeout) as response:
        return int(response.status)


def worker_healthcheck(*, provider=None, prefect_probe=None) -> dict:
    """Verify the worker's authorities, not merely the Prefect sidecar."""

    from hands.providers.omnigent import configured_hands_provider

    api = os.environ.get("PREFECT_API_URL", "http://127.0.0.1:4200/api").rstrip("/")
    probe = prefect_probe or _prefect_health_status
    if probe(f"{api}/health", 3.0) != 200:
        raise RuntimeError("Prefect API health probe failed")
    selected = provider or configured_hands_provider()
    if getattr(selected, "name", None) != "omnigent":
        raise RuntimeError("automation worker requires the Omnigent Hands provider")
    hosts = selected.list_hosts()
    return {"status": "ready", "provider": "omnigent", "hosts": len(hosts)}


def attempt_key(project: str, task_id: str, revision: str) -> str:
    # The namespace is part of the durable routing contract.  v2 separates
    # ProjectWorkspace + Runner attempts from historical Lane-based runs so a
    # retry cannot join an incompatible Prefect flow created by the old model.
    return f"oc-work-v2:{project}:{task_id}:{revision}"


def active_dispatch_counts() -> tuple[dict[str, int], dict[str, int]]:
    """Read Prefect active states; unavailability fails dispatch closed."""

    with get_client(sync_client=True) as client:
        rows = client.read_flow_runs(
            flow_run_filter=FlowRunFilter(
                tags=FlowRunFilterTags(all_=[TAG]),
                state=FlowRunFilterState(type=FlowRunFilterStateType(any_=[
                    "SCHEDULED", "PENDING", "RUNNING", "PAUSED",
                ])),
            ),
            limit=200,
        )
    projects: dict[str, int] = {}
    runners: dict[str, int] = {}
    for row in rows:
        tags = set(row.tags or ())
        project = next((tag.removeprefix("oc-project:") for tag in tags
                        if tag.startswith("oc-project:")), None)
        runner = next((tag.removeprefix("oc-runner:") for tag in tags
                       if tag.startswith("oc-runner:")), None)
        if project:
            projects[project] = projects.get(project, 0) + 1
        if runner:
            runners[runner] = runners.get(runner, 0) + 1
    return projects, runners


def reconcile_control_transitions(repository, client) -> dict:
    """Repair takeover/return transitions left between Prefect and OC CAS writes."""

    checked = repaired = rolled_back = errors = 0
    for attempt in repository.recent(limit=200):
        if attempt.control_mode not in {"takeover_requested", "return_requested"}:
            continue
        checked += 1
        try:
            run = client.read_flow_run(UUID(str(attempt.prefect_flow_run_ref)))
            raw_type = getattr(getattr(run, "state", None), "type", "")
            state_type = str(getattr(raw_type, "value", raw_type)).upper()
            if attempt.control_mode == "takeover_requested":
                # stop() deliberately uses the same fail-closed transition
                # before cancellation.  A cancelling/cancelled Prefect run is
                # authoritative proof that the stop leg landed, so finish the
                # durable blocked marker; the normal operator-stop reconciler
                # will repair Kanboard and Omnigent afterwards.
                if state_type in {"CANCELLING", "CANCELLED"}:
                    controlled = repository.update_control(
                        attempt, mode="human_control",
                        expected_revision=attempt.control_revision,
                        updated_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                    )
                    repository.update_outcome(
                        controlled.attempt_id, outcome="blocked",
                        reason="Stopped by operator; Prefect cancellation reconciled",
                        updated_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                    )
                    repaired += 1
                    continue
                if state_type in {"COMPLETED", "FAILED", "CRASHED"}:
                    repository.update_control(
                        attempt, mode="automation_control",
                        expected_revision=attempt.control_revision,
                        updated_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                    )
                    rolled_back += 1
                    continue
                if state_type == "PAUSED":
                    repository.update_control(
                        attempt, mode="human_control",
                        expected_revision=attempt.control_revision,
                        updated_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                    )
                    repaired += 1
                # Active runs own their suspension. Forcing PAUSED here would
                # revoke the deployment lease while the Flow process is alive.
                continue

            # return_requested: a paused run still needs resume; active states
            # prove the resume landed before the OC CAS write. Terminal states
            # can never be returned, so fail closed to human_control.
            if state_type == "PAUSED":
                result = client.resume_flow_run(UUID(str(attempt.prefect_flow_run_ref)))
                status = getattr(result, "status", "")
                accepted = str(getattr(status, "value", status)).upper()
                if accepted not in {"ACCEPT", "ACCEPTED"}:
                    continue
                state_type = "RUNNING"
            target = (
                "automation_control"
                if state_type in {"SCHEDULED", "PENDING", "RUNNING"}
                else "human_control"
            )
            repository.update_control(
                attempt, mode=target, expected_revision=attempt.control_revision,
                updated_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            )
            repaired += int(target == "automation_control")
            rolled_back += int(target == "human_control")
        except Exception:
            # A deleted/unreachable historical Flow or a racing CAS must not
            # prevent independent transitions from being reconciled.  The
            # durable mode remains transitional and is retried next scan.
            errors += 1
    return {
        "checked": checked, "repaired": repaired,
        "rolled_back": rolled_back, "errors": errors,
    }


def reap_stale_maintenance_runs(*, max_age_seconds: int = 0,
                                now: datetime | None = None) -> dict:
    """Cancel only orphaned dispatcher/reconciler runs after a Worker restart.

    The Compose deployment has one authoritative Worker process. This runs
    before the new process starts serving deployments, so every older active
    maintenance run belongs to the previous process and is orphaned. Waiting
    for an age threshold here is unsafe because startup recovery runs only
    once: a recent orphan would retain the deployment concurrency slot
    forever. Business execute-task runs never carry either maintenance tag
    and are outside this operation. A nonzero threshold remains available to
    diagnostics that do not run at Worker startup.
    """

    current = now or datetime.now(timezone.utc)
    cutoff = current - timedelta(seconds=max(0, int(max_age_seconds)))
    checked = cancelled = 0
    with get_client(sync_client=True) as client:
        rows = client.read_flow_runs(
            flow_run_filter=FlowRunFilter(
                tags=FlowRunFilterTags(any_=list(MAINTENANCE_TAGS)),
                state=FlowRunFilterState(type=FlowRunFilterStateType(any_=[
                    "PENDING", "RUNNING", "CANCELLING",
                ])),
            ),
            sort="EXPECTED_START_TIME_ASC",
            limit=200,
        )
        for row in rows:
            checked += 1
            tags = set(row.tags or ())
            if TAG not in tags or not tags.intersection(MAINTENANCE_TAGS):
                continue
            started = row.start_time or row.expected_start_time
            if started is None or started > cutoff:
                continue
            client.set_flow_run_state(
                UUID(str(row.id)),
                Cancelled(message="OC Worker startup retired an orphaned maintenance run"),
                force=True,
            )
            cancelled += 1
    return {"checked": checked, "cancelled": cancelled}


@flow(name="oc-work-task", persist_result=True, retries=2, retry_delay_seconds=5)
def execute_task(project: str, task_id: str, task_revision: str,
                 idempotency_key: str, poll_seconds: float = 2,
                 timeout_seconds: float = 3600,
                 failed_grace_seconds: float = 15) -> dict:
    """Execute exactly one automatic Task turn through an Omnigent Session."""

    from oc_app.bootstrap.storage import configure_storage
    catalog, runtime = configure_storage()
    runtime.check()
    run_ref = str(get_run_context().flow_run.id)
    app = build_automation_application(storage_catalog=catalog, sql_runtime=runtime)
    begun = app.begin(
        project, task_id, task_revision, flow_run_ref=run_ref,
        idempotency_key=idempotency_key,
    )
    if begun["signal"] != "running":
        return begun
    attempt_id = str(begun["attempt"]["attempt_id"])
    if begun["task"].get("status") == "blocked":
        resumed = app.resume(attempt_id)
        if resumed["signal"] == "waiting_human":
            # The reconciler only resumes after Omnigent says the pending
            # elicitation has cleared.  This guard handles an early manual
            # Prefect resume without making a second Session.
            _messages(app).waiting(resumed)
            _suspend_human_wait(attempt_id, resumed["session"])
        else:
            if resumed["signal"] == "stale":
                return resumed
            if resumed["signal"] != "human_control":
                _messages(app).resolve_waiting(resumed)

    started = time.monotonic()
    interval = max(0.5, min(float(poll_seconds), 30.0))
    maximum = max(30.0, min(float(timeout_seconds), 86_400.0))
    failed_grace = max(interval, min(float(failed_grace_seconds), 120.0))
    failed_since: float | None = None
    while True:
        observed = app.observe(attempt_id)
        signal = observed["signal"]
        if signal == "human_control":
            mode = str((observed.get("attempt") or {}).get("control_mode") or "")
            if mode == "takeover_requested":
                app.confirm_takeover(attempt_id)
                suspend_flow_run(timeout=None, key=f"oc-takeover-{attempt_id}")
            elif mode == "human_control":
                # A recovered run must release its process cleanly; returning
                # control will schedule this same Flow and Attempt again.
                suspend_flow_run(timeout=None, key=f"oc-takeover-{attempt_id}")
            # return_requested is the short CAS window after resume. Let the
            # API finish it instead of immediately suspending the new process.
            time.sleep(interval)
            continue
        if signal == "turn_complete":
            failed_since = None
            completed = app.complete(attempt_id)
            if completed["signal"] == "continuing":
                # A marked continuation is reconciled upstream, so a worker
                # retry can safely re-enter this loop without duplicating the
                # message.  Reset only the observation timeout for that turn.
                started = time.monotonic()
                time.sleep(interval)
                continue
            return completed
        if signal == "failed":
            # Provider transports can briefly surface `failed` while a remote
            # harness is reconnecting and still completing the same turn.  A
            # single observation must not race durable findings/acceptance and
            # incorrectly block the Task.  The grace window never creates a
            # new Attempt or Session; a stable terminal state still blocks.
            now = time.monotonic()
            if failed_since is None:
                failed_since = now
            if now - failed_since < failed_grace:
                time.sleep(interval)
                continue
            return app.block(attempt_id, f"Omnigent Session {observed['session']['status']}")
        failed_since = None
        if signal == "waiting_human":
            # Communication acceptance is the hard precondition for leaving
            # an unattended Agent suspended.  A failed publish escapes this
            # flow and is retried with the same source event identity.
            _messages(app).waiting(observed)
            blocked = app.block(attempt_id, "Omnigent Session requires human input")
            if blocked["signal"] == "human_control":
                continue
            _suspend_human_wait(attempt_id, observed["session"])
        if time.monotonic() - started > maximum:
            return app.block(attempt_id, "automation observation timeout")
        time.sleep(interval)


@flow(name="oc-work-dispatch", persist_result=True, timeout_seconds=120)
def dispatch_ready(projects: list[str] | None = None) -> dict:
    """Create idempotent Prefect runs for ready automatic Tasks."""

    # Explicit projects are an operator-only shadow/migration seam. The resident
    # deployment passes no list and reads the Automation policy authority.
    from oc_app.bootstrap.storage import configure_storage
    catalog, runtime = configure_storage()
    runtime.check()
    control = build_automation_control_application(storage_catalog=catalog, sql_runtime=runtime)
    selected = (tuple(projects) if projects is not None else control.enabled_projects())
    if not selected:
        return {"projects": 0, "ready": 0, "dispatched": 0, "runs": []}
    app = build_automation_application(storage_catalog=catalog, sql_runtime=runtime)
    ready_count = 0
    runs = []
    skipped = []
    project_counts, runner_counts = active_dispatch_counts()
    active_before = {"projects": dict(project_counts), "runners": dict(runner_counts)}
    for project in selected:
        configured = control.get_project_policy(project)["policy"]
        if not configured or not configured.get("enabled"):
            skipped.append({"project": project, "reason": "project automation is disabled"})
            continue
        automatic_ready: set[str] = set()
        for task in app.work.ready_tasks(project)["tasks"]:
            if (task.get("execution") or {}).get("mode") != "automatic":
                continue
            automatic_ready.add(str(task["id"]))
            ready_count += 1
            try:
                plan = app.plan(project, task)
            except (KeyError, RuntimeError, ValueError) as error:
                reason_code = _messages(app).unroutable_reason(error)
                if reason_code is not None:
                    _messages(app).unroutable(
                        project, task, reason_code=reason_code,
                        observed_at=datetime.now(timezone.utc).isoformat(),
                    )
                skipped.append({"project": project, "task_id": str(task["id"]),
                                "reason": str(error)})
                continue
            _messages(app).resolve_unroutable(
                project, str(task["id"]),
                resolved_at=str(task.get("updated_at") or datetime.now(timezone.utc).isoformat()),
            )
            if project_counts.get(project, 0) >= int(configured["max_concurrency"]):
                skipped.append({"project": project, "task_id": str(task["id"]),
                                "reason": "project concurrency exhausted"})
                continue
            runner_ref = str(plan["runner_ref"])
            if runner_counts.get(runner_ref, 0) >= int(plan["max_concurrency"]):
                skipped.append({"project": project, "task_id": str(task["id"]),
                                "reason": "runner concurrency exhausted"})
                continue
            key = attempt_key(project, str(task["id"]), str(task["revision"]))
            tags = [TAG, f"oc-project:{project}", f"oc-task:{task['id']}",
                    f"oc-runner:{runner_ref}",
                    f"oc-machine:{plan['resolved_machine_ref']}"]
            if plan.get("resolved_hand"):
                tags.append(f"oc-hand:{plan['resolved_hand']}")
            if plan.get("resolved_assignee"):
                tags.append(f"oc-assignee:{plan['resolved_assignee']}")
            run = run_deployment(
                TASK_DEPLOYMENT,
                parameters={
                    "project": project, "task_id": str(task["id"]),
                    "task_revision": str(task["revision"]), "idempotency_key": key,
                },
                flow_run_name=f"{project}-task-{task['id']}", timeout=0,
                tags=tags,
                idempotency_key=key, as_subflow=False,
            )
            runs.append({"project": project, "task_id": str(task["id"]),
                         "runner_ref": runner_ref,
                         "flow_run_ref": str(run.id), "idempotency_key": key})
            project_counts[project] = project_counts.get(project, 0) + 1
            runner_counts[runner_ref] = runner_counts.get(runner_ref, 0) + 1
        _messages(app).resolve_stale_unroutable(
            project, automatic_ready, resolved_at=datetime.now(timezone.utc).isoformat(),
        )
    return {"projects": len(selected), "ready": ready_count,
            "dispatched": len(runs), "runs": runs, "skipped": skipped,
            "active_before_scan": active_before}


@flow(name="oc-work-hitl-reconciler", persist_result=True, timeout_seconds=120)
def reconcile_human_waits() -> dict:
    """Resume Prefect after an Omnigent Workbench elicitation is resolved."""

    from oc_app.bootstrap.storage import configure_storage
    catalog, runtime = configure_storage()
    runtime.check()
    app = build_automation_application(storage_catalog=catalog, sql_runtime=runtime)
    repository = app.repository
    with get_client(sync_client=True) as client:
        transitions = reconcile_control_transitions(repository, client)
        active = client.read_flow_runs(
            flow_run_filter=FlowRunFilter(
                state=FlowRunFilterState(type=FlowRunFilterStateType(any_=[
                    "SCHEDULED", "PENDING", "RUNNING", "PAUSED",
                ])),
            ),
            limit=200,
        )
        checked = resumed = resume_rejected = blocked_published = blocked_resolved = 0
        active_attempt_ids: set[str] = set()
        for run in active:
            if TAG not in set(run.tags or ()):
                continue
            attempt = repository.by_flow_run(str(run.id))
            if attempt is None or not attempt.task_session_binding_id:
                continue
            active_attempt_ids.add(attempt.attempt_id)
            state_type = getattr(getattr(run, "state", None), "type", "PAUSED")
            if str(getattr(state_type, "value", state_type)).upper() != "PAUSED":
                continue
            if attempt.control_mode != "automation_control":
                continue
            checked += 1
            observed = app.observe(attempt.attempt_id)
            if observed["signal"] == "waiting_human":
                _messages(app).waiting(observed)
                continue
            if observed["signal"] == "human_control":
                continue
            result = client.resume_flow_run(UUID(str(run.id)))
            status = getattr(result, "status", "")
            if str(getattr(status, "value", status)).upper() not in {"ACCEPT", "ACCEPTED"}:
                resume_rejected += 1
                continue
            _messages(app).resolve_waiting(observed)
            resumed += 1
    # Reconcile only the newest Attempt for each Task.  Older Attempts are
    # history, not independent actionable work; querying Kanboard once per
    # historical row made this maintenance flow both misleading and slow.
    recent_attempts = repository.recent(limit=200)
    stale_waiting_resolved = _messages(app).resolve_stale_waiting(
        active_attempt_ids,
        ({attempt.attempt_id for attempt in recent_attempts} if len(active) < 200 else set()),
        resolved_at=datetime.now(timezone.utc).isoformat(),
    )
    seen_tasks: set[tuple[str, str]] = set()
    for attempt in recent_attempts:
        task_key = (attempt.project, attempt.task_id)
        if task_key in seen_tasks:
            continue
        seen_tasks.add(task_key)
        task = {"id": attempt.task_id}
        if attempt.outcome == "blocked":
            try:
                task = app.work.get_task(attempt.project, attempt.task_id)
            except KeyError:
                task = {"id": attempt.task_id, "status": "archived"}
        if attempt.outcome == "blocked" and attempt.control_mode == "human_control":
            repaired = app.reconcile_operator_stop(attempt.attempt_id)
            task = repaired.get("task", task)
        observed = {"attempt": attempt.model_dump(mode="json"), "task": task}
        if attempt.outcome == "blocked" and task.get("status") == "blocked":
            result = _messages(app).blocked(
                observed, reason=str(attempt.outcome_reason or "automatic execution blocked"),
            )
            blocked_published += int(bool(result and result.get("created")))
        else:
            blocked_resolved += len(_messages(app).resolve_blocked(observed))
    return {"checked": checked, "resumed": resumed, "transitions": transitions,
            "resume_rejected": resume_rejected,
            "blocked_published": blocked_published, "blocked_resolved": blocked_resolved,
            "stale_waiting_resolved": stale_waiting_resolved}


def deployments(*, projects: tuple[str, ...] | None = None, interval: int = 15,
                work_pool: str | None = None):
    task_deployment = execute_task.to_deployment(
        name="execute-task", work_pool_name=work_pool,
        concurrency_limit=max(1, int(os.environ.get("OC_AUTOMATION_CONCURRENCY", "4"))),
        tags=[TAG],
    )
    dispatcher = dispatch_ready.to_deployment(
        name="scan-ready", interval=max(5, interval), work_pool_name=work_pool,
        parameters={"projects": list(projects) if projects is not None else None},
        tags=[TAG, "oc-work-dispatcher"],
        concurrency_limit=ConcurrencyLimitConfig(
            limit=1, collision_strategy=ConcurrencyLimitStrategy.CANCEL_NEW,
            grace_period_seconds=60,
        ),
    )
    reconciler = reconcile_human_waits.to_deployment(
        name="resume-human-waits", interval=max(10, interval),
        work_pool_name=work_pool, tags=[TAG, "oc-work-reconciler"],
        concurrency_limit=ConcurrencyLimitConfig(
            limit=1, collision_strategy=ConcurrencyLimitStrategy.CANCEL_NEW,
            grace_period_seconds=60,
        ),
    )
    return task_deployment, dispatcher, reconciler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prefect automation for OC Kanboard Tasks")
    parser.add_argument("command", choices=("serve", "deploy", "dispatch", "health"))
    parser.add_argument("--projects", default=None, help="comma-separated Project slugs")
    parser.add_argument("--interval", type=int, default=15)
    parser.add_argument("--work-pool", default=None)
    args = parser.parse_args(argv)
    # Lifecycle is explicit and read-only here; never rerun historical imports.
    from oc_app.bootstrap.storage import configure_storage
    _, runtime = configure_storage()
    runtime.check()
    projects = configured_projects(args.projects) if args.projects is not None else None
    if args.command == "health":
        print(worker_healthcheck())
        return 0
    if args.command == "dispatch":
        print(dispatch_ready(list(projects) if projects is not None else None))
        return 0
    selected = deployments(
        projects=projects, interval=args.interval,
        work_pool=args.work_pool if args.command == "deploy" else None,
    )
    if args.command == "deploy":
        if not args.work_pool:
            parser.error("deploy requires --work-pool")
        for deployment in selected:
            deployment.apply(work_pool_name=args.work_pool)
        print(f"deployed to Prefect work pool {args.work_pool}")
        return 0
    print("maintenance_recovery=" + str(reap_stale_maintenance_runs()))
    serve(*selected, limit=max(1, int(os.environ.get("OC_AUTOMATION_CONCURRENCY", "4"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "active_dispatch_counts", "attempt_key", "configured_projects", "deployments", "dispatch_ready",
    "execute_task", "reap_stale_maintenance_runs", "reconcile_control_transitions",
    "reconcile_human_waits",
    "worker_healthcheck",
]
