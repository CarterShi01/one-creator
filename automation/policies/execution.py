"""Pure decisions for one automatic Task turn."""

from __future__ import annotations

import hashlib
import json


AUTOMATION_EXECUTION_POLICY = {
    "policy_id": "oc.automation.task-turn",
    "version": 1,
}


def session_signal(session: dict, usage: dict, *, delivery_state: str | None = None) -> str:
    status = str(session.get("status") or "unknown").lower()
    if int(session.get("pending_elicitations") or 0) > 0:
        if not tuple(session.get("pending_elicitation_refs") or ()):
            raise RuntimeError("pending elicitation has no stable opaque reference")
        return "waiting_human"
    if status in {"failed", "cancelled", "canceled", "error"}:
        return "failed"
    if status != "idle":
        return "running"
    if delivery_state is not None:
        if delivery_state not in {"absent", "pending", "responded", "failed"}:
            raise RuntimeError("automatic delivery state is invalid")
        if delivery_state == "failed":
            return "failed"
        return "turn_complete" if delivery_state == "responded" else "running"
    completed_turn = any(
        int(usage.get(field) or 0) > 0 for field in ("output_tokens", "total_tokens")
    ) or float(usage.get("total_cost_usd") or 0) > 0
    return "turn_complete" if completed_turn else "running"


def human_wait_key(attempt_id: str, session: dict, *, running_state_id: str) -> str:
    """Identify a live wait within one authoritative Prefect RUNNING state.

    Prefect consumes pause keys for the lifetime of the flow. Different pending
    requests must not share a key. An early manual resume must also be able to
    pause the *same* unresolved request again: Prefect does not increment
    run_count on resume, but creates a new RUNNING state id. Never use a random
    key or timestamps from polling, which would defeat same-state idempotency.
    """
    session_ref = session.get("ref")
    refs = session.get("pending_elicitation_refs")
    identities = (attempt_id, session_ref, running_state_id)
    if any(not isinstance(value, str) or not value.strip() for value in identities):
        raise ValueError("human wait requires Attempt, Session and RUNNING state identity")
    if (not isinstance(refs, (list, tuple)) or not refs
            or any(not isinstance(value, str) or not value.strip() for value in refs)):
        raise RuntimeError("human wait has no stable opaque reference")
    payload = [attempt_id, session_ref, sorted(set(refs)), running_state_id]
    digest = hashlib.sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()
    return f"oc-work-hitl-v2-{digest}"


def recovery_message(missing: list[str], *, execution_ref: str) -> str:
    return (
        "Your previous automatic turn ended before publishing all required Task "
        f"evidence ({', '.join(missing)}). Continue this same Task now. Call "
        f"Contexture open directly with ref `{execution_ref}` and follow its ACTIVE "
        "instructions and declared Publication contract. Perform and verify the requested "
        "workspace work; do not merely describe the next step. Judge acceptance only from "
        "the Task's requested deliverable and observable criteria. In automatic execution, "
        "Task lifecycle completion is platform-owned: do not call move-task, and do not make "
        "done/blocked status or a refused lifecycle mutation an acceptance criterion. When "
        "every requested criterion passes, publish the exact standalone `OC-ACCEPTANCE: PASS` "
        "line; the automation evidence check will then move the Task to done. If completion is "
        "genuinely impossible or a decision is required, record the blocker and use "
        "Omnigent's native human-interaction flow instead of claiming success."
    )


__all__ = ["AUTOMATION_EXECUTION_POLICY", "human_wait_key", "recovery_message",
           "session_signal"]
