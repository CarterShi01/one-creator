"""Per-thread reuse of SQLite handles: the one connection pool of OC storage.

Opening a handle costs far more than the statements most callers run on it
(``connect`` sets pragmas and validates the whole migration ledger), and one
HTTP request makes dozens of short reads. The pool keeps one idle handle per
thread for each access mode and hands it back out while it is still the handle
a fresh ``open`` would have produced.

A handle is reused only when all of these still hold, otherwise it is closed
and replaced by a freshly opened (and freshly validated) one:

- same process (SQLite handles never cross ``fork``);
- same thread (a ``threading.local`` slot; sqlite3 refuses other threads);
- not inside a transaction (an idle handle never pins a WAL snapshot);
- same database file (device and inode: a restore that replaces the file is
  seen on the next lease);
- same schema (``PRAGMA schema_version``: any DDL forces the full ledger check
  again).

A lease that ends with an exception, or with a transaction still open, drops
its handle instead of returning it. The pool knows nothing about schemas,
transactions or repositories: callers supply ``open`` and keep every other
rule.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import sqlite3
import threading
import weakref


@dataclass(frozen=True, slots=True)
class _Fingerprint:
    pid: int
    file: tuple[int, int]
    schema: int


class ThreadLocalConnectionPool:
    """At most one idle handle per thread; see the module docstring for reuse rules."""

    def __init__(self, path: Path, open_connection: Callable[[], sqlite3.Connection]):
        self._path = path
        self._open = open_connection
        self._slot = threading.local()
        # Every handle this pool opened and has not closed, across threads, so
        # ``close_all`` can release them. Weak: a dead thread's handle may go.
        self._handles: weakref.WeakSet[sqlite3.Connection] = weakref.WeakSet()
        self._lock = threading.Lock()

    @contextmanager
    def lease(self) -> Iterator[sqlite3.Connection]:
        connection = self._acquire()
        clean = False
        try:
            yield connection
            clean = not connection.in_transaction
        finally:
            if not clean:
                self._discard(connection)

    def close_all(self) -> None:
        """Close every idle and leased handle (shutdown, restore, tests).

        A handle owned by another thread is closed from here only when SQLite
        allows it; that thread's next lease then opens a new one.
        """
        with self._lock:
            handles = list(self._handles)
            self._handles.clear()
        self._slot = threading.local()
        for connection in handles:
            _close_quietly(connection)

    def _acquire(self) -> sqlite3.Connection:
        held = getattr(self._slot, "held", None)
        if held is not None:
            connection, fingerprint = held
            if fingerprint.pid != os.getpid():
                # Inherited across fork: the parent still owns this handle.
                self._slot.held = None
            elif not connection.in_transaction and self._current(connection) == fingerprint:
                return connection
            else:
                self._discard(connection)
        connection = self._open()
        try:
            fingerprint = self._current(connection)
            if fingerprint is None:
                raise sqlite3.OperationalError("database file vanished after open")
        except BaseException:
            _close_quietly(connection)
            raise
        self._slot.held = (connection, fingerprint)
        with self._lock:
            self._handles.add(connection)
        return connection

    def _current(self, connection: sqlite3.Connection) -> _Fingerprint | None:
        try:
            stat = os.stat(self._path)
            schema = connection.execute("PRAGMA schema_version").fetchone()[0]
        except (OSError, sqlite3.Error):
            return None
        return _Fingerprint(os.getpid(), (stat.st_dev, stat.st_ino), schema)

    def _discard(self, connection: sqlite3.Connection) -> None:
        held = getattr(self._slot, "held", None)
        if held is not None and held[0] is connection:
            self._slot.held = None
        with self._lock:
            self._handles.discard(connection)
        _close_quietly(connection)


def _close_quietly(connection: sqlite3.Connection) -> None:
    try:
        connection.close()
    except Exception:  # another process's or thread's handle: nothing to release here
        pass


__all__ = ["ThreadLocalConnectionPool"]
