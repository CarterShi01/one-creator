"""A Reconciliation run read as one Agent session record (pure rules, no I/O).

A person sees a session, not a run: its title, when it happened, which Agent
uploaded it, the Project it belongs to, one line about it, what it produced or
will produce, and whether it was archived. The words a person reads are
「会话」 and 「归档」; the module keeps its name.
"""

from __future__ import annotations

import hashlib

from .model import ReconcilePlan, ReconcileRun

#: Run state -> the status a person reads.
DISCOVERED, PENDING, ARCHIVED, NOT_ARCHIVED = "discovered", "pending", "archived", "not_archived"
STATUS_LABELS = {DISCOVERED: "待归档", PENDING: "待你批准", ARCHIVED: "已归档", NOT_ARCHIVED: "不归档"}
_OUTPUT_KINDS = {"write_project_context": "page", "create_team_draft": "team_draft"}


def agent_key(client_id: str) -> str:
    """Stable folder-safe key of one Agent connection (its credential's client id).

    It is the same key the Agent roster gives a connection that has not declared
    itself (``connection-<24 hex>``), so a page can match the two.
    """
    client = str(client_id or "").strip()
    if not client:
        raise ValueError("an Agent connection is required")
    return "connection-" + hashlib.sha256(client.encode("utf-8")).hexdigest()[:24]


def session_status(run: ReconcileRun) -> str:
    if run.state == "discovered":
        return DISCOVERED
    if run.selector.kind == "record":
        # Recorded after the writes: nothing waits on the person here. A Team
        # draft among its outputs still waits in the Team's own review.
        return ARCHIVED
    if run.state == "finalized":
        written = any(
            receipt.get("outcome") == "ok" and receipt.get("action") in _OUTPUT_KINDS
            for receipt in run.receipts
        )
        return ARCHIVED if written else NOT_ARCHIVED
    if run.state in {"dismissed", "aborted"}:
        return NOT_ARCHIVED
    # collecting, awaiting_review, applying and failed_retriable all still wait
    # on the person's decision or its completion; ``state`` keeps the detail.
    return PENDING


def _outputs(run: ReconcileRun, plan: ReconcilePlan | None) -> list[dict]:
    if run.selector.kind == "record":
        return [{"kind": row.kind, "ref": row.ref, "title": row.title or None, "state": "written"}
                for row in run.outputs]
    done = {str(receipt.get("operation_id")): receipt for receipt in run.receipts
            if receipt.get("outcome") == "ok"}
    rows = []
    for operation in (plan.operations if plan is not None else ()):
        kind = _OUTPUT_KINDS.get(operation.action)
        if kind is None:
            continue
        receipt = done.get(operation.operation_id)
        ref = operation.target_ref
        if kind == "team_draft":
            result = (receipt or {}).get("result") or {}
            draft = result.get("draft") if isinstance(result, dict) else None
            ref = str((draft or {}).get("draft_id") or "") or None
        rows.append({"kind": kind, "ref": ref, "title": str(
            operation.payload.get("title") or operation.payload.get("ref") or "")[:200] or None,
            "state": "written" if receipt is not None else "planned"})
    return rows


def session_view(run: ReconcileRun, plan: ReconcilePlan | None) -> dict:
    """The public session record of one run; never evidence text or the upload."""
    source = run.source_summary[0] if run.source_summary else {}
    status = session_status(run)
    agent = run.requested_by
    project = run.target_policy.project_ref
    return {
        "session_ref": run.run_ref,
        "title": str(source.get("title") or "未命名会话")[:200],
        "session_at": run.session_at or run.created_at,
        "agent": None if agent is None or not agent.client_id else {
            "client_id": agent.client_id, "label": agent.label, "kind": agent.kind,
            "agent_key": agent_key(agent.client_id),
        },
        "project": project.removeprefix("project://") if project else None,
        "summary": run.summary,
        "scanned_at": run.scanned_at,
        "outputs": _outputs(run, plan),
        "status": status,
        "status_label": STATUS_LABELS[status],
        "state": run.state,
        "plan_digest": run.plan_digest,
        "allowed_decisions": list(run.allowed_decisions),
        "created_at": run.created_at,
        "updated_at": run.updated_at,
    }


__all__ = ["ARCHIVED", "DISCOVERED", "NOT_ARCHIVED", "PENDING", "STATUS_LABELS", "agent_key",
           "session_status", "session_view"]
