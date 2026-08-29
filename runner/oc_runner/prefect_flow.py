"""Production Runner flow: one durable claim/ACP/HITL/signal cycle per run."""
from __future__ import annotations

import copy
import os
from pathlib import Path

from pydantic import BaseModel
from prefect import flow, serve, task
from prefect.client.schemas.objects import ConcurrencyLimitConfig, ConcurrencyLimitStrategy
from prefect.client.schemas.filters import FlowRunFilter, FlowRunFilterState, FlowRunFilterStateType
from prefect.context import get_run_context
from prefect.concurrency.sync import concurrency
from prefect.flow_runs import suspend_flow_run

from . import prefect_runtime as PX


class HumanAnswer(BaseModel):
    request_id: str
    kind: str = "input"
    option_id: str | None = None
    option_kind: str | None = None
    text: str = ""
    by: str = "human"
    at: str = ""


def _config_path(path: str) -> str:
    return str(Path(path).expanduser().resolve())


@task(persist_result=True, retries=3, retry_delay_seconds=2)
def claim_card(config_path: str, project: str, flow_run_id: str) -> dict:
    from . import cli, presence
    cfg = cli.load_config(config_path)
    stable = cli.runner_identity(cfg)
    args = cli._next_work_args(cfg, project, 1)
    args["runner_id"] = PX.runner_ref(stable, flow_run_id)
    ready = presence.preclaim(cfg, project)
    if not ready.ready:
        return {"card": None, "principal": None, "project": project,
                "runner_ref": args["runner_id"], "blocked": ready.reason}
    with PX._client() as client:
        client.upsert_global_concurrency_limit_by_name("oc-work-claim", 1)
    with concurrency("oc-work-claim", occupy=1, strict=True):
        result = cli.build_oc_app_client().call("work-execution/next-work", args)
    cards = list((result or {}).get("awaiting") or [])
    return {"card": cards[0] if cards else None, "principal": (result or {}).get("principal"),
            "project": project, "runner_ref": args["runner_id"]}


def _checkpoint_writer(flow_run_id: str, card: dict):
    def write(state, *, external_handle=None, cursor=None, pending_request_id=None):
        value = PX.read_checkpoint(flow_run_id)
        value.update({"state": state, "card": {k: card.get(k) for k in
                      ("id", "board", "project", "title", "assignee", "run_id", "workdir")},
                      "external_handle": dict(external_handle or {}), "cursor": cursor,
                      "pending_request_id": pending_request_id})
        # Once a request is no longer pending, its answer must not be replayed
        # into a later elicitation after a task/Worker restart.
        if pending_request_id is None:
            value.pop("pending_answer", None)
        PX.write_checkpoint(flow_run_id, value)
        card["_checkpoint"] = value
        return value
    return write


@task(persist_result=True, retries=2, retry_delay_seconds=3)
def execute_acp(claimed: dict, config_path: str, flow_run_id: str,
                answer: dict | None = None) -> dict:
    from . import cli, tool_policy
    from .driver import DriverUnavailable
    from .workspace import WorkspaceManager
    cfg = cli.load_config(config_path)
    card = copy.deepcopy(claimed["card"])
    card["project"] = claimed["project"]
    card["_runner_id"] = claimed["runner_ref"]
    card["run_id"] = flow_run_id
    card["execution_id"] = flow_run_id
    selected_name = cli.driver_for_project(cfg, card["project"])
    selected = cli.DRIVER_REGISTRY.get(selected_name)
    if selected is None:
        raise DriverUnavailable(f"unsupported execution lane:{selected_name}")
    if selected.descriptor.protocol == "omnigent":
        workdir = cli.runtime_workdir_for(cfg, card["project"])
        if not workdir:
            return {"sig": "blocked", "reason": f"runner.runtime.no_workspace:{card['project']}"}
    else:
        workdir = cli.workdir_for(cfg, card["project"])
        if not workdir or not os.path.isdir(workdir):
            return {"sig": "blocked", "reason": f"runner.no_workdir:{card['project']}"}
    app = cli.build_oc_app_client()
    context = app.call("work-execution/card-context", {
        "card_id": card["id"], "board": card["board"], "session": True, "receiver": "assistant"})
    saved = PX.read_checkpoint(flow_run_id)
    if answer:
        saved["pending_answer"] = dict(answer)
        PX.write_checkpoint(flow_run_id, saved)
    card["_checkpoint"] = saved or None
    card["_checkpoint_fn"] = _checkpoint_writer(flow_run_id, card)
    card["_tool_policy"] = tool_policy.materialize(
        context.get("tool_policy") or card.get("tool_policy"), cfg, selected_name,
        frozen=((saved.get("external_handle") or {}).get("tool_policy") if saved else None))
    manager = None
    workspace = None
    if selected.descriptor.protocol == "omnigent":
        card["workdir"] = card["_workspace"] = workdir
    else:
        manager = WorkspaceManager(cfg)
        workspace = manager.prepare(card, workdir)
        card["workdir"] = card["_workspace"] = workspace.path
    handle = dict((saved.get("external_handle") or {}) if saved else {})
    handle["workspace"] = card["workdir"]
    handle["tool_policy"] = card["_tool_policy"]
    card["_checkpoint_fn"]("recovering" if saved else "starting", external_handle=handle,
                           cursor=saved.get("cursor") if saved else None,
                           pending_request_id=saved.get("pending_request_id") if saved else None)
    outcome = selected.run(card, context, cfg, app)
    if manager is not None and workspace is not None:
        manager.release(workspace, outcome)
    return outcome


@task(persist_result=True, retries=3, retry_delay_seconds=2)
def signal_outcome(claimed: dict, outcome: dict, config_path: str) -> dict:
    from . import cli
    card = dict(claimed["card"])
    card["run_id"] = str(outcome.get("flow_run_id") or card.get("run_id"))
    card["_runner_id"] = claimed["runner_ref"]
    app = cli.build_oc_app_client()
    request = outcome.get("hitl_request")
    if isinstance(request, dict):
        result = app.call("work-execution/block-card", {
            "card_id": card["id"], "run_id": card["run_id"], "board": card["board"],
            "runner_id": card["_runner_id"], "reason": "runner.hitl:%s" % request.get("kind", "input"),
            "question": request.get("question"), "options": request.get("options"),
            "tool_call": request.get("tool_call"), "kind": request.get("kind"),
            "source": request.get("source"), "request_id": request.get("request_id"),
            "resume": request.get("resume")})
    elif outcome.get("sig") == "done":
        result = app.call("work-execution/complete-card", {
            "card_id": card["id"], "board": card["board"], "run_id": card["run_id"],
            "runner_id": card["_runner_id"], "result": outcome.get("result") or "ACP run completed",
            "summary": outcome.get("summary") or outcome.get("result") or "ACP run completed"})
    else:
        result = app.call("work-execution/block-card", {
            "card_id": card["id"], "board": card["board"], "run_id": card["run_id"],
            "runner_id": card["_runner_id"], "reason": outcome.get("reason") or "runner.failed"})
    return {**outcome, "oc_app_signal": result}


def _runtime_wait_resume_input(checkpoint: dict, snapshot: dict | None, *, gone: bool = False):
    """Return a synthetic Prefect input only after native pending state cleared."""
    request_id = str(checkpoint.get("pending_request_id") or "")
    handle = checkpoint.get("external_handle") if isinstance(checkpoint.get("external_handle"), dict) else {}
    session_ref = str(handle.get("provider_session_ref") or "")
    if checkpoint.get("state") != "waiting_human" or not request_id.startswith(
            "omnigent:%s:" % session_ref):
        return None
    if not gone:
        pending = snapshot.get("pending_elicitations") if isinstance(snapshot, dict) else None
        if isinstance(pending, list) and pending:
            return None
        status = str((snapshot or {}).get("status") or "unknown").lower()
        if status == "unknown":
            return None
    return {
        "request_id": request_id, "kind": "permission",
        "option_kind": "resolved_external" if not gone else "session_gone",
        "text": "", "by": "omnigent-workbench", "at": "",
    }


@flow(name="oc-runner-runtime-wait-reconciler", persist_result=True)
def reconcile_runtime_waits(config_path: str) -> dict:
    """Resume Prefect when Workbench already resolved an Omnigent elicitation."""
    from . import cli
    from .runtime_client import OmnigentSessionClient, RuntimeGone, RuntimeUnavailable

    cfg = cli.load_config(config_path)
    runtime = cfg.get("runtime") if isinstance(cfg.get("runtime"), dict) else {}
    if not runtime.get("enabled"):
        return {"checked": 0, "resumed": 0}
    provider = OmnigentSessionClient(runtime)
    with PX._client() as client:
        runs = client.read_flow_runs(
            flow_run_filter=FlowRunFilter(
                state=FlowRunFilterState(type=FlowRunFilterStateType(any_=["PAUSED"])),
            ),
            limit=100,
        )
        resumed = 0
        for run in runs:
            if "oc-runner" not in set(run.tags or ()):
                continue
            checkpoint = PX.read_checkpoint(str(run.id))
            handle = checkpoint.get("external_handle") if isinstance(checkpoint.get("external_handle"), dict) else {}
            session_ref = str(handle.get("provider_session_ref") or "")
            if handle.get("provider") != "omnigent" or not session_ref:
                continue
            gone = False
            try:
                snapshot = provider.snapshot(session_ref)
            except RuntimeGone:
                snapshot, gone = None, True
            except RuntimeUnavailable:
                continue
            answer = _runtime_wait_resume_input(checkpoint, snapshot, gone=gone)
            if answer is None:
                continue
            client.resume_flow_run(run.id, run_input=answer)
            resumed += 1
    return {"checked": len(runs), "resumed": resumed}


@flow(name="oc-runner-card", persist_result=True, retries=1)
def card_flow(config_path: str, project: str) -> dict:
    from . import presence

    run_id = str(get_run_context().flow_run.id)
    claimed = claim_card(_config_path(config_path), project, run_id)
    if not claimed.get("card"):
        return {"sig": "blocked" if claimed.get("blocked") else "idle", "project": project,
                **({"reason": claimed["blocked"]} if claimed.get("blocked") else {})}
    with presence.active():
        try:
            outcome = execute_acp(claimed, config_path, run_id)
        except Exception as error:  # noqa: BLE001 -- a claimed Card must converge
            outcome = {"sig": "failed",
                       "reason": f"runner.execute:{type(error).__name__}:{error}"[:500]}
        # One Session may ask more than once. Prefect remains the durable wait
        # authority for every request; ending the flow after the second block
        # would strand the claimed Card under a dead runner identity.
        while True:
            outcome["flow_run_id"] = run_id
            signaled = signal_outcome(claimed, outcome, config_path)
            request = outcome.get("hitl_request")
            if not isinstance(request, dict):
                return signaled
            answer = suspend_flow_run(
                wait_for_input=HumanAnswer, timeout=None,
                key=f"oc-hitl-{request.get('request_id') or card_flow.name}",
            )
            try:
                outcome = execute_acp(claimed, config_path, run_id, answer.model_dump())
            except Exception as error:  # noqa: BLE001 -- resumed failures use the terminal sink
                outcome = {"sig": "failed",
                           "reason": f"runner.resume:{type(error).__name__}:{error}"[:500]}


def serve_runner(config_path: str, cfg: dict) -> None:
    from . import cli, registry

    deployments = []
    interval = max(1, int((cfg.get("poll") or {}).get("idle_seconds") or 30))
    for project in cfg.get("projects") or {}:
        deployments.append(card_flow.to_deployment(
            name=f"oc-runner-{project}", interval=interval,
            # Cancel overlapping ticks while this project's ACP run is active.
            # Queuing them would create a permanent backlog whenever startup
            # takes longer than the polling interval.
            concurrency_limit=ConcurrencyLimitConfig(
                limit=1, collision_strategy=ConcurrencyLimitStrategy.CANCEL_NEW,
                # Bound recovery after a host/container death. Prefect renews
                # this lease while a run is healthy; an orphaned slot is
                # reclaimed after the minimum supported grace period.
                grace_period_seconds=60),
            parameters={"config_path": _config_path(config_path), "project": project},
            tags=["oc-runner", f"oc-project:{project}"]))
    if any(
        (registry.get(name) is not None
         and registry.get(name).descriptor.protocol == "omnigent")
        for name in cli.project_drivers(cfg).values()
    ):
        deployments.append(reconcile_runtime_waits.to_deployment(
            name="oc-runner-runtime-waits", interval=max(10, interval),
            parameters={"config_path": _config_path(config_path)},
            tags=["oc-runner-reconciler"],
        ))
    if not deployments:
        raise RuntimeError("runner has no configured projects")
    # The core host intentionally executes one ACP Card at a time. This also
    # keeps Prefect's supported single-node SQLite profile to one flow-state
    # writer while deployment heartbeats and the scheduler use the same DB.
    serve(*deployments, limit=1, pause_on_shutdown=False,
          print_starting_message=False)


__all__ = [
    "HumanAnswer", "card_flow", "reconcile_runtime_waits", "serve_runner",
]
