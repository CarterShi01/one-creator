"""Prefect deployments for automatic Kanboard Tasks.

The dispatcher sees only derived-ready automatic Tasks.  One flow run owns
one Task turn, Omnigent owns the Session, and all Task lifecycle writes go
straight back to Kanboard.  No WorkItem, Execution, Activity or Runner claim
is used on this path.
"""

from __future__ import annotations

import argparse
import os
import time
from uuid import UUID

from prefect import flow, serve
from prefect.client.orchestration import get_client
from prefect.client.schemas.filters import (
    FlowRunFilter, FlowRunFilterState, FlowRunFilterStateType,
)
from prefect.client.schemas.objects import (
    ConcurrencyLimitConfig, ConcurrencyLimitStrategy,
)
from prefect.context import get_run_context
from prefect.deployments import run_deployment
from prefect.flow_runs import suspend_flow_run

from .repository import AutomationAttemptRepository
from .runtime import build_automation_application


TASK_DEPLOYMENT = "oc-work-task/execute-task"
TAG = "oc-work-v1"


def configured_projects(value: str | None = None) -> tuple[str, ...]:
    raw = value if value is not None else os.environ.get("OC_AUTOMATION_PROJECTS", "")
    projects = tuple(dict.fromkeys(part.strip() for part in raw.split(",") if part.strip()))
    if any("/" in project for project in projects):
        raise ValueError("OC_AUTOMATION_PROJECTS must contain Project slugs")
    return projects


def attempt_key(project: str, task_id: str, revision: str) -> str:
    return f"oc-work-v1:{project}:{task_id}:{revision}"


@flow(name="oc-work-task", persist_result=True, retries=2, retry_delay_seconds=5)
def execute_task(project: str, task_id: str, task_revision: str,
                 idempotency_key: str, poll_seconds: float = 2,
                 timeout_seconds: float = 3600) -> dict:
    """Execute exactly one automatic Task turn through an Omnigent Session."""

    run_ref = str(get_run_context().flow_run.id)
    app = build_automation_application()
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
            suspend_flow_run(timeout=None, key=f"oc-work-hitl-{attempt_id}")

    started = time.monotonic()
    interval = max(0.5, min(float(poll_seconds), 30.0))
    maximum = max(30.0, min(float(timeout_seconds), 86_400.0))
    while True:
        observed = app.observe(attempt_id)
        signal = observed["signal"]
        if signal == "done":
            return app.complete(attempt_id)
        if signal == "failed":
            return app.block(attempt_id, f"Omnigent Session {observed['session']['status']}")
        if signal == "waiting_human":
            app.block(attempt_id, "Omnigent Session requires human input")
            suspend_flow_run(timeout=None, key=f"oc-work-hitl-{attempt_id}")
            # A suspended deployment restarts from the top when resumed; this
            # line is reached only by execution engines that preserve frames.
            app.resume(attempt_id)
        if time.monotonic() - started > maximum:
            return app.block(attempt_id, "automation observation timeout")
        time.sleep(interval)


@flow(name="oc-work-dispatch", persist_result=True)
def dispatch_ready(projects: list[str] | None = None) -> dict:
    """Create idempotent Prefect runs for ready automatic Tasks."""

    selected = tuple(projects or configured_projects())
    if not selected:
        return {"projects": 0, "ready": 0, "dispatched": 0, "runs": []}
    app = build_automation_application()
    ready_count = 0
    runs = []
    for project in selected:
        for task in app.work.ready_tasks(project)["tasks"]:
            if (task.get("execution") or {}).get("mode") != "automatic":
                continue
            ready_count += 1
            key = attempt_key(project, str(task["id"]), str(task["revision"]))
            run = run_deployment(
                TASK_DEPLOYMENT,
                parameters={
                    "project": project, "task_id": str(task["id"]),
                    "task_revision": str(task["revision"]), "idempotency_key": key,
                },
                flow_run_name=f"{project}-task-{task['id']}", timeout=0,
                tags=[TAG, f"oc-project:{project}", f"oc-task:{task['id']}"],
                idempotency_key=key, as_subflow=False,
            )
            runs.append({"project": project, "task_id": str(task["id"]),
                         "flow_run_ref": str(run.id), "idempotency_key": key})
    return {"projects": len(selected), "ready": ready_count,
            "dispatched": len(runs), "runs": runs}


@flow(name="oc-work-hitl-reconciler", persist_result=True)
def reconcile_human_waits() -> dict:
    """Resume Prefect after an Omnigent Workbench elicitation is resolved."""

    repository = AutomationAttemptRepository()
    app = build_automation_application()
    with get_client(sync_client=True) as client:
        paused = client.read_flow_runs(
            flow_run_filter=FlowRunFilter(
                state=FlowRunFilterState(type=FlowRunFilterStateType(any_=["PAUSED"])),
            ),
            limit=200,
        )
        checked = resumed = 0
        for run in paused:
            if TAG not in set(run.tags or ()):
                continue
            attempt = repository.by_flow_run(str(run.id))
            if attempt is None or not attempt.task_session_binding_id:
                continue
            checked += 1
            observed = app.observe(attempt.attempt_id)
            if observed["signal"] == "waiting_human":
                continue
            client.resume_flow_run(UUID(str(run.id)))
            resumed += 1
    return {"checked": checked, "resumed": resumed}


def deployments(*, projects: tuple[str, ...], interval: int = 15,
                work_pool: str | None = None):
    task_deployment = execute_task.to_deployment(
        name="execute-task", work_pool_name=work_pool,
        concurrency_limit=max(1, int(os.environ.get("OC_AUTOMATION_CONCURRENCY", "4"))),
        tags=[TAG],
    )
    dispatcher = dispatch_ready.to_deployment(
        name="scan-ready", interval=max(5, interval), work_pool_name=work_pool,
        parameters={"projects": list(projects)}, tags=[TAG, "oc-work-dispatcher"],
        concurrency_limit=ConcurrencyLimitConfig(
            limit=1, collision_strategy=ConcurrencyLimitStrategy.CANCEL_NEW,
            grace_period_seconds=60,
        ),
    )
    reconciler = reconcile_human_waits.to_deployment(
        name="resume-human-waits", interval=max(10, interval),
        work_pool_name=work_pool, tags=[TAG, "oc-work-reconciler"],
        concurrency_limit=1,
    )
    return task_deployment, dispatcher, reconciler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prefect automation for OC Kanboard Tasks")
    parser.add_argument("command", choices=("serve", "deploy", "dispatch"))
    parser.add_argument("--projects", default=None, help="comma-separated Project slugs")
    parser.add_argument("--interval", type=int, default=15)
    parser.add_argument("--work-pool", default=None)
    args = parser.parse_args(argv)
    projects = configured_projects(args.projects)
    if args.command == "dispatch":
        print(dispatch_ready(list(projects)))
        return 0
    if not projects:
        parser.error("set --projects or OC_AUTOMATION_PROJECTS")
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
    serve(*selected, limit=max(1, int(os.environ.get("OC_AUTOMATION_CONCURRENCY", "4"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "attempt_key", "configured_projects", "deployments", "dispatch_ready",
    "execute_task", "reconcile_human_waits",
]
