"""Object DB persistence for Project knowledge promotion metadata."""

from __future__ import annotations

import base64
import json
import sqlite3
from pathlib import Path

from storage.relational import SQLiteFactory, SQLiteRepository
from oc_app.bootstrap.storage import repository_factory

from ..domain.knowledge_promotion import KnowledgePromotion


def _encode_cursor(created_at: str, promotion_id: str) -> str:
    raw = json.dumps([created_at, promotion_id], separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode_cursor(cursor: str) -> tuple[str, str]:
    try:
        raw = base64.urlsafe_b64decode(str(cursor) + "=" * (-len(str(cursor)) % 4))
        value = json.loads(raw)
    except Exception as error:
        raise ValueError("invalid knowledge promotion cursor") from error
    if not isinstance(value, list) or len(value) != 2 or not all(
        isinstance(item, str) and item for item in value
    ):
        raise ValueError("invalid knowledge promotion cursor")
    return value[0], value[1]


class ObjectDbKnowledgePromotionRepository(SQLiteRepository):
    def __init__(self, path: str | Path | None = None, *, factory: SQLiteFactory | None = None,
                 connection=None) -> None:
        super().__init__(factory=repository_factory(path, factory=factory), connection=connection)

    @staticmethod
    def _row(row) -> KnowledgePromotion:
        return KnowledgePromotion.model_validate_json(row["doc"])

    def get(self, promotion_id: str) -> KnowledgePromotion | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM project_knowledge_promotion WHERE promotion_id=?",
                (promotion_id,),
            ).fetchone()
        return self._row(row) if row else None

    def by_key(self, project: str, task_id: str,
               idempotency_key: str) -> KnowledgePromotion | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM project_knowledge_promotion "
                "WHERE project=? AND task_id=? AND idempotency_key=?",
                (project, task_id, idempotency_key),
            ).fetchone()
        return self._row(row) if row else None

    def put(self, value: KnowledgePromotion) -> None:
        try:
            with self._write() as connection:
                connection.execute(
                    "INSERT INTO project_knowledge_promotion("
                    "promotion_id,project,task_id,idempotency_key,state,genre,created_at,updated_at,doc) "
                    "VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        value.promotion_id, value.project, value.task_id,
                        value.idempotency_key, value.state,
                        value.genre, value.created_at, value.updated_at,
                        value.model_dump_json(exclude_none=True),
                    ),
                )
        except sqlite3.IntegrityError as error:
            raise RuntimeError("Project knowledge promotion conflict") from error

    def list(self, project: str, *, state: str = "", task_id: str = "",
             cursor: str = "", limit: int = 50) -> tuple[list[KnowledgePromotion], str]:
        bounded = max(1, min(int(limit), 100))
        where = ["project=?"]
        values: list[object] = [project]
        if state:
            where.append("state=?")
            values.append(state)
        if task_id:
            where.append("task_id=?")
            values.append(task_id)
        if cursor:
            created_at, promotion_id = _decode_cursor(cursor)
            where.append("(created_at < ? OR (created_at = ? AND promotion_id < ?))")
            values.extend((created_at, created_at, promotion_id))
        values.append(bounded + 1)
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM project_knowledge_promotion WHERE "
                + " AND ".join(where)
                + " ORDER BY created_at DESC,promotion_id DESC LIMIT ?",
                values,
            ).fetchall()
        selected = [self._row(row) for row in rows[:bounded]]
        next_cursor = (
            _encode_cursor(selected[-1].created_at, selected[-1].promotion_id)
            if len(rows) > bounded and selected else ""
        )
        return selected, next_cursor

    def update(self, value: KnowledgePromotion, *, expected_revision: int) -> None:
        with self._write() as connection:
            row = connection.execute(
                "SELECT doc FROM project_knowledge_promotion WHERE promotion_id=?",
                (value.promotion_id,),
            ).fetchone()
            if row is None:
                raise KeyError(value.promotion_id)
            current = self._row(row)
            if current.revision != int(expected_revision):
                raise RuntimeError("knowledge promotion revision conflict")
            result = connection.execute(
                "UPDATE project_knowledge_promotion SET state=?,updated_at=?,doc=? "
                "WHERE promotion_id=?",
                (
                    value.state, value.updated_at,
                    value.model_dump_json(exclude_none=True), value.promotion_id,
                ),
            )
            if result.rowcount != 1:
                raise RuntimeError("knowledge promotion update failed")


__all__ = ["ObjectDbKnowledgePromotionRepository"]
