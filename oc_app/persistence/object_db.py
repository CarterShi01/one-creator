"""Connection and transaction mechanics for the central Object DB.

This module deliberately knows the physical schema but no Goal/Project business
rules.  Domain repositories own their row mapping; Storage owns the physical
location selected by ``storage://oc.object-db``.
"""

from __future__ import annotations

import contextlib
import sqlite3
import threading
from pathlib import Path

from storage.api import location, root


_BUSY_TIMEOUT_MS = 10_000
_INITIALIZED: set[str] = set()
_LOCK = threading.Lock()

# This subset is byte-compatible with the existing central schema.  It is safe
# to initialise only these tables because every statement is IF NOT EXISTS and
# this module never writes PRAGMA user_version.
GOAL_SCHEMA_SQL = """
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
"""

# Additive subset for Project.  The central legacy schema already owns these
# exact tables; keeping the DDL here makes a fresh, explicitly configured DB
# usable without importing Brain's runtime kernel.
PROJECT_SCHEMA_SQL = """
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
CREATE INDEX IF NOT EXISTS ix_object_member_principal ON project_member(principal_ref, project);
"""

PROJECT_INTENT_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS project_intent_node (
  project     TEXT NOT NULL,
  id          TEXT NOT NULL,
  kind        TEXT NOT NULL,
  revision    INTEGER NOT NULL,
  doc         TEXT NOT NULL,
  PRIMARY KEY(project, id),
  FOREIGN KEY(project) REFERENCES project(slug) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_object_intent_node_kind ON project_intent_node(project, kind);
"""

WORKITEM_SCHEMA_SQL = """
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
"""

# Activity is intentionally last-writer-wins telemetry, not a declaration
# aggregate.  These tables mirror the central Object DB's existing physical
# ownership and therefore have no revision column.
ACTIVITY_SCHEMA_SQL = """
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
CREATE TABLE IF NOT EXISTS machine_activity (
  machine     TEXT PRIMARY KEY,
  owner_ref   TEXT NOT NULL DEFAULT 'principal://founder',
  machine_ref TEXT,
  scanned_at  TEXT NOT NULL DEFAULT '',
  updated_at  TEXT NOT NULL DEFAULT '',
  doc         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_machine_activity_seen ON machine_activity(owner_ref, scanned_at DESC);
"""


def object_db_path(path: str | Path | None = None) -> Path:
    """Resolve the declared DB location without opening or creating it.

    An explicit path is solely an isolated-test seam.  Production runtime must
    name ``OC_STORAGE_ROOT`` just like the legacy Object DB: silently creating
    a repository-local ``oc-storage`` would create a second truth authority.
    """

    if path is not None:
        return Path(path).expanduser().resolve()
    root(required=True)
    return location("oc.object-db").path


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    """Open a configured Object DB and initialise the Goal-owned table subset."""

    target = object_db_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(target, timeout=_BUSY_TIMEOUT_MS / 1000)
    try:
        connection.row_factory = sqlite3.Row
        connection.isolation_level = None
        connection.execute(f"PRAGMA busy_timeout={_BUSY_TIMEOUT_MS}")
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute("PRAGMA foreign_keys=ON")
        resolved = str(target.resolve())
        if resolved not in _INITIALIZED:
            with _LOCK:
                if resolved not in _INITIALIZED:
                    connection.executescript(GOAL_SCHEMA_SQL + PROJECT_SCHEMA_SQL + PROJECT_INTENT_SCHEMA_SQL + WORKITEM_SCHEMA_SQL + ACTIVITY_SCHEMA_SQL)
                    _INITIALIZED.add(resolved)
    except Exception:
        connection.close()
        raise
    return connection


@contextlib.contextmanager
def immediate_transaction(connection: sqlite3.Connection):
    """Serialize read-check-write sequences, including CAS comparison."""

    connection.execute("BEGIN IMMEDIATE")
    try:
        yield connection
    except Exception:
        connection.rollback()
        raise
    else:
        connection.commit()


__all__ = ["ACTIVITY_SCHEMA_SQL", "GOAL_SCHEMA_SQL", "PROJECT_SCHEMA_SQL", "PROJECT_INTENT_SCHEMA_SQL", "WORKITEM_SCHEMA_SQL", "connect", "immediate_transaction", "object_db_path"]
