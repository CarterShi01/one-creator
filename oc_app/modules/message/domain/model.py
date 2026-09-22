"""Pure Message normalization, references and lifecycle invariants."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

from .catalog import definition_for


_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MESSAGE_ID = re.compile(r"^msg_[0-9a-f]{24}$")
_PRINCIPAL = re.compile(r"^principal://[A-Za-z0-9][A-Za-z0-9_.:@-]{0,127}$")
_SAFE_SCHEMES = frozenset({
    "automation", "cockpit", "information", "kanban", "notebook", "oc-app",
    "operations", "principal", "project", "project-knowledge", "repo", "session",
    "task", "workbench",
})


def text(value: object, field: str, maximum: int, *, required: bool = False) -> str:
    rendered = str(value or "").strip()
    if required and not rendered:
        raise ValueError(f"{field} is required")
    if _CONTROL.search(rendered):
        raise ValueError(f"{field} contains control characters")
    if len(rendered) > maximum:
        raise ValueError(f"{field} exceeds {maximum} characters")
    return rendered


def timestamp(value: object, field: str) -> str:
    rendered = text(value, field, 64, required=True)
    try:
        parsed = datetime.fromisoformat(rendered.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"{field} must be an ISO-8601 timestamp") from error
    if parsed.tzinfo is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def principal_ref(value: object) -> str:
    rendered = text(value, "recipient_ref", 140, required=True)
    if not _PRINCIPAL.fullmatch(rendered):
        raise ValueError("recipient_ref must be a canonical principal ref")
    return rendered


def message_id(value: object) -> str:
    rendered = text(value, "message_id", 32, required=True)
    if not _MESSAGE_ID.fullmatch(rendered):
        raise ValueError("invalid Message id")
    return rendered


def message_ref(value: object) -> str:
    rendered = text(value, "message_ref", 48, required=True)
    if not rendered.startswith("message://"):
        raise ValueError("invalid Message ref")
    return "message://" + message_id(rendered.removeprefix("message://"))


def id_from_ref(value: object) -> str:
    return message_ref(value).removeprefix("message://")


def _typed_ref(value: object, field: str) -> str:
    rendered = text(value, field, 1000, required=True)
    parsed = urlsplit(rendered)
    if parsed.scheme.lower() not in _SAFE_SCHEMES or not parsed.netloc:
        raise ValueError(f"{field} uses an unsafe or unknown typed ref scheme")
    return rendered


def _refs(value: object, field: str, *, maximum: int = 8) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, (list, tuple)) or len(value) > maximum:
        raise ValueError(f"{field} must contain at most {maximum} refs")
    result: list[str] = []
    for item in value:
        ref = _typed_ref(item, field)
        if ref not in result:
            result.append(ref)
    return result


def _payload_digest(message: dict) -> str:
    immutable = {
        key: message[key]
        for key in (
            "schema", "message_id", "ref", "recipient_ref", "producer_id",
            "source_event_key", "message_type", "kind", "priority", "summary",
            "instruction", "subject_refs", "evidence_refs", "completion_policy",
            "occurred_at",
        )
    }
    encoded = json.dumps(immutable, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def canonical_message(command: dict, *, producer_id: str, now: str) -> dict:
    producer = text(producer_id, "producer_id", 128, required=True)
    source_key = text(command.get("source_event_key"), "source_event_key", 512, required=True)
    message_type = text(command.get("message_type"), "message_type", 128, required=True)
    definition = definition_for(message_type, producer)
    recipient = principal_ref(command.get("recipient_ref"))
    identity = hashlib.sha256(f"{producer}\0{source_key}".encode("utf-8")).hexdigest()[:24]
    identity = "msg_" + identity
    value = {
        "schema": "oc.message/1",
        "message_id": identity,
        "ref": "message://" + identity,
        "recipient_ref": recipient,
        "producer_id": producer,
        "source_event_key": source_key,
        "message_type": message_type,
        "kind": definition.kind,
        "priority": definition.priority,
        "summary": text(command.get("summary"), "summary", 240, required=True),
        "instruction": text(command.get("instruction"), "instruction", 1000),
        "subject_refs": _refs(command.get("subject_refs"), "subject_refs"),
        "evidence_refs": _refs(command.get("evidence_refs"), "evidence_refs"),
        "completion_policy": definition.completion_policy,
        "state": "open",
        "occurred_at": timestamp(command.get("occurred_at"), "occurred_at"),
        "received_at": timestamp(now, "received_at"),
        "resolved_at": None,
        "withdrawn_at": None,
        "withdraw_reason": None,
        "revision": 1,
    }
    value["payload_digest"] = _payload_digest(value)
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > 16 * 1024:
        raise ValueError("Message exceeds 16 KiB")
    return value


def transition(message: dict, *, state: str, now: str, reason_code: str = "") -> dict:
    if state not in {"resolved", "withdrawn"}:
        raise ValueError("invalid Message terminal state")
    if message.get("state") == state:
        return dict(message)
    if message.get("state") != "open":
        raise ValueError("terminal Message cannot be reopened or changed")
    value = dict(message)
    moment = timestamp(now, f"{state}_at")
    value["state"] = state
    value[f"{state}_at"] = moment
    if state == "withdrawn":
        value["withdraw_reason"] = text(reason_code, "reason_code", 64, required=True)
    value["revision"] = int(message.get("revision") or 0) + 1
    return value


def effective_disposition(disposition: dict | None, *, now: str) -> str:
    if not disposition:
        return "unread"
    if disposition.get("acknowledged_at"):
        return "acknowledged"
    until = disposition.get("snoozed_until")
    if until and timestamp(until, "snoozed_until") > timestamp(now, "now"):
        return "snoozed"
    return "read" if disposition.get("read_at") else "unread"


__all__ = [
    "canonical_message", "effective_disposition", "id_from_ref", "message_id",
    "message_ref", "principal_ref", "text", "timestamp", "transition",
]
