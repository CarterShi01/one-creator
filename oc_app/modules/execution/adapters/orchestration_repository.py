"""Object DB adapter for WorkExecution's multi-Session ordering ledger."""

from __future__ import annotations

import contextlib
import sqlite3
from pathlib import Path

from oc_app.platform.persistence.object_db import connect, immediate_transaction

from ..domain import ExecutionOrchestrationConflict, WorkExecutionOrchestration


class ObjectDbExecutionOrchestrationRepository:
    """Own orchestration access while W1 deliberately reuses the legacy table."""

    def __init__(self, path: str | Path | None = None) -> None:
        self._path = path

    @staticmethod
    def _value(row) -> WorkExecutionOrchestration:
        return WorkExecutionOrchestration.model_validate_json(row["doc"])

    def orchestration(self, owner_ref: str,
                      orchestration_id: str) -> WorkExecutionOrchestration | None:
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute(
                "SELECT doc FROM execution_orchestration "
                "WHERE owner_ref=? AND orchestration_id=?",
                (owner_ref, orchestration_id),
            ).fetchone()
        return self._value(row) if row else None

    def orchestration_by_idempotency(
        self, owner_ref: str, key: str,
    ) -> WorkExecutionOrchestration | None:
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute(
                "SELECT doc FROM execution_orchestration "
                "WHERE owner_ref=? AND idempotency_key=?",
                (owner_ref, key),
            ).fetchone()
        return self._value(row) if row else None

    def orchestrations(self, owner_ref: str, *, project_ref: str | None = None,
                       workitem_ref: str | None = None,
                       include_released: bool = False,
                       limit: int = 200) -> list[WorkExecutionOrchestration]:
        clauses, values = ["owner_ref=?"], [owner_ref]
        if project_ref is not None:
            clauses.append("project_ref=?")
            values.append(project_ref)
        if workitem_ref is not None:
            clauses.append("workitem_ref=?")
            values.append(workitem_ref)
        if not include_released:
            clauses.append("relationship != 'released'")
        values.append(max(1, min(int(limit), 500)))
        with contextlib.closing(connect(self._path)) as connection:
            rows = connection.execute(
                "SELECT doc FROM execution_orchestration WHERE "
                + " AND ".join(clauses) + " ORDER BY updated_at DESC LIMIT ?",
                tuple(values),
            ).fetchall()
        return [self._value(row) for row in rows]

    def put_orchestration(self, value: WorkExecutionOrchestration) -> None:
        try:
            with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
                connection.execute(
                    "INSERT INTO execution_orchestration("
                    "owner_ref,orchestration_id,project_ref,workitem_ref,card_ref,state,relationship,"
                    "idempotency_key,revision,created_at,updated_at,doc) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (value.owner_ref, value.orchestration_id, value.project_ref,
                     value.workitem_ref, value.card_ref, value.state, value.relationship,
                     value.idempotency_key, value.revision, value.created_at,
                     value.updated_at, value.model_dump_json(exclude_none=True)),
                )
        except sqlite3.IntegrityError as error:
            raise ExecutionOrchestrationConflict(
                "execution orchestration identity or idempotency conflict"
            ) from error

    def update_orchestration(self, value: WorkExecutionOrchestration, *,
                             expected_revision: int) -> None:
        with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
            result = connection.execute(
                "UPDATE execution_orchestration "
                "SET state=?,relationship=?,revision=?,updated_at=?,doc=? "
                "WHERE owner_ref=? AND orchestration_id=? AND revision=?",
                (value.state, value.relationship, value.revision, value.updated_at,
                 value.model_dump_json(exclude_none=True), value.owner_ref,
                 value.orchestration_id, expected_revision),
            )
            if result.rowcount != 1:
                raise ExecutionOrchestrationConflict(
                    "execution orchestration revision conflict"
                )


__all__ = ["ObjectDbExecutionOrchestrationRepository"]
