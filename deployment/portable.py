"""Platform boundary for owner-private lifecycle state.

POSIX installs keep the strict ownership and ``0700``/``0600`` mode contract.
Windows has no POSIX owner bits: the per-user profile directory
(``%LOCALAPPDATA%``) already carries an owner-only ACL, so the portable
contract there is "a real directory/regular file, never a link or a
multiply-linked file".  Every lifecycle module asks this one boundary instead
of interpreting ``st_mode``/``st_uid`` itself.
"""

from __future__ import annotations

import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

WINDOWS = os.name == "nt"

if WINDOWS:  # pragma: no cover - exercised on the Windows test machine
    import msvcrt
else:
    import fcntl


class LockBusy(RuntimeError):
    """Another process holds the requested exclusive lock."""


def current_uid() -> int:
    return -1 if WINDOWS else os.geteuid()


def private_directory(info: os.stat_result) -> bool:
    """Return whether *info* (from ``lstat``) is an owner-only real directory."""
    if not stat.S_ISDIR(info.st_mode):
        return False
    if WINDOWS:
        return True
    return info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700


def owned_directory(info: os.stat_result) -> bool:
    """A real directory owned by this user (mode is not constrained)."""
    if not stat.S_ISDIR(info.st_mode):
        return False
    return WINDOWS or info.st_uid == os.geteuid()


def safe_parent(info: os.stat_result) -> bool:
    """A parent that other local users cannot write into."""
    if not owned_directory(info):
        return False
    return WINDOWS or not stat.S_IMODE(info.st_mode) & 0o022


def private_file(info: os.stat_result) -> bool:
    """Return whether *info* is an owner-only, singly linked regular file."""
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        return False
    if WINDOWS:
        return True
    return info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o600


def no_follow(flags: int) -> int:
    return flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)


def restrict(path: Path, mode: int) -> None:
    """Apply a POSIX mode; Windows inherits the profile ACL instead."""
    if not WINDOWS:
        os.chmod(path, mode, follow_symlinks=False)


def fsync_directory(path: Path) -> None:
    """Persist a directory entry change where the platform supports it."""
    if WINDOWS:
        return
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def try_lock(descriptor: int) -> None:
    """Take a non-blocking exclusive lock on an open file descriptor."""
    if WINDOWS:  # pragma: no cover - Windows only
        try:
            os.lseek(descriptor, 0, os.SEEK_SET)
            msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise LockBusy("lock is held by another process") from error
        return
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as error:
        raise LockBusy("lock is held by another process") from error


def unlock(descriptor: int) -> None:
    if WINDOWS:  # pragma: no cover - Windows only
        try:
            os.lseek(descriptor, 0, os.SEEK_SET)
            msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        return
    fcntl.flock(descriptor, fcntl.LOCK_UN)


@contextmanager
def exclusive_lock(path: Path) -> Iterator[None]:
    """Hold an exclusive advisory lock file for the duration of the block."""
    descriptor = os.open(path, no_follow(os.O_RDWR | os.O_CREAT), 0o600)
    try:
        info = os.fstat(descriptor)
        if not private_file(info):
            raise LockBusy("lock file ownership or mode is invalid")
        try_lock(descriptor)
        try:
            yield
        finally:
            unlock(descriptor)
    finally:
        os.close(descriptor)


__all__ = [
    "LockBusy", "WINDOWS", "current_uid", "exclusive_lock", "fsync_directory",
    "no_follow", "owned_directory", "private_directory", "private_file", "restrict",
    "safe_parent", "try_lock", "unlock",
]
