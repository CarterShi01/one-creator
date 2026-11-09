"""Windows implementation of the Personal local-content file capability.

The POSIX implementation in :mod:`storage.files` deliberately relies on
``dir_fd`` and ``O_NOFOLLOW``.  Windows has neither interface, so using it on a
local Windows OC used to fail during Instance creation.  This implementation
keeps the same on-disk tree and API while applying the Windows boundaries:

* every existing root/path component is inspected with ``lstat`` and reparse
  points (symlinks and junctions) are rejected;
* one stable, byte-range-locked file coordinates processes, with a reentrant
  process-local lock coordinating threads and store instances;
* writes use an exclusive same-directory temporary, file flush and atomic
  replace (or no-replace rename), and CAS is checked under that lock; and
* names Windows aliases or normalizes (devices and trailing dots/spaces) are
  rejected before touching the filesystem.

The owner of a local OC already controls this OS account and can modify its
files directly.  The boundary prevents product paths and ordinary content
names from escaping through Windows namespace aliases or reparse points; it is
not an ACL boundary against the owner.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import stat
import threading
import uuid
from pathlib import Path

from storage.adapters.filesystem import UnsafePath, is_reserved_name, normalize_relative_path
from storage.files import (FileConflict, FileDurabilityError, FileLockOrderError,
                           FileLockUnavailable, FileTooLarge)

_REPARSE_POINT = 0x400
_WINDOWS_DEVICES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{number}" for number in range(1, 10)),
    *(f"LPT{number}" for number in range(1, 10)),
}
_registry_guard = threading.Lock()
_thread_locks: dict[str, threading.RLock] = {}
_local = threading.local()


def safe_windows_segment(value: str) -> str:
    """Validate one portable Windows filename without filesystem access."""
    if not value or value in (".", "..") or "/" in value or "\\" in value:
        raise UnsafePath("unsafe Windows path segment")
    if value.endswith((" ", ".")) or ":" in value:
        raise UnsafePath("Windows path aliases are forbidden")
    stem = value.split(".", 1)[0].upper()
    if stem in _WINDOWS_DEVICES:
        raise UnsafePath("Windows device names are forbidden")
    return value


def _identity(info: os.stat_result | None):
    return None if info is None else (
        info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns,
        info.st_mode,
    )


def _reject_reparse(info: os.stat_result, label: str) -> None:
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & _REPARSE_POINT:
        raise UnsafePath(f"{label} is a Windows reparse point")


def _inspect(path: Path) -> os.stat_result:
    info = path.lstat()
    _reject_reparse(info, str(path))
    return info


def inspect_windows_path(path: str | Path) -> os.stat_result:
    """Inspect one existing path without following a Windows reparse point."""
    return _inspect(Path(path))


def inspect_windows_file(path: str | Path) -> os.stat_result:
    """Inspect a file after rejecting reparse points in every parent."""
    selected = Path(path)
    _walk_directory(selected.parent, create=False)
    return _inspect(selected)


def _walk_directory(path: Path, *, create: bool) -> os.stat_result:
    """Walk lexically from the drive root and reject every reparse point."""
    anchor = Path(path.anchor)
    if not path.is_absolute() or not path.anchor:
        raise UnsafePath("Windows Storage root must be absolute")
    current = anchor
    anchor_info = _inspect(current)
    if not stat.S_ISDIR(anchor_info.st_mode):
        raise UnsafePath("Windows Storage drive root is not a directory")
    for part in path.parts[1:]:
        safe_windows_segment(part)
        current = current / part
        try:
            info = _inspect(current)
        except FileNotFoundError:
            if not create:
                raise
            try:
                current.mkdir(mode=0o700)
            except FileExistsError:
                pass
            info = _inspect(current)
        if not stat.S_ISDIR(info.st_mode):
            raise UnsafePath(f"Windows path component is not a directory: {current}")
    return info


def _relative_parts(value: str, *, allow_root: bool = False) -> tuple[str, ...]:
    normalized = normalize_relative_path(value, allow_root=allow_root)
    if not normalized:
        return ()
    return tuple(safe_windows_segment(part) for part in normalized.split("/"))


def _chunks(data):
    if isinstance(data, (bytes, bytearray, memoryview)):
        view = memoryview(data)
        for start in range(0, len(view), 1024 * 1024):
            yield view[start:start + 1024 * 1024]
    elif hasattr(data, "read"):
        yield from iter(lambda: data.read(1024 * 1024), b"")
    else:
        yield from data


def _thread_lock(key: str) -> threading.RLock:
    with _registry_guard:
        return _thread_locks.setdefault(key, threading.RLock())


class WindowsFileStore:
    """The subset-compatible Windows peer of :class:`storage.files.FileStore`."""

    def __init__(self, root: str | Path, *, lock_root: str | Path | None = None):
        self.root = Path(root)
        self.lock_root = Path(lock_root) if lock_root is not None else self.root
        if (not self.root.is_absolute() or not self.lock_root.is_absolute()
                or ".." in self.root.parts or ".." in self.lock_root.parts):
            raise UnsafePath("file roots must be absolute without traversal")
        try:
            self.root.relative_to(self.lock_root)
        except ValueError as error:
            raise UnsafePath("file root must be within its lock root") from error
        for part in (*self.root.parts[1:], *self.lock_root.parts[1:]):
            safe_windows_segment(part)
        self._root_identity: tuple[int, int] | None = None
        self._key = os.path.normcase(os.path.abspath(self.lock_root))

    def _root(self, *, create: bool) -> Path:
        info = _walk_directory(self.root, create=create)
        identity = (info.st_dev, info.st_ino)
        if self._root_identity is None:
            self._root_identity = identity
        elif self._root_identity != identity:
            raise UnsafePath("Windows Storage root identity changed")
        return self.root

    def _path(self, relative: str, *, allow_root: bool = False,
              create_parent: bool = False) -> Path:
        parts = _relative_parts(relative, allow_root=allow_root)
        root = self._root(create=create_parent)
        if not parts:
            return root
        parent = root.joinpath(*parts[:-1])
        _walk_directory(parent, create=create_parent)
        return parent / parts[-1]

    @staticmethod
    def _target(path: Path) -> os.stat_result | None:
        try:
            info = _inspect(path)
        except FileNotFoundError:
            return None
        if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
            raise UnsafePath("unsupported Windows file kind")
        return info

    @contextlib.contextmanager
    def locked(self, *, shared: bool = False, create: bool = False):
        import msvcrt

        process_lock = _thread_lock(self._key)
        with process_lock:
            held = getattr(_local, "held", None)
            if held is None:
                held = _local.held = {}
            if self._key in held:
                if held[self._key] and not shared:
                    raise FileLockOrderError("shared file lock cannot be upgraded")
                yield
                return
            _walk_directory(self.lock_root, create=create)
            metadata = self.lock_root / ".oc-storage"
            try:
                _walk_directory(metadata, create=create or not shared)
            except FileNotFoundError as error:
                if shared:
                    raise FileLockUnavailable(
                        "stable read lock missing; initialize with writer lifecycle"
                    ) from error
                raise
            lock = metadata / "write.lock"
            if lock.exists():
                info = _inspect(lock)
                if not stat.S_ISREG(info.st_mode):
                    raise UnsafePath("Windows lock must be a regular file")
            elif shared:
                raise FileLockUnavailable(
                    "stable read lock missing; initialize with writer lifecycle"
                )
            with open(lock, "a+b") as handle:
                if handle.seek(0, os.SEEK_END) == 0:
                    handle.write(b"\0")
                    handle.flush()
                    os.fsync(handle.fileno())
                handle.seek(0)
                mode = msvcrt.LK_RLCK if shared else msvcrt.LK_LOCK
                msvcrt.locking(handle.fileno(), mode, 1)
                held[self._key] = shared
                try:
                    yield
                finally:
                    del held[self._key]
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)

    def initialize(self) -> None:
        with self.locked(create=True):
            self._root(create=True)

    def _hash(self, path: Path) -> tuple[str, int]:
        before = _inspect(path)
        digest, size = hashlib.sha256(), 0
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
                size += len(chunk)
        if _identity(_inspect(path)) != _identity(before):
            raise FileConflict("file changed during hashing")
        return "sha256:" + digest.hexdigest(), size

    def read(self, path: str, *, byte_budget: int = 1024 * 1024) -> dict:
        if type(byte_budget) is not int or byte_budget < 0:
            raise ValueError("byte_budget must be a non-negative integer")
        with self.locked(shared=True):
            target = self._path(path)
            before = self._target(target)
            if before is None:
                raise FileNotFoundError(path)
            if not stat.S_ISREG(before.st_mode):
                raise IsADirectoryError(path)
            digest, size, kept = hashlib.sha256(), 0, bytearray()
            with open(target, "rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
                    size += len(chunk)
                    kept.extend(chunk[:max(0, byte_budget - len(kept))])
            if _identity(self._target(target)) != _identity(before):
                raise FileConflict("file changed during read")
            return {"path": path, "data": bytes(kept), "size": size,
                    "truncated": size > byte_budget, "etag": "sha256:" + digest.hexdigest(),
                    "mtime_ns": before.st_mtime_ns}

    def stat(self, path: str, *, hash_content: bool = True) -> dict:
        normalized = normalize_relative_path(path, allow_root=True)
        with self.locked(shared=True):
            target = self._path(normalized, allow_root=True)
            info = self._target(target)
            if info is None:
                raise FileNotFoundError(path)
            kind = "directory" if stat.S_ISDIR(info.st_mode) else "file"
            row = {"path": normalized, "name": Path(normalized).name if normalized else "",
                   "kind": kind, "size": info.st_size, "mtime_ns": info.st_mtime_ns,
                   "etag": None}
            if kind == "file" and hash_content:
                etag, size = self._hash(target)
                current = self._target(target)
                row.update(etag=etag, size=size, mtime_ns=current.st_mtime_ns)
            return row

    def list(self, path: str = "", *, hash_content: bool = False,
             limit: int | None = None) -> list[dict]:
        normalized = normalize_relative_path(path, allow_root=True)
        if limit is not None and (type(limit) is not int or limit < 1):
            raise ValueError("limit must be a positive integer")
        with self.locked(shared=True):
            directory = self._path(normalized, allow_root=True)
            info = self._target(directory)
            if info is None:
                raise FileNotFoundError(path)
            if not stat.S_ISDIR(info.st_mode):
                raise NotADirectoryError(path)
            names = []
            for candidate in directory.iterdir():
                safe_windows_segment(candidate.name)
                _inspect(candidate)
                if not is_reserved_name(candidate.name):
                    names.append(candidate.name)
            names.sort(key=str.casefold)
            if limit is not None:
                names = names[:limit]
            prefix = normalized + "/" if normalized else ""
            return [self.stat(prefix + name, hash_content=hash_content) for name in names]

    def _check(self, path: str, expected_etag: str | None,
               expected_mtime_ns: int | None) -> None:
        if expected_mtime_ns is not None and (
                type(expected_mtime_ns) is not int or expected_mtime_ns < 0):
            raise ValueError("expected_mtime_ns must be a non-negative integer")
        if expected_etag is None and expected_mtime_ns is None:
            return
        try:
            row = self.stat(path, hash_content=expected_etag is not None)
        except FileNotFoundError as error:
            raise FileConflict("CAS target is missing") from error
        if ((expected_etag is not None and row["etag"] != expected_etag)
                or (expected_mtime_ns is not None and row["mtime_ns"] != expected_mtime_ns)):
            raise FileConflict("file revision mismatch")

    def write(self, path: str, data, *, expected_etag: str | None = None,
              expected_mtime_ns: int | None = None, create_only: bool = False,
              max_bytes: int | None = None, create_parents: bool = True,
              mode: int | None = None) -> dict:
        normalized = normalize_relative_path(path)
        if max_bytes is not None and (type(max_bytes) is not int or max_bytes < 0):
            raise ValueError("max_bytes must be a non-negative integer")
        with self.locked(create=create_parents):
            self._check(normalized, expected_etag, expected_mtime_ns)
            target = self._path(normalized, create_parent=create_parents)
            before = self._target(target)
            if before is not None and stat.S_ISDIR(before.st_mode):
                raise IsADirectoryError(path)
            if create_only and before is not None:
                raise FileExistsError(path)
            temporary = target.with_name(".oc-storage-tmp-" + uuid.uuid4().hex)
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                                 mode=0o600)
            published = False
            try:
                size, digest = 0, hashlib.sha256()
                handle = os.fdopen(descriptor, "wb")
                descriptor = None
                with handle:
                    for chunk in _chunks(data):
                        if not isinstance(chunk, (bytes, bytearray, memoryview)):
                            raise TypeError("file stream must yield bytes")
                        size += len(chunk)
                        if max_bytes is not None and size > max_bytes:
                            raise FileTooLarge("file exceeds max_bytes")
                        digest.update(chunk)
                        handle.write(chunk)
                    handle.flush()
                    os.fsync(handle.fileno())
                if mode is not None:
                    os.chmod(temporary, mode)
                if _identity(self._target(target)) != _identity(before):
                    raise FileConflict("target changed during atomic write")
                if create_only:
                    os.rename(temporary, target)
                else:
                    os.replace(temporary, target)
                published = True
                current = _inspect(target)
                return {"size": size, "etag": "sha256:" + digest.hexdigest(),
                        "mtime_ns": current.st_mtime_ns}
            except OSError as error:
                if published:
                    raise FileDurabilityError("file published; durability uncertain") from error
                raise
            finally:
                if descriptor is not None:
                    os.close(descriptor)
                with contextlib.suppress(FileNotFoundError):
                    temporary.unlink()

    def mkdir(self, path: str) -> None:
        normalized = normalize_relative_path(path)
        with self.locked(create=True):
            _walk_directory(self._path(normalized, create_parent=True), create=True)

    def move(self, source: str, target: str, *, expected_etag: str | None = None,
             expected_mtime_ns: int | None = None) -> dict:
        source, target = normalize_relative_path(source), normalize_relative_path(target)
        with self.locked():
            self._check(source, expected_etag, expected_mtime_ns)
            old = self._path(source)
            old_info = self._target(old)
            if old_info is None:
                raise FileNotFoundError(source)
            new = self._path(target, create_parent=True)
            if self._target(new) is not None:
                raise FileExistsError(target)
            os.rename(old, new)
            if self._target(old) is not None:
                raise FileDurabilityError("Windows move left the source present")
            return self.stat(target, hash_content=False)

    def delete(self, path: str, *, expected_etag: str | None = None,
               expected_mtime_ns: int | None = None) -> None:
        normalized = normalize_relative_path(path)
        with self.locked():
            self._check(normalized, expected_etag, expected_mtime_ns)
            target = self._path(normalized)
            info = self._target(target)
            if info is None:
                raise FileNotFoundError(path)
            if stat.S_ISDIR(info.st_mode):
                target.rmdir()
            else:
                target.unlink()


__all__ = [
    "WindowsFileStore", "inspect_windows_file", "inspect_windows_path",
    "safe_windows_segment",
]
