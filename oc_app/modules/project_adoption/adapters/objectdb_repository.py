"""CAS repository for Project Adoption process state."""

from __future__ import annotations

import contextlib
import json
from pathlib import Path

from oc_app.platform.persistence.object_db import connect, immediate_transaction

from ..domain import AdoptionRun


class AdoptionNotFoundError(KeyError):
    pass


class AdoptionConflictError(RuntimeError):
    pass


class ObjectDbAdoptionRepository:
    def __init__(self, path: str | Path | None = None) -> None:
        self._path = path

    def run(self, run_id: str, owner_ref: str) -> AdoptionRun:
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute(
                "SELECT doc FROM project_adoption_run WHERE run_id=? AND owner_ref=?",
                (run_id, owner_ref),
            ).fetchone()
        if row is None:
            raise AdoptionNotFoundError(run_id)
        return AdoptionRun.model_validate_json(row[0])

    def active(self, source_id: str, owner_ref: str) -> AdoptionRun | None:
        terminal = ("finalized", "aborted")
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute(
                "SELECT doc FROM project_adoption_run WHERE source_id=? AND owner_ref=? "
                "AND state NOT IN (?,?) ORDER BY updated_at DESC LIMIT 1",
                (source_id, owner_ref, *terminal),
            ).fetchone()
        return AdoptionRun.model_validate_json(row[0]) if row else None

    def put(self, candidate: AdoptionRun, *, expected_revision: int | None) -> bool:
        document = candidate.model_dump_json(exclude_none=True)
        with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
            row = connection.execute(
                "SELECT revision FROM project_adoption_run WHERE run_id=?", (candidate.run_id,)
            ).fetchone()
            if row is None:
                if expected_revision is not None or candidate.revision != 1:
                    raise AdoptionConflictError("new Adoption run must have revision 1")
                connection.execute(
                    "INSERT INTO project_adoption_run(run_id,owner_ref,source_id,state,revision,created_at,updated_at,doc) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    (candidate.run_id, candidate.owner_ref, candidate.source_id, candidate.state,
                     candidate.revision, candidate.created_at, candidate.updated_at, document),
                )
                return True
            if expected_revision is None or int(row[0]) != expected_revision:
                raise AdoptionConflictError("Adoption run revision conflict")
            result = connection.execute(
                "UPDATE project_adoption_run SET state=?,revision=?,updated_at=?,doc=? "
                "WHERE run_id=? AND revision=?",
                (candidate.state, candidate.revision, candidate.updated_at, document,
                 candidate.run_id, expected_revision),
            )
            if result.rowcount != 1:
                raise AdoptionConflictError("Adoption run changed during update")
        return False

    def receipt(self, run_id: str, operation_id: str) -> dict | None:
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute(
                "SELECT doc FROM project_adoption_receipt WHERE run_id=? AND operation_id=?",
                (run_id, operation_id),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def begin_operation(
        self, run_id: str, operation_id: str, receipt: dict, *, at: str
    ) -> tuple[dict, bool]:
        body = json.dumps(receipt, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
            row = connection.execute(
                "SELECT doc FROM project_adoption_receipt WHERE run_id=? AND operation_id=?",
                (run_id, operation_id),
            ).fetchone()
            if row is not None:
                return json.loads(row[0]), False
            connection.execute(
                "INSERT INTO project_adoption_receipt(run_id,operation_id,outcome,updated_at,doc) VALUES(?,?,?,?,?)",
                (run_id, operation_id, "started", at, body),
            )
        return receipt, True

    def complete_operation(self, run_id: str, operation_id: str, receipt: dict, *, at: str) -> None:
        body = json.dumps(receipt, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
            row = connection.execute(
                "SELECT doc FROM project_adoption_receipt WHERE run_id=? AND operation_id=?",
                (run_id, operation_id),
            ).fetchone()
            if row is None:
                raise AdoptionConflictError("operation was not durably started")
            previous = json.loads(row[0])
            if previous.get("outcome") == "ok":
                if row[0] != body:
                    raise AdoptionConflictError("operation receipt conflict")
                return
            if previous.get("outcome") != "started":
                raise AdoptionConflictError("operation receipt is not recoverable")
            result = connection.execute(
                "UPDATE project_adoption_receipt SET outcome=?,updated_at=?,doc=? "
                "WHERE run_id=? AND operation_id=? AND outcome='started'",
                (str(receipt.get("outcome") or "ok"), at, body, run_id, operation_id),
            )
            if result.rowcount != 1:
                raise AdoptionConflictError("operation receipt changed during completion")

    def checkpoint(self, source_id: str, owner_ref: str) -> dict | None:
        with contextlib.closing(connect(self._path)) as connection:
            row = connection.execute(
                "SELECT doc FROM project_adoption_checkpoint WHERE source_id=? AND owner_ref=?",
                (source_id, owner_ref),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def finalize(self, candidate: AdoptionRun, checkpoint: dict, *, expected_revision: int) -> None:
        body = candidate.model_dump_json(exclude_none=True)
        checkpoint_body = json.dumps(checkpoint, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":"))
        with contextlib.closing(connect(self._path)) as connection, immediate_transaction(connection):
            result = connection.execute(
                "UPDATE project_adoption_run SET state=?,revision=?,updated_at=?,doc=? "
                "WHERE run_id=? AND revision=?",
                (candidate.state, candidate.revision, candidate.updated_at, body,
                 candidate.run_id, expected_revision),
            )
            if result.rowcount != 1:
                raise AdoptionConflictError("Adoption finalize revision conflict")
            connection.execute(
                "INSERT INTO project_adoption_checkpoint(owner_ref,source_id,cursor_digest,project_ref,updated_at,doc) "
                "VALUES(?,?,?,?,?,?) ON CONFLICT(owner_ref,source_id) DO UPDATE SET "
                "cursor_digest=excluded.cursor_digest,project_ref=excluded.project_ref,"
                "updated_at=excluded.updated_at,doc=excluded.doc",
                (candidate.owner_ref, candidate.source_id, checkpoint["cursor_digest"],
                 checkpoint.get("project_ref"), candidate.updated_at, checkpoint_body),
            )


__all__ = ["AdoptionConflictError", "AdoptionNotFoundError", "ObjectDbAdoptionRepository"]
