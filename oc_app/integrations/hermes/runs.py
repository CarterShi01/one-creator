"""OC App-owned interactive Hermes run journal and provider controls."""

from __future__ import annotations

import json
import re
import threading
import time
from typing import Any

from contexture import Principal

from . import gateway


_LOCK = threading.RLock()
_CONDITION = threading.Condition(_LOCK)
_JOURNALS: dict[str, dict[str, Any]] = {}
_LIMIT = 4000
_TTL_SECONDS = 3600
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


def _new_journal(
    *, owner: str | None = None, allowed_projects: tuple[str, ...] = (),
    target: str | None = None,
) -> dict[str, Any]:
    return {
        "events": [], "next_seq": 1, "status": "running", "terminal": False,
        "started": False, "submitted_approvals": set(), "error": None,
        "updated_at": time.time(), "owner": owner,
        "allowed_projects": tuple(allowed_projects), "target": target,
    }


def _status(value: object) -> str | None:
    raw = str(value or "").strip().lower()
    return _STATUS_ALIASES.get(raw, raw or None)


def _sweep() -> None:
    cutoff = time.time() - _TTL_SECONDS
    with _LOCK:
        for run_id in [
            key for key, item in _JOURNALS.items()
            if item["terminal"] and item["updated_at"] < cutoff
        ]:
            _JOURNALS.pop(run_id, None)


def _target(target: object, principal: Principal) -> str | None:
    value = str(target or "").strip()
    if not value:
        return None
    if len(value) > 200:
        raise gateway.GatewayInvalid("action_target_ref 过长")
    if value.startswith("project://"):
        project = value.removeprefix("project://")
        if not _PROJECT.fullmatch(project):
            raise gateway.GatewayInvalid("action_target_ref project 非法")
        founder = "oc:founder" in principal.scopes
        allowed = set(principal.claims.get("projects") or ())
        if not founder and project not in allowed:
            raise PermissionError("project is not authorized for this principal")
        return value
    if "oc:founder" not in principal.scopes:
        raise PermissionError("non-project Agent Run targets require founder scope")
    return value


def _authorise(run_id: str, principal: Principal) -> dict[str, Any]:
    run_id = gateway.check_id(run_id)
    with _LOCK:
        journal = _JOURNALS.get(run_id)
        if journal is not None and journal.get("owner"):
            if journal["owner"] != principal.subject:
                raise PermissionError("Agent Run belongs to another principal")
            return journal

    # A process restart loses the bounded replay journal, not ownership. Ask
    # Hermes for the metadata OC App stamped at creation and fail closed when
    # the provider cannot prove it.
    raw = gateway.get_run(run_id)
    metadata = raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}
    owner = str(metadata.get("principal") or "")
    if not owner or owner != principal.subject:
        raise PermissionError("Agent Run ownership cannot be established")
    journal = _new_journal(
        owner=owner,
        allowed_projects=tuple(metadata.get("allowed_projects") or ()),
        target=str(metadata.get("action_target_ref") or "") or None,
    )
    journal["status"] = _status(raw.get("status")) or "running"
    with _LOCK:
        return _JOURNALS.setdefault(run_id, journal)


def _normalise_event(raw: object, run_id: str, seq: int) -> tuple[dict[str, Any], str | None]:
    event = dict(raw) if isinstance(raw, dict) else {"event": "message.raw", "raw": raw}
    kind = _EVENT_ALIASES.get(
        str(event.get("type") or event.get("event") or "message.raw"),
        str(event.get("type") or event.get("event") or "message.raw"),
    )
    event.update(
        type=kind, event=kind, seq=seq, run_id=event.get("run_id") or run_id,
        event_id=event.get("event_id") or f"{run_id}:{seq}",
    )
    if event.get("timestamp") is not None and event.get("created_at") is None:
        event["created_at"] = event["timestamp"]
    if not isinstance(event.get("payload"), dict):
        event["payload"] = {
            key: value for key, value in event.items() if key not in {
                "event", "type", "seq", "event_id", "run_id", "session_id",
                "timestamp", "created_at", "terminal", "payload",
            }
        }
    if kind == "approval.requested":
        event["payload"].setdefault("approval_id", f"approval_{seq}")
        event["approval_id"] = event["payload"]["approval_id"]
    terminal = _TERMINAL.get(kind)
    if terminal:
        event["terminal"] = True
    return event, terminal


def _append(run_id: str, raw: object) -> None:
    with _CONDITION:
        journal = _JOURNALS.setdefault(run_id, _new_journal())
        event, terminal = _normalise_event(raw, run_id, journal["next_seq"])
        journal["next_seq"] += 1
        journal["events"].append(event)
        journal["events"] = journal["events"][-_LIMIT:]
        if event["type"] == "approval.requested":
            journal["status"] = "awaiting_approval"
        elif event["type"] == "approval.resolved":
            journal["status"] = "running"
        elif event["type"] == "clarify.requested":
            journal["status"] = "awaiting_clarify"
        elif event["type"] == "clarify.resolved":
            journal["status"] = "running"
        if terminal:
            journal["status"], journal["terminal"] = terminal, True
        journal["error"], journal["updated_at"] = None, time.time()
        _CONDITION.notify_all()


def _iter_sse(response):
    lines: list[str] = []
    for raw in response:
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        if not line:
            if lines:
                text = "\n".join(lines)
                try:
                    yield json.loads(text)
                except json.JSONDecodeError:
                    yield {"event": "message.raw", "raw": text}
                lines = []
        elif line.startswith("data:"):
            lines.append(line[5:].lstrip())
    if lines:
        text = "\n".join(lines)
        try:
            yield json.loads(text)
        except json.JSONDecodeError:
            yield {"event": "message.raw", "raw": text}


def _pump(run_id: str) -> None:
    try:
        with gateway.open_events(gateway.events_request(run_id)) as response:
            for event in _iter_sse(response):
                _append(run_id, event)
        with _LOCK:
            ended = _JOURNALS.get(run_id, {}).get("terminal", False)
        if not ended:
            raise EOFError("Gateway SSE ended before terminal event")
    except Exception as error:
        with _CONDITION:
            journal = _JOURNALS.setdefault(run_id, _new_journal())
            journal["error"] = f"Gateway SSE 中断:{type(error).__name__}"
            journal["updated_at"] = time.time()
            _CONDITION.notify_all()
    finally:
        with _CONDITION:
            _JOURNALS.setdefault(run_id, _new_journal())["updated_at"] = time.time()
            _CONDITION.notify_all()


def _ensure_pump(run_id: str) -> None:
    _sweep()
    with _LOCK:
        journal = _JOURNALS.setdefault(run_id, _new_journal())
        if journal["started"] or journal["terminal"]:
            return
        journal["started"] = True
    threading.Thread(
        target=_pump, args=(run_id,), daemon=True,
        name=f"oc-app-hermes-sse-{run_id[-12:]}",
    ).start()


def start(
    message: str, *, principal: Principal, session_id: str | None = None,
    action_target_ref: str | None = None,
) -> dict:
    target = _target(action_target_ref, principal)
    allowed = tuple(str(value) for value in principal.claims.get("projects") or ())
    metadata = {
        "principal": principal.subject,
        "allowed_projects": allowed,
        **({"action_target_ref": target} if target else {}),
    }
    result = gateway.start_run(
        message, session_id=session_id, metadata=metadata,
    )
    run_id = result.get("run_id") if isinstance(result, dict) else None
    if run_id:
        run_id = gateway.check_id(run_id)
        journal = _new_journal(
            owner=principal.subject, allowed_projects=allowed, target=target,
        )
        journal["status"] = _status(result.get("status")) or "running"
        with _LOCK:
            _JOURNALS.setdefault(run_id, journal)
        _ensure_pump(run_id)
    return shape_run(result)


def observe(run_id: str, cursor: str | None, *, principal: Principal) -> dict:
    run_id = gateway.check_id(run_id)
    try:
        after = int(cursor or 0)
    except (TypeError, ValueError) as error:
        raise gateway.GatewayInvalid("cursor 必须是非负整数") from error
    if after < 0:
        raise gateway.GatewayInvalid("cursor 必须是非负整数")
    _authorise(run_id, principal)
    _ensure_pump(run_id)
    with _CONDITION:
        journal = _JOURNALS[run_id]
        if (
            not any(item["seq"] > after for item in journal["events"])
            and not journal["terminal"] and not journal["error"]
        ):
            _CONDITION.wait(timeout=0.2)
        if not journal["terminal"] and journal["error"] and not journal["events"]:
            raise gateway.GatewayUnreachable(journal["error"])
        events = [item for item in journal["events"] if item["seq"] > after][:500]
        return {
            "events": [shape_event(item) for item in events],
            "cursor": str(events[-1]["seq"] if events else after),
            "status": journal["status"], "truncated": len(events) == 500,
        }


def status(run_id: str, *, principal: Principal) -> dict:
    run_id = gateway.check_id(run_id)
    _authorise(run_id, principal)
    result = gateway.get_run(run_id)
    with _LOCK:
        journal = _JOURNALS.get(run_id)
        if journal and journal["events"]:
            result["last_event_id"] = journal["events"][-1]["event_id"]
            pending = next((
                item for item in reversed(journal["events"])
                if item["type"] == "approval.requested"
            ), None)
            resolved = next((
                item for item in reversed(journal["events"])
                if item["type"] == "approval.resolved"
            ), None)
            if pending and (not resolved or resolved["seq"] < pending["seq"]):
                result["pending_approval_id"] = pending.get("approval_id")
    return shape_run(result)


def cancel(run_id: str, *, principal: Principal) -> dict:
    _authorise(run_id, principal)
    return gateway.cancel_run(run_id)


def approve(
    run_id: str, approval_id: str, choice: str, *, principal: Principal,
) -> dict:
    run_id, approval_id = gateway.check_id(run_id), gateway.check_id(approval_id, "approval_id")
    journal = _authorise(run_id, principal)
    with _LOCK:
        pending = next((
            item for item in reversed(journal["events"])
            if item["type"] == "approval.requested"
        ), None)
        resolved = next((
            item for item in reversed(journal["events"])
            if item["type"] == "approval.resolved"
        ), None)
        if not pending or (resolved and resolved["seq"] > pending["seq"]):
            raise gateway.GatewayInvalid("当前 run 没有待审批请求")
        if pending.get("approval_id") != approval_id:
            raise gateway.GatewayInvalid("approval_id 不是当前待审批请求")
        if approval_id in journal["submitted_approvals"]:
            raise gateway.GatewayInvalid("该审批已提交")
        journal["submitted_approvals"].add(approval_id)
    try:
        return gateway.respond_approval(run_id, approval_id, choice)
    except Exception:
        with _LOCK:
            journal["submitted_approvals"].discard(approval_id)
        raise


def clarify(
    run_id: str, clarify_id: str, response: str, *, principal: Principal,
) -> dict:
    _authorise(run_id, principal)
    return gateway.respond_clarify(run_id, clarify_id, response)


def message(run_id: str, text: str, mode: str, *, principal: Principal) -> dict:
    _authorise(run_id, principal)
    return gateway.queue_message(run_id, text, mode)


def shape_run(raw: object) -> dict:
    item = raw if isinstance(raw, dict) else {}
    controls = item.get("active_controls")
    return {
        "run_id": str(item.get("run_id") or "")[:128] or None,
        "session_id": str(item.get("session_id") or "")[:128] or None,
        "status": _status(item.get("status")) or "unknown",
        "last_event_id": str(item.get("last_event_id") or "")[:128] or None,
        "terminal_state": str(item.get("terminal_state") or "")[:64] or None,
        "active_controls": [str(x)[:64] for x in controls][:16]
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
        payload = {
            "_truncated": True, "_bytes": len(encoded),
            "preview": encoded[:4096].decode("utf-8", errors="replace"),
        }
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
    "approve", "cancel", "clarify", "message", "observe", "shape_event",
    "shape_run", "start", "status",
]
