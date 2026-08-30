"""Object DB repository for Task/Session reference joins only."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from oc_app.platform.persistence.object_db import connect, immediate_transaction

from .domain import TaskSessionBinding


class TaskSessionRepository:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = path

    @staticmethod
    def _binding(row) -> TaskSessionBinding:
        return TaskSessionBinding.model_validate_json(row["doc"])

    def get(self, binding_id: str) -> TaskSessionBinding | None:
        with connect(self.path) as connection:
            row = connection.execute(
                "SELECT doc FROM task_session_binding WHERE binding_id=?", (binding_id,)
            ).fetchone()
        return self._binding(row) if row else None

    def by_key(self, project: str, task_id: str,
               idempotency_key: str) -> TaskSessionBinding | None:
        with connect(self.path) as connection:
            row = connection.execute(
                "SELECT doc FROM task_session_binding "
                "WHERE project=? AND task_id=? AND idempotency_key=?",
                (project, task_id, idempotency_key),
            ).fetchone()
        return self._binding(row) if row else None

    def by_session(self, provider: str, session_ref: str) -> TaskSessionBinding | None:
        with connect(self.path) as connection:
            row = connection.execute(
                "SELECT doc FROM task_session_binding "
                "WHERE provider=? AND provider_session_ref=?",
                (provider, session_ref),
            ).fetchone()
        return self._binding(row) if row else None

    def list(self, project: str, task_id: str, *, include_released: bool = False,
             limit: int = 100) -> list[TaskSessionBinding]:
        clause = "" if include_released else " AND released_at IS NULL"
        with connect(self.path) as connection:
            rows = connection.execute(
                "SELECT doc FROM task_session_binding WHERE project=? AND task_id=?"
                + clause + " ORDER BY created_at DESC LIMIT ?",
                (project, task_id, max(1, min(int(limit), 200))),
            ).fetchall()
        return [self._binding(row) for row in rows]

    def put(self, binding: TaskSessionBinding) -> None:
        document = binding.model_dump_json(exclude_none=True)
        try:
            with connect(self.path) as connection, immediate_transaction(connection):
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

    def release(self, binding: TaskSessionBinding, released_at: str) -> TaskSessionBinding:
        updated = binding.model_copy(update={"released_at": released_at})
        document = updated.model_dump_json(exclude_none=True)
        with connect(self.path) as connection, immediate_transaction(connection):
            result = connection.execute(
                "UPDATE task_session_binding SET released_at=?,doc=? "
                "WHERE binding_id=? AND released_at IS NULL",
                (released_at, document, binding.binding_id),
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


__all__ = ["TaskSessionRepository"]
