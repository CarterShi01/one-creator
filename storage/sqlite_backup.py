"""SQLite backup API artifacts; manifest-last publication and no-clobber restore.

POSIX local filesystems only. Callers must control the namespace against hostile
same-UID mutation. Live sources use mode=ro (not immutable: WAL must be read).
Sealed recovery artifacts use immutable read-only connections and no sidecars.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import stat
import tempfile
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path


class SQLiteBackupError(RuntimeError):
    """A backup, verification, or restore precondition failed."""


@contextmanager
def _parent(path, *, create=False):
    """Pin every directory component without following symlinks, including root."""
    path = Path(path)
    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW"):
        raise SQLiteBackupError("safe backup requires POSIX O_NOFOLLOW")
    if ".." in path.parts:
        raise SQLiteBackupError("parent traversal is forbidden")
    path = path.absolute()
    if path == Path("/"):
        raise SQLiteBackupError("filesystem root is not an artifact")
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in path.parent.parts[1:]:
            if create:
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                            dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd, path.name, Path("/proc/self/fd") / str(fd)
    finally:
        os.close(fd)


def _regular(path):
    info = Path(path).lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise SQLiteBackupError("expected a regular, non-aliased database/material")
    return info


def _absent(parent_fd, name):
    try:
        os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise SQLiteBackupError("destination already exists")


def _hash(path):
    digest = hashlib.sha256()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise SQLiteBackupError("hash input is not a regular file")
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _sidecars(path, *, sealed):
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = Path(str(path) + suffix)
        if os.path.lexists(sidecar):
            _regular(sidecar)
            if sealed:
                raise SQLiteBackupError("sealed artifact must not have SQLite sidecars")


def _readonly(path, *, sealed=False):
    _regular(path)
    _sidecars(path, sealed=sealed)
    uri = Path(path).absolute().as_uri() + "?mode=ro" + ("&immutable=1" if sealed else "")
    return sqlite3.connect(uri, uri=True, timeout=10)


def _metadata(path):
    try:
        with closing(_readonly(path, sealed=True)) as connection:
            if [row[0] for row in connection.execute("PRAGMA integrity_check")] != ["ok"]:
                raise SQLiteBackupError("SQLite integrity check failed")
            if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise SQLiteBackupError("SQLite foreign key check failed")
            schema = connection.execute(
                "SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name"
            ).fetchall()
            return {
                "sqlite_user_version": connection.execute("PRAGMA user_version").fetchone()[0],
                "sqlite_schema_version": connection.execute("PRAGMA schema_version").fetchone()[0],
                "sqlite_schema_sha256": hashlib.sha256(json.dumps(
                    schema, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest(),
            }
    except sqlite3.DatabaseError as error:
        raise SQLiteBackupError("database cannot be verified") from error


def _access_scope_metadata(path):
    """Bind a physical backup to its logical tenant/scope authority state."""
    try:
        with closing(_readonly(path, sealed=True)) as connection:
            tables = {
                row[0] for row in connection.execute(
                    "SELECT name FROM sqlite_schema WHERE type='table'"
                )
            }
            required = {
                "oc_authorization_authority", "oc_tenant", "oc_resource_scope",
                "oc_scope_membership", "oc_capability_assignment", "oc_access_revision",
            }
            if not required.issubset(tables):
                return {"schema": "tenant-access-v2/1", "authority_state": "legacy-unscoped",
                        "source_digest": None, "tenants": [], "scope_counts": {}}
            authority = connection.execute(
                "SELECT state,source_digest FROM oc_authorization_authority WHERE id=1"
            ).fetchone()
            tenants = [{
                "tenant_id": row[0], "status": row[1], "revision": row[2],
                "access_revision": row[3],
            } for row in connection.execute(
                "SELECT t.tenant_id,t.status,t.revision,r.revision "
                "FROM oc_tenant t LEFT JOIN oc_access_revision r USING(tenant_id) "
                "ORDER BY t.tenant_id"
            ).fetchall()]
            return {
                "schema": "tenant-access-v2/1",
                "authority_state": "not-started" if authority is None else authority[0],
                "source_digest": None if authority is None else authority[1],
                "tenants": tenants,
                "scope_counts": {
                    row[0]: row[1] for row in connection.execute(
                        "SELECT scope_kind,count(*) FROM oc_resource_scope "
                        "GROUP BY scope_kind ORDER BY scope_kind"
                    ).fetchall()
                },
                "membership_count": connection.execute(
                    "SELECT count(*) FROM oc_scope_membership"
                ).fetchone()[0],
                "assignment_count": connection.execute(
                    "SELECT count(*) FROM oc_capability_assignment"
                ).fetchone()[0],
            }
    except sqlite3.DatabaseError as error:
        raise SQLiteBackupError("authorization scope metadata cannot be read") from error


def _integrity(path):
    metadata = _metadata(path)
    return "ok", metadata["sqlite_user_version"]


def _write_json(path, document):
    """Atomic, exclusive JSON publication; usable as a completion marker."""
    path = Path(path)
    fd, temporary = tempfile.mkstemp(prefix=".manifest-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(document, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path, follow_symlinks=False)
    finally:
        os.unlink(temporary)


def _remove_owned(path, identity):
    try:
        info = path.lstat()
        if (info.st_dev, info.st_ino) == identity:
            path.unlink()
    except FileNotFoundError:
        pass


def _json_pairs(pairs):
    document = {}
    for key, value in pairs:
        if key in document:
            raise SQLiteBackupError("duplicate backup manifest key")
        document[key] = value
    return document


def create_backup(source, destination):
    """Export using backup(), then publish the manifest last, without overwrite.

    A crash between the two links leaves an unsealed DB, never a success receipt.
    """
    with _parent(source) as (_, source_name, source_parent), _parent(
            destination, create=True) as (parent_fd, name, parent):
        source_path = source_parent / source_name
        _regular(source_path)
        _absent(parent_fd, name)
        _absent(parent_fd, name + ".json")
        fd, temporary = tempfile.mkstemp(prefix=".sqlite-backup-", suffix=".db", dir=parent)
        os.close(fd)
        temporary = Path(temporary)
        destination_path = parent / name
        published = None
        try:
            with closing(_readonly(source_path)) as live, closing(
                    sqlite3.connect(temporary)) as copy:
                live.backup(copy)
            document = {
                "schema": 2,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "bytes": temporary.stat().st_size,
                "sha256": _hash(temporary),
                "sqlite_engine_version": sqlite3.sqlite_version,
                **_metadata(temporary),
                "access_scope": _access_scope_metadata(temporary),
            }
            with temporary.open("rb") as stream:
                os.fsync(stream.fileno())
            os.link(temporary, destination_path, follow_symlinks=False)
            info = temporary.stat()
            published = (info.st_dev, info.st_ino)
            temporary.unlink()
            _write_json(parent / (name + ".json"), document)
            os.fsync(parent_fd)
            return {"database": str(destination), "manifest": str(destination) + ".json",
                    **document}
        except BaseException:
            if published:
                _remove_owned(destination_path, published)
            raise
        finally:
            temporary.unlink(missing_ok=True)


def verify_backup(database, manifest=None):
    """Read-only checksum, size, integrity, FK and schema checks (no WAL/SHM)."""
    manifest = manifest if manifest is not None else str(database) + ".json"
    with _parent(database) as (_, name, parent), _parent(manifest) as (_, mname, mparent):
        database = parent / name
        manifest = mparent / mname
        _regular(database)
        _regular(manifest)
        try:
            if manifest.stat().st_size > 65536:
                raise SQLiteBackupError("backup manifest too large")
            document = json.loads(manifest.read_text(encoding="utf-8"), object_pairs_hook=_json_pairs)
        except (OSError, UnicodeError, json.JSONDecodeError) as error:
            raise SQLiteBackupError("backup manifest is invalid") from error
        if (not isinstance(document, dict) or type(document.get("schema")) is not int
                or document["schema"] not in {1, 2}):
            raise SQLiteBackupError("unsupported backup manifest schema")
        if (type(document.get("bytes")) is not int or document["bytes"] < 0
                or not isinstance(document.get("sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", document["sha256"])
                or type(document.get("sqlite_user_version")) is not int):
            raise SQLiteBackupError("invalid backup metadata")
        if database.stat().st_size != document["bytes"] or _hash(database) != document["sha256"]:
            raise SQLiteBackupError("backup size/checksum does not match manifest")
        metadata = _metadata(database)
        for key, value in metadata.items():
            # Schema 1 legacy artifacts only included user_version.
            if (key in document or key == "sqlite_user_version") and document.get(key) != value:
                raise SQLiteBackupError("backup SQLite metadata does not match manifest")
        if document["schema"] == 2:
            access_scope = document.get("access_scope")
            if not isinstance(access_scope, dict) or access_scope != _access_scope_metadata(database):
                raise SQLiteBackupError("backup authorization scope metadata does not match database")
        else:
            access_scope = None
        return {"ok": True, "bytes": document["bytes"], "sha256": document["sha256"],
                **metadata, **({"access_scope": access_scope} if access_scope is not None else {})}


def restore_backup(database, target, manifest=None):
    """Restore into a private temporary DB, then link without replacing a racer."""
    verify_backup(database, manifest)
    with _parent(database) as (_, source_name, source_parent), _parent(
            target, create=True) as (parent_fd, name, parent):
        _absent(parent_fd, name)
        for suffix in ("-wal", "-shm", "-journal"):
            _absent(parent_fd, name + suffix)
        fd, temporary = tempfile.mkstemp(prefix=".sqlite-restore-", suffix=".db", dir=parent)
        os.close(fd)
        temporary = Path(temporary)
        published = None
        try:
            with closing(_readonly(source_parent / source_name, sealed=True)) as source, closing(
                    sqlite3.connect(temporary)) as destination:
                source.backup(destination)
            metadata = _metadata(temporary)
            with temporary.open("rb") as stream:
                os.fsync(stream.fileno())
            _sidecars(parent / name, sealed=True)
            os.link(temporary, parent / name, follow_symlinks=False)
            info = temporary.stat()
            published = (info.st_dev, info.st_ino)
            _sidecars(parent / name, sealed=True)
            os.fsync(parent_fd)
            return {"ok": True, "target": str(target), **metadata}
        except BaseException:
            if published:
                _remove_owned(parent / name, published)
            raise
        finally:
            temporary.unlink(missing_ok=True)
