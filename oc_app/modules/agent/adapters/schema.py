"""Append-only Object DB contribution for Agent sessions (formerly Source Reconciliation).

The migration keeps its id and owner, ``reconciliation.v1`` / ``reconciliation``:
both are in every installed ledger and frozen in migration-identities.json.
"""

from storage.migrations import Migration


# reconcile_binding and reconcile_coverage are retired by ``retired.drop.v5``
# (round one, D5), which also rebuilds the run tables without ``binding_ref``.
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


# Runs the knowledge-sync bindings created, runs that asked for a retired
# schedule, and ``needs_rebase`` runs (never written) are not carried over; the
# rest lose the retired keys. Children are dropped first so no cascade fires,
# and the renames rewrite the plan/receipt foreign keys to the new run table.
RETIRE_BINDING_AND_COVERAGE_SQL = """
CREATE TABLE reconcile_run_next (
  run_ref TEXT PRIMARY KEY,
  owner_ref TEXT NOT NULL,
  idempotency_key TEXT NOT NULL,
  state TEXT NOT NULL,
  revision INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  doc TEXT NOT NULL CHECK(json_valid(doc)),
  UNIQUE(owner_ref,idempotency_key)
);
INSERT INTO reconcile_run_next
  SELECT run_ref, owner_ref, idempotency_key, state, revision, created_at, updated_at,
         json_remove(doc, '$.binding_ref', '$.target_policy.schedule_candidate',
                     '$.scope.coverage')
  FROM reconcile_run
  WHERE binding_ref IS NULL AND state <> 'needs_rebase'
    AND json_extract(doc, '$.target_policy.schedule_candidate') IS NULL;
CREATE TABLE reconcile_plan_next (
  run_ref TEXT NOT NULL,
  plan_digest TEXT NOT NULL,
  created_at TEXT NOT NULL,
  doc TEXT NOT NULL CHECK(json_valid(doc)),
  PRIMARY KEY(run_ref,plan_digest),
  FOREIGN KEY(run_ref) REFERENCES reconcile_run_next(run_ref) ON DELETE CASCADE
);
INSERT INTO reconcile_plan_next SELECT run_ref, plan_digest, created_at, doc
  FROM reconcile_plan WHERE run_ref IN (SELECT run_ref FROM reconcile_run_next);
CREATE TABLE reconcile_operation_receipt_next (
  run_ref TEXT NOT NULL,
  operation_id TEXT NOT NULL,
  outcome TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  doc TEXT NOT NULL CHECK(json_valid(doc)),
  PRIMARY KEY(run_ref,operation_id),
  FOREIGN KEY(run_ref) REFERENCES reconcile_run_next(run_ref) ON DELETE CASCADE
);
INSERT INTO reconcile_operation_receipt_next
  SELECT run_ref, operation_id, outcome, updated_at, doc FROM reconcile_operation_receipt
  WHERE run_ref IN (SELECT run_ref FROM reconcile_run_next);
DROP TABLE reconcile_operation_receipt;
DROP TABLE reconcile_plan;
DROP TABLE reconcile_run;
ALTER TABLE reconcile_run_next RENAME TO reconcile_run;
ALTER TABLE reconcile_plan_next RENAME TO reconcile_plan;
ALTER TABLE reconcile_operation_receipt_next RENAME TO reconcile_operation_receipt;
CREATE INDEX ix_reconcile_run_owner
  ON reconcile_run(owner_ref,state,updated_at DESC);
"""


def schema_contributions() -> tuple[Migration, ...]:
    # This owner is appended after the complete production prefix.
    return (Migration(
        "reconciliation.v1", "reconciliation", 1, SQL,
        ("account.v4",),
    ),)


__all__ = ["RETIRE_BINDING_AND_COVERAGE_SQL", "schema_contributions"]
