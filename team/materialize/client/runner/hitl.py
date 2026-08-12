#!/usr/bin/env python3
"""Hand a human-in-the-loop ACP request to the brain to project, without composing
the format here.

Composing the marker and JSON itself, and calling the board comment and signal
tools directly, once left the format living in a runner-private module that
nothing on the cockpit side recognized, with the pending → resolved state
transition never actually implemented. That broke the invariant that there is
exactly one source of truth (the Backlog Card comment) with exactly two
interaction trigger points — the hands, and the cockpit.

Now the runner only describes the request (the question, options, and a resume
handle) through one `work_signal` call, and the format plus the state machine
live entirely on the brain side. One implementation, two surfaces reading the
same thing.

The shape is copied straight from ACP: `options` travels unchanged, and the
runner does not translate it — translating into the Hermes Gateway's own
vocabulary belongs to the brain-side relay layer, and doing it here would create
a second translation point.
"""
from __future__ import annotations


def _payload(event):
    if isinstance(event, dict):
        payload = event.get("payload")
        return payload if isinstance(payload, dict) else event
    return {}


def _options(payload):
    """Take ACP's options; empty when absent, so the brain side applies the default
    closed set — kept in exactly one place."""
    out = []
    for raw in (payload.get("options") or []):
        if not isinstance(raw, dict):
            continue
        opt_id = raw.get("optionId") or raw.get("option_id") or raw.get("kind")
        if not opt_id:
            continue
        out.append({"optionId": str(opt_id),
                    "name": str(raw.get("name") or opt_id),
                    "kind": str(raw.get("kind") or "")})
    return out


def request_from_event(event, *, gateway_run_id, card):
    """An ACP event → the structured pending-item arguments for `work_signal`.

    `kind` has exactly two values, matching both the brain side and ACP itself,
    which has no separate clarify RPC: `permission` for a permission request,
    `input` for a turn ending while waiting on the user.
    """
    payload = _payload(event)
    etype = str(event.get("type") or payload.get("type") or "")
    is_permission = (etype in ("approval.requested", "session/request_permission")
                     or bool(payload.get("approval_id")) or bool(payload.get("options")))
    kind = "permission" if is_permission else "input"
    request_id = (payload.get("approval_id") or payload.get("clarify_id")
                  or payload.get("request_id") or event.get("event_id") or event.get("seq"))
    question = (payload.get("question") or payload.get("summary") or payload.get("command")
                or payload.get("message") or payload.get("reason") or "")
    tool_call = payload.get("toolCall") or payload.get("tool_call") or {}
    return {
        "request_id": str(request_id or ""),
        "kind": kind,
        "question": str(question or "")[:2000],
        "options": _options(payload),
        "tool_call": tool_call if isinstance(tool_call, dict) else {},
        "source": "acp",
        # an opaque resume handle the brain-side relay uses to tell whether the live
        # run still exists and where to respond
        "resume": {"gateway_run_id": str(gateway_run_id or ""),
                   "request_id": str(request_id or "")},
    }


def project(mcp, card, request):
    """One `work_signal` call. No comment is written here; see the module docstring."""
    return mcp.call("work_signal", {
        "task_id": card.get("id"),
        "run_id": card.get("run_id"),
        "board": card.get("board"),
        "sig": "blocked",
        "question": request.get("question"),
        "options": request.get("options"),
        "tool_call": request.get("tool_call"),
        "kind": request.get("kind"),
        "source": request.get("source"),
        "request_id": request.get("request_id"),
        "resume": request.get("resume"),
    })
