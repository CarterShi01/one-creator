"""Object DB store for Task leases, their timeline, dispatch pause and Agent presence.

Every record is keyed by the global Task id; ``project`` is the Task's
optional Project, kept so dispatch can be read and paused per Project.  The
schema below is the frozen ``work.leases.v1``; ``work.tasks.v2`` rebuilds it
(see ``objectdb_store``).  A lease row is one Agent's exclusive hold on one Task.  ``is_open`` is ``1``
while the hold is live and ``NULL`` afterwards, so the ``UNIQUE(task_id,
is_open)`` constraint admits any number of finished holds but only one live
hold per Task.  ``unsettled`` is ``1`` while a closed lease still owes its Task
a move off ``running``.  The lease token is never stored, only its SHA-256.
"""

from __future__ import annotations

import json
import sqlite3

from oc_app.bootstrap.storage import repository_factory
from storage.relational import SQLiteFactory, SQLiteRepository

from ..domain import LeaseConflict
from ..policies.task_lease import EVENT_KINDS, OPEN_STATES

WORK_LEASES_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS work_task_lease (
  lease_id    TEXT PRIMARY KEY,
  project     TEXT NOT NULL REFERENCES work_board(project),
  task_id     INTEGER NOT NULL REFERENCES work_task(task_id),
  attempt_no  INTEGER NOT NULL,
  state       TEXT NOT NULL CHECK (state IN
              ('active','waiting_human','succeeded','released','expired','revoked')),
  is_open     INTEGER CHECK (is_open IS NULL OR is_open = 1),
  unsettled   INTEGER CHECK (unsettled IS NULL OR unsettled = 1),
  token_hash  TEXT NOT NULL UNIQUE,
  holder_key  TEXT NOT NULL,
  expires_at  TEXT NOT NULL,
  revision    INTEGER NOT NULL,
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL,
  doc         TEXT NOT NULL,
  UNIQUE(project, task_id, attempt_no),
  UNIQUE(task_id, is_open)
);
CREATE INDEX IF NOT EXISTS ix_work_task_lease_expiry ON work_task_lease(is_open, expires_at);
CREATE INDEX IF NOT EXISTS ix_work_task_lease_holder ON work_task_lease(holder_key, is_open);
CREATE INDEX IF NOT EXISTS ix_work_task_lease_unsettled ON work_task_lease(unsettled, updated_at);

CREATE TABLE IF NOT EXISTS work_task_lease_event (
  event_id    INTEGER PRIMARY KEY AUTOINCREMENT,
  lease_id    TEXT NOT NULL REFERENCES work_task_lease(lease_id),
  project     TEXT NOT NULL,
  task_id     INTEGER NOT NULL,
  kind        TEXT NOT NULL,
  actor       TEXT NOT NULL,
  summary     TEXT NOT NULL,
  doc         TEXT NOT NULL,
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_work_task_lease_event_task
  ON work_task_lease_event(project, task_id, event_id);

CREATE TABLE IF NOT EXISTS work_task_offer (
  project     TEXT NOT NULL,
  task_id     INTEGER NOT NULL,
  offered_at  TEXT NOT NULL,
  PRIMARY KEY (project, task_id)
);

CREATE TABLE IF NOT EXISTS work_dispatch_control (
  scope       TEXT PRIMARY KEY,
  paused      INTEGER NOT NULL CHECK (paused IN (0, 1)),
  revision    INTEGER NOT NULL,
  note        TEXT NOT NULL,
  updated_by  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS work_agent_presence (
  agent_key     TEXT PRIMARY KEY,
  principal     TEXT NOT NULL,
  last_seen_at  TEXT NOT NULL,
  doc           TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_work_agent_presence_principal
  ON work_agent_presence(principal, last_seen_at DESC);
"""


def _task_id(value: object) -> int:
    text = str(value).strip()
    if not text.isdigit():
        raise KeyError(value)
    return int(text)


def _encode(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class ObjectDbLeaseRepository(SQLiteRepository):
    def __init__(self, path=None, *, factory: SQLiteFactory | None = None, connection=None) -> None:
        super().__init__(factory=repository_factory(path, factory=factory), connection=connection)

    # ------------------------------------------------------------- leases
    @staticmethod
    def _lease(row) -> dict:
        value = json.loads(row["doc"])
        value["revision"] = int(row["revision"])
        return value

    def create(self, lease: dict, token_hash: str) -> dict:
        """Insert a live hold; the attempt number is assigned in this transaction."""

        task_id = _task_id(lease["task_id"])
        try:
            with self._write() as connection:
                row = connection.execute(
                    "SELECT COALESCE(MAX(attempt_no), 0) + 1 AS value FROM work_task_lease "
                    "WHERE task_id=?", (task_id,),
                ).fetchone()
                created = {**lease, "attempt_no": int(row["value"]), "revision": 1}
                connection.execute(
                    "INSERT INTO work_task_lease(lease_id, project, task_id, attempt_no, state, "
                    "is_open, token_hash, holder_key, expires_at, revision, created_at, "
                    "updated_at, doc) VALUES(?, ?, ?, ?, ?, 1, ?, ?, ?, 1, ?, ?, ?)",
                    (created["lease_id"], created["project"], task_id, created["attempt_no"],
                     created["state"], token_hash, created["holder"]["key"],
                     created["expires_at"], created["created_at"], created["updated_at"],
                     _encode({k: v for k, v in created.items() if k != "revision"})),
                )
                return created
        except sqlite3.IntegrityError as error:
            raise LeaseConflict("Task is already held by another lease") from error

    def get(self, lease_id: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc, revision FROM work_task_lease WHERE lease_id=?", (str(lease_id),),
            ).fetchone()
        return self._lease(row) if row else None

    def by_token(self, token_hash: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc, revision FROM work_task_lease WHERE token_hash=?", (str(token_hash),),
            ).fetchone()
        return self._lease(row) if row else None

    def open_for_task(self, task_id: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc, revision FROM work_task_lease WHERE task_id=? AND is_open=1",
                (_task_id(task_id),),
            ).fetchone()
        return self._lease(row) if row else None

    def history(self, task_id: str, *, limit: int = 20) -> list[dict]:
        """Every hold on one Task, newest first."""

        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc, revision FROM work_task_lease WHERE task_id=? "
                "ORDER BY attempt_no DESC LIMIT ?",
                (_task_id(task_id), max(1, min(int(limit), 200))),
            ).fetchall()
        return [self._lease(row) for row in rows]

    def save(self, lease: dict, *, expected_revision: int) -> dict:
        """Replace one lease under optimistic concurrency."""

        is_open = 1 if lease["state"] in OPEN_STATES else None
        unsettled = 1 if (lease.get("give_back") or {}).get("state") == "pending" else None
        updated = {**lease, "revision": int(expected_revision) + 1}
        try:
            with self._write() as connection:
                result = connection.execute(
                    "UPDATE work_task_lease SET state=?, is_open=?, unsettled=?, expires_at=?, "
                    "revision=?, updated_at=?, doc=? WHERE lease_id=? AND revision=?",
                    (updated["state"], is_open, unsettled, updated["expires_at"],
                     updated["revision"],
                     updated["updated_at"],
                     _encode({k: v for k, v in updated.items() if k != "revision"}),
                     updated["lease_id"], int(expected_revision)),
                )
                if result.rowcount != 1:
                    raise LeaseConflict("lease changed concurrently")
        except sqlite3.IntegrityError as error:
            raise LeaseConflict("Task is already held by another lease") from error
        return updated

    def open_expired(self, now: str, *, limit: int = 200) -> list[dict]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc, revision FROM work_task_lease WHERE is_open=1 AND expires_at<=? "
                "ORDER BY expires_at LIMIT ?", (str(now), max(1, min(int(limit), 500))),
            ).fetchall()
        return [self._lease(row) for row in rows]

    def unsettled(self, *, limit: int = 200) -> list[dict]:
        """Closed leases whose Task has not yet been given back to the board."""

        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc, revision FROM work_task_lease WHERE unsettled=1 "
                "ORDER BY updated_at LIMIT ?", (max(1, min(int(limit), 500)),),
            ).fetchall()
        return [self._lease(row) for row in rows]

    def open_for_holder(self, holder_key: str) -> list[dict]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc, revision FROM work_task_lease WHERE holder_key=? AND is_open=1 "
                "ORDER BY created_at", (str(holder_key),),
            ).fetchall()
        return [self._lease(row) for row in rows]

    def open_all(self, projects: tuple[str | None, ...] | None = None, *,
                 limit: int = 500) -> list[dict]:
        """Live holds, optionally only on Tasks of *projects* (``None`` = no Project)."""

        if projects is not None and not projects:
            return []
        clause, values = "", []
        if projects is not None:
            clause = " AND (" + " OR ".join("project IS ?" for _ in projects) + ")"
            values.extend(projects)
        values.append(max(1, min(int(limit), 1000)))
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc, revision FROM work_task_lease WHERE is_open=1" + clause
                + " ORDER BY created_at LIMIT ?", values,
            ).fetchall()
        return [self._lease(row) for row in rows]

    # ------------------------------------------------------------- events
    def append_event(self, lease: dict, kind: str, *, actor: str, summary: str,
                     detail: dict | None = None, at: str) -> dict:
        if kind not in EVENT_KINDS:
            raise ValueError(f"unknown lease event kind: {kind}")
        with self._write() as connection:
            cursor = connection.execute(
                "INSERT INTO work_task_lease_event(lease_id, project, task_id, kind, actor, "
                "summary, doc, created_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                (lease["lease_id"], lease["project"], _task_id(lease["task_id"]), str(kind),
                 str(actor), str(summary), _encode(detail or {}), str(at)),
            )
            return {"event_id": int(cursor.lastrowid), "kind": kind, "created_at": at}

    def events(self, task_id: str, *, limit: int = 200) -> list[dict]:
        """The Task's timeline, oldest first, bounded to the most recent rows."""

        with self._read() as connection:
            rows = connection.execute(
                "SELECT * FROM (SELECT event_id, lease_id, kind, actor, summary, doc, created_at "
                "FROM work_task_lease_event WHERE task_id=? "
                "ORDER BY event_id DESC LIMIT ?) ORDER BY event_id",
                (_task_id(task_id), max(1, min(int(limit), 500))),
            ).fetchall()
        return [{
            "event_id": int(row["event_id"]), "lease_id": row["lease_id"],
            "kind": row["kind"], "actor": row["actor"], "summary": row["summary"],
            "detail": json.loads(row["doc"]), "created_at": row["created_at"],
        } for row in rows]

    # ------------------------------------------------------------- offers
    def sync_offers(self, project: str | None, task_ids: list[str], *,
                    at: str) -> tuple[dict[str, str], list[str]]:
        """Make the offer set of one scope equal *task_ids*; keep the first-offered instant.

        The scope is one Project, or ``None`` for Tasks without a Project.
        Returns the current offers and the Task ids that just left the set.
        """

        wanted = {_task_id(value) for value in task_ids}
        with self._write() as connection:
            rows = connection.execute(
                "SELECT task_id, offered_at FROM work_task_offer WHERE project IS ?",
                (project,),
            ).fetchall()
            current = {int(row["task_id"]): row["offered_at"] for row in rows}
            dropped = sorted(set(current) - wanted)
            for stale in dropped:
                connection.execute("DELETE FROM work_task_offer WHERE task_id=?", (stale,))
            for fresh in wanted - set(current):
                connection.execute(
                    "INSERT INTO work_task_offer(task_id, project, offered_at) VALUES(?, ?, ?) "
                    "ON CONFLICT(task_id) DO UPDATE SET project=excluded.project, "
                    "offered_at=excluded.offered_at",
                    (fresh, project, str(at)),
                )
                current[fresh] = str(at)
        return ({str(task_id): current[task_id] for task_id in sorted(wanted)},
                [str(task_id) for task_id in dropped])

    # ------------------------------------------------------------ control
    def control(self, scope: str) -> dict:
        with self._read() as connection:
            row = connection.execute(
                "SELECT * FROM work_dispatch_control WHERE scope=?", (str(scope),),
            ).fetchone()
        if row is None:
            return {"scope": scope, "paused": False, "revision": 0, "note": "",
                    "updated_by": None, "updated_at": None}
        return {"scope": row["scope"], "paused": bool(row["paused"]),
                "revision": int(row["revision"]), "note": row["note"],
                "updated_by": row["updated_by"], "updated_at": row["updated_at"]}

    def set_control(self, scope: str, *, paused: bool, note: str, actor: str, at: str) -> dict:
        with self._write() as connection:
            row = connection.execute(
                "SELECT revision FROM work_dispatch_control WHERE scope=?", (str(scope),),
            ).fetchone()
            revision = (int(row["revision"]) if row else 0) + 1
            connection.execute(
                "INSERT INTO work_dispatch_control(scope, paused, revision, note, updated_by, "
                "updated_at) VALUES(?, ?, ?, ?, ?, ?) ON CONFLICT(scope) DO UPDATE SET "
                "paused=excluded.paused, revision=excluded.revision, note=excluded.note, "
                "updated_by=excluded.updated_by, updated_at=excluded.updated_at",
                (str(scope), 1 if paused else 0, revision, str(note), str(actor), str(at)),
            )
        return {"scope": scope, "paused": bool(paused), "revision": revision, "note": note,
                "updated_by": actor, "updated_at": at}

    # ----------------------------------------------------------- presence
    def presence(self, agent_key: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM work_agent_presence WHERE agent_key=?", (str(agent_key),),
            ).fetchone()
        return json.loads(row["doc"]) if row else None

    def save_presence(self, presence: dict) -> dict:
        with self._write() as connection:
            connection.execute(
                "INSERT INTO work_agent_presence(agent_key, principal, last_seen_at, doc) "
                "VALUES(?, ?, ?, ?) ON CONFLICT(agent_key) DO UPDATE SET "
                "principal=excluded.principal, last_seen_at=excluded.last_seen_at, "
                "doc=excluded.doc",
                (presence["agent_key"], presence["principal"], presence["last_seen_at"],
                 _encode(presence)),
            )
        return presence

    def presences(self, principal: str, *, limit: int = 100) -> list[dict]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM work_agent_presence WHERE principal=? "
                "ORDER BY last_seen_at DESC LIMIT ?",
                (str(principal), max(1, min(int(limit), 200))),
            ).fetchall()
        return [json.loads(row["doc"]) for row in rows]

    def delete_presence(self, agent_key: str) -> None:
        with self._write() as connection:
            connection.execute("DELETE FROM work_agent_presence WHERE agent_key=?",
                               (str(agent_key),))


__all__ = ["LeaseConflict", "ObjectDbLeaseRepository", "WORK_LEASES_SCHEMA_SQL"]
