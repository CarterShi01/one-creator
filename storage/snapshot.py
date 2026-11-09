"""Content-addressed, inspectable filesystem snapshots for Storage authorities."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


_SECRET_NAMES = re.compile(
    r"(^|/)(\.env(?:\..*)?|credentials(?:\..*)?|id_(?:rsa|dsa|ecdsa|ed25519)|[^/]*\.pem)$",
    re.I)
_SECRET_CONTENT = (
    ("private-key", re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("github-token", re.compile(rb"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("aws-access-key", re.compile(rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("literal-secret-field", re.compile(
        rb"(?im)^\s*(?:api[_-]?key|access[_-]?token|client[_-]?secret|password)\s*[:=]\s*[\"']?(?!\$\{|<|REDACTED|CHANGE_ME)[^\s#\"']{8,}")),
)


class SnapshotError(RuntimeError):
    pass


def _relative(value: str) -> str:
    text = str(value or "").replace("\\", "/").strip("/")
    parts = text.split("/") if text else []
    if not parts or any(part in ("", ".", "..") for part in parts):
        raise SnapshotError("invalid snapshot relative path: %r" % value)
    return "/".join(parts)


def _hash_and_scan(path: Path, relative: str, *, scan_secrets: bool) -> tuple[str, int]:
    if scan_secrets and _SECRET_NAMES.search(relative):
        raise SnapshotError("secret scan rejected %s (secret-filename)" % relative)
    digest = hashlib.sha256()
    size = 0
    tail = b""
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            size += len(block)
            digest.update(block)
            if scan_secrets:
                probe = tail + block
                for rule, pattern in _SECRET_CONTENT:
                    if pattern.search(probe):
                        raise SnapshotError("secret scan rejected %s (%s)" % (relative, rule))
                tail = probe[-256:]
    return digest.hexdigest(), size


def _selected(source: Path, selections: Iterable[str] | None) -> list[Path]:
    if selections is None:
        return sorted(source.iterdir(), key=lambda path: path.name)
    result = []
    seen = set()
    for raw in selections:
        relative = _relative(raw)
        if relative in seen:
            continue
        seen.add(relative)
        path = source / relative
        current = source
        parts = Path(relative).parts
        for index, part in enumerate(parts):
            current = current / part
            try:
                info = current.lstat()
            except FileNotFoundError as exc:
                raise SnapshotError(
                    "selected snapshot path is missing: %s" % relative) from exc
            if index < len(parts) - 1 and (stat.S_ISLNK(info.st_mode)
                                           or not stat.S_ISDIR(info.st_mode)):
                raise SnapshotError(
                    "selected snapshot ancestor is unsafe: %s" %
                    current.relative_to(source).as_posix())
        result.append(path)
    return sorted(result, key=lambda path: path.as_posix())


def _inventory(source: Path, selections: Iterable[str] | None, *,
               allow_symlinks: bool, scan_secrets: bool,
               exclude: set[str]) -> list[dict[str, Any]]:
    entries: dict[str, dict[str, Any]] = {}

    def add(path: Path) -> None:
        relative = path.relative_to(source).as_posix()
        if relative in exclude:
            return
        try:
            info = path.lstat()
        except OSError as exc:
            raise SnapshotError("cannot stat snapshot source %s: %s" % (relative, exc)) from exc
        mode = stat.S_IMODE(info.st_mode)
        if stat.S_ISLNK(info.st_mode):
            if not allow_symlinks:
                raise SnapshotError("symlink is forbidden in this snapshot: %s" % relative)
            entries[relative] = {"path": relative, "kind": "symlink", "mode": mode,
                                 "link": os.readlink(path)}
            return
        if stat.S_ISREG(info.st_mode):
            digest, size = _hash_and_scan(path, relative, scan_secrets=scan_secrets)
            entries[relative] = {"path": relative, "kind": "file", "mode": mode,
                                 "bytes": size, "sha256": digest}
            return
        if not stat.S_ISDIR(info.st_mode):
            raise SnapshotError("unsupported snapshot source entry: %s" % relative)
        entries[relative] = {"path": relative, "kind": "directory", "mode": mode}
        try:
            children = sorted(path.iterdir(), key=lambda child: child.name)
        except OSError as exc:
            raise SnapshotError("cannot list snapshot source %s: %s" % (relative, exc)) from exc
        for child in children:
            add(child)

    for path in _selected(source, selections):
        # Explicit selections may be nested; record their ancestors so restore
        # has a complete directory shape without broadening the selected data.
        parent = path.parent
        ancestors = []
        while parent != source:
            ancestors.append(parent)
            parent = parent.parent
        for ancestor in reversed(ancestors):
            relative = ancestor.relative_to(source).as_posix()
            if relative not in entries:
                mode = stat.S_IMODE(ancestor.lstat().st_mode)
                entries[relative] = {"path": relative, "kind": "directory", "mode": mode}
        add(path)
    return [entries[name] for name in sorted(entries)]


def _payload_digest(entries: list[dict[str, Any]]) -> str:
    payload = json.dumps(entries, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":")).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def _mkdir_safe(root: Path, relative: str, mode=0o700) -> Path:
    current = root
    current.mkdir(mode=0o700, parents=True, exist_ok=True)
    for part in Path(relative).parts:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            current.mkdir(mode=mode)
            continue
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise SnapshotError("unsafe snapshot directory component: %s" % current)
    return current


def _copy_entry(source: Path, payload: Path, entry: dict[str, Any]) -> None:
    relative = entry["path"]
    source_entry = source / relative
    try:
        info = source_entry.lstat()
    except OSError as exc:
        raise SnapshotError("snapshot source entry changed: %s" % relative) from exc
    actual_kind = ("symlink" if stat.S_ISLNK(info.st_mode) else
                   "file" if stat.S_ISREG(info.st_mode) else
                   "directory" if stat.S_ISDIR(info.st_mode) else "unsupported")
    if actual_kind != entry["kind"]:
        raise SnapshotError("snapshot source type changed: %s" % relative)
    if stat.S_IMODE(info.st_mode) != entry["mode"]:
        raise SnapshotError("snapshot source mode changed: %s" % relative)
    target = payload / relative
    _mkdir_safe(payload, str(Path(relative).parent)) if "/" in relative else payload.mkdir(
        mode=0o700, parents=True, exist_ok=True)
    if entry["kind"] == "directory":
        _mkdir_safe(payload, relative, entry["mode"])
        return
    if entry["kind"] == "symlink":
        if os.readlink(source_entry) != entry["link"]:
            raise SnapshotError("snapshot source symlink changed: %s" % relative)
        os.symlink(entry["link"], target)
        return
    descriptor, temporary = tempfile.mkstemp(prefix=".snapshot-", dir=target.parent)
    try:
        if os.name != "nt":
            os.fchmod(descriptor, entry["mode"] or 0o600)
        digest = hashlib.sha256()
        with os.fdopen(descriptor, "wb") as output, source_entry.open("rb") as stream:
            descriptor = -1
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
                output.write(block)
            output.flush()
            os.fsync(output.fileno())
        if digest.hexdigest() != entry["sha256"]:
            raise SnapshotError("snapshot source changed during copy: %s" % relative)
        os.link(temporary, target)
        os.unlink(temporary)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def create_snapshot(source: Path, output: Path, *, channel: str,
                    selections: Iterable[str] | None = None,
                    empty_directories: Iterable[str] = (),
                    allow_symlinks: bool = False, scan_secrets: bool = True,
                    exclude: Iterable[str] = ()) -> dict[str, Any]:
    source_input = source.expanduser()
    if source_input.is_symlink():
        raise SnapshotError("snapshot source must be a real directory")
    source = source_input.resolve()
    output = output.expanduser()
    if not output.is_absolute():
        raise SnapshotError("snapshot output must be absolute")
    output = output.resolve(strict=False)
    if not source.is_dir():
        raise SnapshotError("snapshot source must be a real directory")
    try:
        output.relative_to(source)
    except ValueError:
        pass
    else:
        raise SnapshotError("snapshot output must not live inside its source")
    if output.exists() or output.is_symlink():
        raise SnapshotError("snapshot output already exists: %s" % output)
    entries = _inventory(source, selections, allow_symlinks=allow_symlinks,
                         scan_secrets=scan_secrets,
                         exclude={_relative(value) for value in exclude})
    by_path = {entry["path"]: entry for entry in entries}
    for raw in empty_directories:
        relative = _relative(raw)
        path = source / relative
        if path.is_symlink() or not path.is_dir():
            raise SnapshotError("empty-directory selection is missing or unsafe: %s" % relative)
        chain = []
        current = path
        while current != source:
            chain.append(current)
            current = current.parent
        for directory in reversed(chain):
            name = directory.relative_to(source).as_posix()
            by_path.setdefault(name, {"path": name, "kind": "directory",
                                      "mode": stat.S_IMODE(directory.stat().st_mode)})
    entries = [by_path[name] for name in sorted(by_path)]
    document = {
        "schema": 1,
        "channel": str(channel),
        "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "payload_digest": _payload_digest(entries),
        "files": sum(entry["kind"] == "file" for entry in entries),
        "directories": sum(entry["kind"] == "directory" for entry in entries),
        "symlinks": sum(entry["kind"] == "symlink" for entry in entries),
        "bytes": sum(entry.get("bytes", 0) for entry in entries),
        "entries": entries,
    }
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    staging = output.parent / (".snapshot-%s" % uuid.uuid4().hex)
    try:
        payload = staging / "payload"
        payload.mkdir(mode=0o700, parents=True)
        for entry in entries:
            _copy_entry(source, payload, entry)
        # Directory modes are applied last so read-only directories do not
        # block population.
        for entry in reversed(entries):
            if entry["kind"] == "directory":
                os.chmod(payload / entry["path"], entry["mode"])
        manifest = staging / "snapshot.json"
        manifest.write_text(json.dumps(document, ensure_ascii=False, indent=2,
                                       sort_keys=True) + "\n", encoding="utf-8")
        os.chmod(manifest, 0o600)
        with manifest.open("rb") as stream:
            os.fsync(stream.fileno())
        os.replace(staging, output)
        _fsync_dir(output.parent)
    finally:
        if staging.exists():
            import shutil
            shutil.rmtree(staging)
    return document


def _load(snapshot: Path) -> dict[str, Any]:
    try:
        document = json.loads((snapshot / "snapshot.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SnapshotError("invalid snapshot manifest: %s" % exc) from exc
    if document.get("schema") != 1 or not isinstance(document.get("entries"), list):
        raise SnapshotError("unsupported snapshot manifest")
    if document.get("payload_digest") != _payload_digest(document["entries"]):
        raise SnapshotError("snapshot manifest digest mismatch")
    entries = document["entries"]
    by_path: dict[str, dict[str, Any]] = {}
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise SnapshotError("snapshot entry %d must be an object" % index)
        relative = _relative(entry.get("path"))
        if entry.get("path") != relative:
            raise SnapshotError("snapshot entry path is not canonical: %r" %
                                entry.get("path"))
        if relative in by_path:
            raise SnapshotError("duplicate snapshot entry: %s" % relative)
        kind = entry.get("kind")
        if kind not in ("file", "directory", "symlink"):
            raise SnapshotError("unknown snapshot entry kind: %s" % relative)
        mode = entry.get("mode")
        if isinstance(mode, bool) or not isinstance(mode, int) or not 0 <= mode <= 0o7777:
            raise SnapshotError("invalid snapshot entry mode: %s" % relative)
        if kind == "file":
            digest = entry.get("sha256")
            size = entry.get("bytes")
            if (not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
                    or isinstance(size, bool) or not isinstance(size, int) or size < 0):
                raise SnapshotError("invalid snapshot file metadata: %s" % relative)
        elif kind == "symlink":
            link = entry.get("link")
            if not isinstance(link, str) or not link or "\0" in link:
                raise SnapshotError("invalid snapshot symlink metadata: %s" % relative)
        by_path[relative] = entry
    if [entry["path"] for entry in entries] != sorted(by_path):
        raise SnapshotError("snapshot entries must be unique and path-sorted")
    for relative in by_path:
        parent = Path(relative).parent
        while str(parent) != ".":
            ancestor = by_path.get(parent.as_posix())
            if ancestor is None or ancestor["kind"] != "directory":
                raise SnapshotError("snapshot entry has unsafe/missing parent: %s" % relative)
            parent = parent.parent
    expected_counts = {
        "files": sum(entry["kind"] == "file" for entry in entries),
        "directories": sum(entry["kind"] == "directory" for entry in entries),
        "symlinks": sum(entry["kind"] == "symlink" for entry in entries),
        "bytes": sum(entry.get("bytes", 0) for entry in entries),
    }
    if any(document.get(name) != value for name, value in expected_counts.items()):
        raise SnapshotError("snapshot manifest aggregate counts mismatch")
    return document


def verify_snapshot(snapshot: Path) -> dict[str, Any]:
    snapshot_input = snapshot.expanduser()
    if snapshot_input.is_symlink():
        raise SnapshotError("snapshot root must be a real directory")
    snapshot = snapshot_input.resolve()
    document = _load(snapshot)
    payload = snapshot / "payload"
    errors = []
    expected = set()
    for entry in document["entries"]:
        try:
            relative = _relative(entry.get("path"))
        except SnapshotError as exc:
            errors.append(str(exc))
            continue
        expected.add(relative)
        path = payload / relative
        kind = entry.get("kind")
        if kind == "directory":
            if path.is_symlink() or not path.is_dir():
                errors.append("snapshot directory missing or unsafe: %s" % relative)
        elif kind == "symlink":
            if not path.is_symlink() or os.readlink(path) != entry.get("link"):
                errors.append("snapshot symlink mismatch: %s" % relative)
        elif kind == "file":
            if path.is_symlink() or not path.is_file():
                errors.append("snapshot file missing or unsafe: %s" % relative)
            elif _hash_and_scan(path, relative, scan_secrets=False)[0] != entry.get("sha256"):
                errors.append("snapshot file hash mismatch: %s" % relative)
        else:
            errors.append("unknown snapshot entry kind: %s" % relative)
        if _path_kind(path) == kind and stat.S_IMODE(path.lstat().st_mode) != entry.get("mode"):
            errors.append("snapshot entry mode mismatch: %s" % relative)
    actual = set()
    if payload.is_dir():
        for current, dirnames, filenames in os.walk(payload, followlinks=False):
            base = Path(current)
            for name in dirnames + filenames:
                actual.add((base / name).relative_to(payload).as_posix())
    errors.extend("snapshot has unmanifested payload: %s" % path
                  for path in sorted(actual - expected))
    return {"ok": not errors, "channel": document.get("channel"),
            "payload_digest": document["payload_digest"], "errors": errors,
            "files": document["files"], "bytes": document["bytes"]}


def restore_snapshot(snapshot: Path, target: Path) -> dict[str, Any]:
    snapshot_input = snapshot.expanduser()
    if snapshot_input.is_symlink():
        raise SnapshotError("snapshot root must be a real directory")
    snapshot = snapshot_input.resolve()
    target = target.expanduser()
    if not target.is_absolute():
        raise SnapshotError("restore target must be absolute")
    target = target.resolve(strict=False)
    verified = verify_snapshot(snapshot)
    if not verified["ok"]:
        raise SnapshotError("snapshot verification failed: %s" % verified["errors"][:3])
    if target.exists() or target.is_symlink():
        raise SnapshotError("restore target must not exist: %s" % target)
    document = _load(snapshot)
    staging = target.parent / (".restore-%s" % uuid.uuid4().hex)
    try:
        staging.mkdir(mode=0o700, parents=True)
        for entry in document["entries"]:
            _copy_entry(snapshot / "payload", staging, entry)
        for entry in reversed(document["entries"]):
            if entry["kind"] == "directory":
                os.chmod(staging / entry["path"], entry["mode"])
        os.replace(staging, target)
        _fsync_dir(target.parent)
    finally:
        if staging.exists():
            import shutil
            shutil.rmtree(staging)
    return {"ok": True, "target": str(target),
            "payload_digest": document["payload_digest"],
            "files": document["files"], "bytes": document["bytes"]}


def _path_kind(path: Path) -> str:
    try:
        info = path.lstat()
    except OSError:
        return "missing"
    if stat.S_ISLNK(info.st_mode):
        return "symlink"
    if stat.S_ISREG(info.st_mode):
        return "file"
    if stat.S_ISDIR(info.st_mode):
        return "directory"
    return "unsupported"


def _fsync_dir(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
