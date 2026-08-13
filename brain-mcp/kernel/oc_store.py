"""Sole connection point for oc.db, the runtime source of truth using SQLite.

See docs/design/brain-mcp-persistence.md.
"""
import contextlib
import os
import sqlite3
import sys
import threading

import storage_port

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

DB_FILENAME = "oc.db"
SCHEMA_VERSION = 2

# Cache table initialization state to avoid redundant schema setup.
_INITIALIZED = set()
_INIT_LOCK = threading.Lock()

_BUSY_TIMEOUT_MS = 10000


SCHEMA_SQL = """
-- WARN: No UNIQUE constraint on `id` despite global uniqueness contract.
--       Constraints change semantics; kept for safe incremental deployment.
CREATE TABLE IF NOT EXISTS workitem (
  ref            TEXT PRIMARY KEY,
  id             TEXT NOT NULL,
  project        TEXT NOT NULL,
  status         TEXT NOT NULL,
  owner          TEXT NOT NULL DEFAULT '',
  board_ref      TEXT,
  root_card_ref  TEXT,
  binding_state  TEXT,
  revision       INTEGER NOT NULL,
  created_at     TEXT NOT NULL,
  updated_at     TEXT NOT NULL,
  doc            TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_wi_id          ON workitem(id);
CREATE INDEX IF NOT EXISTS ix_wi_status      ON workitem(status);
CREATE INDEX IF NOT EXISTS ix_wi_proj_status ON workitem(project, status);
CREATE INDEX IF NOT EXISTS ix_wi_owner       ON workitem(owner);
CREATE INDEX IF NOT EXISTS ix_wi_board       ON workitem(board_ref);
CREATE INDEX IF NOT EXISTS ix_wi_updated     ON workitem(updated_at DESC);

-- Records must have an owner; queries filter by ownership.
-- Empty string `''` means unowned, not founder-owned.
-- See docs/design/access-control.md.
CREATE TABLE IF NOT EXISTS record (
  seq        INTEGER PRIMARY KEY AUTOINCREMENT,
  id         TEXT NOT NULL UNIQUE,
  at         TEXT NOT NULL,
  kind       TEXT,
  actor      TEXT,
  target_ref TEXT,
  outcome    TEXT,
  owner      TEXT NOT NULL DEFAULT '',
  doc        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_rec_at    ON record(at DESC);
CREATE INDEX IF NOT EXISTS ix_rec_owner ON record(owner, seq DESC);

-- WARN: acquired_at/expires_at are REAL (epoch seconds), not TEXT.
--       Silent type coercion silently corrupts arithmetic; use fail-closed semantics.
CREATE TABLE IF NOT EXISTS work_lease (
  board       TEXT NOT NULL,
  card_id     TEXT NOT NULL,
  holder      TEXT,
  run_id      TEXT,
  acquired_at REAL,
  expires_at  REAL,
  PRIMARY KEY (board, card_id)
);
CREATE INDEX IF NOT EXISTS ix_lease_expiry ON work_lease(expires_at);

-- owner/created_at columns enable efficient LRU eviction by owner.
CREATE TABLE IF NOT EXISTS session (
  id         TEXT PRIMARY KEY,
  owner      TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL,
  doc        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_session_owner   ON session(owner, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_session_updated ON session(updated_at DESC);

-- Event outbox: append-only log of all board events.
-- WARN: `board` column is mandatory for filtering; all queries must include it.
-- WARN: Use AUTOINCREMENT to prevent cursor regression on deletions.
CREATE TABLE IF NOT EXISTS run_event (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  board      TEXT NOT NULL,
  card_id    TEXT NOT NULL,
  kind       TEXT NOT NULL,
  payload    TEXT,
  run_id     TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_outbox_cursor  ON run_event(board, id);
CREATE INDEX IF NOT EXISTS ix_outbox_card    ON run_event(board, card_id, id DESC);
CREATE INDEX IF NOT EXISTS ix_outbox_clock   ON run_event(board, created_at, id);

-- Export state: marks exported revisions to identify dirty rows.
-- Meaning of exported_rev varies by entity type (workitem revision vs. record seq).
CREATE TABLE IF NOT EXISTS export_state (
  entity       TEXT NOT NULL,
  ref          TEXT NOT NULL,
  exported_rev INTEGER NOT NULL,
  exported_at  TEXT NOT NULL,
  path         TEXT NOT NULL,
  PRIMARY KEY (entity, ref)
);
"""


def db_path(principal=None):
    """Resolve the sole runtime DB; ``OC_DB_PATH`` remains a test pin."""
    pinned = os.environ.get("OC_DB_PATH")
    if pinned:
        return os.path.abspath(os.path.expanduser(pinned))
    if not storage_port.configured():
        raise RuntimeError(
            "Storage port is not configured; set OC_DB_PATH only for an isolated test")
    return storage_port.location("work.runtime-db", principal=storage_port.principal(principal))


def _apply_pragmas(conn):
    conn.execute("PRAGMA busy_timeout=%d" % _BUSY_TIMEOUT_MS)
    conn.execute("PRAGMA journal_mode=WAL")
    # Use FULL synchronous mode: runtime source of truth cannot trade durability for speed.
    conn.execute("PRAGMA synchronous=FULL")
    conn.execute("PRAGMA foreign_keys=ON")


def connect(path=None, principal=None):
    """Open (or create) oc.db with mandatory schema initialization.

    Caller responsible for closing; prefer `connect_closing()`.
    """
    target = path or db_path(principal)
    directory = os.path.dirname(target)
    if directory:
        os.makedirs(directory, exist_ok=True)
    conn = sqlite3.connect(target, timeout=_BUSY_TIMEOUT_MS / 1000.0)
    try:
        conn.row_factory = sqlite3.Row
        # Autocommit mode: all transactions explicit via txn().
        conn.isolation_level = None
        _apply_pragmas(conn)
        resolved = os.path.realpath(target)
        if resolved not in _INITIALIZED:
            with _INIT_LOCK:
                if resolved not in _INITIALIZED:
                    migrate(conn)
                    _INITIALIZED.add(resolved)
    except Exception:
        conn.close()
        raise
    return conn


@contextlib.contextmanager
def connect_closing(path=None, principal=None):
    """Context manager ensuring connection close.

    sqlite3.connect() context manager only manages transactions, not connections.
    """
    conn = connect(path, principal)
    try:
        yield conn
    finally:
        conn.close()


@contextlib.contextmanager
def txn(conn):
    """BEGIN IMMEDIATE transaction: commit on success, rollback on exception.

    IMMEDIATE mode acquires write lock at start to prevent read-check-write races.
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except Exception:
        conn.rollback()
        raise
    conn.commit()


def schema_version(conn):
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def migrate(conn):
    """Idempotent schema creation and version advancement. Only add, never drop."""
    current = schema_version(conn)
    if current > SCHEMA_VERSION:
        raise RuntimeError(
            "oc.db schema version %d exceeds supported %d; did you downgrade code?"
            % (current, SCHEMA_VERSION))
    conn.executescript(SCHEMA_SQL)
    # Migration: Add owner column to existing record tables.
    if current < 2:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(record)")}
        if "owner" not in columns:
            conn.execute("ALTER TABLE record ADD COLUMN owner TEXT NOT NULL DEFAULT ''")
        conn.execute("CREATE INDEX IF NOT EXISTS ix_rec_owner ON record(owner, seq DESC)")
    if current < SCHEMA_VERSION:
        conn.execute("PRAGMA user_version=%d" % SCHEMA_VERSION)
    conn.commit()
    return SCHEMA_VERSION


def reset_init_cache():
    """Clear initialization cache (test-only: for repeated temporary DB creation)."""
    with _INIT_LOCK:
        _INITIALIZED.clear()


TABLES = ("workitem", "record", "work_lease", "session", "export_state")


def table_counts(conn):
    """Row counts per table for migration/export reconciliation."""
    return {name: int(conn.execute("SELECT count(*) FROM %s" % name).fetchone()[0])
            for name in TABLES}
