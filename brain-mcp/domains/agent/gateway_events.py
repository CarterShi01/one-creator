"""brain-mcp · native/gateway/gateway_events -- envelope validation and reshaping for
events (pure functions).

Principle: **pass values through as-is; never invent a second vocabulary.** The upstream
RFC (`docs/rfcs/hermes-run-adapter-contract.md`) already defines the envelope and the
family table; building a parallel mapping in the cockpit would only add another place for
drift.

This layer does exactly three things:
  1. **Envelope validation** -- a missing `seq` or `type` means a broken event; dropping
     it is better than making downstream guess.
  2. **Flag unknown types rather than drop them** -- when upstream adds a new event, the
     cockpit shouldn't go silently blind, but it also shouldn't pretend to recognize
     something it doesn't.
  3. **Size capping** -- a single event's payload has an upper bound. A tool's output can
     be an entire file; without a cap, one observe call could take down the whole SSE
     stream.

This layer deliberately does **not** filter content. The payload carries the agent's
actual output (tokens, tool results) -- that's exactly what the user is here to see;
trimming it at this layer would mean deciding on the user's behalf how much they're
allowed to see. The browser renders it as **untrusted data** (React escapes by default),
and that's where that responsibility belongs.
"""

# The closed set of event families defined by the upstream RFC (`hermes-run-adapter-contract.md`, Event Families section).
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
    # SSE event names actually observed from the deployed Hermes Gateway on the core machine.
    "message.delta", "reasoning.available", "run.completed",
    "run.failed", "run.cancelled", "run.canceled", "message.raw",
    # A live probe against the core machine found that Gateway emits this exact
    # spelling for completed tool calls. Keep it visible and non-unknown end to
    # end.
    "tool.completed",
})

# Same as the RFC's Reconnect Metadata section.
RUN_STATUS = frozenset({
    "queued", "running", "awaiting_approval", "awaiting_clarify", "paused",
    "cancelling", "cancelled", "failed", "completed", "expired",
    # The Gateway actually deployed on the core machine returns
    # `{"run_id": ..., "status": "started"}` when a run starts (confirmed by a live
    # probe against the core machine). Omitting this value means `shape_run` would
    # classify every run start as `unknown`. Not fatal (it can't misclassify a
    # terminal status), but a closed set missing a value that has actually been
    # observed is a closed set that's lying.
    "started",
})

# Upper bound on a single event's payload, in serialized bytes. tool.done can carry an entire file.
MAX_PAYLOAD_BYTES = 64 * 1024
# Upper bound on how many events a single observe call can return -- don't dump a hundred thousand events at once when replaying a long run.
MAX_EVENTS = 500


def run_status(raw):
    """Map a run status to the closed set. Unrecognized always becomes `unknown` (never guessed, and never defaulted to running)."""
    value = str(raw or "").strip().lower()
    return value if value in RUN_STATUS else "unknown"


def _payload(raw):
    """Pass the payload through as-is, only capping its size. Anything that isn't a dict gets wrapped as `{"value": ...}` to keep the downstream shape stable."""
    import json
    body = raw if isinstance(raw, dict) else ({} if raw is None else {"value": raw})
    try:
        encoded = json.dumps(body, ensure_ascii=False)
    except (TypeError, ValueError):
        return {"_unserializable": True}
    if len(encoded.encode("utf-8")) <= MAX_PAYLOAD_BYTES:
        return body
    # Truncation must be visible -- truncating silently would make it look like the tool only ever produced that much output.
    return {"_truncated": True, "_bytes": len(encoded.encode("utf-8")),
            "preview": encoded[:4096]}


def shape_event(raw):
    """Convert one event into its egress envelope. A broken event returns `None` (the caller drops it)."""
    item = raw if isinstance(raw, dict) else None
    if item is None:
        return None
    kind = str(item.get("type") or "").strip()
    seq = item.get("seq")
    if not kind or not isinstance(seq, (int, float)) or isinstance(seq, bool):
        # No type, or no monotonic sequence number, means it can't be deduplicated or ordered -- keeping it would only pollute downstream.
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
        # Flag it rather than drop it: when upstream adds a new event, the cockpit
        #   needs to be able to see "there's something I don't recognize," rather
        #   than quietly showing one fewer thing.
        shaped["unknown"] = True
    return shaped


def shape_observe(raw):
    """Convert a `GET /v1/runs/{id}/events` response into its egress shape.

    cursor passes through as-is -- it's an opaque handle owned by upstream, and the
    cockpit never parses or constructs it.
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
        # Upstream may return status alongside this; if present, pass it through as-is, and if absent, it's None (never guessed).
        "status": run_status(body.get("status")) if body.get("status") else None,
        "truncated": isinstance(items, list) and len(items) > MAX_EVENTS,
    }


def shape_run(raw):
    """Convert a `GET /v1/runs/{id}` response into reconnect metadata (per the RFC's Reconnect Metadata section)."""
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
