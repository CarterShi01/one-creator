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
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .api import StorageCatalog, catalog as default_catalog
from .model import StorageError


MEMORY_WORK_SCOPE = "memory-work"
OC_CORE_SCOPE = "oc-core"
OBJECT_DB_SCOPE = "object-db"
CONTEXT_FILES_SCOPE = "context-files"
_SCOPES = {MEMORY_WORK_SCOPE, OC_CORE_SCOPE, OBJECT_DB_SCOPE,
           CONTEXT_FILES_SCOPE}
_MODES = {"migrated", "fresh"}


class StorageActivationError(StorageError):
    """The selected root lacks valid, verified cutover evidence."""


@contextmanager
def temporary_activated_root(scopes: tuple[str, ...], *, source_digest: str):
    """Provide an activated disposable root when no runtime root is configured."""
    from .api import configured

    if configured():
        yield
        return

    previous = os.environ.get("OC_STORAGE_ROOT")
    with tempfile.TemporaryDirectory(prefix="oc-storage-build-") as temporary:
        os.environ["OC_STORAGE_ROOT"] = temporary
        try:
            for scope in scopes:
                activate_scope(scope, mode="fresh", source_digest=source_digest)
            yield
        finally:
            if previous is None:
                os.environ.pop("OC_STORAGE_ROOT", None)
            else:
                os.environ["OC_STORAGE_ROOT"] = previous


def _write_manifest(document: dict[str, Any], selected: StorageCatalog) -> None:
    path = _path(selected)
    payload = (json.dumps(document, ensure_ascii=False, indent=2,
                          sort_keys=True) + "\n").encode("utf-8")
    if os.name == "nt":
        from .providers.local.windows_files import WindowsFileStore

        WindowsFileStore(path.parent).write(
            path.name,
            payload,
            max_bytes=1_048_576,
            mode=0o600,
        )
    else:
        from .adapters.filesystem import DirectoryBoundary
        from .files import atomic_replace_at

        with DirectoryBoundary(path.parent, create=True).open_dir() as fd:
            atomic_replace_at(fd, path.name, payload, mode=0o600)


def _catalog(value: StorageCatalog | None) -> StorageCatalog:
    return value or default_catalog()


def _path(value: StorageCatalog | None = None) -> Path:
    location = _catalog(value).location("storage.activation", purpose="admin")
    return location.root / location.relative_path


def read_activation(value: StorageCatalog | None = None) -> dict[str, Any]:
    path = _path(value)
    try:
        if os.name == "nt":
            from .providers.local.windows_files import (WindowsFileStore,
                                                         inspect_windows_path)

            inspect_windows_path(path)
            row = WindowsFileStore(path.parent).read(path.name, byte_budget=1_048_577)
            raw = row["data"]
        else:
            from .adapters.filesystem import DirectoryBoundary
            from .files import open_file_at

            with DirectoryBoundary(path.parent).open_dir() as fd:
                with open_file_at(fd, path.name) as stream:
                    raw = stream.read(1_048_577)
        if len(raw) > 1_048_576:
            raise StorageActivationError("activation manifest too large")
        loaded = json.loads(raw)
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise StorageActivationError("invalid Storage activation manifest: %s" % exc) from exc
    if not isinstance(loaded, dict):
        raise StorageActivationError("Storage activation manifest must be an object")
    return loaded


def upgrade_v1_activation(*, source_layout_digest: str,
                          value: StorageCatalog | None = None) -> dict[str, Any]:
    """Explicitly acknowledge the v1 -> v2 classification-only change.

    Store ids and addresses are unchanged by layout v2, so the verified scope
    evidence remains valid.  Runtime paths still reject a v1 manifest until an
    operator invokes this function with the reviewed v1 layout digest.
    """

    selected = _catalog(value)
    if selected.layout_version != 2:
        raise StorageActivationError(
            "v1 activation upgrade requires a layout version 2 catalog")
    digest = str(source_layout_digest or "").strip()
    if not digest:
        raise StorageActivationError("source_layout_digest is required")
    loaded = read_activation(selected)
    if loaded.get("schema") != 1 or loaded.get("layout_version") != 1:
        raise StorageActivationError("activation manifest is not layout version 1")
    scopes = loaded.get("scopes")
    if not isinstance(scopes, dict):
        raise StorageActivationError("layout v1 activation scopes are invalid")
    document = dict(loaded)
    document.update({
        "layout_version": 2,
        "classification_upgrade": {
            "from_layout_version": 1,
            "source_layout_digest": digest,
            "classification_only": True,
            "upgraded_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        },
    })
    document["scopes"] = dict(scopes)
    _write_manifest(document, selected)
    return document


def require_activation(scope: str, value: StorageCatalog | None = None) -> dict[str, Any]:
    selected = _catalog(value)
    _require_scope(scope, selected)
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
    if mode not in _MODES:
        raise StorageActivationError("invalid activation mode: %s" % mode)
    digest = str(source_digest or "").strip()
    if not digest:
        raise StorageActivationError("source_digest is required")
    selected = _catalog(value)
    _require_scope(scope, selected)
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
    why = str(reason or "").strip()
    if not why:
        raise StorageActivationError("activation revocation reason is required")
    selected = _catalog(value)
    _require_scope(scope, selected)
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


def _require_scope(scope: str, selected: StorageCatalog) -> None:
    """Optional provider scopes require an explicit Catalog authority declaration.

    Legacy migration callers may supply their reviewed provider-only Catalog.
    The product default Catalog cannot activate an external mock's private Home.
    """
    provider_scopes = {row["authority"] for row in selected.inventory()
                       if row["scope"] == "provider"}
    if scope not in _SCOPES and scope not in provider_scopes:
        raise StorageActivationError("unknown activation scope: %s" % scope)
