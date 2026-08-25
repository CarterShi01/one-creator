"""OC-owned ownership side table for Scheduler-provider job IDs.

The provider's jobs file remains its authority.  Job ownership is OC business
truth and intentionally stays in the existing platform-level ownership file;
using the same address performs a single-writer code cutover without copying
or dual-writing historical claims.
"""
from __future__ import annotations

import json
import os
import tempfile

from oc_app.platform.persistence.atomic_file import file_lock
from storage.api import configured as storage_configured
from storage.api import location as storage_location

_KIND = "cron"


def _root() -> str:
    override = os.environ.get("OC_PLATFORM_ROOT")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    if storage_configured():
        return os.fspath(storage_location("platform.ownership", purpose="admin").path.parent)
    raise RuntimeError("Storage is not configured for Schedule ownership")


def _path() -> str:
    if not os.environ.get("OC_PLATFORM_ROOT") and storage_configured():
        return os.fspath(storage_location("platform.ownership", purpose="admin").path)
    return os.path.join(_root(), "ownership.json")


def _key(job_id: str) -> str:
    value = str(job_id or "").strip()
    if not value:
        raise ValueError("schedule job id is required")
    return f"{_KIND}:{value}"


def _load() -> dict:
    try:
        with open(_path(), encoding="utf-8") as stream:
            doc = json.load(stream)
    except (OSError, ValueError):
        return {"schema_version": 1, "own": {}}
    if not isinstance(doc, dict) or not isinstance(doc.get("own"), dict):
        return {"schema_version": 1, "own": {}}
    return doc


def _save(doc: dict) -> None:
    root = _root()
    os.makedirs(root, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".ownership-", suffix=".json", dir=root)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(doc, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, _path())
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def owner_of(job_id: str) -> str | None:
    return _load()["own"].get(_key(job_id)) or None


def owned_by(job_id: str, principal_id: str) -> bool:
    return owner_of(job_id) == str(principal_id or "")


def claim(job_id: str, principal_id: str) -> None:
    owner = str(principal_id or "").strip()
    if not owner:
        raise ValueError("schedule job owner is required")
    with file_lock(os.path.join(_root(), ".ownership.lock")):
        doc = _load()
        doc["own"][_key(job_id)] = owner
        _save(doc)


def release(job_id: str) -> None:
    with file_lock(os.path.join(_root(), ".ownership.lock")):
        doc = _load()
        doc["own"].pop(_key(job_id), None)
        _save(doc)
