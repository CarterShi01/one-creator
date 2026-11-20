"""POSIX file capabilities. No domain routing, headings, quotas or classification.

Cooperating writers lock a stable *root* .oc-storage/write.lock (Desk v1).
Subtree capabilities must explicitly share their owner's lock_root. Native
editors do not honor advisory locks; CAS detects changes, not a native-writer
transaction. Lock files are never removed, including during recovery.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
from pathlib import Path
import stat
import threading
import uuid

from .adapters.filesystem import (DirectoryBoundary, UnsafePath, is_reserved_name,
                                  normalize_relative_path, require_safe_filesystem)


class FileConflict(RuntimeError):
    pass


class FileTooLarge(ValueError):
    pass


class FileDurabilityError(OSError):
    """Namespace mutation happened; directory fsync failed. Do not blind-retry."""
    committed = True


class FileLockOrderError(RuntimeError):
    pass


class FileLockUnavailable(RuntimeError):
    """Writer lifecycle must provision the stable lock before live reads."""


def _noreplace_rename(libc, platform):
    """The system call that renames without replacing, and its flag, or (None, 0)."""
    if platform == 'darwin':
        # renameatx_np(fromfd, from, tofd, to, RENAME_EXCL); macOS has no renameat2.
        return getattr(libc, 'renameatx_np', None), 0x4
    # renameat2(olddirfd, oldpath, newdirfd, newpath, RENAME_NOREPLACE)
    return getattr(libc, 'renameat2', None), 0x1


def rename_noreplace_at(source_fd, source, target_fd, target):
    """Atomic no-clobber rename for files AND directories (Linux, macOS); no fallback."""
    import ctypes
    import sys
    require_safe_filesystem()
    if any(not name or name in ('.', '..') or '/' in name or '\\' in name
           for name in (source, target)):
        raise UnsafePath('rename requires single path segments')
    libc = ctypes.CDLL(None, use_errno=True)
    rename, flag = _noreplace_rename(libc, sys.platform)
    if rename is None:
        raise NotImplementedError('atomic no-replace rename unavailable')
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(source_fd, os.fsencode(source), target_fd, os.fsencode(target), flag):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


_guard = threading.Lock()
_locks = {}
_local = threading.local()
_active_fds = set()


def _after_fork():
    global _guard, _locks, _local, _active_fds
    # A child must not inherit the parent's open-file-description flock.
    for fd in _active_fds:
        with contextlib.suppress(OSError):
            os.close(fd)
    _guard, _locks, _local, _active_fds = threading.Lock(), {}, threading.local(), set()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_after_fork)


@contextlib.contextmanager
def lock_at(parent_fd: int, name: str, *, shared=False):
    """Internal fd-relative lock; reentrant across instances on one thread.

    Distinct resources acquire ascending (parent device, inode, lock name).
    Reverse order and shared->exclusive upgrades fail immediately, not deadlock.
    Locks are synchronous/thread-owned; do not hold across an async await.
    """
    require_safe_filesystem()
    import fcntl
    if not name or name in (".", "..") or "/" in name or "\\" in name:
        raise UnsafePath("invalid lock name")
    info = os.fstat(parent_fd)
    key = (info.st_dev, info.st_ino, name)
    held = getattr(_local, "held", None)
    if held is None:
        held = _local.held = {}
    if key in held:
        if held[key] and not shared:
            raise FileLockOrderError("shared file lock cannot be upgraded")
        yield
        return
    if held and key < max(held):
        raise FileLockOrderError("acquire distinct file locks in ascending resource order")
    with _guard:
        # Refcount avoids an unbounded registry in short-lived capability users.
        entry = _locks.setdefault(key, [threading.RLock(), 0])
        entry[1] += 1
    try:
        with entry[0]:
            try:
                fd = os.open(name, (os.O_RDONLY if shared else os.O_RDWR | os.O_CREAT)
                             | os.O_NOFOLLOW | os.O_NONBLOCK, mode=0o600, dir_fd=parent_fd)
            except FileNotFoundError as exc:
                if shared:
                    raise FileLockUnavailable('stable read lock missing; initialize with writer lifecycle') from exc
                raise
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise UnsafePath("lock must be a single-link regular file")
                with _guard:
                    _active_fds.add(fd)
                fcntl.flock(fd, fcntl.LOCK_SH if shared else fcntl.LOCK_EX)
                current = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
                if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
                    raise UnsafePath("lock identity changed while waiting")
                held[key] = shared
                try:
                    yield
                finally:
                    del held[key]
            finally:
                with _guard:
                    _active_fds.discard(fd)
                os.close(fd)
    finally:
        with _guard:
            entry[1] -= 1
            if not entry[1]:
                del _locks[key]


def _fingerprint(info):
    return None if info is None else (info.st_dev, info.st_ino, info.st_size,
                                      info.st_mtime_ns, info.st_ctime_ns, info.st_mode)


def _target(parent_fd, name):
    try:
        info = DirectoryBoundary.lstat(parent_fd, name)
    except FileNotFoundError:
        return None
    DirectoryBoundary.reject_symlink(info, name)
    if not stat.S_ISREG(info.st_mode):
        raise UnsafePath("target must be a regular file")
    return info


@contextlib.contextmanager
def open_file_at(parent_fd, name):
    info = _target(parent_fd, name)
    if info is None:
        raise FileNotFoundError(name)
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent_fd)
    try:
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode):
            raise UnsafePath("opened target is not a regular file")
        if _fingerprint(opened) != _fingerprint(info):
            raise FileConflict("file changed while opening")
        with os.fdopen(fd, "rb", closefd=False) as handle:
            yield handle
    finally:
        os.close(fd)


def hash_file_at(parent_fd, name):
    with open_file_at(parent_fd, name) as handle:
        before = os.fstat(handle.fileno())
        digest, size = hashlib.sha256(), 0
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
        if _fingerprint(os.fstat(handle.fileno())) != _fingerprint(before):
            raise FileConflict("file changed during hashing")
        return "sha256:" + digest.hexdigest(), size


def _chunks(data):
    if isinstance(data, (bytes, bytearray, memoryview)):
        view = memoryview(data)
        for start in range(0, len(view), 1024 * 1024):
            yield view[start:start + 1024 * 1024]
    elif hasattr(data, "read"):
        yield from iter(lambda: data.read(1024 * 1024), b"")
    else:
        yield from data


def atomic_replace_at(parent_fd, name, data, *, mode=None, max_bytes=None,
                      create_only=False):
    """The sole temp/write/fchmod/fsync/replace/dir-fsync implementation.

    Caller holds its policy lock and checks CAS/quota first. Short writes are
    retried; pre-publication errors preserve the old file and clean the temp.
    SIGKILL can leave a reserved temp: never auto-publish or auto-delete it.
    create_only uses link(2) for atomic no-clobber publication (same filesystem).
    """
    if not name or name in (".", "..") or "/" in name or "\\" in name:
        raise UnsafePath("atomic target must be one segment")
    before = _target(parent_fd, name)
    if create_only and before is not None:
        raise FileExistsError(name)
    selected_mode = mode if mode is not None else (stat.S_IMODE(before.st_mode) & 0o777
                                                  if before else 0o600)
    temporary = ".oc-storage-tmp-" + uuid.uuid4().hex
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                 mode=0o600, dir_fd=parent_fd)
    published = False
    try:
        size, digest = 0, hashlib.sha256()
        for chunk in _chunks(data):
            if not isinstance(chunk, (bytes, bytearray, memoryview)):
                raise TypeError("file stream must yield bytes")
            size += len(chunk)
            if max_bytes is not None and size > max_bytes:
                raise FileTooLarge("file exceeds max_bytes")
            digest.update(chunk)
            view = memoryview(chunk)
            while view:
                written = os.write(fd, view)
                if written <= 0:
                    raise OSError("short file write made no progress")
                view = view[written:]
        os.fchmod(fd, selected_mode)
        os.fsync(fd)
        if _fingerprint(_target(parent_fd, name)) != _fingerprint(before):
            raise FileConflict("target changed during atomic write")
        if create_only:
            os.link(temporary, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd,
                    follow_symlinks=False)
            published = True
            os.unlink(temporary, dir_fd=parent_fd)
        else:
            os.replace(temporary, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
            published = True
        DirectoryBoundary.fsync_dir(parent_fd)
        return {"size": size, "etag": "sha256:" + digest.hexdigest(),
                "mtime_ns": os.fstat(fd).st_mtime_ns}
    except OSError as exc:
        if published:
            raise FileDurabilityError("file published; directory durability uncertain") from exc
        raise
    finally:
        os.close(fd)
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporary, dir_fd=parent_fd)


class FileStore:
    """Cold directory capability. Paths are relative; no automatic root discovery.

    expected_etag is sha256:<hex>; None means unconditional. create_only is
    explicit. expected_mtime_ns preserves a native caller's existing token.
    A lock_root can cover subtrees; it must lexically contain this root, and
    every component is subsequently opened NOFOLLOW. It grants no Desk policy.
    """
    def __init__(self, root: str | Path, *, lock_root: str | Path | None = None):
        self.root = Path(root)
        self.lock_root = Path(lock_root) if lock_root is not None else self.root
        if not self.root.is_absolute() or ".." in self.root.parts or ".." in self.lock_root.parts:
            raise UnsafePath("file roots must be absolute without traversal")
        self.root.relative_to(self.lock_root)

    @contextlib.contextmanager
    def locked(self, *, shared=False, create=False):
        boundary = DirectoryBoundary(self.lock_root, create=create)
        # Missing root retains FileNotFoundError (Context's empty-tree contract).
        with boundary.open_dir():
            pass
        try:
            with boundary.open_dir((".oc-storage",), create=not shared) as fd:
                with lock_at(fd, "write.lock", shared=shared):
                    yield
        except FileNotFoundError as exc:
            if shared and exc.filename == '.oc-storage':
                raise FileLockUnavailable('stable read lock missing; initialize with writer lifecycle') from exc
            raise

    def initialize(self):
        """Explicit writer lifecycle; never called by an ordinary read."""
        with self.locked(create=True):
            pass

    @contextlib.contextmanager
    def stream(self, path: str):
        relative = normalize_relative_path(path)
        with self.locked(shared=True):
            boundary = DirectoryBoundary(self.root)
            with boundary.open_parent(relative) as (fd, name), open_file_at(fd, name) as handle:
                yield handle

    def read(self, path: str, *, byte_budget=1024 * 1024):
        if type(byte_budget) is not int or byte_budget < 0:
            raise ValueError("byte_budget must be a non-negative integer")
        with self.stream(path) as handle:
            info = os.fstat(handle.fileno())
            digest, size, kept = hashlib.sha256(), 0, bytearray()
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
                size += len(chunk)
                kept.extend(chunk[:max(0, byte_budget - len(kept))])
            if _fingerprint(os.fstat(handle.fileno())) != _fingerprint(info):
                raise FileConflict("file changed during read")
        return {"path": path, "data": bytes(kept), "size": size,
                "truncated": size > byte_budget, "etag": "sha256:" + digest.hexdigest(),
                "mtime_ns": info.st_mtime_ns}

    def stat(self, path: str, *, hash_content=True):
        relative = normalize_relative_path(path, allow_root=True)
        with self.locked(shared=True):
            boundary = DirectoryBoundary(self.root)
            if not relative:
                with boundary.open_dir() as fd:
                    info = os.fstat(fd)
            else:
                with boundary.open_parent(relative) as (fd, name):
                    info = boundary.lstat(fd, name)
                    boundary.reject_symlink(info)
            if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
                raise UnsafePath("unsupported file kind")
            row = {"path": relative, "name": Path(relative).name if relative else "",
                   "kind": "directory" if stat.S_ISDIR(info.st_mode) else "file",
                   "size": info.st_size, "mtime_ns": info.st_mtime_ns, "etag": None}
            if row["kind"] == "file" and hash_content:
                row.update({key: value for key, value in self.read(relative, byte_budget=0).items()
                            if key in ("size", "etag", "mtime_ns")})
            return row

    def list(self, path="", *, hash_content=False, limit=None):
        relative = normalize_relative_path(path, allow_root=True)
        if limit is not None and (type(limit) is not int or limit < 1):
            raise ValueError("limit must be a positive integer")
        with self.locked(shared=True):
            boundary = DirectoryBoundary(self.root)
            with boundary.open_dir(relative.split("/") if relative else ()) as fd:
                names = sorted(name for name in os.listdir(fd) if not is_reserved_name(name))
            if limit is not None:
                names = names[:limit]
            return [self.stat((relative + "/" if relative else "") + name,
                              hash_content=hash_content) for name in names]

    def _check(self, path, expected_etag, expected_mtime_ns):
        if expected_mtime_ns is not None and (type(expected_mtime_ns) is not int or expected_mtime_ns < 0):
            raise ValueError("expected_mtime_ns must be a non-negative integer")
        if expected_etag is None and expected_mtime_ns is None:
            return
        try:
            row = self.stat(path, hash_content=expected_etag is not None)
        except FileNotFoundError as exc:
            raise FileConflict("CAS target is missing") from exc
        if ((expected_etag is not None and row["etag"] != expected_etag)
                or (expected_mtime_ns is not None and row["mtime_ns"] != expected_mtime_ns)):
            raise FileConflict("file revision mismatch")

    def write(self, path, data, *, expected_etag=None, expected_mtime_ns=None,
              create_only=False, max_bytes=None, create_parents=True, mode=None):
        relative = normalize_relative_path(path)
        if max_bytes is not None and (type(max_bytes) is not int or max_bytes < 0):
            raise ValueError("max_bytes must be a non-negative integer")
        with self.locked(create=create_parents):
            self._check(relative, expected_etag, expected_mtime_ns)
            boundary = DirectoryBoundary(self.root, create=create_parents)
            with boundary.open_parent(relative, create=create_parents) as (fd, name):
                return atomic_replace_at(fd, name, data, mode=mode, max_bytes=max_bytes,
                                         create_only=create_only)

    def mkdir(self, path):
        relative = normalize_relative_path(path)
        with self.locked(create=True):
            with DirectoryBoundary(self.root, create=True).open_dir(relative.split("/"), create=True):
                pass

    def move(self, source, target, *, expected_etag=None, expected_mtime_ns=None):
        src, dst = normalize_relative_path(source), normalize_relative_path(target)
        with self.locked():
            self._check(src, expected_etag, expected_mtime_ns)
            boundary = DirectoryBoundary(self.root)
            with boundary.open_parent(src) as (sf, sn), boundary.open_parent(dst, create=True) as (df, dn):
                before = _target(sf, sn)
                if before is None:
                    raise FileNotFoundError(src)
                # Files only: hard-link publication supplies POSIX no-clobber;
                # an interrupted move can leave two names, never lose the body.
                os.link(sn, dn, src_dir_fd=sf, dst_dir_fd=df, follow_symlinks=False)
                try:
                    linked = _target(df, dn)
                    current = _target(sf, sn)
                    if any(info is None or (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
                           != (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
                           for info in (linked, current)):
                        raise FileConflict("source changed during move; inspect both names")
                    boundary.fsync_dir(df)
                    os.unlink(sn, dir_fd=sf)
                    boundary.fsync_dir(sf)
                except (OSError, FileConflict, UnsafePath) as exc:
                    error = FileDurabilityError("move published; inspect both names before retry")
                    error.reconciliation = {'operation': 'move', 'source': src, 'target': dst,
                                            'source_identity': (before.st_dev, before.st_ino),
                                            'state': 'published-reconcile-both-names'}
                    raise error from exc
            return self.stat(dst)

    def delete(self, path, *, expected_etag=None, expected_mtime_ns=None):
        relative = normalize_relative_path(path)
        with self.locked():
            self._check(relative, expected_etag, expected_mtime_ns)
            boundary = DirectoryBoundary(self.root)
            with boundary.open_parent(relative) as (fd, name):
                if _target(fd, name) is None:
                    raise FileNotFoundError(relative)
                os.unlink(name, dir_fd=fd)
                try:
                    boundary.fsync_dir(fd)
                except OSError as exc:
                    raise FileDurabilityError("delete committed; directory durability uncertain") from exc



