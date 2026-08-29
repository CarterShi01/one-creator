"""Durable developer/reviewer/fixer coordination over independent Sessions.

Prefect checkpoints keep the live flow cursor and transient summaries.  OC's
Runtime orchestration ledger receives only binding edges and SHA-256 evidence;
Omnigent remains authority for every Session and transcript.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from typing import Callable

from .driver import DriverUnavailable


_ROLE_REF = re.compile(r"^agent://[A-Za-z0-9][A-Za-z0-9._~/-]{0,254}$")


def config(runtime: dict) -> dict:
    value = runtime.get("orchestration")
    return dict(value) if isinstance(value, dict) else {}


def enabled(runtime: dict) -> bool:
    return config(runtime).get("enabled") is True


def valid_config(runtime: dict) -> bool:
    selected = config(runtime)
    if selected.get("enabled") is not True:
        return True
    roles = [str(selected.get(key) or "") for key in (
        "developer_role_ref", "reviewer_role_ref", "fixer_role_ref",
    )]
    try:
        rounds = int(selected.get("max_fixer_rounds", 1))
        attempts = int(selected.get("session_attempts", 2))
    except (TypeError, ValueError):
        return False
    return (
        runtime.get("agent_mode") == "session-bundle"
        and len(set(roles)) == 3
        and all(_ROLE_REF.fullmatch(role) for role in roles)
        and 0 <= rounds <= 5 and 1 <= attempts <= 5
        and selected.get("retention", "keep") in {"keep", "archive-release"}
    )


def _workitem_ref(context: object) -> str:
    if not isinstance(context, dict):
        return ""
    pack = context.get("context") if isinstance(context.get("context"), dict) else {}
    subject = context.get("subject") if isinstance(context.get("subject"), dict) else {}
    value = str(pack.get("subject_ref") or subject.get("workitem_ref") or "").strip()
    return value if value.startswith("workitem://") else ""


def _review(value: str) -> tuple[str, str]:
    try:
        document = json.loads(value)
    except (TypeError, json.JSONDecodeError) as error:
        raise ValueError("reviewer must return one JSON object") from error
    if (not isinstance(document, dict)
            or set(document) - {"decision", "summary"}
            or document.get("decision") not in {"accepted", "changes-requested"}
            or not isinstance(document.get("summary"), str)
            or not document["summary"].strip()
            or len(document["summary"]) > 4000):
        raise ValueError("reviewer decision JSON has an invalid shape")
    return str(document["decision"]), document["summary"].strip()


def _stage_prompt(kind: str, *, parent: dict | None, orchestration_id: str) -> str:
    prior = ""
    if parent:
        summary = str(parent.get("terminal_summary") or "")[:4000]
        prior = (
            "\nParent evidence:\n"
            f"- binding: {parent.get('binding_id') or 'unknown'}\n"
            f"- sha256: {parent.get('evidence_sha256') or 'unknown'}\n"
            + (f"- summary: {summary}\n" if summary else "")
        )
    if kind == "developer":
        instruction = (
            "Implement the Card in the shared runtime workspace. Run proportionate checks and "
            "finish with a concise evidence summary."
        )
    elif kind == "fixer":
        instruction = (
            "Apply the review changes in the shared runtime workspace, verify them, and finish "
            "with a concise evidence summary."
        )
    else:
        instruction = (
            "Independently inspect the current workspace, diff and tests. Do not modify files. "
            "Your entire final response MUST be one JSON object with exactly: "
            '{"decision":"accepted|changes-requested","summary":"..."}.'
        )
    return (
        f"\nMulti-Session orchestration: {orchestration_id}\n"
        f"Stage: {kind}\n{instruction}\n{prior}"
    )


def run(
    card: dict, context: dict, cfg: dict, app,
    single_run: Callable[[dict, dict, dict, object], dict],
) -> dict:
    runtime = cfg.get("hands") if isinstance(cfg.get("hands"), dict) else {}
    selected = config(runtime)
    if not valid_config(runtime):
        raise DriverUnavailable("hands.orchestration.invalid_config")
    writer = card.get("_checkpoint_fn")
    if not callable(writer):
        raise DriverUnavailable("hands.orchestration.checkpoint_required")
    checkpoint = card.get("_checkpoint") if isinstance(card.get("_checkpoint"), dict) else {}
    outer_handle = dict(checkpoint.get("external_handle") or {})
    flow_state = dict(outer_handle.get("execution_orchestration") or {})
    stages = dict(flow_state.get("stages") or {})
    flow_state["stages"] = stages

    def persist(*, pending_request_id: str | None = None) -> None:
        outer_handle["execution_orchestration"] = flow_state
        writer("running", external_handle=outer_handle,
               pending_request_id=pending_request_id)

    workitem_ref = _workitem_ref(context)
    if not workitem_ref:
        raise DriverUnavailable("runtime.context.workitem_ref_missing")
    project = str(card.get("project") or "")
    card_ref = "card://%s/%s" % (card.get("board"), card.get("id"))
    roles = {
        "developer": str(selected["developer_role_ref"]),
        "reviewer": str(selected["reviewer_role_ref"]),
        "fixer": str(selected["fixer_role_ref"]),
    }
    if not flow_state.get("orchestration_id"):
        created = app.call("work-execution/create-orchestration", {
            "runner_id": card.get("_runner_id"),
            "project_ref": "project://" + project,
            "workitem_ref": workitem_ref, "card_ref": card_ref,
            "developer_role_ref": roles["developer"],
            "reviewer_role_ref": roles["reviewer"],
            "fixer_role_ref": roles["fixer"],
            "max_fixer_rounds": int(selected.get("max_fixer_rounds", 1)),
            "idempotency_key": "runtime-orchestration:%s:%s" % (
                card.get("run_id"), card.get("id"),
            ),
        })
        ledger = created.get("orchestration")
        if not isinstance(ledger, dict):
            raise DriverUnavailable("hands.orchestration.create_invalid")
        flow_state.update({
            "orchestration_id": ledger.get("orchestration_id"),
            "ledger_revision": ledger.get("revision"),
        })
        persist()

    orchestration_id = str(flow_state.get("orchestration_id") or "")
    ledger = app.call("work-execution/orchestration-get", {
        "orchestration_id": orchestration_id,
    })

    def accepted_result(current_ledger: dict) -> dict:
        latest_steps = list(current_ledger.get("steps") or [])
        latest_key = str(latest_steps[-1].get("step_key") or "") if latest_steps else ""
        summary = str(stages.get(latest_key, {}).get(
            "decision_summary") or "review accepted")[:4000]
        result = {
            "sig": "done", "result": "multi-Session review accepted",
            "summary": summary, "orchestration_id": orchestration_id,
        }
        if selected.get("retention", "keep") == "keep":
            return result

        retention = flow_state.get("retention")
        if not isinstance(retention, dict):
            retention = {}
            flow_state["retention"] = retention
        for step in latest_steps:
            binding_id = str(step.get("binding_id") or "")
            if not binding_id:
                raise DriverUnavailable("hands.orchestration.retention_binding_missing")
            saved = retention.get(binding_id)
            if isinstance(saved, dict) and saved.get("state") == "released":
                continue
            managed = app.call("hands/managed-session-get", {
                "binding_id": binding_id,
            })
            binding = managed.get("binding") if isinstance(managed, dict) else None
            if not isinstance(binding, dict):
                raise DriverUnavailable("hands.orchestration.retention_binding_invalid")
            if binding.get("relationship") != "released":
                session = managed.get("session")
                if session is None and not managed.get("gone"):
                    raise DriverUnavailable(
                        "hands.orchestration.retention_provider_unavailable"
                    )
                if isinstance(session, dict) and session.get("archived") is not True:
                    archived = app.call("hands/archive-managed-session", {
                        "runner_id": card.get("_runner_id"),
                        "binding_id": binding_id,
                        "expected_revision": binding["revision"],
                    })
                    binding = archived.get("binding") if isinstance(archived, dict) else None
                    if not isinstance(binding, dict):
                        raise DriverUnavailable(
                            "hands.orchestration.retention_archive_invalid"
                        )
                    retention[binding_id] = {
                        "state": "archived", "revision": binding.get("revision"),
                    }
                    persist()
                released = app.call("hands/release-binding", {
                    "runner_id": card.get("_runner_id"),
                    "binding_id": binding_id,
                    "expected_revision": binding["revision"],
                })
                if not isinstance(released, dict) or released.get("relationship") != "released":
                    raise DriverUnavailable(
                        "hands.orchestration.retention_release_invalid"
                    )
                binding = released
            retention[binding_id] = {
                "state": "released", "revision": binding.get("revision"),
            }
            persist()
        if current_ledger.get("relationship") != "released":
            current_ledger = app.call("work-execution/close-orchestration", {
                "runner_id": card.get("_runner_id"),
                "orchestration_id": orchestration_id,
                "expected_revision": current_ledger["revision"], "outcome": "released",
            })
            if (not isinstance(current_ledger, dict)
                    or current_ledger.get("relationship") != "released"):
                raise DriverUnavailable(
                    "hands.orchestration.retention_orchestration_release_invalid"
                )
            flow_state["ledger_revision"] = current_ledger.get("revision")
            persist()
        return {**result, "retention": "archive-release"}

    if (ledger.get("relationship") == "released"
            and ledger.get("state") == "review-accepted"):
        return accepted_result(ledger)
    if ledger.get("relationship") != "active":
        return {
            "sig": "failed", "reason": "hands.orchestration.released",
            "orchestration_id": orchestration_id,
        }
    if ledger.get("state") == "review-accepted":
        return accepted_result(ledger)
    if ledger.get("state") != "active":
        return {
            "sig": "failed", "reason": "hands.orchestration.%s" % ledger.get("state"),
            "orchestration_id": orchestration_id,
        }

    maximum_steps = 64
    for _ in range(maximum_steps):
        steps = list(ledger.get("steps") or [])
        latest = steps[-1] if steps else None
        parent = None
        if latest is None:
            kind = "developer"
        elif latest.get("outcome") in {"failed", "cancelled"}:
            kind = str(latest.get("kind") or "")
            parent_key = str(latest.get("parent_step_key") or "")
            logical_attempts = [
                row for row in steps
                if row.get("kind") == kind
                and str(row.get("parent_step_key") or "") == parent_key
            ]
            if len(logical_attempts) >= int(selected.get("session_attempts", 2)):
                closed = app.call("work-execution/close-orchestration", {
                    "runner_id": card.get("_runner_id"),
                    "orchestration_id": orchestration_id,
                    "expected_revision": ledger["revision"], "outcome": "failed",
                })
                flow_state["ledger_revision"] = closed.get("revision")
                persist()
                return {
                    "sig": "failed", "reason": "hands.orchestration.session_attempts_exhausted",
                    "orchestration_id": orchestration_id,
                }
            if parent_key:
                parent = next((row for row in steps if row.get("step_key") == parent_key), None)
        elif latest.get("kind") in {"developer", "fixer"} and latest.get("outcome") == "produced":
            kind, parent = "reviewer", latest
        elif latest.get("kind") == "reviewer" and latest.get("outcome") == "changes-requested":
            changes = sum(
                row.get("kind") == "reviewer" and row.get("outcome") == "changes-requested"
                for row in steps
            )
            if changes > int(selected.get("max_fixer_rounds", 1)):
                closed = app.call("work-execution/close-orchestration", {
                    "runner_id": card.get("_runner_id"),
                    "orchestration_id": orchestration_id,
                    "expected_revision": ledger["revision"], "outcome": "failed",
                })
                flow_state["ledger_revision"] = closed.get("revision")
                persist()
                return {
                    "sig": "failed", "reason": "hands.orchestration.fixer_rounds_exhausted",
                    "orchestration_id": orchestration_id,
                }
            kind, parent = "fixer", latest
        elif latest.get("kind") == "reviewer" and latest.get("outcome") == "accepted":
            return {
                "sig": "done", "result": "multi-Session review accepted",
                "summary": str(stages.get(latest["step_key"], {}).get(
                    "decision_summary") or "review accepted")[:4000],
                "orchestration_id": orchestration_id,
            }
        else:
            raise DriverUnavailable("hands.orchestration.invalid_ledger_state")

        attempt = 1 + sum(row.get("kind") == kind for row in steps)
        step_key = f"{kind}-{attempt}"
        stage = dict(stages.get(step_key) or {})
        parent_key = str((parent or {}).get("step_key") or "") or None
        parent_stage = stages.get(parent_key or "") if parent_key else None
        stage_card = copy.copy(card)
        stage_card.update({
            "assignee": roles[kind],
            "run_id": "%s:%s" % (card.get("run_id"), step_key),
            "_execution_orchestration_stage": True,
            "_execution_orchestration_prompt": _stage_prompt(
                kind, parent=parent_stage, orchestration_id=orchestration_id,
            ),
        })
        if kind == "reviewer":
            from .tool_policy import narrow_filesystem
            stage_card["_tool_policy"] = narrow_filesystem(
                stage_card.get("_tool_policy"), "read-only",
            )
        root_pending = str(checkpoint.get("pending_request_id") or "")
        if (root_pending and root_pending == str(stage.get("pending_request_id") or "")
                and isinstance(checkpoint.get("pending_answer"), dict)):
            stage["pending_answer"] = dict(checkpoint["pending_answer"])
        stage_card["_checkpoint"] = stage or None

        def stage_writer(state: str, *, external_handle=None, cursor=None,
                         pending_request_id=None, _key=step_key):
            current = dict(stages.get(_key) or {})
            current.update({
                "state": state, "external_handle": dict(external_handle or {}),
                "cursor": cursor, "pending_request_id": pending_request_id,
            })
            if pending_request_id is None:
                current.pop("pending_answer", None)
            stages[_key] = current
            flow_state["active_step"] = _key
            persist(pending_request_id=pending_request_id)
            return current

        stage_card["_checkpoint_fn"] = stage_writer
        outcome = single_run(stage_card, context, cfg, app)
        if isinstance(outcome.get("hitl_request"), dict):
            return {**outcome, "orchestration_id": orchestration_id,
                    "orchestration_step": step_key}
        binding_id = str(outcome.get("binding_id") or "")
        if not binding_id:
            return {**outcome, "orchestration_id": orchestration_id,
                    "reason": outcome.get("reason") or "hands.orchestration.no_binding"}
        raw_summary = str(
            outcome.get("summary") or outcome.get("result") or outcome.get("reason") or ""
        )[:4000]
        result_outcome = "produced" if outcome.get("sig") == "done" else "failed"
        decision_summary = ""
        if kind == "reviewer" and outcome.get("sig") == "done":
            try:
                result_outcome, decision_summary = _review(raw_summary)
            except ValueError:
                result_outcome = "failed"
        evidence = hashlib.sha256(raw_summary.encode()).hexdigest()
        stage = dict(stages.get(step_key) or {})
        stage.update({
            "binding_id": binding_id, "terminal_summary": raw_summary,
            "decision_summary": decision_summary,
            "evidence_sha256": evidence, "ledger_outcome": result_outcome,
        })
        stages[step_key] = stage
        persist()
        appended = app.call("work-execution/append-orchestration-step", {
            "runner_id": card.get("_runner_id"),
            "orchestration_id": orchestration_id,
            "expected_revision": ledger["revision"], "step_key": step_key,
            "kind": kind, "role_ref": roles[kind], "binding_id": binding_id,
            "parent_step_key": parent_key, "attempt": attempt,
            "outcome": result_outcome, "evidence_sha256": evidence,
        })
        ledger = appended.get("orchestration")
        if not isinstance(ledger, dict):
            raise DriverUnavailable("hands.orchestration.append_invalid")
        flow_state["ledger_revision"] = ledger.get("revision")
        flow_state["active_step"] = None
        persist()
        if ledger.get("state") == "review-accepted":
            return accepted_result(ledger)
    raise DriverUnavailable("hands.orchestration.step_limit_exceeded")


__all__ = ["config", "enabled", "run", "valid_config"]
