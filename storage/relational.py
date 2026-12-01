"""SQLite mechanics only; schemas are supplied by owners, never imported here.

Connections never create a database or migrate it. Context exit closes and
rolls back unfinished work, unlike sqlite3.Connection's committing context.
Explicit transactions own commits; participants borrow an active connection.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import os
import sqlite3
from typing import TYPE_CHECKING
from .model import StorageError
from .pool import ThreadLocalConnectionPool

if TYPE_CHECKING:
    from .migrations import MigrationRegistry


class SqlStorageError(StorageError):
    """Storage lifecycle/configuration failure (not an empty business result)."""


class SchemaMismatch(SqlStorageError):
    pass


class StorageBusy(SqlStorageError):
    """Bounded lock acquisition failed; never retry external side effects."""


class TransactionError(SqlStorageError):
    pass


def require_wal_lifecycle_support():
    if not (hasattr(sqlite3.Connection, 'setconfig')
            and hasattr(sqlite3, 'SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE')):
        raise SqlStorageError('persistent WAL requires Python >=3.12 and SQLite NO_CKPT_ON_CLOSE; this SQL runtime is blocked')


@dataclass(frozen=True)
class SQLitePolicy:
    # Retain messaging's longer bound instead of weakening its 30s contract.
    # FULL preserves committed WAL durability; FK is mandatory on every handle.
    busy_timeout_ms: int = 30_000
    wal_autocheckpoint_pages: int = 1000
    wal_size_limit: int = 16 * 1024 * 1024
    wal_pressure_bytes: int = 64 * 1024 * 1024

    def __post_init__(self):
        if self.busy_timeout_ms < 0:
            raise ValueError("busy_timeout_ms must be nonnegative")
        if min(self.wal_autocheckpoint_pages, self.wal_size_limit, self.wal_pressure_bytes) <= 0:
            raise ValueError('WAL budgets must be positive')


class ClosingConnection(sqlite3.Connection):
    _rollback_only = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._pid = os.getpid()

    def _check_process(self):
        if self._pid != os.getpid():
            raise TransactionError("SQLite connections cannot cross process boundaries")

    def execute(self, *args, **kwargs):
        self._check_process()
        try:
            return super().execute(*args, **kwargs)
        except BaseException:
            if self.in_transaction:
                self._rollback_only = True
            raise

    def executemany(self, *args, **kwargs):
        self._check_process()
        try:
            return super().executemany(*args, **kwargs)
        except BaseException:
            if self.in_transaction:
                self._rollback_only = True
            raise

    def executescript(self, *args, **kwargs):
        raise TransactionError("executescript may implicitly commit; use individual execute calls")

    def commit(self):
        self._check_process()
        if self._rollback_only:
            raise TransactionError("transaction is rollback-only after an operation failed")
        return super().commit()

    def rollback(self):
        self._check_process()
        result = super().rollback()
        self._rollback_only = False
        return result

    def close(self):
        self._check_process()
        return super().close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.close()  # sqlite rolls back an outstanding transaction on close
        return False


def _open(path: Path, policy: SQLitePolicy, *, mode: str) -> ClosingConnection:
    """Internal primitive. Only the lifecycle runner may request mode=rwc."""
    require_wal_lifecycle_support()  # fail before creating/opening a database
    try:
        connection = sqlite3.connect(
            path.as_uri() + "?mode=" + mode, uri=True,
            timeout=policy.busy_timeout_ms / 1000, isolation_level=None,
            factory=ClosingConnection,
        )
    except sqlite3.OperationalError as exc:
        raise SqlStorageError("database unavailable; run explicit init/check") from exc
    try:
        connection.setconfig(sqlite3.SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE, True)
        if not connection.getconfig(sqlite3.SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE):
            raise SqlStorageError('SQLite refused persistent WAL lifecycle')
        connection.row_factory = sqlite3.Row
        connection.execute(f"PRAGMA busy_timeout={policy.busy_timeout_ms}")
        connection.execute("PRAGMA foreign_keys=ON")
        # Connection-local, including read-only handles; does not switch WAL.
        connection.execute("PRAGMA synchronous=FULL")
        if mode == "ro":
            connection.execute("PRAGMA query_only=ON")
        else:
            connection.execute(f'PRAGMA wal_autocheckpoint={policy.wal_autocheckpoint_pages}')
            connection.execute(f'PRAGMA journal_size_limit={policy.wal_size_limit}')
        return connection
    except BaseException:
        connection.close()
        raise


@contextmanager
def immediate_transaction(connection: sqlite3.Connection):
    """Own one transaction. Nested ownership is an error, never a hidden commit."""
    if connection.in_transaction:
        raise TransactionError("nested transaction; explicitly borrow the active connection")
    try:
        connection.execute("BEGIN IMMEDIATE")
        yield connection
        connection.commit()
    except BaseException as exc:
        connection.rollback()
        if isinstance(exc, sqlite3.OperationalError) and getattr(
            exc, "sqlite_errorcode", 0
        ) & 0xff in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            raise StorageBusy("SQLite write lock timeout") from exc
        raise


class SQLiteFactory:
    """Cold, process-local configuration; no DB handle or global singleton."""

    def __init__(self, path: str | Path, registry: MigrationRegistry,
                 policy: SQLitePolicy | None = None):
        self.path = Path(path).expanduser().absolute()
        self.registry = registry
        self.policy = policy or SQLitePolicy()
        # ``read`` and ``transaction`` lease reused handles; ``connect`` stays a
        # fresh, unpooled handle for lifecycle and maintenance callers.
        self._readers = ThreadLocalConnectionPool(self.path, lambda: self.connect(readonly=True))
        self._writers = ThreadLocalConnectionPool(self.path, lambda: self.connect())

    def connect(self, *, readonly: bool = False) -> ClosingConnection:
        connection = _open(self.path, self.policy, mode="ro" if readonly else "rw")
        try:
            # Version validation only, never DDL or migration on connect.
            self.registry.validate_ledger(connection, complete=True)
            if connection.execute("PRAGMA journal_mode").fetchone()[0] != "wal":
                raise SchemaMismatch("WAL lifecycle step incomplete; run explicit upgrade")
            return connection
        except BaseException:
            connection.close()
            raise

    @contextmanager
    def read(self, *, connection: sqlite3.Connection | None = None):
        if connection is not None:
            with self.transaction(connection=connection) as borrowed:
                yield borrowed
        else:
            with self._readers.lease() as owned:
                yield owned

    def close_pooled(self) -> None:
        """Release every reused handle (shutdown, file restore, tests)."""
        self._readers.close_all()
        self._writers.close_all()

    @contextmanager
    def transaction(self, *, connection: sqlite3.Connection | None = None):
        if connection is not None:
            if not isinstance(connection, ClosingConnection):
                raise TransactionError("borrow a Storage-managed connection")
            if not connection.in_transaction:
                raise TransactionError("participant requires an active transaction")
            actual = connection.execute("PRAGMA database_list").fetchone()[2]
            if Path(actual).resolve() != self.path.resolve():
                raise TransactionError("participant belongs to another database")
            # Borrowed handle: do not begin, commit, roll back or close it.
            try:
                yield connection
            except BaseException:
                connection._rollback_only = True
                raise
        else:
            with self._writers.lease() as owned:
                self._admit_writer(owned)
                with immediate_transaction(owned):
                    yield owned

    def uow(self) -> SQLiteUnitOfWork:
        return SQLiteUnitOfWork(self)

    def checkpoint(self, *, restart=False) -> dict:
        """PASSIVE online; bounded RESTART at a reader gap. Never unlink/TRUNCATE.

        Busy is observable, not a successful drain. journal_size_limit reclaims
        allocation on the next WAL reuse. This concerns OC SQLite only.
        """
        with self.connect() as connection:
            return self._checkpoint(connection, restart=restart)

    @staticmethod
    def _checkpoint(connection, *, restart=False):
        mode = 'RESTART' if restart else 'PASSIVE'
        busy, frames, completed = connection.execute(f'PRAGMA wal_checkpoint({mode})').fetchone()
        return {'mode': mode, 'busy': busy, 'frames': frames, 'checkpointed': completed}

    def _admit_writer(self, connection):
        # Pinned readers defeat autocheckpoint. Refuse the next transaction
        # above the pressure budget until a bounded RESTART succeeds. A single
        # transaction is not byte-limited; this is admission, not a disk quota.
        wal = Path(str(self.path) + '-wal')
        if wal.stat().st_size > self.policy.wal_pressure_bytes:
            if self._checkpoint(connection, restart=True)['busy']:
                raise StorageBusy('WAL pressure: release long readers and retry explicit checkpoint')

    def check(self, *, connection: sqlite3.Connection | None = None) -> dict:
        """Validate the complete owned schema on a managed connection.

        Maintenance adapters may borrow their active transaction so integrity
        is checked before commit without taking raw SQLite mechanics back into
        a product owner.
        """
        with self.read(connection=connection) as managed:
            self.registry.validate_schema(managed, self.registry.migrations)
            return {"status": "ready", "migrations": len(self.registry.migrations),
                    "journal_mode": "wal"}


class SQLiteRepository:
    """Handle-free adapter binding. Subclasses retain all SQL/domain semantics.

    The composition root supplies a factory. A borrowed connection is explicit,
    must be active and match the resource, and is never owned by this binding.
    """

    def __init__(self, *, factory: SQLiteFactory, connection=None):
        self.factory = factory
        self.connection = connection

    def _read(self):
        return self.factory.read(connection=self.connection)

    def _write(self):
        return self.factory.transaction(connection=self.connection)


class SQLiteUnitOfWork:
    """Explicit commit; normal exit without commit also rolls back.

    Share ``connection`` with factory.transaction(connection=...) or an adapter.
    UoWs/handles must not be shared between threads or processes.
    """

    def __init__(self, factory: SQLiteFactory):
        self.factory = factory
        self.connection: ClosingConnection | None = None

    def __enter__(self):
        if self.connection is not None:
            raise TransactionError("UoW already active")
        connection = self.factory.connect()
        try:
            self.factory._admit_writer(connection)
            connection.execute("BEGIN IMMEDIATE")
        except BaseException as exc:
            connection.close()
            if isinstance(exc, sqlite3.OperationalError) and getattr(
                exc, "sqlite_errorcode", 0
            ) & 0xff in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise StorageBusy("SQLite UoW lock timeout") from exc
            raise
        self.connection = connection
        return self

    def commit(self):
        if self.connection is None or not self.connection.in_transaction:
            raise TransactionError("UoW is not active")
        self.connection.commit()

    def rollback(self):
        if self.connection is None:
            raise TransactionError("UoW is not active")
        self.connection.rollback()

    def __exit__(self, exc_type, exc, traceback):
        if self.connection is not None:
            self.connection.close()
            self.connection = None
        return False
