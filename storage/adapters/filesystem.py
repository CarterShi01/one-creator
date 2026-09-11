"""Filesystem containment primitives used by Storage custody adapters.

Every traversal opens directories relative to a trusted root fd with
``O_NOFOLLOW``.  A precomputed absolute path is never used as the authority for
an operation, which keeps a symlink swap from turning a checked path into an
escape between validation and use.
"""

from __future__ import annotations

import contextlib
import errno
import os
import stat
import threading
import unicodedata
from pathlib import Path


RESERVED_PREFIX = ".oc-storage"
RESERVED_PREFIXES = (RESERVED_PREFIX, ".oc-context-")
_DIRECTORY_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)


def is_reserved_name(value: str) -> bool:
    """Return whether a path segment belongs to OC's internal storage machinery."""

    return any(value.startswith(prefix) for prefix in RESERVED_PREFIXES)


class FilesystemBoundaryError(ValueError):
    pass


class UnsafePath(FilesystemBoundaryError):
    pass


def require_safe_filesystem():
    if os.name != "posix" or not _NOFOLLOW or not getattr(os, "O_DIRECTORY", 0):
        raise NotImplementedError("safe Storage files require POSIX dir_fd/O_NOFOLLOW")


@contextlib.contextmanager
def _absolute_directory(path: Path, *, create=False):
    """Walk from / without resolving away symlinks, including root ancestors."""
    require_safe_filesystem()
    fd = os.open(path.anchor, _DIRECTORY_FLAGS | _NOFOLLOW)
    try:
        for part in path.parts[1:]:
            if part in (".", ".."):
                raise UnsafePath("dot segments in root are forbidden")
            if create:
                try:
                    os.mkdir(part, mode=0o700, dir_fd=fd)
                    os.fsync(fd)
                except FileExistsError:
                    pass
            try:
                child = os.open(part, _DIRECTORY_FLAGS | _NOFOLLOW, dir_fd=fd)
            except OSError as exc:
                if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                    raise UnsafePath("root component is a symlink or not a directory") from exc
                raise
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def normalize_relative_path(value, *, allow_root=False) -> str:
    """Return an NFC, slash-separated relative path or fail closed."""

    if not isinstance(value, str):
        raise UnsafePath("path must be a string")
    value = unicodedata.normalize("NFC", value)
    if value == "":
        if allow_root:
            return ""
        raise UnsafePath("path must not be empty")
    if value.startswith("/") or "\\" in value or (len(value) >= 2 and value[1] == ":"):
        raise UnsafePath("absolute and backslash paths are forbidden")
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise UnsafePath("empty/dot/traversal path segments are forbidden")
    if any(is_reserved_name(part) for part in parts):
        raise UnsafePath("reserved Storage metadata path")
    for part in parts:
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in part):
            raise UnsafePath("control characters are forbidden")
        if len(part.encode("utf-8")) > 255:
            raise UnsafePath("path segment exceeds 255 UTF-8 bytes")
    if len(value.encode("utf-8")) > 4096:
        raise UnsafePath("path exceeds 4096 UTF-8 bytes")
    return value


class DirectoryBoundary:
    """Safe operations beneath one trusted directory root."""

    def __init__(self, root: str | Path, *, create=False):
        require_safe_filesystem()
        raw = Path(root)
        if not raw.is_absolute() or ".." in raw.parts:
            raise UnsafePath("Storage root must be absolute without traversal")
        self.root = raw
        with _absolute_directory(raw, create=create) as fd:
            info = os.fstat(fd)
            self._identity = (info.st_dev, info.st_ino)
        self._thread_lock = threading.RLock()

    @contextlib.contextmanager
    def open_dir(self, parts=(), *, create=False):
        with _absolute_directory(self.root) as root_fd:
            if (os.fstat(root_fd).st_dev, os.fstat(root_fd).st_ino) != self._identity:
                raise UnsafePath("Storage root identity changed")
            fd = os.dup(root_fd)
        try:
            for part in parts:
                if part in ("", ".", "..") or "/" in part or "\\" in part:
                    raise UnsafePath("unsafe internal directory segment: %r" % part)
                if create:
                    try:
                        os.mkdir(part, mode=0o700, dir_fd=fd)
                        os.fsync(fd)
                    except FileExistsError:
                        pass
                try:
                    next_fd = os.open(part, _DIRECTORY_FLAGS | _NOFOLLOW, dir_fd=fd)
                except OSError as exc:
                    if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                        raise UnsafePath("path component is a symlink or not a directory") from exc
                    raise
                info = os.fstat(next_fd)
                if not stat.S_ISDIR(info.st_mode):
                    os.close(next_fd)
                    raise UnsafePath("path component is not a directory: %s" % part)
                os.close(fd)
                fd = next_fd
            yield fd
        finally:
            os.close(fd)

    @contextlib.contextmanager
    def open_parent(self, relative: str, *, create=False):
        parts = relative.split("/")
        with self.open_dir(parts[:-1], create=create) as fd:
            yield fd, parts[-1]

    @staticmethod
    def lstat(parent_fd: int, name: str):
        return os.stat(name, dir_fd=parent_fd, follow_symlinks=False)

    @staticmethod
    def reject_symlink(info, label="entry"):
        if stat.S_ISLNK(info.st_mode):
            raise UnsafePath("%s is a symbolic link" % label)

    @staticmethod
    def fsync_dir(fd: int):
        os.fsync(fd)

    @property
    def thread_lock(self):
        return self._thread_lock
