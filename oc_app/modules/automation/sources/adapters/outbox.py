"""Atomic Information event + Outbox composition; construction is cold."""

from __future__ import annotations

from storage.relational import SQLiteFactory
from oc_app.platform.messaging import SqliteMessageStore
from ..application.delivery import ContentOutgressApplication
from .objectdb_repository import ObjectDbInformationRepository

# Import compatibility only: the store itself is already cold, not lazy-init.
LazySqliteOutboxStore = SqliteMessageStore


class SqliteInformationUnitOfWork:
    def __init__(self, factory: SQLiteFactory, *, clock):
        self._unit = factory.uow()
        self._clock = clock

    def __enter__(self):
        self._unit.__enter__()
        try:
            self.repository = ObjectDbInformationRepository(
                factory=self._unit.factory, connection=self._unit.connection,
            )
            self.outgress = ContentOutgressApplication(
                SqliteMessageStore(factory=self._unit.factory, connection=self._unit.connection),
                clock=self._clock,
            )
        except BaseException:
            self._unit.__exit__(None, None, None)
            raise
        return self

    def commit(self):
        self._unit.commit()

    def rollback(self):
        self._unit.rollback()

    def __exit__(self, exc_type, exc, traceback):
        return self._unit.__exit__(exc_type, exc, traceback)


__all__ = ["LazySqliteOutboxStore", "SqliteInformationUnitOfWork"]
