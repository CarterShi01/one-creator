"""Open and migrate the central structured-object SQLite authority.

Business repositories own row semantics. This module owns only location,
connections, transactions, schema, and versioning.

See docs/design/3-control/context.md §5.
"""

from __future__ import annotations

import contextlib
import os
import sqlite3
import threading

import storage_port


SCHEMA_VERSION = 3
_BUSY_TIMEOUT_MS = 10000
_INITIALIZED = set()
_INIT_LOCK = threading.Lock()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS area (
  slug        TEXT PRIMARY KEY,
  owner_ref   TEXT NOT NULL,
  status      TEXT NOT NULL,
  revision    INTEGER NOT NULL,
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL,
  doc         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_object_area_owner ON area(owner_ref, status);

CREATE TABLE IF NOT EXISTS goal (
  slug         TEXT PRIMARY KEY,
  owner_ref    TEXT NOT NULL,
  area         TEXT NOT NULL,
  status       TEXT NOT NULL,
  revision     INTEGER NOT NULL,
  created_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL,
  context_json TEXT NOT NULL CHECK(json_valid(context_json)),
  doc          TEXT NOT NULL,
  FOREIGN KEY(area) REFERENCES area(slug)
);
CREATE INDEX IF NOT EXISTS ix_object_goal_owner ON goal(owner_ref, status);
CREATE INDEX IF NOT EXISTS ix_object_goal_area ON goal(area, status);

CREATE TABLE IF NOT EXISTS focus (
  id          TEXT PRIMARY KEY CHECK(id = 'current'),
  owner_ref   TEXT NOT NULL,
  revision    INTEGER NOT NULL,
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL,
  doc         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project (
  slug         TEXT PRIMARY KEY,
  owner_ref    TEXT NOT NULL,
  status       TEXT NOT NULL,
  exposure     TEXT NOT NULL,
  revision     INTEGER NOT NULL,
  created_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL,
  context_json TEXT NOT NULL CHECK(json_valid(context_json)),
  doc          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_object_project_owner ON project(owner_ref, status);
CREATE INDEX IF NOT EXISTS ix_object_project_exposure ON project(exposure, status);

CREATE TABLE IF NOT EXISTS project_member (
  project       TEXT NOT NULL,
  principal_ref TEXT NOT NULL,
  PRIMARY KEY(project, principal_ref),
  FOREIGN KEY(project) REFERENCES project(slug) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_object_member_principal
  ON project_member(principal_ref, project);

CREATE TABLE IF NOT EXISTS project_intent_node (
  project     TEXT NOT NULL,
  id          TEXT NOT NULL,
  kind        TEXT NOT NULL,
  revision    INTEGER NOT NULL,
  doc         TEXT NOT NULL,
  PRIMARY KEY(project, id),
  FOREIGN KEY(project) REFERENCES project(slug) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_object_intent_node_kind
  ON project_intent_node(project, kind);

CREATE TABLE IF NOT EXISTS project_intent_link (
  project     TEXT NOT NULL,
  id          TEXT NOT NULL,
  source_ref  TEXT NOT NULL,
  target_ref  TEXT NOT NULL,
  kind        TEXT NOT NULL,
  revision    INTEGER NOT NULL,
  doc         TEXT NOT NULL,
  PRIMARY KEY(project, id),
  FOREIGN KEY(project) REFERENCES project(slug) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_object_intent_link_source
  ON project_intent_link(project, source_ref);
CREATE INDEX IF NOT EXISTS ix_object_intent_link_target
  ON project_intent_link(project, target_ref);

CREATE TABLE IF NOT EXISTS workitem (
  ref          TEXT PRIMARY KEY,
  id           TEXT NOT NULL UNIQUE,
  project      TEXT NOT NULL,
  owner_ref    TEXT NOT NULL,
  status       TEXT NOT NULL,
  board_ref    TEXT,
  root_card_ref TEXT,
  binding_state TEXT,
  revision     INTEGER NOT NULL,
  created_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL,
  context_json TEXT NOT NULL CHECK(json_valid(context_json)),
  doc          TEXT NOT NULL,
  FOREIGN KEY(project) REFERENCES project(slug)
);
CREATE INDEX IF NOT EXISTS ix_object_workitem_project ON workitem(project, status);
CREATE INDEX IF NOT EXISTS ix_object_workitem_owner ON workitem(owner_ref, status);
CREATE INDEX IF NOT EXISTS ix_object_workitem_board ON workitem(board_ref);

CREATE TABLE IF NOT EXISTS record (
  seq         INTEGER PRIMARY KEY AUTOINCREMENT,
  id          TEXT NOT NULL UNIQUE,
  owner_ref   TEXT NOT NULL,
  at          TEXT NOT NULL,
  kind        TEXT,
  target_ref  TEXT,
  outcome     TEXT,
  doc         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_object_record_owner ON record(owner_ref, seq DESC);

CREATE TABLE IF NOT EXISTS work_lease (
  owner_ref   TEXT NOT NULL,
  board       TEXT NOT NULL,
  card_id     TEXT NOT NULL,
  holder      TEXT,
  run_id      TEXT,
  acquired_at REAL,
  expires_at  REAL,
  PRIMARY KEY(owner_ref, board, card_id)
);
CREATE INDEX IF NOT EXISTS ix_object_lease_owner ON work_lease(owner_ref, expires_at);

CREATE TABLE IF NOT EXISTS session (
  id          TEXT PRIMARY KEY,
  owner_ref   TEXT NOT NULL,
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL,
  doc         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_object_session_owner ON session(owner_ref, updated_at DESC);

CREATE TABLE IF NOT EXISTS run_event (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_ref   TEXT NOT NULL,
  board       TEXT NOT NULL,
  card_id     TEXT NOT NULL,
  kind        TEXT NOT NULL,
  payload     TEXT,
  run_id      TEXT,
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_object_run_cursor ON run_event(owner_ref, board, id);

CREATE TABLE IF NOT EXISTS runner_execution (
  execution_id       TEXT PRIMARY KEY,
  owner_ref          TEXT NOT NULL,
  board              TEXT NOT NULL,
  card_id            TEXT NOT NULL,
  runner_id          TEXT NOT NULL,
  driver             TEXT NOT NULL DEFAULT '',
  executor           TEXT NOT NULL DEFAULT '',
  claim_run_id       TEXT,
  state              TEXT NOT NULL,
  external_handle    TEXT,
  cursor             TEXT,
  pending_request_id TEXT,
  pending_answer     TEXT,
  attempt_no         INTEGER NOT NULL DEFAULT 1,
  started_at         TEXT NOT NULL DEFAULT '',
  doc                TEXT NOT NULL DEFAULT '{}',
  updated_at         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_object_runner_execution_card
  ON runner_execution(owner_ref, board, card_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS ix_object_runner_execution
  ON runner_execution(owner_ref, runner_id, state, updated_at DESC);

CREATE TABLE IF NOT EXISTS runner_node (
  owner_ref   TEXT NOT NULL,
  runner_id   TEXT NOT NULL,
  driver      TEXT NOT NULL DEFAULT '',
  executor    TEXT NOT NULL DEFAULT '',
  hand_ref    TEXT NOT NULL DEFAULT '',
  projects    TEXT NOT NULL DEFAULT '[]',
  capacity    INTEGER NOT NULL DEFAULT 0,
  active      INTEGER NOT NULL DEFAULT 0,
  health      TEXT NOT NULL DEFAULT 'unknown',
  renew_errors INTEGER NOT NULL DEFAULT 0,
  last_error  TEXT NOT NULL DEFAULT '',
  doc         TEXT NOT NULL DEFAULT '{}',
  last_seen   REAL NOT NULL,
  updated_at  TEXT NOT NULL,
  PRIMARY KEY(owner_ref, runner_id)
);

CREATE TABLE IF NOT EXISTS runner_kick (
  owner_ref   TEXT NOT NULL,
  project     TEXT NOT NULL,
  seq         INTEGER NOT NULL DEFAULT 0,
  updated_at  TEXT NOT NULL,
  PRIMARY KEY(owner_ref, project)
);

-- ── ACTIVITY(observed twin of Infra)────────────────────────────────────────
-- Infra declares which seats *should* exist; these two tables record what was
-- observed. Neither carries a `revision` column, and that is the point: presence
-- is disposable telemetry with a TTL, so two concurrent beats are not a conflict
-- to arbitrate — the later one is simply the truth. Adding CAS here would force
-- a read before every beat for a row that expires in 90 seconds.
--
-- `last_seen` is TEXT (ISO-8601), unlike `work_lease`'s REAL epoch seconds: this
-- column is stamped by the *server* on receipt and only ever compared against
-- other ISO stamps, so there is no arithmetic to lose. The reporting machine's
-- own clock never lands in a comparable column — a skewed host would otherwise
-- look permanently fresh.
CREATE TABLE IF NOT EXISTS agent_node (
  node_id     TEXT PRIMARY KEY,
  owner_ref   TEXT NOT NULL DEFAULT 'principal://founder',
  kind        TEXT NOT NULL DEFAULT 'runner',
  hand_ref    TEXT,
  machine_ref TEXT,
  health      TEXT NOT NULL DEFAULT 'unknown',
  last_seen   TEXT NOT NULL DEFAULT '',
  updated_at  TEXT NOT NULL DEFAULT '',
  doc         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_agent_node_seen ON agent_node(owner_ref, last_seen DESC);
CREATE INDEX IF NOT EXISTS ix_agent_node_kind ON agent_node(owner_ref, kind, last_seen DESC);

-- One row per machine, holding that machine's whole session inventory plus the
-- dismissals a person made about it. One row rather than one row per session:
-- the machine reports its inventory wholesale (it is the only authority on its
-- own disk), and the candidate difference reads every machine anyway, so a
-- per-session table would buy indexes no query needs while making a partial
-- report indistinguishable from a deletion.
CREATE TABLE IF NOT EXISTS machine_activity (
  machine     TEXT PRIMARY KEY,
  owner_ref   TEXT NOT NULL DEFAULT 'principal://founder',
  machine_ref TEXT,
  scanned_at  TEXT NOT NULL DEFAULT '',
  updated_at  TEXT NOT NULL DEFAULT '',
  doc         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_machine_activity_seen
  ON machine_activity(owner_ref, scanned_at DESC);

CREATE TABLE IF NOT EXISTS export_state (
  entity       TEXT NOT NULL,
  ref          TEXT NOT NULL,
  exported_rev INTEGER NOT NULL,
  exported_at  TEXT NOT NULL,
  path         TEXT NOT NULL,
  PRIMARY KEY(entity, ref)
);
"""


TABLES = (
    "area", "goal", "focus", "project", "project_member",
    "project_intent_node", "project_intent_link", "workitem", "record",
    "work_lease", "session", "run_event", "runner_execution", "runner_node",
    "runner_kick", "agent_node", "machine_activity", "export_state",
)


def db_path():
    """Resolve the central authority; ``OC_OBJECT_DB_PATH`` is test-only."""
    pinned = os.environ.get("OC_OBJECT_DB_PATH")
    if pinned:
        return os.path.abspath(os.path.expanduser(pinned))
    if storage_port.configured():
        return storage_port.location("oc.object-db")

    import _repo
    storage = _repo.storage_api()
    if not storage.configured():
        raise RuntimeError(
            "Storage is not configured; OC_OBJECT_DB_PATH is only for isolated tests")
    storage.root(required=True)
    storage.require_activation(storage.OBJECT_DB_SCOPE)
    return os.fspath(storage.location("oc.object-db").path)


def _apply_pragmas(connection):
    connection.execute("PRAGMA busy_timeout=%d" % _BUSY_TIMEOUT_MS)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA synchronous=FULL")
    connection.execute("PRAGMA foreign_keys=ON")


def connect(path=None):
    """Open the center database and migrate it once per process path."""
    target = os.path.abspath(os.path.expanduser(path or db_path()))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    connection = sqlite3.connect(target, timeout=_BUSY_TIMEOUT_MS / 1000.0)
    try:
        connection.row_factory = sqlite3.Row
        connection.isolation_level = None
        _apply_pragmas(connection)
        resolved = os.path.realpath(target)
        if resolved not in _INITIALIZED:
            with _INIT_LOCK:
                if resolved not in _INITIALIZED:
                    migrate(connection)
                    _INITIALIZED.add(resolved)
    except Exception:
        connection.close()
        raise
    return connection


@contextlib.contextmanager
def connect_closing(path=None):
    """Close every per-call connection explicitly."""
    connection = connect(path)
    try:
        yield connection
    finally:
        connection.close()


@contextlib.contextmanager
def txn(connection):
    """Serialize read-check-write sequences with an immediate transaction."""
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield connection
    except Exception:
        connection.rollback()
        raise
    connection.commit()


def migrate(connection):
    """Create the additive center schema and advance its user version."""
    current = int(connection.execute("PRAGMA user_version").fetchone()[0])
    if current > SCHEMA_VERSION:
        raise RuntimeError("object DB schema %d exceeds supported version %d" %
                           (current, SCHEMA_VERSION))
    connection.executescript(SCHEMA_SQL)
    if current < 2:
        # v1 carried owner_ref but keyed leases globally by board/card. Rebuild
        # the table so equal project names owned by different principals never
        # share the same fencing row.
        pk = [row[1] for row in connection.execute("PRAGMA table_info(work_lease)")
              if int(row[5] or 0) > 0]
        if pk == ["board", "card_id"]:
            connection.executescript("""
                ALTER TABLE work_lease RENAME TO work_lease_v1;
                CREATE TABLE work_lease (
                  owner_ref TEXT NOT NULL,
                  board TEXT NOT NULL,
                  card_id TEXT NOT NULL,
                  holder TEXT,
                  run_id TEXT,
                  acquired_at REAL,
                  expires_at REAL,
                  PRIMARY KEY(owner_ref, board, card_id)
                );
                INSERT INTO work_lease(owner_ref,board,card_id,holder,run_id,acquired_at,expires_at)
                  SELECT owner_ref,board,card_id,holder,run_id,acquired_at,expires_at
                    FROM work_lease_v1;
                DROP TABLE work_lease_v1;
                CREATE INDEX IF NOT EXISTS ix_object_lease_owner
                  ON work_lease(owner_ref, expires_at);
            """)
        additions = {
            "runner_execution": (
                ("driver", "TEXT NOT NULL DEFAULT ''"),
                ("executor", "TEXT NOT NULL DEFAULT ''"),
                ("claim_run_id", "TEXT"),
                ("external_handle", "TEXT"),
                ("cursor", "TEXT"),
                ("pending_request_id", "TEXT"),
                ("pending_answer", "TEXT"),
                ("attempt_no", "INTEGER NOT NULL DEFAULT 1"),
                ("started_at", "TEXT NOT NULL DEFAULT ''"),
            ),
            "runner_node": (
                ("driver", "TEXT NOT NULL DEFAULT ''"),
                ("executor", "TEXT NOT NULL DEFAULT ''"),
                ("hand_ref", "TEXT NOT NULL DEFAULT ''"),
                ("projects", "TEXT NOT NULL DEFAULT '[]'"),
                ("capacity", "INTEGER NOT NULL DEFAULT 0"),
                ("active", "INTEGER NOT NULL DEFAULT 0"),
                ("health", "TEXT NOT NULL DEFAULT 'unknown'"),
                ("renew_errors", "INTEGER NOT NULL DEFAULT 0"),
                ("last_error", "TEXT NOT NULL DEFAULT ''"),
            ),
        }
        for table, columns in additions.items():
            present = {row[1] for row in connection.execute(
                "PRAGMA table_info(%s)" % table)}
            for name, declaration in columns:
                if name not in present:
                    connection.execute("ALTER TABLE %s ADD COLUMN %s %s" %
                                       (table, name, declaration))
        connection.execute(
            "CREATE INDEX IF NOT EXISTS ix_object_runner_execution_card "
            "ON runner_execution(owner_ref, board, card_id, updated_at DESC)")
    if current < SCHEMA_VERSION:
        connection.execute("PRAGMA user_version=%d" % SCHEMA_VERSION)
    connection.commit()
    return SCHEMA_VERSION


def table_counts(connection):
    """Return row counts for migration and restore reconciliation."""
    return {name: int(connection.execute("SELECT count(*) FROM %s" % name).fetchone()[0])
            for name in TABLES}


def reset_init_cache():
    """Clear process-local migration state for isolated tests."""
    with _INIT_LOCK:
        _INITIALIZED.clear()
