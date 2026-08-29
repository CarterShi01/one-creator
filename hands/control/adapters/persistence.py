"""Hands-owned Object DB mechanics for relationship and Host-link state."""

from __future__ import annotations

import contextlib
import sqlite3
import threading
from pathlib import Path

from storage.api import location, root


_BUSY_TIMEOUT_MS = 10_000
_INITIALIZED: set[str] = set()
_LOCK = threading.Lock()

HANDS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS hand_session_binding (
  owner_ref TEXT NOT NULL, binding_id TEXT NOT NULL, provider TEXT NOT NULL,
  provider_session_ref TEXT NOT NULL, origin TEXT NOT NULL, project_ref TEXT,
  workitem_ref TEXT, card_ref TEXT, role_ref TEXT, conversation_ref TEXT,
  executor_kind TEXT NOT NULL, placement_json TEXT NOT NULL, autonomy TEXT NOT NULL,
  agent_spec_revision TEXT, policy_revision TEXT, idempotency_key TEXT NOT NULL,
  relationship TEXT NOT NULL CHECK(relationship IN ('requested','bound','released','gone')),
  last_control_receipt_json TEXT, revision INTEGER NOT NULL, created_at TEXT NOT NULL,
  released_at TEXT, doc TEXT NOT NULL,
  PRIMARY KEY(owner_ref, binding_id),
  UNIQUE(owner_ref, provider, provider_session_ref),
  UNIQUE(owner_ref, idempotency_key)
);
CREATE INDEX IF NOT EXISTS ix_hand_binding_project
  ON hand_session_binding(owner_ref, project_ref, relationship, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_hand_binding_workitem
  ON hand_session_binding(owner_ref, workitem_ref, created_at DESC);
CREATE TABLE IF NOT EXISTS hand_session_intent (
  owner_ref TEXT NOT NULL, idempotency_key TEXT NOT NULL, intent_digest TEXT NOT NULL,
  provider TEXT NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('requested','created','bound','failed')),
  provider_session_ref TEXT, binding_id TEXT, revision INTEGER NOT NULL,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, last_error_code TEXT,
  doc TEXT NOT NULL, PRIMARY KEY(owner_ref, idempotency_key),
  UNIQUE(owner_ref, intent_digest)
);
CREATE INDEX IF NOT EXISTS ix_hand_intent_reconcile
  ON hand_session_intent(provider, state, updated_at);
CREATE TABLE IF NOT EXISTS hand_host_link (
  owner_ref TEXT NOT NULL, provider TEXT NOT NULL, provider_host_ref TEXT NOT NULL,
  machine_ref TEXT NOT NULL, paired_by TEXT NOT NULL, created_at TEXT NOT NULL,
  revision INTEGER NOT NULL, doc TEXT NOT NULL,
  PRIMARY KEY(owner_ref, provider, provider_host_ref),
  UNIQUE(owner_ref, machine_ref)
);
"""


def object_db_path(path: str | Path | None = None) -> Path:
    if path is not None:
        return Path(path).expanduser().resolve()
    root(required=True)
    return location("oc.object-db").path


def connect(path: str | Path | None = None) -> sqlite3.Connection:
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
                    connection.executescript(HANDS_SCHEMA_SQL)
                    _INITIALIZED.add(resolved)
    except Exception:
        connection.close()
        raise
    return connection


@contextlib.contextmanager
def immediate_transaction(connection: sqlite3.Connection):
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield connection
    except Exception:
        connection.rollback()
        raise
    else:
        connection.commit()


__all__ = ["HANDS_SCHEMA_SQL", "connect", "immediate_transaction", "object_db_path"]
