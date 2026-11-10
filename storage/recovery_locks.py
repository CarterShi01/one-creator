"""Bounded locks shared by migrations and offline recovery, never deleted.

These coordinate cooperating maintenance tools, NOT running SQLite/native writers.
All writers must separately be stopped/drained by the operator.
"""
from contextlib import contextmanager, ExitStack
from functools import wraps
import os
from pathlib import Path
import stat
import threading
import time

from storage.adapters.filesystem import DirectoryBoundary


_WINDOWS_REPARSE_POINT = 0x400
_windows_registry_guard = threading.Lock()
_windows_thread_locks: dict[str, threading.RLock] = {}


def _windows_thread_lock(path: Path) -> threading.RLock:
    key = os.path.normcase(os.path.abspath(path))
    with _windows_registry_guard:
        return _windows_thread_locks.setdefault(key, threading.RLock())


def _windows_identity(info: os.stat_result) -> tuple[int, int, int, int]:
    return info.st_dev, info.st_ino, info.st_mode, info.st_nlink


def _windows_inspect(path: Path) -> os.stat_result:
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & _WINDOWS_REPARSE_POINT:
        raise ValueError("unsafe maintenance lock path")
    return info


def _windows_parent(path: Path) -> None:
    if not path.is_absolute() or not path.anchor or ".." in path.parts:
        raise ValueError("maintenance lock path must be absolute without traversal")
    current = Path(path.anchor)
    info = _windows_inspect(current)
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError("maintenance lock drive root is not a directory")
    for part in path.parent.parts[1:]:
        current /= part
        info = _windows_inspect(current)
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError("maintenance lock parent is not a directory")


def _windows_unlock(descriptor: int) -> None:
    import msvcrt

    try:
        os.lseek(descriptor, 0, os.SEEK_SET)
        msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
    except OSError:
        pass


@contextmanager
def _windows_maintenance_locks(paths, *, timeout: float):
    import msvcrt

    deadline = time.monotonic() + timeout
    entries: dict[str, Path] = {}
    for value in paths:
        path = Path(value)
        _windows_parent(path)
        entries[os.path.normcase(os.path.abspath(path))] = path
    with ExitStack() as stack:
        for _, path in sorted(entries.items()):
            process_lock = _windows_thread_lock(path)
            if not process_lock.acquire(timeout=max(0, deadline - time.monotonic())):
                raise TimeoutError("maintenance lock busy")
            stack.callback(process_lock.release)
            try:
                before = _windows_inspect(path)
            except FileNotFoundError:
                before = None
            descriptor = os.open(
                path,
                os.O_CREAT | os.O_RDWR | getattr(os, "O_BINARY", 0),
                0o600,
            )
            stack.callback(os.close, descriptor)
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError("unsafe maintenance lock")
            if before is not None and _windows_identity(before) != _windows_identity(info):
                raise ValueError("maintenance lock replaced")
            if info.st_size == 0:
                os.write(descriptor, b"\0")
                os.fsync(descriptor)
            while True:
                try:
                    os.lseek(descriptor, 0, os.SEEK_SET)
                    msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("maintenance lock busy") from None
                    time.sleep(min(.02, max(0, deadline - time.monotonic())))
            stack.callback(_windows_unlock, descriptor)
            current = _windows_inspect(path)
            if _windows_identity(info) != _windows_identity(current):
                raise ValueError("maintenance lock replaced")
        yield


@contextmanager
def maintenance_locks(paths, *, timeout=5):
    if os.name == "nt":
        with _windows_maintenance_locks(paths, timeout=timeout):
            yield
        return
    import fcntl
    deadline = time.monotonic() + timeout
    with ExitStack() as stack:
        entries = {}
        for path in paths:
            path = Path(path)
            boundary = DirectoryBoundary(path.parent)
            parent = stack.enter_context(boundary.open_dir())
            info = os.fstat(parent)
            entries[(info.st_dev, info.st_ino, path.name)] = (parent, path.name)
        for _, (parent, name) in sorted(entries.items()):
            fd = os.open(name, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK,
                         0o600, dir_fd=parent)
            stack.callback(os.close, fd)
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or info.st_uid != os.geteuid() or info.st_mode & 0o022):
                raise ValueError("unsafe maintenance lock")
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("maintenance lock busy") from None
                    # Bounded lock retry, not a process-completion polling loop.
                    time.sleep(min(.02, max(0, deadline - time.monotonic())))
            current = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if (info.st_dev, info.st_ino) != (current.st_dev, current.st_ino):
                raise ValueError("maintenance lock replaced")
        yield


def database_maintenance(function):
    """Owner import/activation uses the same physical lock as schema migration."""
    @wraps(function)
    def wrapped(*args, **kwargs):
        from storage.migrations import _migration_lock
        with _migration_lock(kwargs['factory']):
            return function(*args, **kwargs)
    return wrapped
