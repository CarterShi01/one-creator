"""P1 controlled LOCAL export: coordinate existing SQLite and file snapshots.

No Catalog/env discovery, writer control, provider scan, publication or crypto.
The caller owns the source-stopped window and an exclusive, trusted namespace.
Linux/WSL local filesystem only; hostile same-UID writers are outside this
contract (a stop assertion is not a filesystem snapshot or a security fence).
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from storage import snapshot
from storage import sqlite_backup as sql


class OwnedBackupError(RuntimeError):
    """Fail closed; CLI intentionally does not print input paths or contents."""


SCHEMA = "oc.owned-backup/1"
SOURCES_SCHEMA = "oc.owned-backup-sources/1"
RECEIPT_SCHEMA = "oc.owned-backup-receipt/1"
_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,95}")
_LIMIT = 32 * 1024 * 1024
_EXCLUDED = ["all unselected OC resources", "all provider-owned resources",
             "remote payload retrieval and decryption", "external reference reconciliation",
             "ACL/xattr/ownership/mtime and hardlink topology",
             "native Git LFS/submodule/alternate/promisor object closure"]


def _require(condition, message):
    if not condition:
        raise OwnedBackupError(message)


def _relative(value):
    _require(isinstance(value, str) and bool(value), "relative path is required")
    _require(not value.startswith("/") and "\\" not in value and ":" not in value
             and all(part not in ("", ".", "..") for part in value.split("/"))
             and all(ord(c) >= 32 and ord(c) != 127 for c in value),
             "unsafe relative path")
    return value


def _overlap(a, b):
    return a == b or a in b.parents or b in a.parents


def _absolute(value, *, directory=False):
    path = Path(value)
    _require(path.is_absolute() and path != Path("/") and ".." not in path.parts,
             "explicit non-root absolute path is required")
    with sql._parent(path) as (_, name, parent):
        if directory:
            info = (parent / name).lstat()
            _require(stat.S_ISDIR(info.st_mode), "root must be a real directory")
    return path


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def _json(path, limit=_LIMIT):
    with sql._parent(path) as (_, name, parent):
        path = parent / name
        info = sql._regular(path)
        _require(info.st_size <= limit, "manifest exceeds size limit")
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "r", encoding="utf-8") as stream:
            return json.load(stream, object_pairs_hook=_pairs)


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def validate_sources(document):
    """Validate explicit selection; P0 inventory is evidence, NOT a path resolver.

    One physical resource can list many datasets. Parent/child resources must be
    consolidated into one selection; exclusions never make overlapping roots OK.
    """
    _require(isinstance(document, dict) and set(document) == {
        "schema", "code_version", "resources", "uncovered"}, "invalid sources document fields")
    _require(document["schema"] == SOURCES_SCHEMA, "unsupported sources schema")
    _require(isinstance(document["code_version"], str) and 0 < len(
        document["code_version"]) <= 200, "explicit code version is required")
    resources = document["resources"]
    _require(isinstance(resources, list) and bool(resources), "explicit resources are required")
    seen_ids, seen_paths, seen_datasets = set(), [], set()
    for resource in resources:
        _require(isinstance(resource, dict) and set(resource) == {
            "id", "kind", "path", "datasets", "format_version", "sensitivity", "exclusions"
        }, "invalid resource fields")
        rid = resource["id"]
        _require(isinstance(rid, str) and _ID.fullmatch(rid) and rid not in seen_ids,
                 "invalid/duplicate resource id")
        seen_ids.add(rid)
        path = Path(_relative(resource["path"]))
        _require(not any(_overlap(path, prior) for prior in seen_paths),
                 "overlapping source resources")
        seen_paths.append(path)
        _require(resource["kind"] in ("sqlite", "tree"), "unsupported resource kind")
        _require(resource["sensitivity"] in ("public", "private", "restricted",
                                             "credential-digests", "secret"),
                 "explicit sensitivity is required")
        _require(isinstance(resource["format_version"], str) and bool(resource["format_version"]),
                 "explicit owner format version is required")
        datasets = resource["datasets"]
        _require(isinstance(datasets, list) and bool(datasets), "datasets are required")
        for dataset in datasets:
            _require(isinstance(dataset, str) and _ID.fullmatch(dataset)
                     and dataset not in seen_datasets, "invalid/duplicate dataset")
            seen_datasets.add(dataset)
        exclusions = resource["exclusions"]
        _require(isinstance(exclusions, list), "exclusions must be a list")
        _require(resource["kind"] == "tree" or not exclusions, "SQLite exclusions unsupported")
        paths = []
        for exclusion in exclusions:
            _require(isinstance(exclusion, dict) and set(exclusion) == {"path", "reason"}
                     and isinstance(exclusion["reason"], str) and bool(exclusion["reason"]),
                     "exclusion requires a reason")
            excluded = Path(_relative(exclusion["path"]))
            _require(not any(_overlap(excluded, prior) for prior in paths),
                     "duplicate/overlapping exclusion")
            paths.append(excluded)
    _require(isinstance(document["uncovered"], list), "uncovered must be a list")
    for gap in document["uncovered"]:
        _require(isinstance(gap, dict) and set(gap) == {"dataset", "reason"}
                 and isinstance(gap["dataset"], str) and _ID.fullmatch(gap["dataset"])
                 and gap["dataset"] not in seen_datasets
                 and isinstance(gap["reason"], str) and bool(gap["reason"]),
                 "invalid uncovered dataset")
        seen_datasets.add(gap["dataset"])
    return document


def load_sources(path):
    """Read only this explicit JSON recipe, never P0 paths or environment values."""
    return validate_sources(_json(_absolute(path), 1024 * 1024))


def _inventory(root, exclusions=()):
    """No-follow metadata walk of ONLY one explicitly selected tree/material.

    Reject aliasing, special modes/files, unreadable content and cross-device
    descendants. Exclusions are exact subtrees; their contents are never opened.
    Existing snapshot handles streaming bytes and POSIX mode restoration.
    """
    excluded = set(exclusions)
    result = {}
    identities = set()
    with sql._parent(root) as (_, name, parent):
        root_fd = os.open(parent / name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        device = os.fstat(root_fd).st_dev

        def walk(fd, relative):
            info = os.fstat(fd)
            _require(info.st_dev == device and info.st_uid == os.geteuid(),
                     "foreign owner or mount boundary is unsupported")
            mode = stat.S_IMODE(info.st_mode)
            _require(mode & 0o7000 == 0 and mode & 0o500 == 0o500,
                     "directory permissions unsupported")
            result[relative] = (info.st_dev, info.st_ino, info.st_mode,
                                info.st_size, info.st_mtime_ns, info.st_ctime_ns)
            for name in sorted(os.listdir(fd)):
                path = name if not relative else relative + "/" + name
                _relative(path)
                if path in excluded:
                    continue
                item = os.stat(name, dir_fd=fd, follow_symlinks=False)
                _require(item.st_dev == device and item.st_uid == os.geteuid(),
                         "foreign owner or mount boundary is unsupported")
                _require(stat.S_ISREG(item.st_mode) or stat.S_ISDIR(item.st_mode),
                         "symlink or special file is unsupported")
                identity = (item.st_dev, item.st_ino)
                _require(identity not in identities, "aliased resource is unsupported")
                identities.add(identity)
                if stat.S_ISDIR(item.st_mode):
                    child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                    try:
                        walk(child, path)
                    finally:
                        os.close(child)
                else:
                    _require(item.st_nlink == 1 and item.st_mode & 0o7000 == 0
                             and item.st_mode & 0o400, "file permissions/hardlinks unsupported")
                    result[path] = (item.st_dev, item.st_ino, item.st_mode,
                                    item.st_size, item.st_mtime_ns, item.st_ctime_ns)
        walk(root_fd, "")
    finally:
        os.close(root_fd)
    return result


def _private(root):
    info = root.lstat()
    _require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
             and stat.S_IMODE(info.st_mode) == 0o700,
             "local staging/export root must be owned and mode 0700")


def _publish_directory(staging, target):
    """Linux atomic RENAME_NOREPLACE: even an empty competing directory wins."""
    from storage.files import rename_noreplace_at
    with sql._parent(target) as (fd, name, _):
        rename_noreplace_at(fd, staging.name, fd, name)
        os.fsync(fd)


def _cleanup(root):
    # Only our unpredictable private staging; accommodate read-only source modes.
    if root.exists():
        for current, dirs, _ in os.walk(root):
            os.chmod(current, 0o700)
            for name in dirs:
                os.chmod(Path(current) / name, 0o700)
        shutil.rmtree(root)


@contextmanager
def _staging(target):
    target = _absolute(target)
    with sql._parent(target) as (fd, name, parent):
        sql._absent(fd, name)
        info = os.fstat(fd)
        _require(info.st_uid == os.geteuid() and not info.st_mode & 0o022
                 or bool(info.st_mode & stat.S_ISVTX), "unsafe staging parent permissions")
        # Parent must remain caller-controlled throughout the operation.
        staging = Path(tempfile.mkdtemp(prefix=".oc-recovery-", dir=target.parent))
        _private(staging)
        try:
            yield staging
            _publish_directory(staging, target)
        finally:
            _cleanup(staging)


def _coverage(sources):
    return {"scope": "explicit-selected-materials-only", "complete_oc_recovery": False,
            "source_exclusions": {r["id"]: r["exclusions"] for r in sources["resources"]},
            "uncovered": sources["uncovered"], "excluded_capabilities": _EXCLUDED,
            "git_closure": "unsupported-unverified; bytes/metadata only, not gitlink/LFS proof"}


def _populate_tree(source, target, entries):
    """Owner adapter for snapshot's mode-ordering edge, not a new byte engine.

    snapshot._copy_entry remains the streaming/hash-checked file copier. Only
    directory creation is delayed-mode: 0550 parents must not prevent population.
    This runs exclusively inside the OC group's private unpublished staging.
    """
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    for entry in entries:
        if entry["kind"] == "directory":
            snapshot._mkdir_safe(target, entry["path"], mode=0o700)
        else:
            snapshot._copy_entry(source, target, entry)
    for entry in reversed(entries):
        if entry["kind"] == "directory":
            os.chmod(target / entry["path"], entry["mode"])


def _capture_tree(source, target, exclusions, inventory):
    readonly_dirs = any(relative and stat.S_ISDIR(info[2]) and not info[2] & 0o200
                        for relative, info in inventory.items())
    if not readonly_dirs:
        return snapshot.create_snapshot(source, target, channel="oc-owned",
                                        scan_secrets=False, allow_symlinks=False, exclude=exclusions)
    # Inherit the existing schema/metadata and inventory/hash implementation.
    # The empty shell is never a published OC bundle; the outer manifest seals it.
    document = snapshot.create_snapshot(source, target, channel="oc-owned", selections=[],
                                        scan_secrets=False, allow_symlinks=False)
    entries = snapshot._inventory(source, None, allow_symlinks=False,
                                  scan_secrets=False, exclude=set(exclusions))
    _populate_tree(source, target / "payload", entries)
    document.update(entries=entries, payload_digest=snapshot._payload_digest(entries),
                    files=sum(e["kind"] == "file" for e in entries),
                    directories=sum(e["kind"] == "directory" for e in entries),
                    symlinks=0, bytes=sum(e.get("bytes", 0) for e in entries))
    (target / "snapshot.json").unlink()
    sql._write_json(target / "snapshot.json", document)
    return document


def _restore_tree(source, target):
    entries = snapshot._load(source)["entries"]
    if any(e["kind"] == "directory" and not e["mode"] & 0o200 for e in entries):
        _populate_tree(source / "payload", target, entries)
    else:
        snapshot.restore_snapshot(source, target)


def _receipt(action, document, manifest_hash, *, restored=False):
    return {"schema": RECEIPT_SCHEMA, "action": action, "ok": True,
            "backup_id": document["backup_id"], "manifest_sha256": manifest_hash,
            "resource_count": len(document["materials"]),
            "payload_bytes": sum(m["bytes"] for m in document["materials"]),
            "consistency": "source-stopped-operator-assertion",
            "local_verification": "passed", "local_restore": "passed" if restored else "not-run",
            "business_probes": "owner-required", "encryption": "pending-external-encryption",
            "publication": "denied-local-export-only", "remote_retrieval": "not-run",
            "production_gate": "blocked", "complete_oc_recovery": False}


def create_owned_backup(root, sources, target, *, apply=False, source_stopped=False):
    """Capture a caller-selected DB + trees while ALL relevant writers are stopped."""
    _require(apply is True and source_stopped is True, "apply and source-stopped are required")
    sources = validate_sources(sources)
    root = _absolute(root, directory=True)
    target = _absolute(target)
    _require(not _overlap(root, target), "live root and export target must be disjoint")
    started = time.monotonic()
    started_at = datetime.now(timezone.utc).isoformat()
    before = {}
    identities = set()
    for resource in sources["resources"]:
        path = _absolute(root / resource["path"], directory=resource["kind"] == "tree")
        excluded = [e["path"] for e in resource["exclusions"]]
        if resource["kind"] == "tree":
            inventory = _inventory(path, excluded)
        else:
            info = sql._regular(path)
            inventory = {"": (info.st_dev, info.st_ino, info.st_mode,
                               info.st_size, info.st_mtime_ns, info.st_ctime_ns)}
            # Capture sidecar identities too; WAL is read by SQLite, never copied.
            sql._sidecars(path, sealed=False)
            for suffix in ("-wal", "-shm", "-journal"):
                sidecar = Path(str(path) + suffix)
                if sidecar.exists():
                    s = sidecar.stat()
                    inventory[suffix] = (s.st_dev, s.st_ino, s.st_mode, s.st_size,
                                         s.st_mtime_ns, s.st_ctime_ns)
        current = {value[:2] for value in inventory.values()}
        _require(not current & identities, "same physical resource selected twice")
        identities.update(current)
        before[resource["id"]] = inventory
    with _staging(target) as staging:
        materials = []
        free_before = shutil.disk_usage(staging).free
        free_min_observed = free_before
        for resource in sources["resources"]:
            path = root / resource["path"]
            material = staging / "materials" / resource["id"]
            material.mkdir(mode=0o700, parents=True)
            mode = stat.S_IMODE(path.stat().st_mode)
            if resource["kind"] == "sqlite":
                result = sql.create_backup(path, material / "database.db")
                mpath = material / "database.db.json"
            else:
                # Existing snapshot copies every selected byte, including .git,
                # dirty/untracked files, Desk metadata/trash and empty directories.
                result = _capture_tree(path, material / "tree",
                                       [e["path"] for e in resource["exclusions"]],
                                       before[resource["id"]])
                mpath = material / "tree/snapshot.json"
                _require(_inventory(path, [e["path"] for e in resource["exclusions"]])
                         == before[resource["id"]], "stopped source tree changed")
            materials.append({"resource": resource, "root_mode": mode,
                              "manifest_sha256": sql._hash(mpath), "bytes": result["bytes"]})
            free_min_observed = min(free_min_observed, shutil.disk_usage(staging).free)
        # Recheck all trees after ALL DB/file captures, not just their own copies.
        for resource in sources["resources"]:
            path = root / resource["path"]
            if resource["kind"] == "tree":
                current = _inventory(path, [e["path"] for e in resource["exclusions"]])
                _require(current == before[resource["id"]], "stopped source tree changed")
            else:
                for suffix, prior in before[resource["id"]].items():
                    info = sql._regular(Path(str(path) + suffix))
                    # SQLite can update SHM read marks; never claim to fence writers.
                    fields = (info.st_dev, info.st_ino, info.st_mode, info.st_size,
                              info.st_mtime_ns, info.st_ctime_ns)
                    _require(fields == prior or suffix == "-shm", "stopped source DB changed")
                for suffix in ("-wal", "-journal"):
                    _require(suffix in before[resource["id"]] or not Path(str(path) + suffix).exists(),
                             "SQLite sidecar appeared during capture")
        document = {"schema": SCHEMA, "backup_id": uuid.uuid4().hex,
                    "capture_started_at": started_at,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "sources": sources, "sources_sha256": _digest(sources),
                    "consistency": "source-stopped-operator-assertion",
                    "coverage": _coverage(sources), "materials": materials,
                    "security": {"scope": "controlled-local-export", "encryption": "pending",
                                 "publish_allowed": False},
                    "capture_seconds": round(time.monotonic() - started, 6),
                    "free_bytes_before": free_before,
                    "free_bytes_min_observed": free_min_observed,
                    "free_bytes_after": shutil.disk_usage(staging).free}
        sql._write_json(staging / "manifest.json", document)
        verified = verify_owned_backup(staging, sources)
        # fsync every directory before the final atomic rename (payload files are
        # already fsynced by the existing SQLite/snapshot engines).
        for current, _, _ in os.walk(staging, topdown=False):
            snapshot._fsync_dir(Path(current))
        receipt = _receipt("backup", document, verified["manifest_sha256"])
    return receipt


def _verify(root, sources, expected_manifest_sha256=None):
    sources = validate_sources(sources)
    root = _absolute(root, directory=True)
    _private(root)
    digest = sql._hash(root / "manifest.json")
    if expected_manifest_sha256 is not None:
        _require(isinstance(expected_manifest_sha256, str)
                 and re.fullmatch("[a-f0-9]{64}", expected_manifest_sha256)
                 and digest == expected_manifest_sha256, "trusted receipt hash mismatch")
    document = _json(root / "manifest.json")
    _require(isinstance(document, dict) and set(document) == {
        "schema", "backup_id", "capture_started_at", "created_at", "sources", "sources_sha256",
        "consistency", "coverage", "materials", "security", "capture_seconds",
        "free_bytes_before", "free_bytes_after", "free_bytes_min_observed"
    } and document.get("schema") == SCHEMA,
             "unsupported bundle manifest")
    for key in ("free_bytes_before", "free_bytes_after", "free_bytes_min_observed"):
        _require(type(document[key]) is int and document[key] >= 0, "invalid capacity metadata")
    _require(type(document["capture_seconds"]) in (int, float)
             and 0 <= document["capture_seconds"] < float("inf"), "invalid capture duration")
    for key in ("capture_started_at", "created_at"):
        _require(isinstance(document[key], str)
                 and datetime.fromisoformat(document[key]).tzinfo is not None, "invalid capture time")
    _require(document.get("sources") == sources and document.get("sources_sha256") == _digest(sources),
             "required selection differs from bundle")
    _require(document.get("coverage") == _coverage(sources)
             and document.get("consistency") == "source-stopped-operator-assertion"
             and document.get("security") == {"scope": "controlled-local-export",
                 "encryption": "pending", "publish_allowed": False}, "unsafe coverage/security claim")
    _require(isinstance(document.get("backup_id"), str)
             and re.fullmatch("[a-f0-9]{32}", document["backup_id"]), "invalid backup identity")
    materials = document.get("materials")
    _require(isinstance(materials, list) and len(materials) == len(sources["resources"]),
             "specified recovery material is missing")
    # Fail before recursion if --root accidentally names a live root/provider.
    # Only a validated recovery manifest and exact shell permit payload traversal.
    _require({path.name for path in root.iterdir()} == {"manifest.json", "materials"},
             "root is not an exact recovery bundle")
    actual = _inventory(root)
    expected = {"", "manifest.json", "materials"}
    for resource, material in zip(sources["resources"], materials):
        _require(isinstance(material, dict) and set(material) == {
            "resource", "root_mode", "manifest_sha256", "bytes"}
                 and material["resource"] == resource, "invalid material binding")
        mode = material["root_mode"]
        _require(type(mode) is int and 0 <= mode <= 0o777
                 and mode & (0o500 if resource["kind"] == "tree" else 0o400)
                 == (0o500 if resource["kind"] == "tree" else 0o400), "invalid root mode")
        prefix = "materials/" + resource["id"]
        path = root / prefix
        expected.add(prefix)
        if resource["kind"] == "sqlite":
            mpath = path / "database.db.json"
            expected.update({prefix + "/database.db", prefix + "/database.db.json"})
        else:
            mpath = path / "tree/snapshot.json"
        _require(sql._hash(mpath) == material["manifest_sha256"], "material manifest hash mismatch")
        if resource["kind"] == "sqlite":
            verified = sql.verify_backup(path / "database.db")
        else:
            tree = path / "tree"
            inner = snapshot._load(tree)
            _require(inner["channel"] == "oc-owned", "wrong snapshot channel")
            expected.update({prefix + "/tree", prefix + "/tree/snapshot.json", prefix + "/tree/payload"})
            for entry in inner["entries"]:
                relative = _relative(entry["path"])
                _require(entry["kind"] in ("file", "directory") and entry["mode"] <= 0o777,
                         "unsafe snapshot kind/mode")
                _require(not any(relative == e["path"] or relative.startswith(e["path"] + "/")
                                 for e in resource["exclusions"]), "excluded payload present")
                expected.add(prefix + "/tree/payload/" + relative)
                if entry["kind"] == "file":
                    _require((tree / "payload" / relative).stat().st_size == entry["bytes"],
                             "snapshot size mismatch")
            verified = snapshot.verify_snapshot(tree)
        _require(verified["ok"] and type(material["bytes"]) is int
                 and verified["bytes"] == material["bytes"], "material verification failed")
    _require(set(actual) == expected, "missing or unmanifested bundle material")
    _require(sql._hash(root / "manifest.json") == digest, "manifest changed during verification")
    return document, digest


def verify_owned_backup(root, sources, *, expected_manifest_sha256=None):
    """Read-only; optionally anchor to a separately retained trusted Ops receipt.

    Without that anchor, checksum self-consistency is NOT authenticity: a party
    able to rewrite the entire package can also recompute every digest.
    """
    document, digest = _verify(root, sources, expected_manifest_sha256)
    return _receipt("verify", document, digest)


def restore_owned_backup(root, sources, target, *, apply=False, expected_manifest_sha256=None):
    """Restore an entire selected set into a NEW root, preserving relative paths.

    No existing root (even empty) is accepted. A partial failure never publishes
    the final root. No business service, schema migration or external replay runs.
    """
    _require(apply is True, "restore requires apply")
    root = _absolute(root, directory=True)
    target = _absolute(target)
    _require(not _overlap(root, target), "bundle and restore root must be disjoint")
    document, digest = _verify(root, sources, expected_manifest_sha256)
    with _staging(target) as staging:
        for material in document["materials"]:
            resource = material["resource"]
            source = root / "materials" / resource["id"]
            destination = staging / resource["path"]
            destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            if resource["kind"] == "sqlite":
                sql.restore_backup(source / "database.db", destination)
                _require(sql._metadata(destination) == sql._metadata(source / "database.db"),
                         "restored SQLite metadata differs")
            else:
                _restore_tree(source / "tree", destination)
                inner = snapshot._load(source / "tree")
                restored = snapshot._inventory(destination, None, allow_symlinks=False,
                                                scan_secrets=False, exclude=set())
                _require(restored == inner["entries"], "restored tree differs")
            os.chmod(destination, material["root_mode"])
        # Verify materials again before publishing; source bundle is caller-sealed.
        _, after = _verify(root, sources)
        _require(after == digest, "bundle changed during restore")
        for current, _, _ in os.walk(staging, topdown=False):
            snapshot._fsync_dir(Path(current))
    return _receipt("restore", document, digest, restored=True)