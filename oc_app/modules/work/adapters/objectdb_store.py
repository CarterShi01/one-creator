"""Object DB Work authority: Tasks, dependencies and comments in OC's SQLite.

This replaces the external Kanboard service for a native Instance.  It keeps
Kanboard's observable contract (the :class:`WorkStore` port and the shared
Task projection): global integer Task ids, an "is blocked by" dependency set,
archive-not-delete, author-attributed comments, and a ``revision`` token that
is both an optimistic-concurrency guard and a recency order.  Revisions come
from one Instance-wide logical clock so sorting by revision still means
"most recently changed first", exactly as Kanboard's modification time did.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from oc_app.bootstrap.storage import repository_factory
from storage.relational import SQLiteFactory, SQLiteRepository

from ..domain import WorkConflictError
from .projection import STATUSES, board_for, owned_metadata, task_document

WORK_TASKS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS work_board (
  project     TEXT PRIMARY KEY,
  created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS work_task (
  task_id          INTEGER PRIMARY KEY AUTOINCREMENT,
  project          TEXT NOT NULL REFERENCES work_board(project),
  title            TEXT NOT NULL,
  description      TEXT NOT NULL,
  status           TEXT NOT NULL CHECK (status IN ('todo','running','blocked','done')),
  active           INTEGER NOT NULL CHECK (active IN (0, 1)),
  revision         INTEGER NOT NULL,
  idempotency_key  TEXT,
  metadata         TEXT NOT NULL,
  created_at       TEXT NOT NULL,
  updated_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_work_task_project ON work_task(project, active, task_id);
CREATE INDEX IF NOT EXISTS ix_work_task_idempotency ON work_task(project, idempotency_key);

CREATE TABLE IF NOT EXISTS work_task_dependency (
  task_id     INTEGER NOT NULL REFERENCES work_task(task_id),
  depends_on  INTEGER NOT NULL REFERENCES work_task(task_id),
  PRIMARY KEY (task_id, depends_on)
);

CREATE TABLE IF NOT EXISTS work_task_comment (
  comment_id  INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id     INTEGER NOT NULL REFERENCES work_task(task_id),
  author      TEXT,
  body        TEXT NOT NULL,
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_work_task_comment_task ON work_task_comment(task_id, comment_id);
"""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _task_id(value: str) -> int:
    text = str(value).strip()
    if not text.isdigit():
        raise KeyError(value)
    return int(text)


class ObjectDbWorkStore(SQLiteRepository):
    """The :class:`~oc_app.modules.work.application.ports.WorkStore` on Object DB."""

    def __init__(self, path=None, *, factory: SQLiteFactory | None = None, connection=None) -> None:
        super().__init__(factory=repository_factory(path, factory=factory), connection=connection)

    board_for = staticmethod(board_for)

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _next_revision(connection) -> int:
        row = connection.execute("SELECT COALESCE(MAX(revision), 0) + 1 AS value FROM work_task").fetchone()
        return int(row["value"])

    @staticmethod
    def _dependencies(connection, task_id: int) -> list[str]:
        return [str(row["depends_on"]) for row in connection.execute(
            "SELECT depends_on FROM work_task_dependency WHERE task_id=? ORDER BY depends_on",
            (task_id,),
        )]

    def _document(self, connection, row) -> dict:
        metadata = json.loads(row["metadata"])
        return task_document(
            project=row["project"],
            task_id=str(row["task_id"]),
            title=row["title"],
            description=row["description"],
            status=row["status"] if row["active"] else "archived",
            metadata=metadata,
            dependencies=self._dependencies(connection, int(row["task_id"])),
            revision=str(row["revision"]),
        )

    @staticmethod
    def _row(connection, project: str, task_id: int):
        return connection.execute(
            "SELECT * FROM work_task WHERE task_id=? AND project=?", (task_id, project),
        ).fetchone()

    @staticmethod
    def _verify(row, expected_revision: str | None) -> None:
        if expected_revision is not None and str(row["revision"]) != str(expected_revision):
            raise WorkConflictError(
                f"revision conflict: expected {expected_revision}, found {row['revision']}"
            )

    @staticmethod
    def _require_dependencies(connection, dependencies: list[str], *, task_id: int | None) -> list[int]:
        selected: list[int] = []
        for value in dependencies:
            dependency = _task_id(value)
            if dependency == task_id:
                raise ValueError("a Task cannot depend on itself")
            if connection.execute("SELECT 1 FROM work_task WHERE task_id=?",
                                  (dependency,)).fetchone() is None:
                raise RuntimeError(f"dependency Task {value} does not exist")
            if dependency not in selected:
                selected.append(dependency)
        return selected

    # --------------------------------------------------------------- port
    def ensure_project(self, project: str) -> dict:
        with self._write() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO work_board(project, created_at) VALUES(?, ?)",
                (project, _now()),
            )
        return {"ok": True, "project": project, "board": board_for(project)}

    def list_tasks(self, project: str, *, include_archived: bool = False) -> list[dict]:
        query = "SELECT * FROM work_task WHERE project=?"
        if not include_archived:
            query += " AND active=1"
        with self._read() as connection:
            rows = connection.execute(query + " ORDER BY active DESC, task_id", (project,)).fetchall()
            return [self._document(connection, row) for row in rows]

    def get_task(self, project: str, task_id: str) -> dict | None:
        try:
            identifier = _task_id(task_id)
        except KeyError:
            return None
        with self._read() as connection:
            row = self._row(connection, project, identifier)
            return None if row is None else self._document(connection, row)

    def create_task(self, project: str, *, title: str, description: str,
                    dependencies: list[str], metadata: dict) -> dict:
        values = owned_metadata(metadata)
        key = values.get("oc_idempotency_key") or None
        with self._write() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO work_board(project, created_at) VALUES(?, ?)",
                (project, _now()),
            )
            if key:
                existing = connection.execute(
                    "SELECT * FROM work_task WHERE project=? AND idempotency_key=? AND active=1 "
                    "ORDER BY task_id LIMIT 1", (project, key),
                ).fetchone()
                if existing is not None:
                    return {"ok": True, "deduped": True,
                            "task": self._document(connection, existing)}
            selected = self._require_dependencies(connection, list(dependencies), task_id=None)
            now = _now()
            cursor = connection.execute(
                "INSERT INTO work_task(project, title, description, status, active, revision, "
                "idempotency_key, metadata, created_at, updated_at) "
                "VALUES(?, ?, ?, 'todo', 1, ?, ?, ?, ?, ?)",
                (project, str(title), str(description or ""), self._next_revision(connection),
                 key, json.dumps(values, sort_keys=True), now, now),
            )
            task_id = int(cursor.lastrowid)
            connection.executemany(
                "INSERT INTO work_task_dependency(task_id, depends_on) VALUES(?, ?)",
                [(task_id, dependency) for dependency in selected],
            )
            row = self._row(connection, project, task_id)
            return {"ok": True, "deduped": False, "task": self._document(connection, row)}

    def update_task(self, project: str, task_id: str, *, title: str | None,
                    description: str | None, metadata: dict,
                    expected_revision: str | None) -> dict:
        identifier = _task_id(task_id)
        with self._write() as connection:
            row = self._row(connection, project, identifier)
            if row is None:
                raise KeyError(task_id)
            self._verify(row, expected_revision)
            merged = {**json.loads(row["metadata"]), **owned_metadata(metadata)}
            new_title = row["title"] if title is None else str(title)
            new_description = row["description"] if description is None else str(description)
            changed = (new_title != row["title"] or new_description != row["description"]
                       or merged != json.loads(row["metadata"]))
            if changed:
                connection.execute(
                    "UPDATE work_task SET title=?, description=?, metadata=?, idempotency_key=?, "
                    "revision=?, updated_at=? WHERE task_id=?",
                    (new_title, new_description, json.dumps(merged, sort_keys=True),
                     merged.get("oc_idempotency_key") or None,
                     self._next_revision(connection), _now(), identifier),
                )
                row = self._row(connection, project, identifier)
            return {"ok": True, "task": self._document(connection, row)}

    def move_task(self, project: str, task_id: str, *, status: str,
                  expected_revision: str | None) -> dict:
        if status not in STATUSES:
            raise ValueError(f"unknown Task status: {status}")
        identifier = _task_id(task_id)
        with self._write() as connection:
            row = self._row(connection, project, identifier)
            if row is None:
                raise KeyError(task_id)
            self._verify(row, expected_revision)
            if row["status"] != status:
                connection.execute(
                    "UPDATE work_task SET status=?, revision=?, updated_at=? WHERE task_id=?",
                    (status, self._next_revision(connection), _now(), identifier),
                )
                row = self._row(connection, project, identifier)
            return {"ok": True, "task": self._document(connection, row)}

    def replace_dependencies(self, project: str, task_id: str,
                             dependencies: list[str]) -> dict:
        identifier = _task_id(task_id)
        with self._write() as connection:
            row = self._row(connection, project, identifier)
            if row is None:
                raise KeyError(task_id)
            selected = self._require_dependencies(connection, list(dependencies),
                                                  task_id=identifier)
            current = {int(value) for value in self._dependencies(connection, identifier)}
            if current != set(selected):
                connection.execute("DELETE FROM work_task_dependency WHERE task_id=?", (identifier,))
                connection.executemany(
                    "INSERT INTO work_task_dependency(task_id, depends_on) VALUES(?, ?)",
                    [(identifier, dependency) for dependency in selected],
                )
                connection.execute(
                    "UPDATE work_task SET revision=?, updated_at=? WHERE task_id=?",
                    (self._next_revision(connection), _now(), identifier),
                )
                row = self._row(connection, project, identifier)
            return {"ok": True, "task": self._document(connection, row)}

    def archive_task(self, project: str, task_id: str) -> dict:
        identifier = _task_id(task_id)
        with self._write() as connection:
            row = self._row(connection, project, identifier)
            if row is None:
                raise KeyError(task_id)
            if row["active"]:
                connection.execute(
                    "UPDATE work_task SET active=0, revision=?, updated_at=? WHERE task_id=?",
                    (self._next_revision(connection), _now(), identifier),
                )
        return {"ok": True, "task_id": str(task_id), "status": "archived"}

    def add_comment(self, project: str, task_id: str, body: str, author: str) -> dict:
        identifier = _task_id(task_id)
        with self._write() as connection:
            if self._row(connection, project, identifier) is None:
                raise KeyError(task_id)
            cursor = connection.execute(
                "INSERT INTO work_task_comment(task_id, author, body, created_at) VALUES(?, ?, ?, ?)",
                (identifier, author, str(body), _now()),
            )
            return {"ok": True, "comment_id": str(cursor.lastrowid)}

    def list_comments(self, project: str, task_id: str) -> list[dict]:
        identifier = _task_id(task_id)
        with self._read() as connection:
            if self._row(connection, project, identifier) is None:
                raise KeyError(task_id)
            rows = connection.execute(
                "SELECT * FROM work_task_comment WHERE task_id=? ORDER BY comment_id",
                (identifier,),
            ).fetchall()
        return [{
            "comment_id": str(row["comment_id"]),
            "author": row["author"],
            "body": row["body"],
            "created_at": row["created_at"],
        } for row in rows]

    # ------------------------------------------------------------ import
    def import_task(self, *, project: str, task_id: int, title: str, description: str,
                    status: str, active: bool, revision: int, metadata: dict,
                    dependencies: list[int], comments: list[dict]) -> bool:
        """Insert one Task with its original id (Kanboard migration only)."""
        values = owned_metadata(metadata)
        with self._write() as connection:
            if connection.execute("SELECT 1 FROM work_task WHERE task_id=?",
                                  (task_id,)).fetchone() is not None:
                return False
            connection.execute(
                "INSERT OR IGNORE INTO work_board(project, created_at) VALUES(?, ?)",
                (project, _now()),
            )
            now = _now()
            connection.execute(
                "INSERT INTO work_task(task_id, project, title, description, status, active, "
                "revision, idempotency_key, metadata, created_at, updated_at) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (task_id, project, title, description, status, 1 if active else 0, revision,
                 values.get("oc_idempotency_key") or None, json.dumps(values, sort_keys=True),
                 now, now),
            )
            for comment in comments:
                connection.execute(
                    "INSERT INTO work_task_comment(task_id, author, body, created_at) "
                    "VALUES(?, ?, ?, ?)",
                    (task_id, comment.get("author"), str(comment.get("body") or ""),
                     comment.get("created_at") or now),
                )
        return True

    def import_dependencies(self, task_id: int, dependencies: list[int]) -> None:
        with self._write() as connection:
            connection.executemany(
                "INSERT OR IGNORE INTO work_task_dependency(task_id, depends_on) VALUES(?, ?)",
                [(task_id, dependency) for dependency in dependencies
                 if connection.execute("SELECT 1 FROM work_task WHERE task_id=?",
                                       (dependency,)).fetchone() is not None],
            )


__all__ = ["ObjectDbWorkStore", "WORK_TASKS_SCHEMA_SQL"]
