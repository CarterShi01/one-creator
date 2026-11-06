"""Small wire-format helpers for opt-in legacy adapter integration only.

No OC application, repository, authorization or Storage implementation lives here.
The resident mock uses its native reporting implementation, not these adapters.
"""
import hashlib
import json
import re
from urllib.parse import quote


def _provider(value):
    value = str(value or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", value):
        raise ValueError("invalid Resident provider id")
    return value


def _component(value):
    value = str(value or "").strip()
    if not value or len(value.encode()) > 1024 or any(ord(c) < 32 for c in value):
        raise ValueError("invalid Resident reference component")
    return quote(value, safe="-._~")


def provider_ref(provider):
    return "resident-provider://" + _provider(provider)


def automation_ref(provider, external):
    return "resident-automation://" + _provider(provider) + "/" + _component(external)


def connection_ref(provider, external):
    return "resident-connection://" + _provider(provider) + "/" + _component(external)


def run_ref(provider, automation, run):
    return "resident-run://" + _provider(provider) + "/" + _component(automation) + "/" + _component(run)


def stable_digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), default=str).encode()).hexdigest()


def bounded_text(value, limit):
    return str(value or "")[:max(0, int(limit))]


def normalized_connection_state(value):
    state = str(value or "").strip().lower()
    state = {"available": "connected", "ready": "connected"}.get(state, state)
    return state if state in {"declared", "authorization-required", "connected",
        "degraded", "unavailable", "disabled", "stale"} else "unavailable"