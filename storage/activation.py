"""Fail-closed activation evidence for physical Storage cutovers.

Selecting a root is not proof that its data exists.  A typo or an empty mount is
otherwise indistinguishable from a legitimate empty installation, and every
authority would quietly disappear from listings.  The activation manifest is a
small, Git-backed Storage-owned record written only after migration verification
or an explicit fresh-install decision.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .api import StorageCatalog, catalog as default_catalog
from .model import StorageError


MEMORY_WORK_SCOPE = "memory-work"
OC_CORE_SCOPE = "oc-core"
PROVIDER_HERMES_SCOPE = "provider-hermes"
OBJECT_DB_SCOPE = "object-db"
_SCOPES = {MEMORY_WORK_SCOPE, OC_CORE_SCOPE, PROVIDER_HERMES_SCOPE, OBJECT_DB_SCOPE}
_MODES = {"migrated", "fresh"}


class StorageActivationError(StorageError):
    """The selected root lacks valid, verified cutover evidence."""


def _write_manifest(document: dict[str, Any], selected: StorageCatalog) -> None:
    path = _path(selected)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    payload = (json.dumps(document, ensure_ascii=False, indent=2,
                          sort_keys=True) + "\n").encode("utf-8")
    fd, temporary = tempfile.mkstemp(prefix=".activation-", dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as stream:
            fd = -1
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY |
                               getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if fd >= 0:
            os.close(fd)
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def _catalog(value: StorageCatalog | None) -> StorageCatalog:
    return value or default_catalog()


def _path(value: StorageCatalog | None = None) -> Path:
    return _catalog(value).location("storage.activation", purpose="admin").path


def read_activation(value: StorageCatalog | None = None) -> dict[str, Any]:
    path = _path(value)
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise StorageActivationError("invalid Storage activation manifest: %s" % exc) from exc
    if not isinstance(loaded, dict):
        raise StorageActivationError("Storage activation manifest must be an object")
    return loaded


def require_activation(scope: str, value: StorageCatalog | None = None) -> dict[str, Any]:
    if scope not in _SCOPES:
        raise StorageActivationError("unknown activation scope: %s" % scope)
    selected = _catalog(value)
    loaded = read_activation(selected)
    if loaded.get("schema") != 1 or loaded.get("layout_version") != selected.layout_version:
        raise StorageActivationError(
            "OC_STORAGE_ROOT is not activated for layout version %s" % selected.layout_version)
    evidence = (loaded.get("scopes") or {}).get(scope)
    if not isinstance(evidence, dict) or evidence.get("status") != "verified":
        raise StorageActivationError(
            "OC_STORAGE_ROOT scope %s has no verified activation evidence" % scope)
    if evidence.get("mode") not in _MODES or not evidence.get("source_digest"):
        raise StorageActivationError("invalid activation evidence for scope %s" % scope)
    return dict(evidence)


def activate_scope(scope: str, *, mode: str, source_digest: str,
                   evidence: dict[str, Any] | None = None,
                   value: StorageCatalog | None = None) -> dict[str, Any]:
    """Atomically record evidence.  Admin/migration code only."""
    if scope not in _SCOPES:
        raise StorageActivationError("unknown activation scope: %s" % scope)
    if mode not in _MODES:
        raise StorageActivationError("invalid activation mode: %s" % mode)
    digest = str(source_digest or "").strip()
    if not digest:
        raise StorageActivationError("source_digest is required")
    selected = _catalog(value)
    try:
        loaded = read_activation(selected)
    except StorageActivationError:
        raise
    if loaded and (loaded.get("schema") != 1 or
                   loaded.get("layout_version") != selected.layout_version):
        raise StorageActivationError("refusing to overwrite an incompatible activation manifest")
    scopes = dict(loaded.get("scopes") or {})
    record = {
        "status": "verified",
        "mode": mode,
        "source_digest": digest,
        "verified_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "evidence": dict(evidence or {}),
    }
    scopes[scope] = record
    document = {"schema": 1, "layout_version": selected.layout_version, "scopes": scopes}

    _write_manifest(document, selected)
    return record


def revoke_scope(scope: str, *, reason: str,
                 value: StorageCatalog | None = None) -> dict[str, Any]:
    """Atomically retain but invalidate one scope's cutover evidence."""
    if scope not in _SCOPES:
        raise StorageActivationError("unknown activation scope: %s" % scope)
    why = str(reason or "").strip()
    if not why:
        raise StorageActivationError("activation revocation reason is required")
    selected = _catalog(value)
    loaded = read_activation(selected)
    if not loaded:
        return {"revoked": False, "scope": scope, "reason": why}
    if (loaded.get("schema") != 1 or
            loaded.get("layout_version") != selected.layout_version):
        raise StorageActivationError("refusing to edit an incompatible activation manifest")
    scopes = dict(loaded.get("scopes") or {})
    prior = scopes.get(scope)
    if not isinstance(prior, dict) or prior.get("status") != "verified":
        return {"revoked": False, "scope": scope, "reason": why}
    record = dict(prior)
    record.update({
        "status": "revoked",
        "revoked_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "revocation_reason": why,
    })
    scopes[scope] = record
    document = dict(loaded)
    document["scopes"] = scopes
    _write_manifest(document, selected)
    return {"revoked": True, "scope": scope, "record": record}
