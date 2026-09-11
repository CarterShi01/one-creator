"""Bounded POSIX locks shared by migrations and offline recovery, never deleted.

These coordinate cooperating maintenance tools, NOT running SQLite/native writers.
All writers must separately be stopped/drained by the operator.
"""
from contextlib import contextmanager, ExitStack
from functools import wraps
import os
from pathlib import Path
import stat
import time

from storage.adapters.filesystem import DirectoryBoundary


@contextmanager
def maintenance_locks(paths, *, timeout=5):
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