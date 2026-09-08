"""Pure decisions for one automatic Task turn."""

from __future__ import annotations


AUTOMATION_EXECUTION_POLICY = {
    "policy_id": "oc.automation.task-turn",
    "version": 1,
}


def session_signal(session: dict, usage: dict) -> str:
    status = str(session.get("status") or "unknown").lower()
    if int(session.get("pending_elicitations") or 0) > 0:
        if not tuple(session.get("pending_elicitation_refs") or ()):
            raise RuntimeError("pending elicitation has no stable opaque reference")
        return "waiting_human"
    if status in {"failed", "cancelled", "canceled", "error"}:
        return "failed"
    if status != "idle":
        return "running"
    completed_turn = any(
        int(usage.get(field) or 0) > 0 for field in ("output_tokens", "total_tokens")
    ) or float(usage.get("total_cost_usd") or 0) > 0
    return "turn_complete" if completed_turn else "running"


def recovery_message(missing: list[str], *, execution_ref: str) -> str:
    return (
        "Your previous automatic turn ended before publishing all required Task "
        f"evidence ({', '.join(missing)}). Continue this same Task now. Call "
        f"Contexture open directly with ref `{execution_ref}` and follow its ACTIVE "
        "instructions and declared Publication contract. Perform and verify the requested "
        "workspace work; do not merely describe the next step. If completion is "
        "genuinely impossible or a decision is required, record the blocker and use "
        "Omnigent's native human-interaction flow instead of claiming success."
    )


__all__ = ["AUTOMATION_EXECUTION_POLICY", "recovery_message", "session_signal"]
