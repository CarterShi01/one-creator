#!/usr/bin/env python3
"""runner/hitl.py — project ACP pending requests onto Kanban."""
from __future__ import annotations

import json


MARKER = "OC_HITL_REQUEST"


def _payload(event):
    if isinstance(event, dict):
        payload = event.get("payload")
        return payload if isinstance(payload, dict) else event
    return {}


def request_from_event(event, *, gateway_run_id, card):
    payload = _payload(event)
    kind = str(event.get("type") or payload.get("type") or "")
    is_approval = kind == "approval.requested" or payload.get("approval_id")
    is_clarify = kind == "clarify.requested" or payload.get("clarify_id")
    request_type = "approval" if is_approval else "clarify" if is_clarify else "unknown"
    request_id = (
        payload.get("approval_id") if request_type == "approval" else payload.get("clarify_id")
    ) or payload.get("request_id") or event.get("event_id") or event.get("seq")
    question = (payload.get("question") or payload.get("summary") or payload.get("command")
                or payload.get("message") or payload.get("reason") or "")
    choices = payload.get("choices")
    if request_type == "approval" and not choices:
        choices = ["once", "session", "deny"]
    out = {
        "source": "acp",
        "gateway_run_id": gateway_run_id,
        "request_id": str(request_id or ""),
        "request_type": request_type,
        "workitem": card.get("workitem") or card.get("workitem_ref"),
        "card": card.get("id"),
        "board": card.get("board"),
        "run_id": card.get("run_id"),
        "question": str(question or "")[:2000],
        "choices": list(choices or []),
        "status": "pending",
    }
    return out


def comment_body(request):
    return (
        f"{MARKER}\n"
        "```json\n"
        + json.dumps(request, ensure_ascii=False, sort_keys=True, indent=2)
        + "\n```\n"
        "回答路径:/next 或 cockpit。若 live ACP run 仍在,回答应同步 respond 回 Gateway;否则保留答案供 runner resume。"
    )


def project(mcp, card, request):
    task_id = card.get("id")
    board = card.get("board")
    mcp.call("kanban_comment", {
        "task_id": task_id,
        "board": board,
        "body": comment_body(request),
        "author": "oc-runner",
    })
    q = request.get("question") or request.get("request_type") or "HITL"
    reason = "hitl:%s:%s" % (request.get("request_type") or "unknown", str(q)[:180])
    return mcp.call("work_signal", {
        "task_id": task_id,
        "run_id": card.get("run_id"),
        "sig": "blocked",
        "reason": reason,
        "board": board,
    })
