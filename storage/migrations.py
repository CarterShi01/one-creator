"""Explicit, serialized SQLite schema lifecycle with an independent ledger.

Only transactional SQL migrations are supported. Journal-mode activation is a
separate, repeatable final step: interruption there leaves runtime fail-closed
until explicit upgrade completes it. user_version is never changed.
"""

from __future__ import annotations

from contextlib import closing, contextmanager
from dataclasses import dataclass
from functools import cached_property, lru_cache
import hashlib
import json
import re
import sqlite3
import time

from .relational import (SchemaMismatch, SQLiteFactory, StorageBusy,
                         SqlStorageError, _open, immediate_transaction,
                         require_wal_lifecycle_support)


LEDGER = "oc_storage_migration"
_INPUT_KEY = re.compile(r"^[a-z][a-z0-9_.-]{0,127}$")
_LEDGER_SQL = f"""CREATE TABLE {LEDGER} (
    migration_id TEXT PRIMARY KEY, owner TEXT NOT NULL, version INTEGER NOT NULL,
    checksum TEXT NOT NULL, dependencies TEXT NOT NULL,
    result TEXT NOT NULL CHECK(result IN ('applied', 'baseline')),
    applied_at TEXT NOT NULL
)"""


def statements(script: str):
    """Split using SQLite's parser boundary, including quoted ';' and triggers."""
    buffer = ""
    for char in script:
        buffer += char
        if char == ";" and sqlite3.complete_statement(buffer):
            yield buffer
            buffer = ""
    if buffer.strip():
        # A trailing comment is accepted by execute; an incomplete SQL fails.
        yield buffer


def _execute(connection, script, *, protected=()):
    # Owner SQL cannot escape the runner's transaction or change durability.
    denied = {sqlite3.SQLITE_TRANSACTION, sqlite3.SQLITE_SAVEPOINT,
              sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH, sqlite3.SQLITE_PRAGMA}

    def authorize(action, arg1, arg2, db, source):
        if action in denied or arg1 == LEDGER or arg2 == LEDGER:
            return sqlite3.SQLITE_DENY
        if arg1 in protected or arg2 in protected:
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    connection.set_authorizer(authorize)
    try:
        for statement in statements(script):
            connection.execute(statement)
    finally:
        connection.set_authorizer(None)


@dataclass(frozen=True)
class Migration:
    migration_id: str
    owner: str
    version: int
    sql: str
    dependencies: tuple[str, ...] = ()
    baseline: bool = False

    @cached_property
    def checksum(self):
        # A frozen value: computed once, not on every connection's ledger check.
        payload = [self.migration_id, self.owner, self.version, self.sql,
                   self.dependencies, self.baseline]
        return hashlib.sha256(json.dumps(payload, separators=(",", ":")).encode()).hexdigest()

    def identity(self):
        return self._identity

    @cached_property
    def _identity(self):
        return (self.migration_id, self.owner, self.version, self.checksum,
                json.dumps(self.dependencies, separators=(",", ":")))


@lru_cache(maxsize=4096)
def _sql_tokens(sql):
    # Pure and called for every schema object on every connection's ledger
    # check: tokenize each distinct definition once per process.
    # Ignore whitespace/comments and IF NOT EXISTS, NOT literal/identifier case.
    tokens = re.findall(r"'(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|`[^`]*`|\[[^]]*\]|--[^\n]*|/\*.*?\*/|\w+|[^\s]",
                        sql or "", flags=re.S)
    tokens = [token if token[0] in "'\"`[" else token.lower()
              for token in tokens if not token.startswith(("--", "/*"))]
    result = []
    index = 0
    while index < len(tokens):
        if tokens[index:index + 3] == ["if", "not", "exists"]:
            index += 3
        else:
            if tokens[index] != ";":
                result.append(tokens[index])
            index += 1
    return tuple(result)


def _objects(connection):
    return {row[1]: (row[0], row[2], _sql_tokens(row[3])) for row in connection.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'"
    )}


class MigrationRegistry:
    def __init__(self, migrations):
        supplied = tuple(migrations)
        by_id = {m.migration_id: m for m in supplied}
        if len(by_id) != len(supplied):
            raise ValueError("duplicate migration ID")
        ordered = []
        seen = set()
        versions = set()
        while len(ordered) < len(supplied):
            ready = [m for m in supplied if m.migration_id not in seen
                     and set(m.dependencies) <= seen]
            if not ready:
                raise ValueError("missing or cyclic migration dependencies")
            for migration in ready[:1]:
                key = (migration.owner, migration.version)
                if not migration.owner or migration.version < 1 or key in versions:
                    raise ValueError("invalid/duplicate owner version")
                versions.add(key)
                seen.add(migration.migration_id)
                ordered.append(migration)
        self.migrations = tuple(ordered)

    def validate_ledger(self, connection, *, complete):
        objects = _objects(connection)
        definition = objects.get(LEDGER)
        if definition != ("table", LEDGER, _sql_tokens(_LEDGER_SQL)):
            raise SchemaMismatch("missing/incompatible migration ledger")
        if any(name != LEDGER and item[1] == LEDGER for name, item in objects.items()):
            raise SchemaMismatch("unrecognized migration ledger index/trigger")
        try:
            rows = connection.execute(
                f"SELECT migration_id,owner,version,checksum,dependencies,result FROM {LEDGER}"
            ).fetchall()
        except sqlite3.DatabaseError as exc:
            raise SchemaMismatch("missing/invalid migration ledger; explicit init required") from exc
        actual = {row[0]: tuple(row) for row in rows}
        expected = {m.migration_id: m for m in self.migrations}
        if actual.keys() - expected.keys():
            raise SchemaMismatch("unknown migration/version; refusing older runtime")
        for name, row in actual.items():
            migration = expected[name]
            if row[:5] != migration.identity() or row[5] not in {"baseline", "applied"}:
                raise SchemaMismatch("migration checksum/identity/result mismatch: " + name)
            if not set(migration.dependencies) <= actual.keys():
                raise SchemaMismatch("migration dependency ledger is incomplete")
        # A ledger is a deterministic prefix, not arbitrary holes to auto-fill.
        applied = self.migrations[:len(actual)]
        if {m.migration_id for m in applied} != actual.keys():
            raise SchemaMismatch("non-prefix migration ledger")
        if complete and len(actual) != len(expected):
            raise SchemaMismatch("schema version too old; explicit upgrade required")
        return applied

    def validate_schema(self, connection, migrations):
        # Reference schema is ephemeral and contains no business data.
        with closing(sqlite3.connect(":memory:", isolation_level=None)) as reference:
            reference.create_function("oc_migration_input", 1, lambda _key: None)
            for migration in migrations:
                _execute(reference, migration.sql)
            expected = _objects(reference)
        actual = _objects(connection)
        for name, definition in expected.items():
            if actual.get(name) != definition:
                raise SchemaMismatch("incompatible table/index/constraint: " + name)
        tables = {name for name, item in expected.items() if item[0] == "table"}
        for name, item in actual.items():
            if item[1] in tables and name not in expected:
                raise SchemaMismatch("unrecognized index/trigger on owned table: " + name)
        # sqlite_schema SQL captures CHECK/COLLATE/UNIQUE/FK/PK and partial/index
        # expressions; strict matching intentionally rejects unreviewed variants.
        for table in tables:
            if connection.execute(f'PRAGMA foreign_key_check("{table}")').fetchone():
                raise SchemaMismatch("foreign key violation: " + table)
        return expected


@contextmanager
def _migration_lock(factory):
    from storage.recovery_locks import maintenance_locks
    try:
        with maintenance_locks([str(factory.path) + ".migration.lock"],
                               timeout=factory.policy.busy_timeout_ms / 1000):
            yield
    except TimeoutError as exc:
        raise StorageBusy("migration lock timeout") from exc


def migrate(factory: SQLiteFactory, *, initialize: bool = False,
            migration_inputs: dict[str, str] | None = None) -> dict:
    """init: create empty DB or register a verified complete legacy baseline.

    upgrade: existing ledger required. Failure rolls back all pending DDL/ledger;
    no durable 'failed' row is invented outside that atomic transaction.
    """
    require_wal_lifecycle_support()
    if initialize:
        factory.path.parent.mkdir(parents=True, exist_ok=True)
    elif not factory.path.is_file():
        raise SqlStorageError("upgrade requires an initialized database")
    inputs = dict(migration_inputs or {})
    if any(
        not isinstance(key, str) or not _INPUT_KEY.fullmatch(key)
        or not isinstance(value, str) or not value or len(value) > 1024 or "\x00" in value
        for key, value in inputs.items()
    ):
        raise ValueError("invalid migration input")
    with _migration_lock(factory):
        with _open(factory.path, factory.policy, mode="rwc" if initialize else "rw") as connection:
            connection.create_function(
                "oc_migration_input", 1, lambda key: inputs.get(str(key)),
            )
            with immediate_transaction(connection):
                objects = _objects(connection)
                baseline_ids = set()
                if LEDGER in objects:
                    applied = factory.registry.validate_ledger(connection, complete=False)
                    known = factory.registry.validate_schema(connection, applied)
                    protected = set(objects) - set(known) - {LEDGER}
                    pending = factory.registry.migrations[len(applied):]
                    baseline = False
                else:
                    if not initialize:
                        raise SchemaMismatch("upgrade requires ledger; use init for verified baseline")
                    applied = ()
                    protected = set()
                    pending = factory.registry.migrations
                    baseline = bool(objects)
                    if baseline:
                        # Only the initial contiguous baseline belongs to the
                        # ledgerless historical image. Later baseline-capable
                        # owners cannot extend that image across versioned DDL.
                        # Preserve every existing migration identity/checksum.
                        boundary = next((i for i, m in enumerate(pending) if not m.baseline), len(pending))
                        baseline_migrations = pending[:boundary]
                        if not baseline_migrations:
                            raise SchemaMismatch("no frozen baseline prefix for existing database")
                        known = factory.registry.validate_schema(connection, baseline_migrations)
                        protected = set(objects) - set(known)
                        baseline_ids = {m.migration_id for m in baseline_migrations}
                    connection.execute(_LEDGER_SQL)
                declared_inputs = {
                    key
                    for migration in pending
                    for key in re.findall(
                        r"oc_migration_input\(\s*'([a-z][a-z0-9_.-]{0,127})'\s*\)",
                        migration.sql,
                    )
                }
                if inputs.keys() - declared_inputs:
                    raise ValueError("migration input is not declared by a pending migration")
                for migration in pending:
                    is_baseline = migration.migration_id in baseline_ids
                    if not is_baseline:
                        _execute(connection, migration.sql, protected=protected)
                    connection.execute(
                        f"INSERT INTO {LEDGER} VALUES (?,?,?,?,?,?,strftime('%Y-%m-%dT%H:%M:%fZ','now'))",
                        (*migration.identity(), "baseline" if is_baseline else "applied"),
                    )
                factory.registry.validate_schema(connection, factory.registry.migrations)
            # journal_mode cannot switch inside the migration transaction. If
            # this fails/interruption occurs, rerun upgrade; runtime checks WAL.
            if connection.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                raise SchemaMismatch("WAL activation incomplete; rerun explicit upgrade")
            # Enter WAL after the mode switch, including an empty fresh install.
            # PASSIVE copies committed frames without removing sidecars.
            connection.execute('SELECT count(*) FROM oc_storage_migration').fetchone()
            factory._checkpoint(connection)
            return {"status": "ready", "registered": len(pending), "baseline": baseline}
