"""Object DB repository for Task/Session reference joins only."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from storage.relational import SQLiteFactory, SQLiteRepository
from oc_app.bootstrap.storage import repository_factory

from .domain import TaskSessionBinding


class TaskSessionRepository(SQLiteRepository):
    def __init__(self, path: str | Path | None = None, *, factory: SQLiteFactory | None = None,
                 connection=None) -> None:
        super().__init__(factory=repository_factory(path, factory=factory), connection=connection)

    @staticmethod
    def _binding(row) -> TaskSessionBinding:
        return TaskSessionBinding.model_validate_json(row["doc"])

    def get(self, binding_id: str) -> TaskSessionBinding | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM task_session_binding WHERE binding_id=?", (binding_id,)
            ).fetchone()
        return self._binding(row) if row else None

    def by_key(self, project: str, task_id: str,
               idempotency_key: str) -> TaskSessionBinding | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM task_session_binding "
                "WHERE project=? AND task_id=? AND idempotency_key=?",
                (project, task_id, idempotency_key),
            ).fetchone()
        return self._binding(row) if row else None

    def by_session(self, provider: str, session_ref: str) -> TaskSessionBinding | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM task_session_binding "
                "WHERE provider=? AND provider_session_ref=? AND released_at IS NULL",
                (provider, session_ref),
            ).fetchone()
        return self._binding(row) if row else None

    def list(self, project: str, task_id: str, *, include_released: bool = False,
             limit: int = 100) -> list[TaskSessionBinding]:
        clause = "" if include_released else " AND released_at IS NULL"
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM task_session_binding WHERE project=? AND task_id=?"
                + clause + " ORDER BY created_at DESC LIMIT ?",
                (project, task_id, max(1, min(int(limit), 200))),
            ).fetchall()
        return [self._binding(row) for row in rows]

    def active(self, projects: tuple[str, ...] | None = None, *,
               limit: int = 200) -> list[TaskSessionBinding]:
        bounded = max(1, min(int(limit), 200))
        if projects is not None and not projects:
            return []
        clause = "released_at IS NULL"
        values: list[object] = []
        if projects is not None:
            clause += " AND project IN (" + ",".join("?" for _ in projects) + ")"
            values.extend(projects)
        values.append(bounded)
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM task_session_binding WHERE " + clause
                + " ORDER BY created_at DESC LIMIT ?", values,
            ).fetchall()
        return [self._binding(row) for row in rows]

    def put(self, binding: TaskSessionBinding) -> None:
        document = binding.model_dump_json(exclude_none=True)
        try:
            with self._write() as connection:
                connection.execute(
                    "INSERT INTO task_session_binding("
                    "binding_id,project,task_id,provider,provider_session_ref,"
                    "provider_agent_ref,idempotency_key,created_by,created_at,released_at,doc) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        binding.binding_id, binding.project, binding.task_id,
                        binding.provider, binding.provider_session_ref,
                        binding.provider_agent_ref, binding.idempotency_key,
                        binding.created_by, binding.created_at, binding.released_at,
                        document,
                    ),
                )
        except sqlite3.IntegrityError as error:
            raise RuntimeError("Task Session binding conflict") from error

    def release(self, binding: TaskSessionBinding, released_at: str,
                expected_revision: int | None = None) -> TaskSessionBinding:
        expected = binding.revision if expected_revision is None else int(expected_revision)
        if binding.revision != expected:
            raise RuntimeError("Task Session binding revision conflict")
        updated = binding.model_copy(update={
            "released_at": released_at, "revision": binding.revision + 1,
        })
        document = updated.model_dump_json(exclude_none=True)
        # The original v1 table has a physical UNIQUE(provider, session_ref).
        # Tombstoning only the indexed column preserves the immutable ref in
        # the document while allowing a deliberately released Session to be
        # attached again without a destructive table rebuild.
        tombstone = f"{binding.provider_session_ref}#released#{binding.binding_id}"
        with self._write() as connection:
            result = connection.execute(
                "UPDATE task_session_binding SET provider_session_ref=?,released_at=?,doc=? "
                "WHERE binding_id=? AND released_at IS NULL",
                (tombstone, released_at, document, binding.binding_id),
            )
            if result.rowcount != 1:
                row = connection.execute(
                    "SELECT doc FROM task_session_binding WHERE binding_id=?",
                    (binding.binding_id,),
                ).fetchone()
                if row is None:
                    raise KeyError(binding.binding_id)
                return self._binding(row)
        return updated

    def activate(self, binding: TaskSessionBinding, *, policy: dict,
                 activated_at: str, expected_revision: int | None = None) -> TaskSessionBinding:
        expected = binding.revision if expected_revision is None else int(expected_revision)
        if binding.revision != expected:
            raise RuntimeError("Task Session binding revision conflict")
        if binding.released_at is not None:
            raise RuntimeError("a released Task Session cannot enter collaboration")
        if binding.collaboration_state == "active":
            return binding
        updated = TaskSessionBinding.model_validate(binding.model_copy(update={
            "collaboration_state": "active", "collaboration_policy": dict(policy),
            "activated_at": activated_at, "revision": binding.revision + 1,
        }).model_dump())
        document = updated.model_dump_json(exclude_none=True)
        with self._write() as connection:
            row = connection.execute(
                "SELECT doc FROM task_session_binding WHERE binding_id=?",
                (binding.binding_id,),
            ).fetchone()
            if row is None:
                raise KeyError(binding.binding_id)
            current = self._binding(row)
            if current.revision != expected:
                raise RuntimeError("Task Session binding revision conflict")
            result = connection.execute(
                "UPDATE task_session_binding SET doc=? WHERE binding_id=?",
                (document, binding.binding_id),
            )
            if result.rowcount != 1:
                raise RuntimeError("Task Session collaboration activation failed")
        return updated


__all__ = ["TaskSessionRepository"]
