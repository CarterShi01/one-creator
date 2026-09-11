"""Transaction ports used by application handlers, implemented by adapters."""

from __future__ import annotations

from typing import Protocol, TypeVar
from storage.api import SQLiteUnitOfWork


class Transaction(Protocol):
    def commit(self) -> None: ...

    def rollback(self) -> None: ...


TransactionT = TypeVar("TransactionT", bound=Transaction, covariant=True)


class UnitOfWork(Protocol[TransactionT]):
    def __enter__(self) -> TransactionT: ...

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> bool | None: ...


__all__ = ["Transaction", "TransactionT", "UnitOfWork", "SQLiteUnitOfWork"]
