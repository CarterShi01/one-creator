"""Object DB Work authority: Tasks, dependencies and comments in OC's SQLite.

The :class:`WorkStore` port over OC's own database: global integer Task ids,
an optional Project per Task, a "depends on" set per Task, archive-not-delete,
author-attributed comments, and a ``revision`` token that is both an
optimistic-concurrency guard and a recency order.  Revisions come from one
Instance-wide logical clock, so sorting by revision means "most recently
changed first".
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import datetime, timezone
from contextlib import nullcontext
from functools import wraps

from oc_app.bootstrap.storage import repository_factory
from storage.relational import SQLiteFactory, SQLiteRepository

from ..domain import WorkConflictError, WorkBoundaryMigrationRequired
from .projection import STATUSES, owned_metadata, task_document

_LOG = logging.getLogger(__name__)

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

# ADR 0156: a Task's Project becomes optional and every lease record is keyed
# by the global Task id.  SQLite cannot relax NOT NULL in place and migrations
# run with foreign keys enforced, so work_task and every table that references
# it are rebuilt together, every row copied, before the old tables are
# dropped.  Renaming a rebuilt table repoints the references to it.  The
# AUTOINCREMENT high-water marks are carried over so ids are never reused.
WORK_TASKS_V2_SQL = """
CREATE TABLE work_task_next (
  task_id          INTEGER PRIMARY KEY AUTOINCREMENT,
  project          TEXT REFERENCES work_board(project),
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
INSERT INTO work_task_next SELECT task_id, project, title, description, status, active,
  revision, idempotency_key, metadata, created_at, updated_at FROM work_task;

CREATE TABLE work_task_dependency_next (
  task_id     INTEGER NOT NULL REFERENCES work_task_next(task_id),
  depends_on  INTEGER NOT NULL REFERENCES work_task_next(task_id),
  PRIMARY KEY (task_id, depends_on)
);
INSERT INTO work_task_dependency_next SELECT task_id, depends_on FROM work_task_dependency;

CREATE TABLE work_task_comment_next (
  comment_id  INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id     INTEGER NOT NULL REFERENCES work_task_next(task_id),
  author      TEXT,
  body        TEXT NOT NULL,
  created_at  TEXT NOT NULL
);
INSERT INTO work_task_comment_next SELECT comment_id, task_id, author, body, created_at
  FROM work_task_comment;

CREATE TABLE work_task_lease_next (
  lease_id    TEXT PRIMARY KEY,
  project     TEXT REFERENCES work_board(project),
  task_id     INTEGER NOT NULL REFERENCES work_task_next(task_id),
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
  UNIQUE(task_id, attempt_no),
  UNIQUE(task_id, is_open)
);
INSERT INTO work_task_lease_next SELECT lease_id, project, task_id, attempt_no, state,
  is_open, unsettled, token_hash, holder_key, expires_at, revision, created_at,
  updated_at, doc FROM work_task_lease;

CREATE TABLE work_task_lease_event_next (
  event_id    INTEGER PRIMARY KEY AUTOINCREMENT,
  lease_id    TEXT NOT NULL REFERENCES work_task_lease_next(lease_id),
  project     TEXT,
  task_id     INTEGER NOT NULL,
  kind        TEXT NOT NULL,
  actor       TEXT NOT NULL,
  summary     TEXT NOT NULL,
  doc         TEXT NOT NULL,
  created_at  TEXT NOT NULL
);
INSERT INTO work_task_lease_event_next SELECT event_id, lease_id, project, task_id, kind,
  actor, summary, doc, created_at FROM work_task_lease_event;

CREATE TABLE work_task_offer_next (
  task_id     INTEGER PRIMARY KEY,
  project     TEXT,
  offered_at  TEXT NOT NULL
);
INSERT INTO work_task_offer_next SELECT task_id, project, offered_at FROM work_task_offer;

DELETE FROM sqlite_sequence
  WHERE name IN ('work_task_next', 'work_task_comment_next', 'work_task_lease_event_next');
INSERT INTO sqlite_sequence(name, seq)
  SELECT name || '_next', seq FROM sqlite_sequence
  WHERE name IN ('work_task', 'work_task_comment', 'work_task_lease_event');

DROP TABLE work_task_offer;
DROP TABLE work_task_lease_event;
DROP TABLE work_task_lease;
DROP TABLE work_task_comment;
DROP TABLE work_task_dependency;
DROP TABLE work_task;

ALTER TABLE work_task_next RENAME TO work_task;
ALTER TABLE work_task_dependency_next RENAME TO work_task_dependency;
ALTER TABLE work_task_comment_next RENAME TO work_task_comment;
ALTER TABLE work_task_lease_next RENAME TO work_task_lease;
ALTER TABLE work_task_lease_event_next RENAME TO work_task_lease_event;
ALTER TABLE work_task_offer_next RENAME TO work_task_offer;

CREATE INDEX ix_work_task_project ON work_task(project, active, task_id);
CREATE INDEX ix_work_task_idempotency ON work_task(project, idempotency_key);
CREATE INDEX ix_work_task_comment_task ON work_task_comment(task_id, comment_id);
CREATE INDEX ix_work_task_lease_expiry ON work_task_lease(is_open, expires_at);
CREATE INDEX ix_work_task_lease_holder ON work_task_lease(holder_key, is_open);
CREATE INDEX ix_work_task_lease_unsettled ON work_task_lease(unsettled, updated_at);
CREATE INDEX ix_work_task_lease_event_task ON work_task_lease_event(task_id, event_id);
"""

WORK_AFFAIRS_V1_SQL = """
ALTER TABLE work_task ADD COLUMN affair_root_id INTEGER REFERENCES work_task(task_id);
CREATE TABLE work_task_dependency_next (
  task_id INTEGER NOT NULL REFERENCES work_task(task_id),
  depends_on INTEGER NOT NULL REFERENCES work_task(task_id),
  dependency_scope TEXT NOT NULL DEFAULT 'task' CHECK (dependency_scope IN ('task', 'affair')),
  PRIMARY KEY (task_id, depends_on)
);
INSERT INTO work_task_dependency_next(task_id, depends_on, dependency_scope)
  SELECT task_id, depends_on, 'task' FROM work_task_dependency;
DROP TABLE work_task_dependency;
ALTER TABLE work_task_dependency_next RENAME TO work_task_dependency;
CREATE INDEX ix_work_task_affair ON work_task(affair_root_id, active, task_id);
"""


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _task_id(value: str) -> int:
    text = str(value).strip()
    if not text.isdigit():
        raise KeyError(value)
    return int(text)


def _task_change_boundary(method):
    @wraps(method)
    def mutate(self, *args, **kwargs):
        self._require_change_boundary()
        task_id = None if method.__name__ == "create_task" else (args[0] if args else kwargs.get("task_id"))
        with self._task_mutation_context(task_id=task_id, project=kwargs.get("project")):
            return method(self, *args, **kwargs)
    return mutate


class ObjectDbWorkStore(SQLiteRepository):
    """The :class:`~oc_app.modules.work.application.ports.WorkStore` on Object DB."""

    def __init__(self, path=None, *, factory: SQLiteFactory | None = None, connection=None) -> None:
        super().__init__(factory=repository_factory(path, factory=factory), connection=connection)
        self._task_change_recorder: Callable[[dict | None, dict], None] | None = None
        self._task_change_enabled: Callable[[], bool] = lambda: True
        self._task_scope = None

    def set_task_change_recorder(self, recorder: Callable[[dict | None, dict], None], *,
                                 enabled: Callable[[], bool] | None = None,
                                 mutation_context: Callable | None = None) -> None:
        """One trusted synchronous owner hook, not the best-effort event bus."""
        self._task_change_recorder = recorder
        self._task_change_enabled = enabled or (lambda: True)
        self._task_scope = mutation_context

    def _task_mutation_context(self, **context):
        return (self._task_scope(**context) if self._task_scope is not None and self._task_change_enabled()
                else nullcontext())

    def _require_change_boundary(self) -> None:
        if (self._task_change_recorder is not None and self._task_change_enabled()
                and self.connection is not None):
            raise ValueError("Task change recording requires its owning commit, not a borrowed transaction")

    def _record_committed_task(self, before: dict | None, after: dict, *, changed: bool) -> None:
        if changed and self._task_change_recorder is not None and self._task_change_enabled():
            self._task_change_recorder(before, after)

    @staticmethod
    def _assert_task_identity(before: dict, after: dict) -> None:
        if (str(before["id"]), before.get("project"), before.get("affair_root_id")) != (
                str(after["id"]), after.get("project"), after.get("affair_root_id")):
            raise WorkConflictError("Task identity, Project and affair association are immutable")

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

    @staticmethod
    def _edges(connection, task_id: int) -> list[dict]:
        return [{"depends_on": str(row["depends_on"]), "scope": row["dependency_scope"]}
                for row in connection.execute(
                    "SELECT depends_on, dependency_scope FROM work_task_dependency "
                    "WHERE task_id=? ORDER BY depends_on", (task_id,),
                )]

    @staticmethod
    def _document(row, dependencies: list[str], edges: list[dict] | None = None) -> dict:
        return task_document(
            project=row["project"],
            task_id=str(row["task_id"]),
            title=row["title"],
            description=row["description"],
            status=row["status"] if row["active"] else "archived",
            metadata=json.loads(row["metadata"]),
            dependencies=dependencies,
            revision=str(row["revision"]),
            affair_root_id=str(row["affair_root_id"]) if row["affair_root_id"] is not None else None,
            dependency_edges=edges,
        )

    def _task(self, connection, row) -> dict:
        return self._document(row, self._dependencies(connection, int(row["task_id"])),
                              self._edges(connection, int(row["task_id"])))

    def _all_tasks(self, connection, *, include_archived: bool = True) -> list[dict]:
        """Every Task in two statements, however many there are."""

        query = "SELECT * FROM work_task" + ("" if include_archived else " WHERE active=1")
        rows = connection.execute(query + " ORDER BY active DESC, task_id").fetchall()
        edges: dict[int, list[dict]] = {}
        for edge in connection.execute(
            "SELECT task_id, depends_on, dependency_scope FROM work_task_dependency ORDER BY task_id, depends_on"
        ):
            edges.setdefault(int(edge["task_id"]), []).append(
                {"depends_on": str(edge["depends_on"]), "scope": edge["dependency_scope"]})
        return [self._document(row, [edge["depends_on"] for edge in edges.get(int(row["task_id"]), [])],
                               edges.get(int(row["task_id"]), [])) for row in rows]

    def _adopt_legacy_boundaries(self, connection) -> int:
        """Give every pre-affair Task its affair, once, inside this write.

        Old rows arrive from ``work.affairs.v1`` without an affair.  Leaving them
        so made every read and write fail, so the store settles them the first
        time it meets one, by the rule the old model itself used.  Revisions are
        untouched: nothing a client holds becomes stale.
        """

        if connection.execute("SELECT 1 FROM work_task WHERE affair_root_id IS NULL LIMIT 1").fetchone() is None:
            return 0
        from ..application.boundary_migration import resolve_legacy_boundaries
        resolved = resolve_legacy_boundaries(self._all_tasks(connection))
        for identity, root in resolved["mappings"].items():
            connection.execute(
                "UPDATE work_task SET affair_root_id=? WHERE task_id=? AND affair_root_id IS NULL",
                (int(root), int(identity)),
            )
        _LOG.warning(
            "work: settled %d pre-affair Tasks (%d joined an existing sink, %d stand alone%s)",
            len(resolved["mappings"]), resolved["joined"], resolved["standalone"],
            "; old sinks were unusable, every Task kept its own identity" if resolved["fallback"] else "",
        )
        return len(resolved["mappings"])

    def adopt_legacy_boundaries(self) -> int:
        with self._write() as connection:
            return self._adopt_legacy_boundaries(connection)

    def _validate_graph(self, connection) -> None:
        from ..domain import cycle_problem, membership_problem
        self._adopt_legacy_boundaries(connection)
        rows = self._all_tasks(connection)
        problem = membership_problem(rows) or cycle_problem(rows)
        if problem:
            if problem.startswith("work_boundary_migration_required"):
                raise WorkBoundaryMigrationRequired()
            raise ValueError(problem)

    @staticmethod
    def _row(connection, task_id: int):
        return connection.execute(
            "SELECT * FROM work_task WHERE task_id=?", (task_id,),
        ).fetchone()

    def _existing(self, connection, task_id: str):
        row = self._row(connection, _task_id(task_id))
        if row is None:
            raise KeyError(task_id)
        return row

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
    def list_tasks(self, *, include_archived: bool = False) -> list[dict]:
        """Every Task, whatever its Project; dependency state spans Projects."""

        with self._read() as connection:
            tasks = self._all_tasks(connection, include_archived=include_archived)
        if any(task["affair_root_id"] is None for task in tasks):
            self.adopt_legacy_boundaries()
            return self.list_tasks(include_archived=include_archived)
        return tasks

    def get_task(self, task_id: str) -> dict | None:
        try:
            identifier = _task_id(task_id)
        except KeyError:
            return None
        with self._read() as connection:
            row = self._row(connection, identifier)
            if row is None:
                return None
            if row["affair_root_id"] is not None:
                return self._task(connection, row)
        self.adopt_legacy_boundaries()
        return self.get_task(task_id)

    @_task_change_boundary
    def create_task(self, *, project: str | None, title: str, description: str,
                    dependencies: list[str], metadata: dict,
                    affair_root_id: str | None = None) -> dict:
        self._require_change_boundary()
        values = owned_metadata(metadata)
        key = values.get("oc_idempotency_key") or None
        with self._write() as connection:
            if project is not None:
                connection.execute(
                    "INSERT OR IGNORE INTO work_board(project, created_at) VALUES(?, ?)",
                    (project, _now()),
                )
            if key:
                existing = connection.execute(
                    "SELECT * FROM work_task WHERE project IS ? AND idempotency_key=? AND active=1 "
                    "ORDER BY task_id LIMIT 1", (project, key),
                ).fetchone()
                if existing is not None:
                    if affair_root_id is not None and str(existing["affair_root_id"]) != str(affair_root_id):
                        raise WorkConflictError("idempotency key belongs to another affair")
                    return {"ok": True, "deduped": True,
                            "task": self._task(connection, existing)}
            if affair_root_id is not None:
                root = self._existing(connection, affair_root_id)
                if (str(root["affair_root_id"]) != str(root["task_id"])
                        or root["project"] != project or not root["active"]):
                    raise ValueError("member must belong to an active affair in the same Project")
                if root["status"] in {"running", "done"}:
                    raise ValueError("cannot add a member to a running or completed affair")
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
            connection.execute("UPDATE work_task SET affair_root_id=? WHERE task_id=?",
                               (int(affair_root_id) if affair_root_id is not None else task_id, task_id))
            if affair_root_id is not None:
                # The Root revision fences a concurrent final integration from
                # a member added after its completion checks.
                connection.execute(
                    "UPDATE work_task SET revision=?,updated_at=? WHERE task_id=?",
                    (self._next_revision(connection), now, int(affair_root_id)),
                )
            connection.executemany(
                "INSERT INTO work_task_dependency(task_id, depends_on) VALUES(?, ?)",
                [(task_id, dependency) for dependency in selected],
            )
            self._validate_graph(connection)
            row = self._row(connection, task_id)
            task = self._task(connection, row)
        self._record_committed_task(None, task, changed=True)
        return {"ok": True, "deduped": False, "task": task}

    @_task_change_boundary
    def update_task(self, task_id: str, *, title: str | None,
                    description: str | None, metadata: dict,
                    expected_revision: str | None) -> dict:
        self._require_change_boundary()
        with self._write() as connection:
            row = self._existing(connection, task_id)
            identifier = int(row["task_id"])
            self._verify(row, expected_revision)
            before = self._task(connection, row)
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
                row = self._row(connection, identifier)
            task = self._task(connection, row)
            self._assert_task_identity(before, task)
        self._record_committed_task(before, task, changed=changed)
        return {"ok": True, "task": task}

    @_task_change_boundary
    def move_task(self, task_id: str, *, status: str,
                  expected_revision: str | None) -> dict:
        self._require_change_boundary()
        if status not in STATUSES:
            raise ValueError(f"unknown Task status: {status}")
        with self._write() as connection:
            row = self._existing(connection, task_id)
            identifier = int(row["task_id"])
            self._verify(row, expected_revision)
            if row["affair_root_id"] is None:
                self._adopt_legacy_boundaries(connection)
                row = self._existing(connection, task_id)
            before = self._task(connection, row)
            changed = row["status"] != status
            if changed:
                connection.execute(
                    "UPDATE work_task SET status=?, revision=?, updated_at=? WHERE task_id=?",
                    (status, self._next_revision(connection), _now(), identifier),
                )
                row = self._row(connection, identifier)
            task = self._task(connection, row)
            self._assert_task_identity(before, task)
        self._record_committed_task(before, task, changed=changed)
        return {"ok": True, "task": task}

    @_task_change_boundary
    def replace_dependencies(self, task_id: str, dependencies: list[str], *,
                             dependency_edges: list[dict] | None = None,
                             expected_revision: str | None = None) -> dict:
        self._require_change_boundary()
        with self._write() as connection:
            row = self._existing(connection, task_id)
            self._verify(row, expected_revision)
            before = self._task(connection, row)
            identifier = int(row["task_id"])
            selected = self._require_dependencies(connection, list(dependencies),
                                                  task_id=identifier)
            edges = dependency_edges if dependency_edges is not None else [
                {"depends_on": str(value), "scope": "task"} for value in selected]
            if ({str(edge["depends_on"]) for edge in edges} != {str(value) for value in selected}
                    or len(edges) != len(selected)
                    or any(edge.get("scope") not in {"task", "affair"} for edge in edges)):
                raise ValueError("dependency edges must match the selected prerequisites")
            current = {(edge["depends_on"], edge["scope"]) for edge in self._edges(connection, identifier)}
            changed = current != {(str(edge["depends_on"]), edge["scope"]) for edge in edges}
            if changed:
                connection.execute("DELETE FROM work_task_dependency WHERE task_id=?", (identifier,))
                connection.executemany(
                    "INSERT INTO work_task_dependency(task_id, depends_on, dependency_scope) VALUES(?, ?, ?)",
                    [(identifier, int(edge["depends_on"]), edge["scope"]) for edge in edges],
                )
                self._validate_graph(connection)
                connection.execute(
                    "UPDATE work_task SET revision=?, updated_at=? WHERE task_id=?",
                    (self._next_revision(connection), _now(), identifier),
                )
                row = self._row(connection, identifier)
            task = self._task(connection, row)
            self._assert_task_identity(before, task)
        self._record_committed_task(before, task, changed=changed)
        return {"ok": True, "task": task}

    @_task_change_boundary
    def archive_task(self, task_id: str) -> dict:
        self._require_change_boundary()
        with self._write() as connection:
            row = self._existing(connection, task_id)
            before = self._task(connection, row)
            changed = bool(row["active"])
            if changed:
                connection.execute(
                    "UPDATE work_task SET active=0, revision=?, updated_at=? WHERE task_id=?",
                    (self._next_revision(connection), _now(), int(row["task_id"])),
                )
            after = self._task(connection, self._row(connection, int(row["task_id"])))
            self._assert_task_identity(before, after)
        self._record_committed_task(before, after, changed=changed)
        return {"ok": True, "task_id": str(task_id), "status": "archived"}

    @_task_change_boundary
    def archive_affair(self, task_id: str, *, expected_revision: str) -> dict:
        self._require_change_boundary()
        evidence = []
        with self._write() as connection:
            root = self._existing(connection, task_id)
            self._verify(root, expected_revision)
            if str(root["affair_root_id"]) != str(root["task_id"]):
                raise ValueError("archive must name an affair Root")
            rows = connection.execute(
                "SELECT * FROM work_task WHERE affair_root_id=? AND active=1 ORDER BY task_id",
                (int(task_id),),
            ).fetchall()
            identifiers = {int(row["task_id"]) for row in rows}
            for edge in connection.execute(
                    "SELECT d.task_id,d.depends_on FROM work_task_dependency d "
                    "JOIN work_task t ON t.task_id=d.task_id WHERE t.active=1"):
                if int(edge["depends_on"]) in identifiers and int(edge["task_id"]) not in identifiers:
                    raise ValueError("affair is still required by another active Task")
            for row in rows:
                before = self._task(connection, row)
                connection.execute(
                    "UPDATE work_task SET active=0,revision=?,updated_at=? WHERE task_id=?",
                    (self._next_revision(connection), _now(), int(row["task_id"])),
                )
                evidence.append((before, self._task(connection, self._row(connection, int(row["task_id"])))))
        for before, after in evidence:
            self._record_committed_task(before, after, changed=True)
        return {"ok": True, "task_id": task_id, "status": "archived",
                "archived_tasks": [str(before["id"]) for before, _ in evidence]}

    def add_comment(self, task_id: str, body: str, author: str) -> dict:
        with self._write() as connection:
            row = self._existing(connection, task_id)
            cursor = connection.execute(
                "INSERT INTO work_task_comment(task_id, author, body, created_at) VALUES(?, ?, ?, ?)",
                (int(row["task_id"]), author, str(body), _now()),
            )
            return {"ok": True, "comment_id": str(cursor.lastrowid)}

    def list_comments(self, task_id: str) -> list[dict]:
        with self._read() as connection:
            row = self._existing(connection, task_id)
            rows = connection.execute(
                "SELECT * FROM work_task_comment WHERE task_id=? ORDER BY comment_id",
                (int(row["task_id"]),),
            ).fetchall()
        return [{
            "comment_id": str(row["comment_id"]),
            "author": row["author"],
            "body": row["body"],
            "created_at": row["created_at"],
        } for row in rows]


__all__ = ["ObjectDbWorkStore", "WORK_TASKS_SCHEMA_SQL", "WORK_TASKS_V2_SQL", "WORK_AFFAIRS_V1_SQL"]
