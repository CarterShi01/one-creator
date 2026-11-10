"""Append-only Object DB evidence for accepted Plans and later graph changes."""

from __future__ import annotations

import json

from storage.relational import SQLiteFactory, SQLiteRepository
from oc_app.bootstrap.storage import repository_factory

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


class ObjectDbPlanReceiptRepository(SQLiteRepository):
    def __init__(self, path=None, *, factory: SQLiteFactory | None = None, connection=None) -> None:
        super().__init__(factory=repository_factory(path, factory=factory), connection=connection)

    @staticmethod
    def _encoded(document: dict) -> str:
        return json.dumps(document, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":"))

    def append_commit(self, receipt: dict) -> dict:
        encoded = self._encoded(receipt)
        with self._write() as connection:
            existing = connection.execute(
                "SELECT doc FROM work_plan_commit_receipt WHERE plan_digest=?",
                (receipt["plan_digest"],),
            ).fetchone()
            if existing is not None:
                existing_doc = json.loads(existing["doc"])
                return {"ref": f"work-plan://{existing_doc['receipt_id']}",
                        "receipt": existing_doc, "deduped": True}
            connection.execute(
                "INSERT INTO work_plan_commit_receipt(receipt_id,project,plan_digest,committed_at,doc) VALUES(?,?,?,?,?)",
                (receipt["receipt_id"], receipt["project"], receipt["plan_digest"],
                 receipt["committed_at"], encoded),
            )
        return {"ref": f"work-plan://{receipt['receipt_id']}",
                "receipt": receipt, "deduped": False}

    def append_change(self, event: dict) -> dict:
        encoded = self._encoded(event)
        with self._write() as connection:
            existing = connection.execute(
                "SELECT doc FROM work_plan_change_evidence WHERE event_id=?",
                (event["event_id"],),
            ).fetchone()
            if existing is not None:
                if existing["doc"] != encoded:
                    raise ValueError("work change event id already has different content")
                return {"ref": f"work-change://{event['event_id']}",
                        "event": event, "deduped": True}
            connection.execute(
                "INSERT INTO work_plan_change_evidence(event_id,project,task_id,kind,occurred_at,doc) VALUES(?,?,?,?,?,?)",
                (event["event_id"], event["project"], event["task_id"],
                 event["kind"], event["occurred_at"], encoded),
            )
        return {"ref": f"work-change://{event['event_id']}",
                "event": event, "deduped": False}

    def get_commit(self, plan_digest: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM work_plan_commit_receipt WHERE plan_digest=?",
                (plan_digest,),
            ).fetchone()
        return json.loads(row["doc"]) if row is not None else None

    def list_changes(self, task_id: str, limit: int = 200) -> list[dict]:
        bounded = max(1, min(int(limit), 500))
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM work_plan_change_evidence WHERE task_id=? ORDER BY seq DESC LIMIT ?",
                (task_id, bounded),
            ).fetchall()
        return [json.loads(row["doc"]) for row in rows]


__all__ = ["ObjectDbPlanReceiptRepository", "WORK_PLANNING_V2_SQL"]