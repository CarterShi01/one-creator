"""SQLite persistence for Reconciliation runs, exact plans and receipts, with CAS."""

from __future__ import annotations

import json

from storage.relational import SQLiteRepository

from ..domain import ReconcilePlan, ReconcileRun


class ReconciliationConflictError(RuntimeError):
    pass


def _json(value: object) -> str:
    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="json")
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class ObjectDbReconciliationRepository(SQLiteRepository):
    def run(self, run_ref: str, owner_ref: str) -> ReconcileRun:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM reconcile_run WHERE run_ref=? AND owner_ref=?",
                (run_ref, owner_ref),
            ).fetchone()
        if row is None:
            raise KeyError(run_ref)
        return ReconcileRun.model_validate_json(row["doc"])

    def replay(self, owner_ref: str, idempotency_key: str) -> ReconcileRun | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM reconcile_run WHERE owner_ref=? AND idempotency_key=?",
                (owner_ref, idempotency_key),
            ).fetchone()
        return ReconcileRun.model_validate_json(row["doc"]) if row else None

    def list_runs(self, owner_ref: str, limit: int = 100,
                  client_id: str = "") -> list[ReconcileRun]:
        """Newest first; only one Agent connection's runs when ``client_id`` is given."""
        bounded = max(1, min(int(limit), 200))
        with self._read() as connection:
            if client_id:
                rows = connection.execute(
                    "SELECT doc FROM reconcile_run WHERE owner_ref=? "
                    "AND json_extract(doc, '$.requested_by.client_id')=? "
                    "ORDER BY updated_at DESC LIMIT ?",
                    (owner_ref, client_id, bounded),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT doc FROM reconcile_run WHERE owner_ref=? ORDER BY updated_at DESC LIMIT ?",
                    (owner_ref, bounded),
                ).fetchall()
        return [ReconcileRun.model_validate_json(row["doc"]) for row in rows]

    def put_run(self, run: ReconcileRun, *, expected_revision: int | None) -> None:
        body = _json(run)
        with self._write() as connection:
            if expected_revision is None:
                try:
                    connection.execute(
                        "INSERT INTO reconcile_run VALUES (?,?,?,?,?,?,?,?)",
                        (run.run_ref, run.owner_ref, run.idempotency_key,
                         run.state, run.revision, run.created_at, run.updated_at, body),
                    )
                except Exception as error:
                    raise ReconciliationConflictError("reconciliation run already exists") from error
                return
            cursor = connection.execute(
                "UPDATE reconcile_run SET state=?,revision=?,updated_at=?,doc=? "
                "WHERE run_ref=? AND owner_ref=? AND revision=?",
                (run.state, run.revision, run.updated_at, body,
                 run.run_ref, run.owner_ref, expected_revision),
            )
            if cursor.rowcount != 1:
                raise ReconciliationConflictError("reconciliation run revision changed")

    def put_plan(self, plan: ReconcilePlan) -> None:
        with self._write() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO reconcile_plan VALUES (?,?,?,?)",
                (plan.run_ref, plan.plan_digest, plan.created_at, _json(plan)),
            )

    def plan(self, run_ref: str, plan_digest: str) -> ReconcilePlan:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM reconcile_plan WHERE run_ref=? AND plan_digest=?",
                (run_ref, plan_digest),
            ).fetchone()
        if row is None:
            raise KeyError(plan_digest)
        return ReconcilePlan.model_validate_json(row["doc"])

    def receipt(self, run_ref: str, operation_id: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM reconcile_operation_receipt WHERE run_ref=? AND operation_id=?",
                (run_ref, operation_id),
            ).fetchone()
        return json.loads(row["doc"]) if row else None

    def begin_operation(self, run_ref: str, operation_id: str, receipt: dict, *, at: str) -> tuple[dict, bool]:
        with self._write() as connection:
            row = connection.execute(
                "SELECT doc FROM reconcile_operation_receipt WHERE run_ref=? AND operation_id=?",
                (run_ref, operation_id),
            ).fetchone()
            if row is not None:
                return json.loads(row["doc"]), False
            connection.execute(
                "INSERT INTO reconcile_operation_receipt VALUES (?,?,?,?,?)",
                (run_ref, operation_id, "started", at, _json(receipt)),
            )
        return receipt, True

    def complete_operation(self, run_ref: str, operation_id: str, receipt: dict, *, at: str) -> None:
        with self._write() as connection:
            cursor = connection.execute(
                "UPDATE reconcile_operation_receipt SET outcome=?,updated_at=?,doc=? "
                "WHERE run_ref=? AND operation_id=?",
                (str(receipt.get("outcome") or "ok"), at, _json(receipt), run_ref, operation_id),
            )
            if cursor.rowcount != 1:
                raise ReconciliationConflictError("operation receipt disappeared")


__all__ = ["ObjectDbReconciliationRepository", "ReconciliationConflictError"]
