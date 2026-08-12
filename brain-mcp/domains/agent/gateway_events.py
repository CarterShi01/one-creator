"""brain-mcp - native/gateway/gateway_events: event-envelope validation and shaping (pure
functions).

Principle: pass data through unchanged, never invent a second vocabulary. The upstream RFC
(`docs/rfcs/hermes-run-adapter-contract.md`) already defines the envelope and the family table;
building a second mapping in the cockpit would just be one more place for the two to drift apart.

This layer does exactly three things:
  1. Envelope validation -- an event missing `seq` or `type` is a bad event, and dropping it beats
     leaving downstream to guess.
  2. Marks unknown types instead of dropping them -- when the upstream adds a new event, the cockpit
     shouldn't silently go blind, but it also shouldn't pretend to recognize something it doesn't.
  3. Size capping -- a single event's payload has an upper bound. Tool output can be an entire file,
     and without a cap one observe call could take down the whole SSE stream.

This deliberately does not filter content. The payload carries the agent's real output (tokens, tool
results), and that's exactly what the user is there to see; trimming it here would mean deciding on
the user's behalf how much they're allowed to see. The browser side renders it as untrusted data
(React escapes by default), and that's where that responsibility belongs.
"""

# The closed set of event families defined by the upstream RFC (`hermes-run-adapter-contract.md`
# section Event Families).
KNOWN_TYPES = frozenset({
    "run.started", "status",
    "token.delta",
    "reasoning.delta", "reasoning.done",
    "progress",
    "tool.started", "tool.updated", "tool.done",
    "approval.requested", "approval.resolved",
    "clarify.requested", "clarify.resolved",
    "title.updated",
    "usage.updated", "usage.final",
    "error", "done",
    # SSE event names observed from the deployed Hermes Gateway on the core machine.
    "message.delta", "reasoning.available", "run.completed",
    "run.failed", "run.cancelled", "run.canceled", "message.raw",
    # A live probe against the core machine found the Gateway emits this exact spelling for
    # completed tool calls. Keep it visible and non-unknown end to end.
    "tool.completed",
})

# Same shape as the RFC's Reconnect Metadata section.
RUN_STATUS = frozenset({
    "queued", "running", "awaiting_approval", "awaiting_clarify", "paused",
    "cancelling", "cancelled", "failed", "completed", "expired",
    # The actually-deployed Gateway responds with `{"run_id": ..., "status": "started"}` when a run
    # starts, as measured directly against the core machine. Missing this value means `shape_run`
    # would classify every start event's status as `unknown`. That's not fatal (it can't be mistaken
    # for a terminal state), but a closed set that's missing a value it has actually observed is a
    # closed set that's lying.
    "started",
})

# Upper bound on a single event's payload, in serialized bytes. tool.done can carry an entire
# file.
MAX_PAYLOAD_BYTES = 64 * 1024
# Upper bound on how many events a single observe call returns -- replaying a long run shouldn't
# dump a hundred thousand events at once.
MAX_EVENTS = 500


def run_status(raw):
    """Maps a run status to the closed set. Anything unrecognized becomes `unknown` -- never guessed at, and never defaulted to running."""
    value = str(raw or "").strip().lower()
    return value if value in RUN_STATUS else "unknown"


def _payload(raw):
    """Passes the payload through unchanged, only capping its size. Anything that isn't a dict gets wrapped as `{"value": ...}` to keep the downstream shape stable."""
    import json
    body = raw if isinstance(raw, dict) else ({} if raw is None else {"value": raw})
    try:
        encoded = json.dumps(body, ensure_ascii=False)
    except (TypeError, ValueError):
        return {"_unserializable": True}
    if len(encoded.encode("utf-8")) <= MAX_PAYLOAD_BYTES:
        return body
    # Truncation has to be visible -- a silent truncation would make it look like the tool only ever
# produced this much output.
    return {"_truncated": True, "_bytes": len(encoded.encode("utf-8")),
            "preview": encoded[:4096]}


def shape_event(raw):
    """Shapes a single event into its egress envelope. A bad event returns `None` (the caller drops it)."""
    item = raw if isinstance(raw, dict) else None
    if item is None:
        return None
    kind = str(item.get("type") or "").strip()
    seq = item.get("seq")
    if not kind or not isinstance(seq, (int, float)) or isinstance(seq, bool):
        # No type, or no monotonic sequence number, means it can't be deduped or ordered -- keeping it
        # would just pollute downstream.
        return None
    shaped = {
        "event_id": str(item.get("event_id") or "")[:128] or None,
        "seq": int(seq),
        "run_id": str(item.get("run_id") or "")[:128] or None,
        "session_id": str(item.get("session_id") or "")[:128] or None,
        "type": kind[:64],
        "created_at": item.get("created_at") if isinstance(item.get("created_at"), (int, float)) else None,
        "terminal": bool(item.get("terminal")),
        "payload": _payload(item.get("payload")),
    }
    if kind not in KNOWN_TYPES:
        # Marked rather than dropped: when the upstream adds a new event, the cockpit needs to be able to
        #   see "there's something here I don't recognize," not silently show one fewer piece of
        #   content.
        shaped["unknown"] = True
    return shaped


def shape_observe(raw):
    """Shapes the response of `GET /v1/runs/{id}/events` for egress.

    cursor passes through unchanged -- it's an opaque handle from the upstream that the cockpit
    never parses or constructs.
    """
    body = raw if isinstance(raw, dict) else {}
    items = body.get("events")
    events = []
    if isinstance(items, list):
        for item in items[:MAX_EVENTS]:
            shaped = shape_event(item)
            if shaped is not None:
                events.append(shaped)
    cursor = body.get("cursor")
    return {
        "events": events,
        "cursor": str(cursor)[:256] if cursor not in (None, "") else None,
        # The upstream may return status alongside this; if present it passes through, if absent it's
        # None -- never guessed at.
        "status": run_status(body.get("status")) if body.get("status") else None,
        "truncated": isinstance(items, list) and len(items) > MAX_EVENTS,
    }


def shape_run(raw):
    """Shapes the response of `GET /v1/runs/{id}` into reconnect metadata (per the RFC's Reconnect Metadata section)."""
    body = raw if isinstance(raw, dict) else {}
    controls = body.get("active_controls")
    return {
        "run_id": str(body.get("run_id") or "")[:128] or None,
        "session_id": str(body.get("session_id") or "")[:128] or None,
        "status": run_status(body.get("status")),
        "last_event_id": str(body.get("last_event_id") or "")[:128] or None,
        "terminal_state": str(body.get("terminal_state") or "")[:64] or None,
        "active_controls": [str(c)[:64] for c in controls][:16] if isinstance(controls, list) else [],
        "pending_approval_id": str(body.get("pending_approval_id") or "")[:128] or None,
        "pending_clarify_id": str(body.get("pending_clarify_id") or "")[:128] or None,
    }
