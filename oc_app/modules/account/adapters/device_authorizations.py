"""Short-lived browser approvals for enrolling an OC machine.

The Agent receives a high-entropy device code while the browser receives a
short human-readable code. Only a SHA-256 digest of the device code is ever
persisted, and an approved request can be consumed exactly once.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from oc_app.platform.persistence.atomic_file import file_lock
from storage.api import configured as storage_configured
from storage.api import location as storage_location


SCHEMA = "oc.account-device-authorizations/1"
TTL_SECONDS = 10 * 60
MAX_ACTIVE = 1_000
AGENTS = frozenset({"pi", "codex", "claude"})
MACHINE_REF = re.compile(r"^machine://[a-z0-9][a-z0-9._-]{0,127}$")
DISPLAY = re.compile(r"^[^\x00-\x1f\x7f]{1,80}$")
PROJECT_HINT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$")
USER_CODE = re.compile(r"^[A-Z2-9]{4}-[A-Z2-9]{4}$")


def path() -> Path:
    configured = os.environ.get("OC_ACCOUNT_DEVICE_AUTHORIZATIONS", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    if os.environ.get("OC_PLATFORM_ROOT"):
        return Path(os.environ["OC_PLATFORM_ROOT"]).expanduser().resolve() / "device-authorizations.json"
    if storage_configured():
        return storage_location("platform.device-authorizations", purpose="runtime").path
    raise RuntimeError("Account device authorization storage is not configured")


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _parse(value: object) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _load(selected: Path) -> list[dict]:
    if not selected.is_file():
        return []
    value = json.loads(selected.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or value.get("schema") != SCHEMA or not isinstance(value.get("authorizations"), list):
        raise ValueError("Account device authorization ledger is corrupt")
    return [dict(row) for row in value["authorizations"] if isinstance(row, dict)]


def _save(rows: list[dict], selected: Path) -> None:
    selected.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".device-authorizations-", dir=selected.parent)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            descriptor = -1
            json.dump({"schema": SCHEMA, "authorizations": rows}, stream,
                      ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, selected)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def _active(row: dict, now: datetime) -> bool:
    expires = _parse(row.get("expires_at"))
    return expires is not None and expires > now and not row.get("consumed_at")


def _public(row: dict) -> dict:
    return {
        "ok": True,
        "user_code": row["user_code"],
        "agent": row["agent"],
        "machine_ref": row["machine_ref"],
        "machine_label": row["machine_label"],
        "project_hint": row.get("project_hint") or None,
        "expires_at": row["expires_at"],
        "state": "approved" if row.get("approved_by") else "pending",
    }


def start(*, agent: str, machine_ref: str, machine_label: str,
          project_hint: str | None = None, selected: Path | None = None,
          now: datetime | None = None) -> dict:
    runtime = str(agent or "").strip().lower()
    machine = str(machine_ref or "").strip().lower()
    label = str(machine_label or "").strip()
    project = str(project_hint or "").strip()
    if runtime not in AGENTS:
        raise ValueError("unsupported_agent")
    if not MACHINE_REF.fullmatch(machine):
        raise ValueError("invalid_machine_ref")
    if not DISPLAY.fullmatch(label):
        raise ValueError("invalid_machine_label")
    if project and not PROJECT_HINT.fullmatch(project):
        raise ValueError("invalid_project_hint")

    target = selected or path()
    current = now or _now()
    with file_lock(str(target) + ".lock"):
        rows = [row for row in _load(target) if _active(row, current)]
        if len(rows) >= MAX_ACTIVE:
            raise RuntimeError("device_authorization_capacity_reached")
        existing_codes = {str(row.get("user_code") or "") for row in rows}
        while True:
            compact = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(8))
            user_code = compact[:4] + "-" + compact[4:]
            if user_code not in existing_codes:
                break
        device_code = "oc_device_" + secrets.token_urlsafe(32)
        expires = current + timedelta(seconds=TTL_SECONDS)
        row = {
            "user_code": user_code,
            "device_code_hash": _hash(device_code),
            "agent": runtime,
            "machine_ref": machine,
            "machine_label": label,
            "project_hint": project or None,
            "created_at": _iso(current),
            "expires_at": _iso(expires),
            "approved_by": None,
            "approved_at": None,
            "consumed_at": None,
        }
        rows.append(row)
        _save(rows, target)
    return {**_public(row), "device_code": device_code,
            "expires_in": TTL_SECONDS, "interval": 3}


def get(user_code: str, *, selected: Path | None = None,
        now: datetime | None = None) -> dict:
    code = str(user_code or "").strip().upper()
    if not USER_CODE.fullmatch(code):
        return {"ok": False, "error": "not_found"}
    target = selected or path()
    current = now or _now()
    row = next((item for item in _load(target) if item.get("user_code") == code), None)
    if row is None or not _active(row, current):
        return {"ok": False, "error": "not_found"}
    return _public(row)


def approve(user_code: str, *, owner: str, selected: Path | None = None,
            now: datetime | None = None) -> dict:
    code = str(user_code or "").strip().upper()
    who = str(owner or "").strip()
    if not USER_CODE.fullmatch(code) or not who:
        return {"ok": False, "error": "not_found"}
    target = selected or path()
    current = now or _now()
    with file_lock(str(target) + ".lock"):
        rows = _load(target)
        row = next((item for item in rows if item.get("user_code") == code), None)
        if row is None or not _active(row, current):
            return {"ok": False, "error": "not_found"}
        prior = str(row.get("approved_by") or "")
        if prior and prior != who:
            return {"ok": False, "error": "already_approved"}
        row["approved_by"] = who
        row["approved_at"] = row.get("approved_at") or _iso(current)
        _save(rows, target)
        return _public(row)


def exchange(device_code: str, issuer: Callable[[dict], dict], *,
             selected: Path | None = None, now: datetime | None = None) -> dict:
    """Consume one approved request while serializing credential issuance."""
    digest = _hash(str(device_code or ""))
    target = selected or path()
    current = now or _now()
    with file_lock(str(target) + ".lock"):
        rows = _load(target)
        row = next((item for item in rows if item.get("device_code_hash") == digest), None)
        if row is None or not _active(row, current):
            return {"ok": False, "error": "expired_token"}
        if not row.get("approved_by"):
            return {"ok": False, "error": "authorization_pending"}
        result = issuer(dict(row))
        row["consumed_at"] = _iso(current)
        _save(rows, target)
        return result


__all__ = ["approve", "exchange", "get", "path", "start"]
