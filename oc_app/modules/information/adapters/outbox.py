"""Lazy Outbox adapter that keeps Contexture composition I/O-free."""

from __future__ import annotations

from pathlib import Path
import threading

from oc_app.platform.messaging import OutboxMessage, SqliteMessageStore
from oc_app.platform.persistence.object_db import object_db_path


class LazySqliteOutboxStore:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = path
        self._store: SqliteMessageStore | None = None
        self._lock = threading.Lock()

    def _ready(self) -> SqliteMessageStore:
        if self._store is None:
            with self._lock:
                if self._store is None:
                    self._store = SqliteMessageStore(object_db_path(self.path))
        return self._store

    def append(self, message: OutboxMessage) -> bool:
        return self._ready().append(message)


__all__ = ["LazySqliteOutboxStore"]
