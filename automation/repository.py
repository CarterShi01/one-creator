"""Object DB repository for Task/Prefect/Session reference joins only."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from storage.relational import SQLiteFactory, SQLiteRepository
from oc_app.bootstrap.storage import repository_factory

from .domain import AutomationAttemptBinding


class AutomationAttemptRepository(SQLiteRepository):
    def __init__(self, path: str | Path | None = None, *, factory: SQLiteFactory | None = None,
                 connection=None) -> None:
        super().__init__(factory=repository_factory(path, factory=factory), connection=connection)

    @staticmethod
    def _attempt(row) -> AutomationAttemptBinding:
        return AutomationAttemptBinding.model_validate_json(row["doc"])

    def get(self, attempt_id: str) -> AutomationAttemptBinding | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM automation_attempt_binding WHERE attempt_id=?",
                (attempt_id,),
            ).fetchone()
        return self._attempt(row) if row else None

    def by_key(self, key: str) -> AutomationAttemptBinding | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM automation_attempt_binding WHERE idempotency_key=?",
                (key,),
            ).fetchone()
        return self._attempt(row) if row else None

    def by_flow_run(self, flow_run_ref: str) -> AutomationAttemptBinding | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM automation_attempt_binding WHERE prefect_flow_run_ref=?",
                (flow_run_ref,),
            ).fetchone()
        return self._attempt(row) if row else None

    def list(self, project: str, task_id: str, *, limit: int = 100) -> list[AutomationAttemptBinding]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM automation_attempt_binding "
                "WHERE project=? AND task_id=? ORDER BY created_at DESC LIMIT ?",
                (project, task_id, max(1, min(int(limit), 200))),
            ).fetchall()
        return [self._attempt(row) for row in rows]

    def recent(self, projects: tuple[str, ...] | None = None, *,
               limit: int = 100) -> list[AutomationAttemptBinding]:
        bounded = max(1, min(int(limit), 200))
        if projects is not None and not projects:
            return []
        clause = ""
        values: list[object] = []
        if projects is not None:
            clause = "WHERE project IN (" + ",".join("?" for _ in projects) + ")"
            values.extend(projects)
        values.append(bounded)
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM automation_attempt_binding " + clause
                + " ORDER BY created_at DESC LIMIT ?", values,
            ).fetchall()
        return [self._attempt(row) for row in rows]

    def reserve(self, attempt: AutomationAttemptBinding) -> AutomationAttemptBinding:
        document = attempt.model_dump_json(exclude_none=True)
        try:
            with self._write() as connection:
                connection.execute(
                    "INSERT INTO automation_attempt_binding("
                    "attempt_id,project,task_id,task_revision,prefect_flow_run_ref,"
                    "task_session_binding_id,idempotency_key,created_at,updated_at,doc) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (
                        attempt.attempt_id, attempt.project, attempt.task_id,
                        attempt.task_revision, attempt.prefect_flow_run_ref,
                        attempt.task_session_binding_id, attempt.idempotency_key,
                        attempt.created_at, attempt.updated_at, document,
                    ),
                )
        except sqlite3.IntegrityError as error:
            existing = self.by_key(attempt.idempotency_key)
            if existing is None:
                raise RuntimeError("automation attempt binding conflict") from error
            return existing
        return attempt

    def bind_session(self, attempt: AutomationAttemptBinding,
                     binding_id: str, updated_at: str) -> AutomationAttemptBinding:
        if attempt.task_session_binding_id:
            if attempt.task_session_binding_id != binding_id:
                raise RuntimeError("automation attempt is already bound to another Session")
            return attempt
        updated = attempt.model_copy(update={
            "task_session_binding_id": binding_id, "updated_at": updated_at,
        })
        document = updated.model_dump_json(exclude_none=True)
        with self._write() as connection:
            result = connection.execute(
                "UPDATE automation_attempt_binding SET task_session_binding_id=?,"
                "updated_at=?,doc=? WHERE attempt_id=? AND task_session_binding_id IS NULL",
                (binding_id, updated_at, document, attempt.attempt_id),
            )
            if result.rowcount != 1:
                current = connection.execute(
                    "SELECT doc FROM automation_attempt_binding WHERE attempt_id=?",
                    (attempt.attempt_id,),
                ).fetchone()
                if current is None:
                    raise KeyError(attempt.attempt_id)
                selected = self._attempt(current)
                if selected.task_session_binding_id != binding_id:
                    raise RuntimeError("automation attempt Session binding conflict")
                return selected
        return updated

    def update_control(self, attempt: AutomationAttemptBinding, *, mode: str,
                       expected_revision: int, updated_at: str) -> AutomationAttemptBinding:
        if attempt.control_revision != int(expected_revision):
            raise RuntimeError("automation control revision conflict")
        updated = AutomationAttemptBinding.model_validate(attempt.model_copy(update={
            "control_mode": mode, "control_revision": attempt.control_revision + 1,
            "updated_at": updated_at,
        }).model_dump())
        document = updated.model_dump_json(exclude_none=True)
        with self._write() as connection:
            row = connection.execute(
                "SELECT doc FROM automation_attempt_binding WHERE attempt_id=?",
                (attempt.attempt_id,),
            ).fetchone()
            if row is None:
                raise KeyError(attempt.attempt_id)
            current = self._attempt(row)
            if current.control_revision != int(expected_revision):
                raise RuntimeError("automation control revision conflict")
            result = connection.execute(
                "UPDATE automation_attempt_binding SET updated_at=?,doc=? WHERE attempt_id=?",
                (updated_at, document, attempt.attempt_id),
            )
            if result.rowcount != 1:
                raise RuntimeError("automation control update failed")
        return updated

    def update_outcome(self, attempt_id: str, *, outcome: str,
                       reason: str | None, updated_at: str,
                       completed_at: str | None = None) -> AutomationAttemptBinding:
        """Update business outcome without overwriting a concurrent control change."""
        with self._write() as connection:
            row = connection.execute(
                "SELECT doc FROM automation_attempt_binding WHERE attempt_id=?",
                (attempt_id,),
            ).fetchone()
            if row is None:
                raise KeyError(attempt_id)
            current = self._attempt(row)
            updated = AutomationAttemptBinding.model_validate(current.model_copy(update={
                "outcome": outcome, "outcome_reason": reason,
                "completed_at": completed_at, "updated_at": updated_at,
            }).model_dump())
            result = connection.execute(
                "UPDATE automation_attempt_binding SET updated_at=?,doc=? WHERE attempt_id=?",
                (updated_at, updated.model_dump_json(exclude_none=True), attempt_id),
            )
            if result.rowcount != 1:
                raise RuntimeError("automation outcome update failed")
        return updated


__all__ = ["AutomationAttemptRepository"]
