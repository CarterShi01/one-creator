"""Backup, restore and uninstall of one native Instance.

A backup is one portable ``.zip`` holding every byte needed to bring the same
OC back on this or another computer: SQLite databases (taken with SQLite's
online backup API, so the center may keep running), local content, the
Instance identity, placement, machine secrets and first-boot receipts.  Logs,
supervisor state and locks are excluded.  The archive contains machine
secrets and private business data; it is written owner-only and must be kept
like the data itself. Explicit ``key_file`` wraps this ZIP in a versioned,
streamed AES-GCM container; omitted keys keep legacy and pre-update ZIPs plain.

Encrypted input is fully authenticated into a private work file before ZIP
validation or any Instance mutation. Restore requires a stopped center, keeps
the replaced state aside under
``backups/pre-restore-<time>/`` and verifies every file digest before the
swap.  Uninstall removes only product-owned runtime state unless the person
explicitly asks to delete their data too.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from deployment import portable
from deployment.native import backup_crypto
from deployment.native import state as native_state
from deployment.native.control import NativeError, stop
from deployment.native.supervisor import is_running

BACKUP_SCHEMA = "contextoctopus.native-backup/1"
MANIFEST = "manifest.json"
#: Top-level Instance entries a backup carries.
_INCLUDED = ("config", "data", "state")
#: Relative paths (prefixes) never carried: logs, live supervisor state, locks.
_EXCLUDED_PREFIXES = (
    "state/logs/", "state/native/supervisor.", "state/native/stop-request",
    "state/maintenance.lock",
    # Contexture owns this live single-writer lock.  It can be unreadable on
    # Windows while the graph is open and must always be recreated, never
    # restored, on the destination instance.
    "data/oc/state/graph/runtime/writer.lock",
)
_SQLITE_HEADER = b"SQLite format 3\x00"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _stamp(moment: datetime) -> str:
    return moment.strftime("%Y%m%dT%H%M%SZ")


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_sqlite(path: Path) -> bool:
    try:
        with open(path, "rb") as stream:
            return stream.read(16) == _SQLITE_HEADER
    except OSError:
        return False


def _members(root: Path):
    for top in _INCLUDED:
        base = root / top
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if path.is_symlink() or not path.is_file():
                continue
            relative = path.relative_to(root).as_posix()
            if relative.endswith(("-wal", "-shm", "-journal")):
                continue
            if any(relative.startswith(prefix) for prefix in _EXCLUDED_PREFIXES):
                continue
            yield path, relative


def _sqlite_copy(source: Path, target: Path) -> None:
    """Consistent copy of a live database through SQLite's backup API."""
    uri = f"file:{source.as_posix()}?mode=ro"
    # sqlite3.Connection.__exit__ commits or rolls back but does not close the
    # connection.  Explicit closing is required before Windows can read and
    # later remove the staged snapshot.
    with closing(sqlite3.connect(uri, uri=True, timeout=30)) as reader, \
            closing(sqlite3.connect(str(target))) as writer:
        reader.backup(writer)
    # A standalone copy must not depend on a WAL file it does not carry.
    with closing(sqlite3.connect(str(target))) as writer:
        writer.execute("PRAGMA journal_mode=DELETE")


def _plain_backup(root: Path | None = None, *, archive: Path | None = None) -> dict[str, Any]:
    root = root or native_state.default_root()
    if not native_state.is_initialized(root):
        raise NativeError("not_installed", "这台电脑上还没有建立 OC。")
    placement = native_state.load_placement(root)
    moment = _now()
    destination = archive or root / "backups" / f"oc-backup-{_stamp(moment)}.zip"
    destination = destination.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    files: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="oc-backup-", dir=str(root / "backups")) as scratch:
        staging = Path(scratch)
        partial = destination.with_name(destination.name + ".partial")
        with zipfile.ZipFile(partial, "w", compression=zipfile.ZIP_DEFLATED,
                             allowZip64=True) as bundle:
            for path, relative in _members(root):
                source = path
                if _is_sqlite(path):
                    source = staging / hashlib.sha256(relative.encode()).hexdigest()
                    _sqlite_copy(path, source)
                files.append({"path": relative, "sha256": _digest(source),
                              "bytes": source.stat().st_size, "sqlite": source is not path})
                bundle.write(source, relative)
            manifest = {
                "schema": BACKUP_SCHEMA,
                "instance_id": placement.instance_id,
                "created_at": moment.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "files": files,
            }
            bundle.writestr(MANIFEST, json.dumps(manifest, indent=2, sort_keys=True))
        portable.restrict(partial, 0o600)
        os.replace(partial, destination)
    return {"archive": str(destination), "instance_id": placement.instance_id,
            "files": len(files), "bytes": destination.stat().st_size}


def _backup_key(root: Path, key_file: Path | None, key: bytes | None, *,
                destination: Path | None = None) -> bytes | None:
    if key_file is not None and key is not None:
        raise NativeError("invalid_request", "备份密钥文件与内部密钥输入不能同时指定。")
    if key_file is not None:
        return backup_crypto.read_key(root, key_file, destination=destination)
    return backup_crypto.checked_key(key) if key is not None else None


def generate_backup_key(root: Path | None = None, *, key_file: Path) -> dict[str, Any]:
    try:
        return backup_crypto.generate_key(root or native_state.default_root(), key_file)
    except backup_crypto.BackupCryptoError as error:
        raise NativeError(error.code, error.message) from error


def backup(root: Path | None = None, *, archive: Path | None = None,
           key_file: Path | None = None, _encryption_key: bytes | None = None) -> dict[str, Any]:
    root = root or native_state.default_root()
    if key_file is None and _encryption_key is None:
        return _plain_backup(root, archive=archive)
    try:
        destination = (archive or root / "backups" / f"oc-backup-{_stamp(_now())}.ocbackup").resolve()
        key = _backup_key(root, key_file, _encryption_key, destination=destination)
        if not native_state.is_initialized(root):
            raise NativeError("not_installed", "这台电脑上还没有建立 OC。")
        if any(destination.is_relative_to((root / top).resolve()) for top in _INCLUDED):
            raise NativeError("backup_invalid", "加密归档不能放在被备份的 config/data/state 目录中。")
        work_parent = backup_crypto.work_parent(root / "backups")
        with tempfile.TemporaryDirectory(prefix=".oc-plain-backup-", dir=work_parent) as scratch:
            private = Path(scratch)
            portable.restrict(private, 0o700)
            plaintext = private / "payload.zip"
            descriptor = os.open(plaintext.with_suffix(".zip.partial"),
                                 portable.no_follow(os.O_WRONLY | os.O_CREAT | os.O_EXCL), 0o600)
            os.close(descriptor)
            result = _plain_backup(root, archive=plaintext)
            backup_crypto.encrypt_archive(plaintext, destination, key)
        return {**result, "archive": str(destination), "bytes": destination.stat().st_size,
                "encryption": backup_crypto.SCHEMA}
    except backup_crypto.BackupCryptoError as error:
        raise NativeError(error.code, error.message) from error
    except OSError as error:
        raise NativeError("backup_failed", "加密备份未完成，请检查路径、权限与磁盘空间，并保留已有成功归档。") from error


@contextmanager
def _backup_archive(root: Path, archive: Path, key_file: Path | None,
                    key: bytes | None) -> Iterator[tuple[Path, bool]]:
    try:
        archive = archive.resolve()
        material = _backup_key(root, key_file, key)
        if material is not None:
            with backup_crypto.decrypted_archive(archive, material, work_parent=root.parent) as plaintext:
                yield plaintext, True
        else:
            if backup_crypto.is_encrypted(archive):
                raise NativeError("backup_key_required", "这是加密备份；请用同一32字节密钥文件及 --key-file 恢复。")
            yield archive, False
    except backup_crypto.BackupCryptoError as error:
        raise NativeError(error.code, error.message) from error
    except (OSError, zipfile.BadZipFile, KeyError, ValueError, TypeError) as error:
        raise NativeError(
            "backup_invalid", "备份不可读、已损坏或恢复步骤未完成；请保留归档与恢复前状态并核验数据。") from error


def _read_manifest(bundle: zipfile.ZipFile) -> dict[str, Any]:
    try:
        manifest = json.loads(bundle.read(MANIFEST))
    except (KeyError, ValueError) as error:
        raise NativeError("backup_invalid", "这个备份文件已损坏或不是 OC 备份。") from error
    if not isinstance(manifest, dict) or manifest.get("schema") != BACKUP_SCHEMA:
        raise NativeError("backup_invalid", "这个备份文件已损坏或不是 OC 备份。")
    for row in manifest.get("files", []):
        relative = str(row.get("path", ""))
        parts = Path(relative).parts
        if (not relative or relative.startswith(("/", "\\")) or ".." in parts
                or parts[0] not in _INCLUDED or ":" in relative):
            raise NativeError("backup_invalid", "备份文件中包含不安全的路径。")
    return manifest


def verify_backup(root: Path | None = None, *, archive: Path,
                  key_file: Path | None = None, _encryption_key: bytes | None = None) -> dict[str, Any]:
    root = root or native_state.default_root()
    with _backup_archive(root, archive, key_file, _encryption_key) as (plaintext, encrypted):
        with zipfile.ZipFile(plaintext) as bundle:
            manifest = _read_manifest(bundle)
            for row in manifest["files"]:
                digest = hashlib.sha256()
                with bundle.open(row["path"]) as source:
                    for chunk in iter(lambda: source.read(1024 * 1024), b""):
                        digest.update(chunk)
                if digest.hexdigest() != row["sha256"]:
                    raise NativeError("backup_invalid", "备份文件摘要校验失败；未执行恢复。")
    return {"verified": True, "instance_id": manifest["instance_id"],
            "files": len(manifest["files"]), "encrypted": encrypted}


def restore(root: Path | None = None, *, archive: Path, key_file: Path | None = None,
            _encryption_key: bytes | None = None) -> dict[str, Any]:
    root = root or native_state.default_root()
    with _backup_archive(root, archive, key_file, _encryption_key) as (plaintext, encrypted):
        result = _restore_plain(root, archive=plaintext)
    return {**result, "encryption": backup_crypto.SCHEMA} if encrypted else result


def _restore_plain(root: Path | None = None, *, archive: Path) -> dict[str, Any]:
    root = root or native_state.default_root()
    if root.exists() and is_running(root / "state" / "native"):
        raise NativeError("running", "请先停止 OC，再恢复备份。")
    archive = archive.resolve()
    root.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    aside: Path | None = None
    with zipfile.ZipFile(archive) as bundle:
        manifest = _read_manifest(bundle)
        # Staged beside the Instance so the final swaps are same-volume renames.
        staging = Path(tempfile.mkdtemp(prefix=".oc-restore-", dir=str(root.parent)))
        try:
            for row in manifest["files"]:
                target = staging / row["path"]
                target.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(row["path"]) as source, open(target, "wb") as stream:
                    shutil.copyfileobj(source, stream)
                if _digest(target) != row["sha256"]:
                    raise NativeError("backup_invalid", "备份文件校验失败，没有做任何修改。")
                portable.restrict(target, 0o600)
            for directory in [staging, *sorted(p for p in staging.rglob("*") if p.is_dir())]:
                portable.restrict(directory, 0o700)
            moment = _stamp(_now())
            aside = root / "backups" / f"pre-restore-{moment}"
            if root.exists():
                aside.mkdir(parents=True, exist_ok=False)
                portable.restrict(aside, 0o700)
                for top in _INCLUDED:
                    if (root / top).exists():
                        os.replace(root / top, aside / top)
            else:
                root.mkdir(mode=0o700, parents=True)
                (root / "backups").mkdir(mode=0o700, exist_ok=True)
            for top in _INCLUDED:
                if (staging / top).exists():
                    os.replace(staging / top, root / top)
            for name in ("state/logs", "state/native"):
                (root / name).mkdir(mode=0o700, parents=True, exist_ok=True)
        finally:
            shutil.rmtree(staging, ignore_errors=True)
    return {"restored": True, "instance_id": manifest["instance_id"],
            "files": len(manifest["files"]),
            "previous_state": str(aside) if aside is not None else None}


def uninstall(root: Path | None = None, *, delete_data: bool = False) -> dict[str, Any]:
    """Remove the runtime; business data stays unless explicitly deleted."""
    root = root or native_state.default_root()
    if not root.exists():
        return {"removed": False, "data_deleted": False}
    if is_running(root / "state" / "native"):
        stop(root)
    if delete_data:
        shutil.rmtree(root)
        parent = root.parent
        try:
            parent.rmdir()  # only when the product directory is now empty
        except OSError:
            pass
        return {"removed": True, "data_deleted": True}
    for relative in ("state/logs", "state/native/supervisor.json", "state/native/supervisor.lock"):
        target = root / relative
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        elif target.exists():
            target.unlink()
    return {"removed": True, "data_deleted": False, "data_root": str(root)}


__all__ = ["backup", "generate_backup_key", "restore", "uninstall", "verify_backup"]
