"""Create and verify consistent SQLite recovery artifacts.

Recovery artifacts are write-only outputs for normal runtime code. Restore only
writes an absent target so a drill cannot overwrite a live authority.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path


class SQLiteBackupError(RuntimeError):
    """A backup, verification, or restore precondition failed."""


def _hash(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _integrity(path):
    uri = "file:%s?mode=ro" % Path(path).resolve().as_posix()
    try:
        with sqlite3.connect(uri, uri=True) as connection:
            return str(connection.execute("PRAGMA integrity_check").fetchone()[0]), int(
                connection.execute("PRAGMA user_version").fetchone()[0])
    except sqlite3.DatabaseError as error:
        raise SQLiteBackupError("database cannot be verified: %s" % error) from error


def create_backup(source, destination):
    """Back up one live database and write a checksum manifest beside it."""
    source = Path(source).expanduser().resolve()
    destination = Path(destination).expanduser().resolve()
    manifest = destination.with_suffix(destination.suffix + ".json")
    if not source.is_file() or source.is_symlink():
        raise SQLiteBackupError("source database is missing or unsafe")
    if destination.exists() or manifest.exists():
        raise SQLiteBackupError("backup destination already exists")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".sqlite-backup-", suffix=".db",
                                     dir=destination.parent)
    os.close(fd)
    temporary = Path(temporary)
    try:
        with sqlite3.connect(source) as live, sqlite3.connect(temporary) as copy:
            live.backup(copy)
        integrity, version = _integrity(temporary)
        if integrity != "ok":
            raise SQLiteBackupError("backup integrity failed: %s" % integrity)
        with temporary.open("rb") as stream:
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
        document = {
            "schema": 1,
            "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "bytes": destination.stat().st_size,
            "sha256": _hash(destination),
            "sqlite_user_version": version,
        }
        payload = json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        manifest.write_text(payload, encoding="utf-8")
        return {"database": str(destination), "manifest": str(manifest), **document}
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def verify_backup(database, manifest=None):
    """Verify checksum, size, SQLite integrity, and schema version."""
    database = Path(database).expanduser().resolve()
    manifest = (Path(manifest).expanduser().resolve() if manifest
                else database.with_suffix(database.suffix + ".json"))
    try:
        document = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise SQLiteBackupError("backup manifest is invalid: %s" % error) from error
    if document.get("schema") != 1:
        raise SQLiteBackupError("unsupported backup manifest schema")
    if not database.is_file() or database.is_symlink():
        raise SQLiteBackupError("backup database is missing or unsafe")
    if database.stat().st_size != document.get("bytes"):
        raise SQLiteBackupError("backup size does not match manifest")
    if _hash(database) != document.get("sha256"):
        raise SQLiteBackupError("backup checksum does not match manifest")
    integrity, version = _integrity(database)
    if integrity != "ok" or version != document.get("sqlite_user_version"):
        raise SQLiteBackupError("backup SQLite metadata does not match manifest")
    return {"ok": True, "bytes": document["bytes"], "sha256": document["sha256"],
            "sqlite_user_version": version}


def restore_backup(database, target, manifest=None):
    """Restore a verified backup into an absent database path."""
    database = Path(database).expanduser().resolve()
    target = Path(target).expanduser().resolve()
    verify_backup(database, manifest)
    if target.exists():
        raise SQLiteBackupError("restore target must not exist")
    target.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(database) as source, sqlite3.connect(target) as destination:
        source.backup(destination)
    integrity, version = _integrity(target)
    if integrity != "ok":
        target.unlink(missing_ok=True)
        raise SQLiteBackupError("restored database integrity failed")
    return {"ok": True, "target": str(target), "sqlite_user_version": version}
