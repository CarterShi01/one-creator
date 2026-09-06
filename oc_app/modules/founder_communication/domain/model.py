"""Pure FounderSignal normalization and lifecycle invariants."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from urllib.parse import urlsplit

from .catalog import definition_for


_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SAFE_SCHEMES = frozenset((
    "automation", "cockpit", "http", "https", "information", "kanban", "notebook",
    "oc-app", "operations", "project", "project-knowledge", "repo", "session", "task", "workbench",
))


def _text(value: object, field: str, maximum: int, *, required: bool = False) -> str:
    rendered = str(value or "").strip()
    if required and not rendered:
        raise ValueError(f"{field} is required")
    if _CONTROL.search(rendered):
        raise ValueError(f"{field} contains control characters")
    if len(rendered) > maximum:
        raise ValueError(f"{field} exceeds {maximum} characters")
    return rendered


def _href(value: object, field: str) -> str:
    href = _text(value, field, 1000, required=True)
    if href.startswith("/") and not href.startswith("//"):
        return href
    parsed = urlsplit(href)
    if parsed.scheme.lower() not in _SAFE_SCHEMES:
        raise ValueError(f"{field} uses an unsafe or unknown scheme")
    return href


def _timestamp(value: object, field: str) -> str:
    rendered = _text(value, field, 64, required=True)
    try:
        parsed = datetime.fromisoformat(rendered.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"{field} must be an ISO-8601 timestamp") from error
    if parsed.tzinfo is None:
        raise ValueError(f"{field} must include a timezone")
    return rendered


def _ref(value: object, field: str, *, required: bool) -> dict | None:
    if value is None and not required:
        return None
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be an object")
    return {
        "label": _text(value.get("label"), f"{field}.label", 200, required=True),
        "href": _href(value.get("href"), f"{field}.href"),
    }


def _subject_refs(value: object) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, (list, tuple)) or len(value) > 8:
        raise ValueError("subject_refs must contain at most 8 refs")
    refs: list[str] = []
    for item in value:
        ref = _href(item, "subject_ref")
        if ref.startswith("/"):
            raise ValueError("subject_ref must be an absolute typed ref")
        if ref not in refs:
            refs.append(ref)
    return refs


def _payload_digest(signal: dict) -> str:
    immutable = {
        key: signal[key]
        for key in (
            "schema", "signal_id", "producer_id", "source_event_id", "signal_type",
            "mode", "blocking", "group", "severity", "summary", "guide",
            "evidence_ref", "action_ref", "subject_refs", "resolution", "occurred_at",
        )
    }
    encoded = json.dumps(immutable, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def canonical_signal(command: dict, *, producer_id: str, now: str) -> dict:
    producer = _text(producer_id, "producer_id", 128, required=True)
    source_event_id = _text(
        command.get("source_event_id"), "source_event_id", 512, required=True,
    )
    signal_type = _text(command.get("signal_type"), "signal_type", 128, required=True)
    definition = definition_for(signal_type, producer)
    summary = _text(command.get("summary"), "summary", 240, required=True)
    guide = _text(command.get("guide"), "guide", 1000)
    evidence = _ref(command.get("evidence_ref"), "evidence_ref", required=True)
    action = _ref(command.get("action_ref"), "action_ref", required=False)
    if definition.mode == "action_required" and (not guide or action is None):
        raise ValueError("action_required signals need guide and action_ref")
    if definition.blocking and definition.resolution != "source":
        raise ValueError("blocking signals must be source-resolved")
    occurred_at = _timestamp(command.get("occurred_at"), "occurred_at")
    signal_id = "fs_" + hashlib.sha256(
        f"{producer}\0{source_event_id}".encode("utf-8")
    ).hexdigest()[:24]
    signal = {
        "schema": "oc.founder-signal/1",
        "signal_id": signal_id,
        "producer_id": producer,
        "source_event_id": source_event_id,
        "signal_type": signal_type,
        "mode": definition.mode,
        "blocking": definition.blocking,
        "group": definition.group,
        "severity": definition.severity,
        "summary": summary,
        "guide": guide,
        "evidence_ref": evidence,
        "action_ref": action,
        "subject_refs": _subject_refs(command.get("subject_refs")),
        "resolution": definition.resolution,
        "occurred_at": occurred_at,
        "received_at": _timestamp(now, "received_at"),
        "state": "open",
        "resolved_at": None,
    }
    signal["payload_digest"] = _payload_digest(signal)
    encoded = json.dumps(signal, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > 16 * 1024:
        raise ValueError("FounderSignal exceeds 16 KiB")
    return signal


def resolve_signal(signal: dict, *, now: str) -> dict:
    if signal.get("state") == "resolved":
        return dict(signal)
    value = dict(signal)
    value["state"] = "resolved"
    value["resolved_at"] = _timestamp(now, "resolved_at")
    return value


__all__ = ["canonical_signal", "resolve_signal"]
