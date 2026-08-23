"""Central Desk's directory-native, principal-scoped file primitives.

This is the storage-layer core only.  Authentication and Mutation Contract
envelopes are supplied by the OC App controller boundary; this class still requires the
resolved principal and emits content-free audit envelopes through a callback.
"""

from __future__ import annotations

import contextlib
import datetime as _dt
import fcntl
import hashlib
import json
import mimetypes
import os
import stat
import uuid
from pathlib import Path
from typing import Callable
from urllib.parse import quote, unquote, urlsplit

from .adapters.filesystem import (DirectoryBoundary, RESERVED_PREFIX, UnsafePath,
                                  normalize_relative_path)
from .model import StorageLocationError, validate_scope_value


DEFAULT_QUOTA_BYTES = 10 * 1024 * 1024 * 1024
DEFAULT_MAX_FILE_BYTES = 1024 * 1024 * 1024
DEFAULT_FREE_RESERVE_BYTES = 64 * 1024 * 1024
_TRASH_ID = __import__("re").compile(r"^[0-9a-f]{32}$")


class DeskError(RuntimeError):
    pass


class DeskNotFound(DeskError, FileNotFoundError):
    pass


class DeskConflict(DeskError):
    pass


class DeskQuotaExceeded(DeskError):
    pass


class DeskTypeError(DeskError):
    pass


class DeskAuditError(DeskError):
    """The file mutation committed, but its injected audit sink failed."""

    committed = True


def desk_ref(principal: str, path: str = "") -> str:
    owner = validate_scope_value("principal", principal)
    relative = normalize_relative_path(path, allow_root=True)
    encoded = "/".join(quote(part, safe="-._~") for part in relative.split("/")) if relative else ""
    return "desk://%s/%s" % (owner, encoded)


def parse_desk_ref(ref: str) -> tuple[str, str]:
    parsed = urlsplit(str(ref or ""))
    if parsed.scheme != "desk" or not parsed.netloc or parsed.query or parsed.fragment:
        raise StorageLocationError("invalid desk ref")
    principal = validate_scope_value("principal", parsed.netloc)
    raw_parts = parsed.path[1:].split("/") if parsed.path.startswith("/") else []
    decoded = []
    for raw in raw_parts:
        part = unquote(raw)
        if "/" in part or "\\" in part:
            raise StorageLocationError("encoded path separator is forbidden")
        decoded.append(part)
    relative = normalize_relative_path("/".join(decoded), allow_root=True)
    return principal, relative


class Desk:
    """One principal's authoritative Desk rooted at an already resolved Location."""

    def __init__(self, root: str | Path, principal: str, *,
                 quota_bytes: int = DEFAULT_QUOTA_BYTES,
                 max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
                 free_reserve_bytes: int = DEFAULT_FREE_RESERVE_BYTES,
                 audit: Callable[[dict], None] | None = None):
        self.principal = validate_scope_value("principal", principal)
        if not isinstance(quota_bytes, int) or quota_bytes <= 0:
            raise ValueError("quota_bytes must be a positive integer")
        if not isinstance(max_file_bytes, int) or max_file_bytes <= 0:
            raise ValueError("max_file_bytes must be a positive integer")
        if max_file_bytes > quota_bytes:
            raise ValueError("max_file_bytes must not exceed quota_bytes")
        if not isinstance(free_reserve_bytes, int) or free_reserve_bytes < 0:
            raise ValueError("free_reserve_bytes must be a non-negative integer")
        self.quota_bytes = quota_bytes
        self.max_file_bytes = max_file_bytes
        self.free_reserve_bytes = free_reserve_bytes
        self._audit_callback = audit
        self._fs = DirectoryBoundary(root, create=True)
        # A principal Desk is private even before Brain's authorization layer is
        # connected.  Keep owner execute for directories and no group/world bits.
        os.chmod(self._fs.root, 0o700)
        with self._fs.open_dir((RESERVED_PREFIX,), create=True):
            pass
        with self._fs.open_dir((RESERVED_PREFIX, "trash"), create=True):
            pass

    @property
    def root(self) -> Path:
        return self._fs.root

    @contextlib.contextmanager
    def _locked(self, *, shared=False):
        """Cross-process + thread lock; all canonical Desk writers use this file."""

        with self._fs.thread_lock:
            with self._fs.open_dir((RESERVED_PREFIX,), create=True) as meta_fd:
                flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
                lock_fd = os.open("write.lock", flags, mode=0o600, dir_fd=meta_fd)
                try:
                    fcntl.flock(lock_fd, fcntl.LOCK_SH if shared else fcntl.LOCK_EX)
                    yield
                finally:
                    fcntl.flock(lock_fd, fcntl.LOCK_UN)
                    os.close(lock_fd)

    def _emit(self, op, path, outcome, *, byte_count=0, **extra):
        if self._audit_callback is None:
            return
        envelope = {
            "principal": self.principal, "op": op, "ref": desk_ref(self.principal, path),
            "bytes": int(byte_count), "outcome": outcome,
        }
        envelope.update(extra)
        try:
            self._audit_callback(envelope)
        except Exception as exc:  # mutation is already durable; say so explicitly
            error = DeskAuditError("Desk mutation committed but audit sink failed")
            error.envelope = envelope
            raise error from exc

    @staticmethod
    def _hash_file(parent_fd, name):
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(name, flags, dir_fd=parent_fd)
        digest = hashlib.sha256()
        size = 0
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode):
                raise DeskTypeError("not a regular file")
            while True:
                block = os.read(fd, 1024 * 1024)
                if not block:
                    break
                size += len(block)
                digest.update(block)
        finally:
            os.close(fd)
        return "sha256:" + digest.hexdigest(), size

    def _hash_dir_fd(self, fd, digest):
        total = 0
        for name in sorted(os.listdir(fd)):
            if name.startswith(RESERVED_PREFIX):
                continue
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            self._fs.reject_symlink(info, name)
            kind = b"d" if stat.S_ISDIR(info.st_mode) else b"f" if stat.S_ISREG(info.st_mode) else b"x"
            digest.update(kind + b"\0" + name.encode("utf-8") + b"\0")
            if stat.S_ISDIR(info.st_mode):
                child = os.open(name, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) |
                                getattr(os, "O_NOFOLLOW", 0), dir_fd=fd)
                try:
                    total += self._hash_dir_fd(child, digest)
                finally:
                    os.close(child)
            elif stat.S_ISREG(info.st_mode):
                etag, size = self._hash_file(fd, name)
                digest.update(etag.encode("ascii"))
                total += size
            else:
                raise DeskTypeError("unsupported filesystem entry: %s" % name)
        return total

    def _entry_locked(self, relative: str) -> dict:
        if relative == "":
            with self._fs.open_dir() as fd:
                info = os.fstat(fd)
                digest = hashlib.sha256()
                size = self._hash_dir_fd(fd, digest)
            return self._info(relative, "directory", size, info.st_mtime_ns,
                              "sha256:" + digest.hexdigest())
        try:
            with self._fs.open_parent(relative) as (parent_fd, name):
                info = self._fs.lstat(parent_fd, name)
                self._fs.reject_symlink(info, relative)
                if stat.S_ISREG(info.st_mode):
                    etag, size = self._hash_file(parent_fd, name)
                    kind = "file"
                elif stat.S_ISDIR(info.st_mode):
                    child = os.open(name, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) |
                                    getattr(os, "O_NOFOLLOW", 0), dir_fd=parent_fd)
                    try:
                        digest = hashlib.sha256()
                        size = self._hash_dir_fd(child, digest)
                        etag = "sha256:" + digest.hexdigest()
                    finally:
                        os.close(child)
                    kind = "directory"
                else:
                    raise DeskTypeError("unsupported filesystem entry: %s" % relative)
                return self._info(relative, kind, size, info.st_mtime_ns, etag)
        except FileNotFoundError as exc:
            raise DeskNotFound(relative) from exc

    def _info(self, relative, kind, size, mtime_ns, etag):
        return {
            "ref": desk_ref(self.principal, relative), "path": relative,
            "name": relative.rsplit("/", 1)[-1] if relative else "",
            "kind": kind, "size": int(size), "mtime_ns": int(mtime_ns),
            "etag": etag,
            "mime_type": (mimetypes.guess_type(relative)[0] or "application/octet-stream")
            if kind == "file" else None,
        }

    def stat(self, path: str = "") -> dict:
        relative = normalize_relative_path(path, allow_root=True)
        with self._locked(shared=True):
            return self._entry_locked(relative)

    def list(self, path: str = "") -> list[dict]:
        relative = normalize_relative_path(path, allow_root=True)
        parts = relative.split("/") if relative else ()
        with self._locked(shared=True):
            try:
                with self._fs.open_dir(parts) as fd:
                    names = [name for name in sorted(os.listdir(fd))
                             if not name.startswith(RESERVED_PREFIX)]
            except (FileNotFoundError, NotADirectoryError) as exc:
                raise DeskNotFound(relative) from exc
            return [self._entry_locked((relative + "/" if relative else "") + name)
                    for name in names]

    def _metadata_entry_locked(self, relative: str, parent_fd: int, name: str) -> dict:
        """Return shallow metadata without opening file bodies or hashing descendants."""
        info = self._fs.lstat(parent_fd, name)
        self._fs.reject_symlink(info, relative)
        if stat.S_ISREG(info.st_mode):
            kind, size = "file", int(info.st_size)
        elif stat.S_ISDIR(info.st_mode):
            kind, size = "directory", 0
        else:
            raise DeskTypeError("unsupported filesystem entry: %s" % relative)
        return self._info(relative, kind, size, info.st_mtime_ns, None)

    def list_metadata(self, path: str = "", *, limit: int = 200) -> dict:
        """List bounded, shallow metadata in O(directory entry count).

        The limit is applied before per-entry stat calls. No file body is opened,
        and directories are never recursively hashed, making this safe for a
        request-path snapshot projection.
        """
        relative = normalize_relative_path(path, allow_root=True)
        if type(limit) is not int or limit < 1:
            raise ValueError("limit must be a positive integer")
        parts = relative.split("/") if relative else ()
        with self._locked(shared=True):
            try:
                with self._fs.open_dir(parts) as fd:
                    names = sorted(name for name in os.listdir(fd)
                                   if not name.startswith(RESERVED_PREFIX))
                    selected = names[:limit]
                    entries = [self._metadata_entry_locked(
                        (relative + "/" if relative else "") + name, fd, name)
                               for name in selected]
            except (FileNotFoundError, NotADirectoryError) as exc:
                raise DeskNotFound(relative) from exc
        return {"ref": desk_ref(self.principal, relative), "entries": entries,
                "count": len(entries), "truncated": len(names) > limit}

    def read(self, path: str, *, byte_budget: int = 1024 * 1024) -> dict:
        relative = normalize_relative_path(path)
        if not isinstance(byte_budget, int) or byte_budget < 0:
            raise ValueError("byte_budget must be a non-negative integer")
        with self._locked(shared=True):
            try:
                with self._fs.open_parent(relative) as (parent_fd, name):
                    target = self._fs.lstat(parent_fd, name)
                    self._fs.reject_symlink(target, relative)
                    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
                    fd = os.open(name, flags, dir_fd=parent_fd)
                    try:
                        info = os.fstat(fd)
                        if not stat.S_ISREG(info.st_mode):
                            raise DeskTypeError("not a regular file: %s" % relative)
                        digest = hashlib.sha256()
                        kept = bytearray()
                        size = 0
                        while True:
                            block = os.read(fd, 1024 * 1024)
                            if not block:
                                break
                            digest.update(block)
                            size += len(block)
                            if len(kept) < byte_budget:
                                kept.extend(block[:byte_budget - len(kept)])
                    finally:
                        os.close(fd)
            except FileNotFoundError as exc:
                raise DeskNotFound(relative) from exc
        return {
            "ref": desk_ref(self.principal, relative), "path": relative,
            "data": bytes(kept), "size": size, "truncated": size > byte_budget,
            "etag": "sha256:" + digest.hexdigest(),
            "mtime_ns": int(info.st_mtime_ns),
            "mime_type": mimetypes.guess_type(relative)[0] or "application/octet-stream",
        }

    def _usage_locked(self):
        with self._fs.open_dir() as fd:
            digest = hashlib.sha256()
            visible = self._hash_dir_fd(fd, digest)
        # Trash is hidden from the user's directory view but still consumes the
        # principal's quota.  Excluding it would let repeated trash operations
        # fill the disk while quota claimed plenty of room remained.
        retained = 0
        with self._fs.open_dir((RESERVED_PREFIX, "trash")) as trash_fd:
            for trash_id in sorted(os.listdir(trash_fd)):
                try:
                    item_fd = os.open(trash_id, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) |
                                      getattr(os, "O_NOFOLLOW", 0), dir_fd=trash_fd)
                except (FileNotFoundError, NotADirectoryError):
                    continue
                try:
                    try:
                        info = os.stat("payload", dir_fd=item_fd, follow_symlinks=False)
                    except FileNotFoundError:  # prepared but not committed trash entry
                        continue
                    self._fs.reject_symlink(info, "trash payload")
                    if stat.S_ISREG(info.st_mode):
                        _, size = self._hash_file(item_fd, "payload")
                        retained += size
                    elif stat.S_ISDIR(info.st_mode):
                        payload_fd = os.open("payload", os.O_RDONLY |
                                             getattr(os, "O_DIRECTORY", 0) |
                                             getattr(os, "O_NOFOLLOW", 0), dir_fd=item_fd)
                        try:
                            retained += self._hash_dir_fd(payload_fd, hashlib.sha256())
                        finally:
                            os.close(payload_fd)
                finally:
                    os.close(item_fd)
        return visible + retained

    def _guard_capacity(self, incoming_size, replaced_size=0):
        usage = self._usage_locked()
        projected = usage - replaced_size + incoming_size
        if projected > self.quota_bytes:
            raise DeskQuotaExceeded("Desk quota exceeded: %d > %d" % (projected, self.quota_bytes))
        disk = os.statvfs(self.root)
        free = disk.f_bavail * disk.f_frsize
        # Atomic replace temporarily needs both old and new files on disk.
        if free < incoming_size + self.free_reserve_bytes:
            raise DeskQuotaExceeded("filesystem free-space guard rejected write")

    def write(self, path: str, data, *, expected_etag: str | None = None) -> dict:
        relative = normalize_relative_path(path)
        if not isinstance(data, (bytes, bytearray, memoryview)):
            raise TypeError("Desk.write data must be bytes-like")
        payload = bytes(data)
        if len(payload) > self.max_file_bytes:
            raise DeskQuotaExceeded("file exceeds max_file_bytes")
        with self._locked():
            try:
                with self._fs.open_parent(relative) as (parent_fd, name):
                    old_size = 0
                    old_mode = 0o600
                    try:
                        current = self._fs.lstat(parent_fd, name)
                    except FileNotFoundError:
                        current = None
                    if current is not None:
                        self._fs.reject_symlink(current, relative)
                        if not stat.S_ISREG(current.st_mode):
                            raise DeskTypeError("write target is not a regular file")
                        actual, old_size = self._hash_file(parent_fd, name)
                        if expected_etag is None:
                            raise DeskConflict("expected_etag is required to overwrite an existing file")
                        if actual != expected_etag:
                            raise DeskConflict("etag mismatch")
                        old_mode = stat.S_IMODE(current.st_mode) & 0o700
                    elif expected_etag is not None:
                        raise DeskConflict("target does not exist")

                    self._guard_capacity(len(payload), old_size)
                    temp_name = "%s-tmp-%s" % (RESERVED_PREFIX, uuid.uuid4().hex)
                    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
                    temp_fd = os.open(temp_name, flags, mode=old_mode, dir_fd=parent_fd)
                    try:
                        view = memoryview(payload)
                        while view:
                            written = os.write(temp_fd, view)
                            if written <= 0:
                                raise OSError("short Desk write made no progress")
                            view = view[written:]
                        os.fsync(temp_fd)
                        os.fchmod(temp_fd, old_mode)
                    except Exception:
                        os.close(temp_fd)
                        os.unlink(temp_name, dir_fd=parent_fd)
                        raise
                    else:
                        os.close(temp_fd)
                    try:
                        os.replace(temp_name, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
                        self._fs.fsync_dir(parent_fd)
                    except Exception:
                        with contextlib.suppress(FileNotFoundError):
                            os.unlink(temp_name, dir_fd=parent_fd)
                        raise
            except FileNotFoundError as exc:
                raise DeskNotFound("parent directory for %s" % relative) from exc
            result = self._entry_locked(relative)
        self._emit("write", relative, "ok", byte_count=len(payload), etag=result["etag"])
        return result

    def mkdir(self, path: str) -> dict:
        relative = normalize_relative_path(path)
        with self._locked():
            try:
                with self._fs.open_dir(tuple(relative.split("/")), create=True):
                    pass
            except (NotADirectoryError, OSError) as exc:
                raise DeskConflict("cannot create directory: %s" % relative) from exc
            result = self._entry_locked(relative)
        self._emit("mkdir", relative, "ok")
        return result

    def move(self, source: str, target: str, *, expected_etag: str) -> dict:
        src = normalize_relative_path(source)
        dst = normalize_relative_path(target)
        if dst.startswith(src + "/"):
            raise DeskConflict("cannot move a directory inside itself")
        with self._locked():
            actual = self._entry_locked(src)
            if actual["etag"] != expected_etag:
                raise DeskConflict("etag mismatch")
            try:
                with self._fs.open_parent(src) as (src_fd, src_name):
                    with self._fs.open_parent(dst) as (dst_fd, dst_name):
                        try:
                            self._fs.lstat(dst_fd, dst_name)
                        except FileNotFoundError:
                            pass
                        else:
                            raise DeskConflict("target already exists")
                        os.rename(src_name, dst_name, src_dir_fd=src_fd, dst_dir_fd=dst_fd)
                        self._fs.fsync_dir(src_fd)
                        if dst_fd != src_fd:
                            self._fs.fsync_dir(dst_fd)
            except FileNotFoundError as exc:
                raise DeskNotFound(str(exc)) from exc
            result = self._entry_locked(dst)
        self._emit("move", src, "ok", target_ref=desk_ref(self.principal, dst))
        return result

    def _write_meta(self, trash_id: str, document: dict):
        encoded = json.dumps(document, ensure_ascii=False, sort_keys=True).encode("utf-8")
        with self._fs.open_dir((RESERVED_PREFIX, "trash", trash_id), create=True) as fd:
            out = os.open("meta.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                          getattr(os, "O_NOFOLLOW", 0), mode=0o600, dir_fd=fd)
            try:
                view = memoryview(encoded)
                while view:
                    written = os.write(out, view)
                    if written <= 0:
                        raise OSError("short trash metadata write made no progress")
                    view = view[written:]
                os.fsync(out)
            finally:
                os.close(out)
            self._fs.fsync_dir(fd)

    def trash(self, path: str, *, expected_etag: str) -> dict:
        relative = normalize_relative_path(path)
        with self._locked():
            actual = self._entry_locked(relative)
            if actual["etag"] != expected_etag:
                raise DeskConflict("etag mismatch")
            trash_id = uuid.uuid4().hex
            meta = {
                "version": 1, "trash_id": trash_id, "principal": self.principal,
                "original_path": relative, "deleted_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
                "etag": actual["etag"], "kind": actual["kind"],
            }
            self._write_meta(trash_id, meta)
            try:
                with self._fs.open_parent(relative) as (src_fd, src_name):
                    with self._fs.open_dir((RESERVED_PREFIX, "trash", trash_id)) as trash_fd:
                        os.rename(src_name, "payload", src_dir_fd=src_fd, dst_dir_fd=trash_fd)
                        self._fs.fsync_dir(src_fd)
                        self._fs.fsync_dir(trash_fd)
            except Exception:
                with self._fs.open_dir((RESERVED_PREFIX, "trash", trash_id)) as trash_fd:
                    with contextlib.suppress(FileNotFoundError):
                        os.unlink("meta.json", dir_fd=trash_fd)
                with self._fs.open_dir((RESERVED_PREFIX, "trash")) as parent_fd:
                    with contextlib.suppress(OSError):
                        os.rmdir(trash_id, dir_fd=parent_fd)
                raise
        self._emit("trash", relative, "ok", trash_id=trash_id)
        return {"trash_id": trash_id, "ref": desk_ref(self.principal, relative),
                "etag": actual["etag"], "deleted_at": meta["deleted_at"]}

    def _read_meta(self, trash_id: str) -> dict:
        if not _TRASH_ID.fullmatch(str(trash_id or "")):
            raise DeskNotFound("invalid trash id")
        try:
            with self._fs.open_dir((RESERVED_PREFIX, "trash", trash_id)) as fd:
                meta_fd = os.open("meta.json", os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0), dir_fd=fd)
                try:
                    chunks = []
                    while True:
                        block = os.read(meta_fd, 65536)
                        if not block:
                            break
                        chunks.append(block)
                finally:
                    os.close(meta_fd)
        except FileNotFoundError as exc:
            raise DeskNotFound(trash_id) from exc
        try:
            document = json.loads(b"".join(chunks).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise DeskError("corrupt trash metadata") from exc
        if document.get("principal") != self.principal:
            raise DeskNotFound(trash_id)
        return document

    def restore(self, trash_id: str) -> dict:
        with self._locked():
            meta = self._read_meta(trash_id)
            relative = normalize_relative_path(meta.get("original_path", ""))
            with self._fs.open_parent(relative, create=True) as (dst_fd, dst_name):
                try:
                    self._fs.lstat(dst_fd, dst_name)
                except FileNotFoundError:
                    pass
                else:
                    raise DeskConflict("restore target already exists")
                with self._fs.open_dir((RESERVED_PREFIX, "trash", trash_id)) as trash_fd:
                    try:
                        payload_info = self._fs.lstat(trash_fd, "payload")
                    except FileNotFoundError as exc:
                        raise DeskError("trash payload is missing") from exc
                    self._fs.reject_symlink(payload_info, "trash payload")
                    os.rename("payload", dst_name, src_dir_fd=trash_fd, dst_dir_fd=dst_fd)
                    os.unlink("meta.json", dir_fd=trash_fd)
                    self._fs.fsync_dir(trash_fd)
                self._fs.fsync_dir(dst_fd)
            with self._fs.open_dir((RESERVED_PREFIX, "trash")) as parent_fd:
                os.rmdir(trash_id, dir_fd=parent_fd)
                self._fs.fsync_dir(parent_fd)
            result = self._entry_locked(relative)
        self._emit("restore", relative, "ok", trash_id=trash_id)
        return result
