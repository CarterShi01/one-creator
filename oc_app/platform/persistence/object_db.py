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

PROJECT_KNOWLEDGE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS project_knowledge_promotion (
  promotion_id TEXT PRIMARY KEY,
  project      TEXT NOT NULL,
  task_id      TEXT NOT NULL,
  idempotency_key TEXT NOT NULL,
  state        TEXT NOT NULL,
  genre        TEXT NOT NULL,
  created_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL,
  doc          TEXT NOT NULL,
  FOREIGN KEY(project) REFERENCES project(slug) ON DELETE CASCADE,
  UNIQUE(project,task_id,idempotency_key)
);
CREATE INDEX IF NOT EXISTS ix_project_knowledge_queue
  ON project_knowledge_promotion(project,state,created_at DESC,promotion_id DESC);
CREATE INDEX IF NOT EXISTS ix_project_knowledge_task
  ON project_knowledge_promotion(project,task_id,created_at DESC);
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

WORK_PLANNING_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS work_plan_commit_receipt (
  receipt_id  TEXT PRIMARY KEY,
  project     TEXT NOT NULL,
  plan_digest TEXT NOT NULL,
  committed_at TEXT NOT NULL,
  doc         TEXT NOT NULL,
  UNIQUE(project, plan_digest)
);
CREATE INDEX IF NOT EXISTS ix_work_plan_receipt_project
  ON work_plan_commit_receipt(project, committed_at DESC);
CREATE TABLE IF NOT EXISTS work_plan_change_evidence (
  seq         INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id    TEXT NOT NULL UNIQUE,
  project     TEXT NOT NULL,
  task_id     TEXT NOT NULL,
  kind        TEXT NOT NULL,
  occurred_at TEXT NOT NULL,
  doc         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_work_plan_change_task
  ON work_plan_change_evidence(project, task_id, seq DESC);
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

# The Hands relationship is deliberately only a join table. Live
# status, transcript, files and lifecycle remain in Omnigent.
TASK_SESSION_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS task_session_binding (
  binding_id          TEXT PRIMARY KEY,
  project             TEXT NOT NULL,
  task_id             TEXT NOT NULL,
  provider            TEXT NOT NULL,
  provider_session_ref TEXT NOT NULL,
  provider_agent_ref  TEXT,
  idempotency_key     TEXT NOT NULL,
  created_by          TEXT NOT NULL,
  created_at          TEXT NOT NULL,
  released_at         TEXT,
  doc                 TEXT NOT NULL,
  UNIQUE(project, task_id, idempotency_key),
  UNIQUE(provider, provider_session_ref),
  FOREIGN KEY(project) REFERENCES project(slug)
);
CREATE INDEX IF NOT EXISTS ix_task_session_task
  ON task_session_binding(project, task_id, created_at DESC);
"""

# Prefect owns run lifecycle, retry and scheduling.  This table is only the
# cross-system identity join needed to navigate from one Kanboard Task to its
# Prefect run and Omnigent Session; it intentionally has no copied run state.
AUTOMATION_ATTEMPT_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS automation_attempt_binding (
  attempt_id              TEXT PRIMARY KEY,
  project                 TEXT NOT NULL,
  task_id                 TEXT NOT NULL,
  task_revision           TEXT NOT NULL,
  prefect_flow_run_ref    TEXT NOT NULL UNIQUE,
  task_session_binding_id TEXT,
  idempotency_key         TEXT NOT NULL UNIQUE,
  created_at              TEXT NOT NULL,
  updated_at              TEXT NOT NULL,
  doc                     TEXT NOT NULL,
  FOREIGN KEY(project) REFERENCES project(slug),
  FOREIGN KEY(task_session_binding_id) REFERENCES task_session_binding(binding_id)
);
CREATE INDEX IF NOT EXISTS ix_automation_attempt_task
  ON automation_attempt_binding(project, task_id, created_at DESC);
"""

# Automation owns only admission and routing policy.  Agent/Host availability,
# Prefect state and Session liveness remain live reads from their authorities.
AUTOMATION_CONTROL_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS automation_runner (
  runner_ref  TEXT PRIMARY KEY,
  status      TEXT NOT NULL,
  revision    INTEGER NOT NULL,
  updated_at  TEXT NOT NULL,
  doc         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_automation_runner_status
  ON automation_runner(status, runner_ref);
-- Legacy Lane rows remain readable only by the explicit migration utility.
CREATE TABLE IF NOT EXISTS automation_lane (
  lane_ref    TEXT PRIMARY KEY,
  status      TEXT NOT NULL,
  revision    INTEGER NOT NULL,
  updated_at  TEXT NOT NULL,
  doc         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_automation_lane_status
  ON automation_lane(status, lane_ref);
CREATE TABLE IF NOT EXISTS project_automation_policy (
  project     TEXT PRIMARY KEY,
  enabled     INTEGER NOT NULL,
  revision    INTEGER NOT NULL,
  updated_at  TEXT NOT NULL,
  doc         TEXT NOT NULL,
  FOREIGN KEY(project) REFERENCES project(slug) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_project_automation_enabled
  ON project_automation_policy(enabled, project);
"""

PROJECT_EXECUTION_WORKSPACE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS workspace_instance (
  workspace_ref    TEXT PRIMARY KEY,
  machine_ref      TEXT NOT NULL,
  project          TEXT,
  root_fingerprint TEXT NOT NULL,
  verification    TEXT NOT NULL,
  revision        INTEGER NOT NULL,
  last_seen_at    TEXT NOT NULL,
  doc             TEXT NOT NULL,
  UNIQUE(machine_ref, root_fingerprint),
  FOREIGN KEY(project) REFERENCES project(slug) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_workspace_instance_machine
  ON workspace_instance(machine_ref, last_seen_at DESC, workspace_ref);
CREATE INDEX IF NOT EXISTS ix_workspace_instance_project
  ON workspace_instance(project, last_seen_at DESC, workspace_ref);
CREATE TABLE IF NOT EXISTS project_execution_workspace (
  project       TEXT PRIMARY KEY,
  machine_ref   TEXT NOT NULL,
  verification TEXT NOT NULL,
  revision      INTEGER NOT NULL,
  updated_at    TEXT NOT NULL,
  doc           TEXT NOT NULL,
  FOREIGN KEY(project) REFERENCES project(slug) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_project_execution_workspace_machine
  ON project_execution_workspace(machine_ref, verification, project);
"""

# Information owns the durable external-event timeline. Provider Sessions and
# raw media stay in their native stores; this table carries only the canonical
# event, Officer decision and cross-domain references needed by OC App.
INFORMATION_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS information_event (
  event_id     TEXT PRIMARY KEY,
  source       TEXT NOT NULL,
  kind         TEXT NOT NULL,
  stage        TEXT NOT NULL,
  priority     TEXT NOT NULL,
  received_at  TEXT NOT NULL,
  updated_at   TEXT NOT NULL,
  doc          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_information_event_stage
  ON information_event(stage, priority, received_at DESC);
CREATE INDEX IF NOT EXISTS ix_information_event_source
  ON information_event(source, received_at DESC);
"""

# Founder Communication owns delivery and resolution facts only.  The source
# object's state and body stay in its owner Module and are represented here by
# bounded references inside ``doc``.
FOUNDER_COMMUNICATION_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS founder_signal (
  signal_id       TEXT PRIMARY KEY,
  producer_id     TEXT NOT NULL,
  source_event_id TEXT NOT NULL,
  signal_type     TEXT NOT NULL,
  group_name      TEXT NOT NULL,
  severity        TEXT NOT NULL,
  blocking        INTEGER NOT NULL,
  state           TEXT NOT NULL,
  occurred_at     TEXT NOT NULL,
  received_at     TEXT NOT NULL,
  resolved_at     TEXT,
  payload_digest  TEXT NOT NULL,
  doc             TEXT NOT NULL,
  UNIQUE(producer_id, source_event_id)
);
CREATE INDEX IF NOT EXISTS ix_founder_signal_attention
  ON founder_signal(state, blocking DESC, severity, occurred_at DESC, signal_id);
CREATE INDEX IF NOT EXISTS ix_founder_signal_group
  ON founder_signal(group_name, state, occurred_at DESC, signal_id);
CREATE INDEX IF NOT EXISTS ix_founder_signal_producer
  ON founder_signal(producer_id, signal_type, state, occurred_at DESC);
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
                    connection.executescript(GOAL_SCHEMA_SQL + PROJECT_SCHEMA_SQL + PROJECT_KNOWLEDGE_SCHEMA_SQL + PROJECT_INTENT_SCHEMA_SQL + PROJECT_EXECUTION_WORKSPACE_SCHEMA_SQL + TASK_SESSION_SCHEMA_SQL + AUTOMATION_ATTEMPT_SCHEMA_SQL + AUTOMATION_CONTROL_SCHEMA_SQL + RECORD_SCHEMA_SQL + WORK_PLANNING_SCHEMA_SQL + PROJECT_ADOPTION_SCHEMA_SQL + INFORMATION_SCHEMA_SQL + FOUNDER_COMMUNICATION_SCHEMA_SQL)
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


__all__ = ["AUTOMATION_ATTEMPT_SCHEMA_SQL", "AUTOMATION_CONTROL_SCHEMA_SQL", "FOUNDER_COMMUNICATION_SCHEMA_SQL", "GOAL_SCHEMA_SQL", "INFORMATION_SCHEMA_SQL", "PROJECT_SCHEMA_SQL", "PROJECT_KNOWLEDGE_SCHEMA_SQL", "PROJECT_INTENT_SCHEMA_SQL", "PROJECT_EXECUTION_WORKSPACE_SCHEMA_SQL", "PROJECT_ADOPTION_SCHEMA_SQL", "RECORD_SCHEMA_SQL", "TASK_SESSION_SCHEMA_SQL", "WORK_PLANNING_SCHEMA_SQL", "connect", "immediate_transaction", "object_db_path"]
