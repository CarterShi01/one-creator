"""Explicit offline OC file cutover, using the existing activation registry.

No home discovery, automatic fallback, source deletion or mtime winner choice.
Private plans contain paths/hashes; public receipts only contain batch digests.
"""
from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import stat

from .activation import CONTEXT_FILES_SCOPE, activate_scope, read_activation
from .adapters.filesystem import DirectoryBoundary, normalize_relative_path, is_reserved_name
from .files import FileStore, open_file_at, atomic_replace_at
from .model import validate_scope_value

VERSION = "oc.context-cutover/2"
GENRES = {"product", "design", "adr", "research", "runbook", "reference"}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _facts(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
            info.st_ctime_ns, info.st_mode, info.st_uid, info.st_gid)


def inventory(root: Path, *, internal=False):
    """Read-only nofollow snapshot, WITHOUT FileStore's writable lock.

    Frozen sources only: detects in-flight drift, not a live native snapshot.
    atime may change. ACL/xattrs and hardlink topology need separate review.
    """
    root = Path(root)
    if not root.is_absolute() or ".." in root.parts:
        raise ValueError("explicit absolute root without traversal required")
    try:
        boundary = DirectoryBoundary(root)
    except FileNotFoundError:
        return {"exists": False, "identity": None, "root_mode": None,
            "root_uid": None, "root_gid": None, "entries": {}}
    rows = {}

    def walk(fd, prefix=""):
        before = os.fstat(fd)
        names = sorted(os.listdir(fd))
        for name in names:
            path = prefix + name
            if not internal and name == ".git":
                raise ValueError("Git repository metadata is native custody; explicit owner review required")
            if not internal and is_reserved_name(name):
                if path == ".oc-storage":
                    with boundary.open_dir((name,)) as meta:
                        if set(os.listdir(meta)) - {"write.lock", "trash", "context-import.json"}:
                            raise ValueError("unreconciled internal Storage material")
                        try:
                            with boundary.open_dir((name, "trash")) as trash:
                                if os.listdir(trash):
                                    raise ValueError("nonempty trash requires recovery review before cutover")
                        except FileNotFoundError:
                            pass
                    continue
                raise ValueError("unreconciled reserved/temp material")
            if not internal and normalize_relative_path(path) != path:
                raise ValueError("noncanonical path requires explicit mapping review")
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            DirectoryBoundary.reject_symlink(info, path)
            record = {"mode": stat.S_IMODE(info.st_mode), "uid": info.st_uid,
                      "gid": info.st_gid, "mtime_ns": info.st_mtime_ns,
                      "identity": [info.st_dev, info.st_ino], "ctime_ns": info.st_ctime_ns}
            if stat.S_ISDIR(info.st_mode):
                child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                try:
                    if _facts(os.fstat(child)) != _facts(info):
                        raise ValueError("directory drift")
                    if not internal and os.listxattr(child):
                        raise ValueError("directory ACL/xattrs unsupported; owner review required")
                    record.update(kind="directory", size=0, sha256=None)
                    rows[path] = record
                    walk(child, path + "/")
                finally:
                    os.close(child)
            elif stat.S_ISREG(info.st_mode):
                if info.st_nlink != 1 and not internal:
                    raise ValueError("hardlink topology needs explicit review")
                with open_file_at(fd, name) as stream:
                    if not internal and os.listxattr(stream.fileno()):
                        raise ValueError("ACL/xattr migration unsupported; owner review required")
                    h = hashlib.sha256()
                    for block in iter(lambda: stream.read(1024 * 1024), b""):
                        h.update(block)
                    if _facts(os.fstat(stream.fileno())) != _facts(info):
                        raise ValueError("file drift during inventory")
                record.update(kind="file", size=info.st_size, sha256=h.hexdigest())
                rows[path] = record
            else:
                raise ValueError("special files unsupported")
        if _facts(os.fstat(fd)) != _facts(before) or sorted(os.listdir(fd)) != names:
            raise ValueError("directory drift during inventory")

    with boundary.open_dir() as fd:
        info = os.fstat(fd)
        if not internal and os.listxattr(fd):
            raise ValueError("root ACL/xattrs unsupported; owner review required")
        walk(fd)
        return {"exists": True, "identity": [info.st_dev, info.st_ino],
            "root_mode": stat.S_IMODE(info.st_mode), "root_uid": info.st_uid,
            "root_gid": info.st_gid, "entries": rows}


def _equivalent(a, b):
    return all(a[k] == b[k] for k in ("kind", "size", "sha256", "mode", "uid", "gid"))


def _target(catalog):
    location = catalog.location("desk.files")
    return location.root / location.relative_path


def _sources(sources, target):
    snapshots, mapped, physical = {}, {}, set()
    for name, source in sorted(sources.items()):
        root = Path(source["root"])
        prefix = normalize_relative_path(source["prefix"], allow_root=True)
        if root == target or root in target.parents or target in root.parents:
            raise ValueError("source/target overlap")
        if name != "legacy-desk":
            slug = validate_scope_value("project", name.removeprefix("project:"))
            if name != "project:" + slug or prefix != f"projects/{slug}/documents":
                raise ValueError("only explicit legacy Desk and Project docs mappings supported")
        elif prefix:
            raise ValueError("legacy Desk maps to the central root")
        snapshot = inventory(root)
        if not snapshot["exists"]:
            raise ValueError("missing source is not an empty dataset")
        if snapshot["root_mode"] & 0o7077 or snapshot["root_uid"] != os.geteuid() or snapshot["root_gid"] != os.getegid():
            raise ValueError("source root requires reviewed private ownership/permissions")
        snapshots[name] = snapshot
        for relative, row in snapshot["entries"].items():
            if name != "legacy-desk" and relative.split("/")[0] not in GENRES:
                raise ValueError("unknown Project docs collection; review separately")
            if row["kind"] == "file":
                identity = tuple(row["identity"])
                if identity in physical:
                    raise ValueError("source file declared more than once")
                physical.add(identity)
            path = (prefix + "/" if prefix else "") + relative
            if path in mapped:
                raise ValueError("multiple sources map to the same target")
            mapped[path] = {"source": name, "relative": relative, "facts": row}
    return snapshots, mapped


def plan(*, catalog, owner, sources, fresh=False, allow_nonempty=False):
    owner = validate_scope_value("principal", owner)
    target = _target(catalog)
    if fresh == bool(sources):
        raise ValueError("choose explicit fresh or explicit frozen sources")
    snapshots, mapped = _sources(sources, target)
    current = inventory(target)
    rows = []
    for path in sorted(set(mapped) | set(current["entries"])):
        old, new = mapped.get(path), current["entries"].get(path)
        category = ("new-only" if old is None else "old-only" if new is None else
                    "equal" if _equivalent(old["facts"], new) else "conflict")
        rows.append({"path": path, "ref": "desk://" + owner + "/" + path,
                     "classification": category})
    document = {"version": VERSION, "owner": owner, "target": str(target),
                "layout_version": catalog.layout_version,
                "sources": sources, "snapshots": snapshots, "mapped": mapped,
                "target_snapshot": current, "fresh": fresh,
                "allow_nonempty": allow_nonempty, "entries": rows,
                "counts": {k: sum(r["classification"] == k for r in rows)
                           for k in ("old-only", "new-only", "equal", "conflict")}}
    document["capacity"] = {"target_bytes": sum(row["size"] for row in current["entries"].values()),
                            "source_bytes": sum(row["facts"]["size"] for row in mapped.values()),
                            "consistency": "frozen-OC-and-native-writers-required",
                            "unsupported": ["links", "ACL/xattrs", "Git metadata", "nonempty trash", "unreconciled temp"]}
    document["digest"] = digest(document)
    return document


def _check(p, catalog, approved=None):
    unsigned = {k: v for k, v in p.items() if k != "digest"}
    if p.get("version") != VERSION or digest(unsigned) != p.get("digest"):
        raise ValueError("invalid plan digest/version")
    if approved is not None and approved != p["digest"]:
        raise ValueError("unapproved plan")
    if str(_target(catalog)) != p["target"] or catalog.layout_version != p["layout_version"]:
        raise ValueError("target/layout drift")
    snapshots, mapped = _sources(p["sources"], _target(catalog))
    if snapshots != p["snapshots"] or mapped != p["mapped"]:
        raise ValueError("source drift; re-plan")
    if p["counts"]["conflict"]:
        raise ValueError("plan has conflicts")
    if p["target_snapshot"]["entries"] and (p["fresh"] or not p["allow_nonempty"]):
        raise ValueError("nonempty target requires explicit reviewed opt-in; fresh must be empty")
    marker = (read_activation(catalog).get("scopes") or {}).get(CONTEXT_FILES_SCOPE)
    if marker and marker.get("source_digest") != p["digest"]:
        raise ValueError("authority already selected by another plan")


def _expected(p):
    rows = dict(p["target_snapshot"]["entries"])
    for path, value in p["mapped"].items():
        rows.setdefault(path, value["facts"])
    return rows


def _generated(expected):
    return {str(parent) for path in expected for parent in Path(path).parents} - {"."}


def _verify_target(p):
    actual = inventory(Path(p["target"]))["entries"]
    expected = _expected(p)
    if set(actual) - set(expected) - _generated(expected) or set(expected) - set(actual):
        raise ValueError("target entry drift")
    for path, row in expected.items():
        if not _equivalent(row, actual[path]):
            raise ValueError("target content/permission drift")
        if row["kind"] == "file" and row["mtime_ns"] != actual[path]["mtime_ns"]:
            raise ValueError("target timestamp drift")
    return actual


def _receipt(p, *, state=None):
    boundary = DirectoryBoundary(Path(p["target"]))
    with boundary.open_dir((".oc-storage",), create=state is not None) as fd:
        if state is not None:
            document = {"plan_digest": p["digest"], "state": state,
                        "target_digest": digest(inventory(Path(p["target"]))) }
            atomic_replace_at(fd, "context-import.json", json.dumps(document).encode(), mode=0o600)
            return document
        with open_file_at(fd, "context-import.json") as stream:
            document = json.load(stream)
    if document.get("plan_digest") != p["digest"]:
        raise ValueError("import receipt belongs to another plan")
    return document


def apply(p, *, catalog, approved_plan_digest, writers_frozen=False):
    if not writers_frozen or approved_plan_digest != p["digest"]:
        raise ValueError("import requires frozen writers and approved plan")
    _check(p, catalog, approved_plan_digest)
    files = FileStore(_target(catalog))
    with files.locked(create=True):
        _check(p, catalog, approved_plan_digest)
        current = inventory(files.root)
        if current["root_mode"] & 0o7077 or current["root_uid"] != os.geteuid() or current["root_gid"] != os.getegid():
            raise ValueError("target root requires private owned permissions")
        original, expected = p["target_snapshot"]["entries"], _expected(p)
        try:
            prior = _receipt(p)
        except FileNotFoundError:
            prior = None
        if prior is not None:
            if prior["target_digest"] != digest(current):
                raise ValueError("target drift since import checkpoint; use recovery plan")
            if prior["state"] in {"imported", "verified"}:
                _verify_target(p)
                return {"status": "imported-not-active", "plan_digest": p["digest"]}
        elif current["entries"] != original:
            raise ValueError("target drift since plan")
        if p["target_snapshot"]["exists"]:
            for key in ("root_mode", "root_uid", "root_gid"):
                if current[key] != p["target_snapshot"][key]:
                    raise ValueError("target root permission drift")
        if p["target_snapshot"]["exists"] and current["identity"] != p["target_snapshot"]["identity"]:
            raise ValueError("target root identity drift")
        for path, row in current["entries"].items():
            if path not in expected:
                if row["kind"] == "directory" and path in _generated(expected):
                    continue
                raise ValueError("target drift")
            if not _equivalent(row, expected[path]):
                raise ValueError("target drift")
            if path in original and row != original[path] and row["kind"] == "file":
                raise ValueError("preexisting target drift")
        if set(original) - set(current["entries"]):
            raise ValueError("preexisting target removed")
        # Prevalidate every permission before any payload write.
        from .desk import DEFAULT_QUOTA_BYTES, DEFAULT_FREE_RESERVE_BYTES, DEFAULT_MAX_FILE_BYTES
        projected = sum(row["size"] for row in expected.values())
        largest = max((row["size"] for row in expected.values()), default=0)
        remaining = sum(row["size"] for path, row in expected.items() if path not in current["entries"])
        disk = os.statvfs(files.root)
        if projected > DEFAULT_QUOTA_BYTES or largest > DEFAULT_MAX_FILE_BYTES:
            raise ValueError("import exceeds central Desk quota/file policy")
        if disk.f_bavail * disk.f_frsize < remaining + DEFAULT_FREE_RESERVE_BYTES:
            raise ValueError("import free-space reserve rejected")
        for path, mapped in p["mapped"].items():
            row = mapped["facts"]
            if path not in current["entries"] and (row["uid"] != os.geteuid() or
                    row["gid"] != os.getegid() or row["mode"] & 0o7077):
                raise ValueError("migration requires owned private entries; no silent permission change")
            _receipt(p, state="importing")
        for path, mapped in sorted(p["mapped"].items(), key=lambda pair: (pair[0].count("/"), pair[0])):
            row = mapped["facts"]
            if path in current["entries"]:
                continue
            if row["kind"] == "directory":
                files.mkdir(path)
                with DirectoryBoundary(files.root).open_dir(path.split("/")) as fd:
                    os.fchmod(fd, row["mode"])
                    os.fsync(fd)
            else:
                source = Path(p["sources"][mapped["source"]]["root"])
                with DirectoryBoundary(source).open_parent(mapped["relative"]) as (fd, name):
                    with open_file_at(fd, name) as stream:
                        files.write(path, stream, create_only=True, mode=row["mode"])
                with DirectoryBoundary(files.root).open_parent(path) as (fd, name):
                    with open_file_at(fd, name) as stream:
                        os.utime(stream.fileno(), ns=(row["mtime_ns"], row["mtime_ns"]))
                        os.fsync(stream.fileno())
                    DirectoryBoundary.fsync_dir(fd)
                    _receipt(p, state="importing")
        _check(p, catalog, approved_plan_digest)
        _verify_target(p)
        _receipt(p, state="imported")
    return {"status": "imported-not-active", "plan_digest": p["digest"]}


def verify(p, *, catalog):
    _check(p, catalog)
    with FileStore(_target(catalog)).locked():
        _check(p, catalog)
        receipt = _receipt(p)
        _verify_target(p)
        if receipt["state"] not in {"imported", "verified"} or digest(inventory(_target(catalog))) != receipt["target_digest"]:
            raise ValueError("target drift after import")
        _receipt(p, state="verified")
    return {"status": "verified-not-active", "plan_digest": p["digest"]}


def activate(p, *, catalog, approved_plan_digest, writers_frozen=False):
    if not writers_frozen or approved_plan_digest != p["digest"]:
        raise ValueError("activation requires frozen writers and approved plan")
    _check(p, catalog, approved_plan_digest)
    with FileStore(_target(catalog)).locked(create=True):
        _check(p, catalog, approved_plan_digest)
        receipt = _receipt(p)
        _verify_target(p)
        if receipt["state"] != "verified" or receipt["target_digest"] != digest(inventory(_target(catalog))):
            raise ValueError("activation requires verified unchanged import")
        activate_scope(CONTEXT_FILES_SCOPE, mode="fresh" if p["fresh"] else "migrated",
                       source_digest=p["digest"], value=catalog,
                       evidence={"owner": p["owner"], "format": VERSION,
                                 "authority": "central-desk", "legacy": "quarantine-not-deleted",
                                 "target_identity": inventory(_target(catalog))["identity"]})
    return {"status": "active", "plan_digest": p["digest"]}


def initialize_fresh(catalog, *, owner):
    """Explicit installation / fixture operation, never runtime startup."""
    p = plan(catalog=catalog, owner=owner, sources={}, fresh=True)
    apply(p, catalog=catalog, approved_plan_digest=p["digest"], writers_frozen=True)
    verify(p, catalog=catalog)
    activate(p, catalog=catalog, approved_plan_digest=p["digest"], writers_frozen=True)
    return p