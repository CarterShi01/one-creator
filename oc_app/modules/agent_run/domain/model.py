"""Pure AgentRun identity, scope, event and wire-shape rules."""

from __future__ import annotations

import json
import re
from typing import Protocol

from .errors import AgentRunInvalid

_ID = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.:-]{0,127}$")
_PROJECT = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")
_STATUS_ALIASES = {
    "started": "running", "stopping": "cancelling",
    "waiting_for_approval": "awaiting_approval",
}
_TERMINAL = {
    "run.completed": "completed", "done": "completed",
    "run.failed": "failed", "error": "failed",
    "run.cancelled": "cancelled", "run.canceled": "cancelled",
}
_EVENT_ALIASES = {
    "approval.request": "approval.requested",
    "approval.responded": "approval.resolved",
}


class AgentRunActorLike(Protocol):
    subject: str
    founder: bool
    allowed_projects: tuple[str, ...]


def check_id(value: object, field: str = "run_id") -> str:
    text = str(value or "").strip()
    if not text or not _ID.match(text):
        raise AgentRunInvalid(f"{field} 形状非法")
    return text


def authorize_target(target: object, actor: AgentRunActorLike) -> str | None:
    value = str(target or "").strip()
    if not value:
        return None
    if len(value) > 200:
        raise AgentRunInvalid("action_target_ref 过长")
    if value.startswith("project://"):
        project = value.removeprefix("project://")
        if not _PROJECT.fullmatch(project):
            raise AgentRunInvalid("action_target_ref project 非法")
        if not actor.founder and project not in set(actor.allowed_projects):
            raise PermissionError("project is not authorized for this principal")
        return value
    if not actor.founder:
        raise PermissionError("non-project Agent Run targets require founder scope")
    return value


def normalize_status(value: object) -> str | None:
    raw = str(value or "").strip().lower()
    return _STATUS_ALIASES.get(raw, raw or None)


def normalize_event(raw: object, run_id: str, seq: int) -> tuple[dict, str | None]:
    event = dict(raw) if isinstance(raw, dict) else {"event": "message.raw", "raw": raw}
    wire = str(event.get("type") or event.get("event") or "message.raw")
    kind = _EVENT_ALIASES.get(wire, wire)
    event.update(type=kind, event=kind, seq=seq,
                 run_id=event.get("run_id") or run_id,
                 event_id=event.get("event_id") or f"{run_id}:{seq}")
    if event.get("timestamp") is not None and event.get("created_at") is None:
        event["created_at"] = event["timestamp"]
    if not isinstance(event.get("payload"), dict):
        event["payload"] = {key: value for key, value in event.items() if key not in {
            "event", "type", "seq", "event_id", "run_id", "session_id",
            "timestamp", "created_at", "terminal", "payload",
        }}
    if kind == "approval.requested":
        event["payload"].setdefault("approval_id", f"approval_{seq}")
        event["approval_id"] = event["payload"]["approval_id"]
    terminal = _TERMINAL.get(kind)
    if terminal:
        event["terminal"] = True
    return event, terminal


def shape_run(raw: object) -> dict:
    item = raw if isinstance(raw, dict) else {}
    controls = item.get("active_controls")
    return {
        "run_id": str(item.get("run_id") or "")[:128] or None,
        "session_id": str(item.get("session_id") or "")[:128] or None,
        "status": normalize_status(item.get("status")) or "unknown",
        "last_event_id": str(item.get("last_event_id") or "")[:128] or None,
        "terminal_state": str(item.get("terminal_state") or "")[:64] or None,
        "active_controls": [str(value)[:64] for value in controls][:16]
        if isinstance(controls, list) else [],
        "pending_approval_id": str(item.get("pending_approval_id") or "")[:128] or None,
        "pending_clarify_id": str(item.get("pending_clarify_id") or "")[:128] or None,
    }


def shape_event(raw: object) -> dict:
    item = raw if isinstance(raw, dict) else {}
    payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
    try:
        encoded = json.dumps(payload, ensure_ascii=False).encode()
    except (TypeError, ValueError):
        payload, encoded = {"_unserializable": True}, b""
    if len(encoded) > 64 * 1024:
        payload = {"_truncated": True, "_bytes": len(encoded),
                   "preview": encoded[:4096].decode("utf-8", errors="replace")}
    return {
        "event_id": str(item.get("event_id") or "")[:128] or None,
        "seq": int(item.get("seq") or 0),
        "run_id": str(item.get("run_id") or "")[:128] or None,
        "session_id": str(item.get("session_id") or "")[:128] or None,
        "type": str(item.get("type") or "message.raw")[:64],
        "created_at": item.get("created_at")
        if isinstance(item.get("created_at"), (int, float)) else None,
        "terminal": bool(item.get("terminal")), "payload": payload,
    }


__all__ = [
    "AgentRunActorLike", "authorize_target", "check_id", "normalize_event",
    "normalize_status", "shape_event", "shape_run",
]
