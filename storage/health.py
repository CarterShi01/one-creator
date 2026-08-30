"""Safe, content-free Storage Health receipts for request-time projections."""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from .api import StorageCatalog


SCHEMA_VERSION = 1
RECEIPT_NAME = "storage-health.json"
DEFAULT_MAX_AGE_SECONDS = 6 * 3600
_ITEMS = (
    "object_database", "runtime_databases", "activation", "git_backup",
    "desk_snapshot", "provider_snapshot", "recovery_restore_drill",
    "derived_index", "notebook_federation",
)
_TARGET_REFS = {
    "runtime_databases": "/?v=workbench&workbench=center",
    "desk_snapshot": "/?v=onboarding&system=files",
    "provider_snapshot": "/?v=onboarding&system=connections",
    "notebook_federation": "/?v=memory&knowledge=notebook",
}


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _item(ok=None, *, available=True, target_ref=None, **metrics):
    safe = {key: value for key, value in metrics.items()
            if isinstance(value, (bool, int, float)) and not isinstance(value, str)}
    return {"available": bool(available), "ok": bool(ok) if available else None,
            "metrics": safe, **({"target_ref": target_ref} if target_ref else {})}


def safe_receipt(report, *, generated_at=None):
    """Construct an outbound-safe receipt; no private strings are copied."""
    checks = (report or {}).get("checks") or {}
    objects = checks.get("object_database") or {}
    databases = checks.get("databases") or {}
    principals = databases.get("principals") or {}
    activation = checks.get("activation") or {}
    active_scopes = activation.get("scopes") or {}
    git = checks.get("git_backup") or {}
    snapshots = checks.get("snapshots") or {}
    channels = snapshots.get("channels") or {}

    def snapshot_item(name):
        row = channels.get(name)
        if not isinstance(row, dict):
            return _item(available=False)
        return _item(bool(row.get("verified")),
                     age_seconds=max(0, int(row.get("age_seconds") or 0)),
                     verified=bool(row.get("verified")))

    items = {
        "object_database": _item(objects.get("ok"), present=bool(objects.get("present")),
                                  bytes=max(0, int(objects.get("bytes") or 0)),
                                  user_version=max(0, int(objects.get("user_version") or 0)),
                                  table_count=len(objects.get("tables") or [])),
        "runtime_databases": _item(databases.get("ok"),
                                    database_count=len(principals),
                                    bytes=sum(max(0, int(row.get("bytes") or 0))
                                              for row in principals.values()
                                              if isinstance(row, dict))),
        "activation": _item(activation.get("ok"),
                             active_scope_count=sum(bool(value)
                                                    for value in active_scopes.values()),
                             scope_count=len(active_scopes)),
        "git_backup": _item(git.get("ok"),
                            age_seconds=max(0, int(git.get("age_seconds") or 0)),
                            remote_verified_age_seconds=max(
                                0, int(git.get("remote_verified_age_seconds") or 0))),
        "desk_snapshot": snapshot_item("desk"),
        "provider_snapshot": snapshot_item("provider"),
        # No canonical receipts exist for these signals yet. Explicit unknown is
        # safer than deriving green from the absence of a reported error.
        "recovery_restore_drill": _item(available=False),
        "derived_index": _item(available=False),
        "notebook_federation": _item(available=False),
    }
    for name, target_ref in _TARGET_REFS.items():
        items[name]["target_ref"] = target_ref
    healthy = sum(row["available"] and row["ok"] is True for row in items.values())
    unhealthy = sum(row["available"] and row["ok"] is False for row in items.values())
    unavailable = sum(not row["available"] for row in items.values())
    return {"schema_version": SCHEMA_VERSION, "generated_at": generated_at or _now(),
            "ok": bool((report or {}).get("ok")), "items": items,
            "summary": {"total": len(_ITEMS), "healthy": healthy,
                        "unhealthy": unhealthy, "unavailable": unavailable}}


def receipt_path(catalog=None):
    selected = catalog or StorageCatalog()
    return selected.location("derived.indexes").path / RECEIPT_NAME


def write_receipt(report, *, catalog=None):
    document = safe_receipt(report)
    target = receipt_path(catalog)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".storage-health-", dir=target.parent)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            descriptor = -1
            json.dump(document, stream, ensure_ascii=False, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
    return document


def read_receipt(*, catalog=None, max_age_seconds=DEFAULT_MAX_AGE_SECONDS, now=None):
    target = receipt_path(catalog)
    if target.is_symlink() or not target.is_file():
        return {"available": False, "stale": False, "generated_at": None,
                "age_seconds": None, "ok": None, "items": {},
                "summary": {"total": len(_ITEMS), "healthy": 0,
                            "unhealthy": 0, "unavailable": len(_ITEMS)}}
    try:
        document = json.loads(target.read_text(encoding="utf-8"))
        if document.get("schema_version") != SCHEMA_VERSION:
            raise ValueError("unsupported health receipt schema")
        generated = datetime.fromisoformat(
            str(document.get("generated_at")).replace("Z", "+00:00"))
        current = now or datetime.now(timezone.utc)
        age = max(0, int((current - generated).total_seconds()))
        items = document.get("items") or {}
        if set(items) != set(_ITEMS):
            raise ValueError("health receipt item set is incomplete")
        # Reconstruct once more at the read edge, so hand-edited extra fields
        # cannot escape merely because the JSON file was writable.
        safe_items = {name: _item(row.get("ok"), available=row.get("available", False),
                                  target_ref=_TARGET_REFS.get(name), **(row.get("metrics") or {}))
                      for name, row in items.items() if isinstance(row, dict)}
        summary = document.get("summary") or {}
        return {"available": True, "stale": age > int(max_age_seconds),
                "generated_at": generated.isoformat(timespec="seconds").replace("+00:00", "Z"),
                "age_seconds": age, "ok": bool(document.get("ok")), "items": safe_items,
                "summary": {key: max(0, int(summary.get(key) or 0))
                            for key in ("total", "healthy", "unhealthy", "unavailable")}}
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return {"available": False, "stale": False, "generated_at": None,
                "age_seconds": None, "ok": None, "items": {},
                "summary": {"total": len(_ITEMS), "healthy": 0,
                            "unhealthy": 0, "unavailable": len(_ITEMS)}}
