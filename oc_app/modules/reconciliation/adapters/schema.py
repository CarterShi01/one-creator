"""Append-only Object DB contribution for Source Reconciliation."""

from storage.migrations import Migration


SQL = """
CREATE TABLE reconcile_binding (
  binding_ref TEXT PRIMARY KEY,
  owner_ref TEXT NOT NULL,
  state TEXT NOT NULL,
  revision INTEGER NOT NULL,
  updated_at TEXT NOT NULL,
  doc TEXT NOT NULL CHECK(json_valid(doc))
);
CREATE INDEX ix_reconcile_binding_owner
  ON reconcile_binding(owner_ref,state,updated_at DESC);
CREATE TABLE reconcile_coverage (
  owner_ref TEXT NOT NULL,
  source_ref TEXT NOT NULL,
  source_epoch TEXT NOT NULL,
  revision INTEGER NOT NULL,
  updated_at TEXT NOT NULL,
  doc TEXT NOT NULL CHECK(json_valid(doc)),
  PRIMARY KEY(owner_ref,source_ref)
);
CREATE TABLE reconcile_run (
  run_ref TEXT PRIMARY KEY,
  owner_ref TEXT NOT NULL,
  binding_ref TEXT,
  idempotency_key TEXT NOT NULL,
  state TEXT NOT NULL,
  revision INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  doc TEXT NOT NULL CHECK(json_valid(doc)),
  UNIQUE(owner_ref,idempotency_key),
  FOREIGN KEY(binding_ref) REFERENCES reconcile_binding(binding_ref)
);
CREATE INDEX ix_reconcile_run_owner
  ON reconcile_run(owner_ref,state,updated_at DESC);
CREATE TABLE reconcile_plan (
  run_ref TEXT NOT NULL,
  plan_digest TEXT NOT NULL,
  created_at TEXT NOT NULL,
  doc TEXT NOT NULL CHECK(json_valid(doc)),
  PRIMARY KEY(run_ref,plan_digest),
  FOREIGN KEY(run_ref) REFERENCES reconcile_run(run_ref) ON DELETE CASCADE
);
CREATE TABLE reconcile_operation_receipt (
  run_ref TEXT NOT NULL,
  operation_id TEXT NOT NULL,
  outcome TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  doc TEXT NOT NULL CHECK(json_valid(doc)),
  PRIMARY KEY(run_ref,operation_id),
  FOREIGN KEY(run_ref) REFERENCES reconcile_run(run_ref) ON DELETE CASCADE
);
"""


def schema_contributions() -> tuple[Migration, ...]:
    # This owner is appended after the complete production prefix.
    return (Migration(
        "reconciliation.v1", "reconciliation", 1, SQL,
        ("account.v4",),
    ),)


__all__ = ["schema_contributions"]
