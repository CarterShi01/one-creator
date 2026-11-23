"""Pure Information Event shape and lifecycle rules."""

from __future__ import annotations

import hashlib
import json


STAGES = ("received", "enriched", "triaged", "actioned", "delivered", "archived", "failed")
PRIORITIES = frozenset(("p0", "p1", "p2", "p3"))
_FORWARD = {
    "received": frozenset(("enriched", "triaged", "archived", "failed")),
    "enriched": frozenset(("triaged", "archived", "failed")),
    "triaged": frozenset(("actioned", "archived", "failed")),
    "actioned": frozenset(("delivered", "archived", "failed")),
    "delivered": frozenset(("archived",)),
    "archived": frozenset(),
    "failed": frozenset(("received", "enriched", "triaged", "actioned", "archived")),
}


def canonical_event(command: dict, *, now: str) -> dict:
    source = str(command.get("source") or "").strip().lower()
    source_event_id = str(command.get("source_event_id") or "").strip()
    kind = str(command.get("kind") or "message").strip().lower()
    payload = command.get("payload")
    if not source or not source_event_id or not isinstance(payload, dict):
        raise ValueError("source, source_event_id and object payload are required")
    if len(source) > 64 or len(source_event_id) > 512 or len(kind) > 64:
        raise ValueError("information source identity is too long")
    fingerprint = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if len(fingerprint.encode("utf-8")) > 2_000_000:
        raise ValueError("information payload exceeds 2 MB")
    event_id = "info_" + hashlib.sha256(
        f"{source}\0{source_event_id}".encode()
    ).hexdigest()[:24]
    priority = str(command.get("priority") or "p2").strip().lower()
    if priority not in PRIORITIES:
        raise ValueError("priority must be p0, p1, p2 or p3")
    return {
        "schema": "oc.information-event/1",
        "event_id": event_id,
        "source": source,
        "source_event_id": source_event_id,
        "kind": kind,
        "stage": "received",
        "priority": priority,
        "occurred_at": str(command.get("occurred_at") or now),
        "received_at": now,
        "updated_at": now,
        "thread_ref": str(command.get("thread_ref") or "")[:1000],
        "payload": payload,
        "payload_digest": hashlib.sha256(fingerprint.encode()).hexdigest(),
        "handled_by": "info-interaction-officer",
        "history": [{"stage": "received", "at": now}],
    }


def transition(event: dict, stage: str, *, now: str, facts: dict | None = None) -> dict:
    current = str(event.get("stage") or "")
    stage = str(stage or "").strip().lower()
    if current not in _FORWARD or stage not in _FORWARD[current]:
        raise ValueError(f"invalid information transition: {current} -> {stage}")
    value = dict(event)
    value["stage"] = stage
    value["updated_at"] = now
    if facts:
        value.update(facts)
    value["history"] = [*(event.get("history") or []), {"stage": stage, "at": now}]
    return value


__all__ = ["PRIORITIES", "STAGES", "canonical_event", "transition"]
