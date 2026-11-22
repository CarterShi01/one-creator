"""The applied work.planning.v2 migration; retired.drop.v9 later drops both tables.

Plan receipts and change evidence had no reader (round two, 02-27). The
migration text stays because the ledger is append-only.
"""

from __future__ import annotations


# ADR 0156: Plans and change evidence may concern Tasks without a Project, and
# both are looked up by their global keys.  The ``work.planning.v1`` tables are
# rebuilt with every row copied.  A plan digest already covers its Project.
WORK_PLANNING_V2_SQL = """
CREATE TABLE work_plan_commit_receipt_next (
  receipt_id   TEXT PRIMARY KEY,
  project      TEXT,
  plan_digest  TEXT NOT NULL UNIQUE,
  committed_at TEXT NOT NULL,
  doc          TEXT NOT NULL
);
INSERT INTO work_plan_commit_receipt_next SELECT receipt_id, project, plan_digest,
  committed_at, doc FROM work_plan_commit_receipt;

CREATE TABLE work_plan_change_evidence_next (
  seq         INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id    TEXT NOT NULL UNIQUE,
  project     TEXT,
  task_id     TEXT NOT NULL,
  kind        TEXT NOT NULL,
  occurred_at TEXT NOT NULL,
  doc         TEXT NOT NULL
);
INSERT INTO work_plan_change_evidence_next SELECT seq, event_id, project, task_id, kind,
  occurred_at, doc FROM work_plan_change_evidence;

DELETE FROM sqlite_sequence WHERE name = 'work_plan_change_evidence_next';
INSERT INTO sqlite_sequence(name, seq)
  SELECT name || '_next', seq FROM sqlite_sequence WHERE name = 'work_plan_change_evidence';

DROP TABLE work_plan_commit_receipt;
DROP TABLE work_plan_change_evidence;
ALTER TABLE work_plan_commit_receipt_next RENAME TO work_plan_commit_receipt;
ALTER TABLE work_plan_change_evidence_next RENAME TO work_plan_change_evidence;

CREATE INDEX ix_work_plan_receipt_project
  ON work_plan_commit_receipt(project, committed_at DESC);
CREATE INDEX ix_work_plan_change_task
  ON work_plan_change_evidence(task_id, seq DESC);
"""


__all__ = ["WORK_PLANNING_V2_SQL"]
