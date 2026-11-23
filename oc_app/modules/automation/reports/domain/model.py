"""Pure normalization rules for the Resident projection."""

from __future__ import annotations

import hashlib
import json


PROVIDER_STATES = frozenset({
    "declared", "probing", "ready", "degraded", "unavailable", "stale",
})
RUN_STATES = frozenset({
    "queued", "running", "succeeded", "failed", "cancelled", "unknown",
})


def stable_digest(value: object) -> str:
    encoded = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def normalized_provider_state(value: object, default: str = "declared") -> str:
    state = str(value or "").strip().lower()
    return state if state in PROVIDER_STATES else default


def bounded_text(value: object, limit: int) -> str:
    return str(value or "")[:max(0, int(limit))]


__all__ = [
    "PROVIDER_STATES", "RUN_STATES", "bounded_text",
    "normalized_provider_state", "stable_digest",
]
