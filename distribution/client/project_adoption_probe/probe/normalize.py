"""Normalize engine records into explicitly untrusted evidence events."""

from __future__ import annotations

from .redact import safe_text


def evidence(*, engine: str, session_id: str, occurred_at: str, role: str,
             text: object, segment_ref: str) -> dict | None:
    value = safe_text(text)
    if value is None or role not in {"human", "agent"}:
        return None
    return {
        "kind": "historical-session-evidence",
        "trust": "evidence-only",
        "engine": engine,
        "session_id": session_id,
        "occurred_at": occurred_at,
        "role": role,
        "segment_ref": segment_ref,
        "text": value,
    }


__all__ = ["evidence"]
