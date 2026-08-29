"""Platform connection and transaction mechanics for the central Object DB.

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
CREATE TABLE IF NOT EXISTS project_binding_ticket (
  ticket_id    TEXT PRIMARY KEY,
  ticket_hash  TEXT NOT NULL UNIQUE,
  owner_ref    TEXT NOT NULL,
  state        TEXT NOT NULL,
  expires_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL,
  doc          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_project_binding_owner
  ON project_binding_ticket(owner_ref, state, expires_at);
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
  doc          TEXT NOT NULL,
  FOREIGN KEY(project) REFERENCES project(slug)
);
CREATE INDEX IF NOT EXISTS ix_object_workitem_project ON workitem(project, status);
CREATE INDEX IF NOT EXISTS ix_object_workitem_owner ON workitem(owner_ref, status);
CREATE INDEX IF NOT EXISTS ix_object_workitem_board ON workitem(board_ref);
"""

WORK_EXECUTION_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS work_lease (
  owner_ref   TEXT NOT NULL,
  board       TEXT NOT NULL,
  card_id     TEXT NOT NULL,
  holder      TEXT,
  run_id      TEXT,
  acquired_at REAL,
  expires_at  REAL,
  PRIMARY KEY (owner_ref, board, card_id)
);
CREATE INDEX IF NOT EXISTS ix_object_lease_expiry ON work_lease(expires_at);
CREATE TABLE IF NOT EXISTS run_event (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_ref  TEXT NOT NULL,
  board      TEXT NOT NULL,
  card_id    TEXT NOT NULL,
  kind       TEXT NOT NULL,
  payload    TEXT,
  run_id     TEXT,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_object_run_cursor ON run_event(owner_ref, board, id);
CREATE INDEX IF NOT EXISTS ix_object_run_card ON run_event(owner_ref, board, card_id, id DESC);
CREATE INDEX IF NOT EXISTS ix_object_run_clock ON run_event(owner_ref, board, created_at, id);
"""

RECORD_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS record (
  seq        INTEGER PRIMARY KEY AUTOINCREMENT,
  id         TEXT NOT NULL UNIQUE,
  owner_ref  TEXT NOT NULL,
  at         TEXT NOT NULL,
  kind       TEXT,
  target_ref TEXT,
  outcome    TEXT,
  doc        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_object_record_owner ON record(owner_ref, seq DESC);
"""

CONVERSATION_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS conversation (
  id          TEXT PRIMARY KEY,
  owner_ref   TEXT NOT NULL,
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL,
  doc         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_object_conversation_owner
  ON conversation(owner_ref, updated_at DESC);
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
CREATE TABLE IF NOT EXISTS activity_migration_receipt (
  owner_ref  TEXT NOT NULL,
  migration  TEXT NOT NULL,
  count      INTEGER NOT NULL,
  applied_at TEXT NOT NULL,
  PRIMARY KEY(owner_ref, migration)
);
"""

PROJECT_ADOPTION_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS project_adoption_run (
  run_id      TEXT PRIMARY KEY,
  owner_ref   TEXT NOT NULL,
  source_id   TEXT NOT NULL,
  state       TEXT NOT NULL,
  revision    INTEGER NOT NULL,
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL,
  doc         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_project_adoption_source
  ON project_adoption_run(owner_ref, source_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS ix_project_adoption_state
  ON project_adoption_run(owner_ref, state, updated_at DESC);
CREATE TABLE IF NOT EXISTS project_adoption_checkpoint (
  owner_ref    TEXT NOT NULL,
  source_id    TEXT NOT NULL,
  cursor_digest TEXT NOT NULL,
  project_ref  TEXT,
  updated_at   TEXT NOT NULL,
  doc          TEXT NOT NULL,
  PRIMARY KEY(owner_ref, source_id)
);
CREATE TABLE IF NOT EXISTS project_adoption_receipt (
  run_id       TEXT NOT NULL,
  operation_id TEXT NOT NULL,
  outcome      TEXT NOT NULL,
  updated_at   TEXT NOT NULL,
  doc          TEXT NOT NULL,
  PRIMARY KEY(run_id, operation_id),
  FOREIGN KEY(run_id) REFERENCES project_adoption_run(run_id) ON DELETE CASCADE
);
"""

# Runner owns external executor attempts and recovery checkpoints.  These are
# intentionally separate from WorkExecution's Card/DAG, lease and HITL truth:
# a checkpoint is disposable recovery evidence, never a second task state
# machine.  The DDL matches the central Object DB's established additive shape.
RUNNER_SCHEMA_SQL = """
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
CREATE TABLE IF NOT EXISTS runner_kick (
  owner_ref   TEXT NOT NULL,
  project     TEXT NOT NULL,
  seq         INTEGER NOT NULL DEFAULT 0,
  updated_at  TEXT NOT NULL,
  PRIMARY KEY(owner_ref, project)
);
CREATE TABLE IF NOT EXISTS runner_http_request (
  owner_ref    TEXT NOT NULL,
  request_id   TEXT NOT NULL,
  route        TEXT NOT NULL,
  request_hash TEXT NOT NULL,
  state        TEXT NOT NULL,
  response     TEXT,
  updated_at   TEXT NOT NULL,
  PRIMARY KEY(owner_ref, request_id)
);
CREATE INDEX IF NOT EXISTS ix_runner_http_request_clock
  ON runner_http_request(updated_at);
"""

# Runtime owns only OC↔Provider relationships and explicit Host identity links.
# Live status, transcript, workspace, terminal, files and liveness must never be
# added here; they remain Provider-backed reads.
RUNTIME_SESSION_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS runtime_session_binding (
  owner_ref            TEXT NOT NULL,
  binding_id           TEXT NOT NULL,
  provider             TEXT NOT NULL,
  provider_session_ref TEXT NOT NULL,
  origin               TEXT NOT NULL,
  project_ref          TEXT,
  workitem_ref         TEXT,
  card_ref             TEXT,
  role_ref             TEXT,
  conversation_ref     TEXT,
  executor_kind        TEXT NOT NULL,
  placement_json       TEXT NOT NULL,
  autonomy             TEXT NOT NULL,
  agent_spec_revision  TEXT,
  policy_revision      TEXT,
  idempotency_key      TEXT NOT NULL,
  relationship         TEXT NOT NULL CHECK(relationship IN ('requested','bound','released','gone')),
  last_control_receipt_json TEXT,
  revision             INTEGER NOT NULL,
  created_at           TEXT NOT NULL,
  released_at          TEXT,
  doc                   TEXT NOT NULL,
  PRIMARY KEY(owner_ref, binding_id),
  UNIQUE(owner_ref, provider, provider_session_ref),
  UNIQUE(owner_ref, idempotency_key)
);
CREATE INDEX IF NOT EXISTS ix_runtime_binding_project
  ON runtime_session_binding(owner_ref, project_ref, relationship, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_runtime_binding_workitem
  ON runtime_session_binding(owner_ref, workitem_ref, created_at DESC);
CREATE TABLE IF NOT EXISTS runtime_session_intent (
  owner_ref           TEXT NOT NULL,
  idempotency_key     TEXT NOT NULL,
  intent_digest       TEXT NOT NULL,
  provider            TEXT NOT NULL,
  state               TEXT NOT NULL CHECK(state IN ('requested','created','bound','failed')),
  provider_session_ref TEXT,
  binding_id          TEXT,
  revision            INTEGER NOT NULL,
  created_at          TEXT NOT NULL,
  updated_at          TEXT NOT NULL,
  last_error_code     TEXT,
  doc                 TEXT NOT NULL,
  PRIMARY KEY(owner_ref, idempotency_key),
  UNIQUE(owner_ref, intent_digest)
);
CREATE INDEX IF NOT EXISTS ix_runtime_intent_reconcile
  ON runtime_session_intent(provider, state, updated_at);
CREATE TABLE IF NOT EXISTS runtime_host_link (
  owner_ref        TEXT NOT NULL,
  provider         TEXT NOT NULL,
  provider_host_ref TEXT NOT NULL,
  machine_ref      TEXT NOT NULL,
  paired_by        TEXT NOT NULL,
  created_at       TEXT NOT NULL,
  revision         INTEGER NOT NULL,
  doc              TEXT NOT NULL,
  PRIMARY KEY(owner_ref, provider, provider_host_ref),
  UNIQUE(owner_ref, machine_ref)
);
CREATE TABLE IF NOT EXISTS runtime_session_orchestration (
  owner_ref        TEXT NOT NULL,
  orchestration_id TEXT NOT NULL,
  project_ref      TEXT NOT NULL,
  workitem_ref     TEXT NOT NULL,
  card_ref         TEXT NOT NULL,
  state            TEXT NOT NULL CHECK(state IN ('active','review-accepted','workitem-accepted','failed')),
  relationship     TEXT NOT NULL CHECK(relationship IN ('active','released')),
  idempotency_key  TEXT NOT NULL,
  revision         INTEGER NOT NULL,
  created_at       TEXT NOT NULL,
  updated_at       TEXT NOT NULL,
  doc              TEXT NOT NULL,
  PRIMARY KEY(owner_ref, orchestration_id),
  UNIQUE(owner_ref, idempotency_key)
);
CREATE INDEX IF NOT EXISTS ix_runtime_orchestration_workitem
  ON runtime_session_orchestration(owner_ref, workitem_ref, updated_at DESC);
CREATE INDEX IF NOT EXISTS ix_runtime_orchestration_project
  ON runtime_session_orchestration(owner_ref, project_ref, relationship, updated_at DESC);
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
                    connection.executescript(GOAL_SCHEMA_SQL + PROJECT_SCHEMA_SQL + PROJECT_INTENT_SCHEMA_SQL + WORKITEM_SCHEMA_SQL + WORK_EXECUTION_SCHEMA_SQL + RECORD_SCHEMA_SQL + CONVERSATION_SCHEMA_SQL + ACTIVITY_SCHEMA_SQL + PROJECT_ADOPTION_SCHEMA_SQL + RUNNER_SCHEMA_SQL + RUNTIME_SESSION_SCHEMA_SQL)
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


__all__ = ["ACTIVITY_SCHEMA_SQL", "CONVERSATION_SCHEMA_SQL", "GOAL_SCHEMA_SQL", "PROJECT_SCHEMA_SQL", "PROJECT_INTENT_SCHEMA_SQL", "PROJECT_ADOPTION_SCHEMA_SQL", "RUNNER_SCHEMA_SQL", "RUNTIME_SESSION_SCHEMA_SQL", "WORKITEM_SCHEMA_SQL", "WORK_EXECUTION_SCHEMA_SQL", "connect", "immediate_transaction", "object_db_path"]
