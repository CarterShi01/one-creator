"""Object DB store for a person's schedules and what became of each due slot."""

from __future__ import annotations

import json

from oc_app.bootstrap.storage import repository_factory
from storage.relational import SQLiteFactory, SQLiteRepository

from ..api import ScheduleConflict

#: Appended to the single migration tail (``oc_app.bootstrap.retired_schemas``).
SCHEDULES_SQL = """
CREATE TABLE IF NOT EXISTS automation_schedule (
  schedule_id   TEXT PRIMARY KEY,
  principal_ref TEXT NOT NULL,
  state         TEXT NOT NULL CHECK(state IN ('on','paused')),
  next_due_at   TEXT,
  revision      INTEGER NOT NULL CHECK(revision>=1),
  doc           TEXT NOT NULL CHECK(json_valid(doc))
);
CREATE INDEX IF NOT EXISTS ix_automation_schedule_due
  ON automation_schedule(principal_ref, state, next_due_at);

CREATE TABLE IF NOT EXISTS automation_schedule_run (
  schedule_id   TEXT NOT NULL,
  slot          TEXT NOT NULL,
  principal_ref TEXT NOT NULL,
  outcome       TEXT NOT NULL,
  settled_at    TEXT NOT NULL,
  doc           TEXT NOT NULL CHECK(json_valid(doc)),
  PRIMARY KEY(schedule_id, slot)
);
CREATE INDEX IF NOT EXISTS ix_automation_schedule_run_time
  ON automation_schedule_run(principal_ref, settled_at);

"""


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class SqlScheduleRepository(SQLiteRepository):
    def __init__(self, path=None, *, factory: SQLiteFactory | None = None, connection=None) -> None:
        super().__init__(factory=repository_factory(path, factory=factory), connection=connection)

    # -------------------------------------------------------------- schedule
    def schedules(self, principal_ref: str) -> list[dict]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM automation_schedule WHERE principal_ref=? ORDER BY schedule_id",
                (principal_ref,),
            ).fetchall()
        return [json.loads(row["doc"]) for row in rows]

    def schedule(self, principal_ref: str, schedule_id: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM automation_schedule WHERE principal_ref=? AND schedule_id=?",
                (principal_ref, schedule_id),
            ).fetchone()
        return json.loads(row["doc"]) if row is not None else None

    def due(self, principal_ref: str, now: str) -> list[dict]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM automation_schedule WHERE principal_ref=? AND state='on' "
                "AND next_due_at IS NOT NULL AND next_due_at<=? ORDER BY next_due_at",
                (principal_ref, now),
            ).fetchall()
        return [json.loads(row["doc"]) for row in rows]

    def next_due_at(self, principal_ref: str) -> str | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT MIN(next_due_at) AS due FROM automation_schedule "
                "WHERE principal_ref=? AND state='on' AND next_due_at IS NOT NULL",
                (principal_ref,),
            ).fetchone()
        return row["due"] if row is not None else None

    def save(self, schedule: dict, *, expected_revision: int | None = None) -> dict:
        with self._write() as connection:
            row = connection.execute(
                "SELECT revision FROM automation_schedule WHERE schedule_id=?",
                (schedule["schedule_id"],),
            ).fetchone()
            current = int(row["revision"]) if row is not None else 0
            if expected_revision is not None and current != int(expected_revision):
                raise ScheduleConflict("the schedule changed; read it again")
            connection.execute(
                "INSERT INTO automation_schedule(schedule_id,principal_ref,state,next_due_at,"
                "revision,doc) VALUES(?,?,?,?,?,?) ON CONFLICT(schedule_id) DO UPDATE SET "
                "state=excluded.state,next_due_at=excluded.next_due_at,"
                "revision=excluded.revision,doc=excluded.doc",
                (schedule["schedule_id"], schedule["principal_ref"], schedule["state"],
                 schedule.get("next_due_at"), schedule["revision"], _json(schedule)),
            )
        return schedule

    def delete(self, principal_ref: str, schedule_id: str) -> bool:
        with self._write() as connection:
            count = connection.execute(
                "DELETE FROM automation_schedule WHERE principal_ref=? AND schedule_id=?",
                (principal_ref, schedule_id),
            ).rowcount
        return count == 1

    # ------------------------------------------------------------------ runs
    def add_run(self, run: dict) -> bool:
        """Record one due slot; ``False`` when that slot was already settled."""

        with self._write() as connection:
            count = connection.execute(
                "INSERT OR IGNORE INTO automation_schedule_run(schedule_id,slot,principal_ref,"
                "outcome,settled_at,doc) VALUES(?,?,?,?,?,?)",
                (run["schedule_id"], run["slot"], run["principal_ref"], run["outcome"],
                 run["settled_at"], _json(run)),
            ).rowcount
        return count == 1

    def save_run(self, run: dict) -> None:
        with self._write() as connection:
            connection.execute(
                "UPDATE automation_schedule_run SET outcome=?,doc=? WHERE schedule_id=? AND slot=?",
                (run["outcome"], _json(run), run["schedule_id"], run["slot"]),
            )

    def runs(self, principal_ref: str, schedule_id: str = "", *, limit: int = 20) -> list[dict]:
        bounded = max(1, min(int(limit), 200))
        with self._read() as connection:
            if schedule_id:
                rows = connection.execute(
                    "SELECT doc FROM automation_schedule_run WHERE principal_ref=? AND "
                    "schedule_id=? ORDER BY slot DESC LIMIT ?",
                    (principal_ref, schedule_id, bounded),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT doc FROM automation_schedule_run WHERE principal_ref=? "
                    "ORDER BY settled_at DESC LIMIT ?", (principal_ref, bounded),
                ).fetchall()
        return [json.loads(row["doc"]) for row in rows]

    def run(self, principal_ref: str, schedule_id: str, slot: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM automation_schedule_run WHERE principal_ref=? AND schedule_id=? "
                "AND slot=?", (principal_ref, schedule_id, slot),
            ).fetchone()
        return json.loads(row["doc"]) if row is not None else None

    def run_for_task(self, principal_ref: str, task_ref: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM automation_schedule_run WHERE principal_ref=? AND "
                "json_extract(doc,'$.task_ref')=? LIMIT 1", (principal_ref, task_ref),
            ).fetchone()
        return json.loads(row["doc"]) if row is not None else None

    def runs_since(self, principal_ref: str, schedule_id: str, since: str) -> int:
        with self._read() as connection:
            row = connection.execute(
                "SELECT count(*) AS n FROM automation_schedule_run WHERE principal_ref=? AND "
                "schedule_id=? AND settled_at>=? AND outcome='task'",
                (principal_ref, schedule_id, since),
            ).fetchone()
        return int(row["n"])


__all__ = ["SCHEDULES_SQL", "SqlScheduleRepository"]
