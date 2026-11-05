"""Append-only Agent Reported ledger for persistent Agent evidence."""

from __future__ import annotations

import json

from storage.migrations import Migration
from storage.relational import SQLiteRepository

from ..domain import stable_digest


SQL = """
CREATE TABLE oc_resident_reporter_binding (
 provider_ref TEXT NOT NULL,
 principal_id TEXT NOT NULL,
 created_at TEXT NOT NULL,
 PRIMARY KEY(provider_ref,principal_id)
);
CREATE TABLE oc_resident_report (
 kind TEXT NOT NULL CHECK(kind IN ('provider','definition','run','connection')),
 provider_ref TEXT NOT NULL,
 target_ref TEXT NOT NULL,
 sequence INTEGER NOT NULL CHECK(sequence>=0),
 state TEXT NOT NULL,
 observed_at TEXT NOT NULL,
 payload TEXT NOT NULL CHECK(json_valid(payload)),
 payload_digest TEXT NOT NULL CHECK(length(payload_digest)=64),
 reporter_principal_id TEXT NOT NULL,
 idempotency_key TEXT NOT NULL,
 created_at TEXT NOT NULL,
 PRIMARY KEY(kind,target_ref,sequence),
 UNIQUE(reporter_principal_id,idempotency_key)
);
CREATE INDEX oc_resident_report_latest
 ON oc_resident_report(kind,provider_ref,target_ref,sequence DESC);
"""


def schema_contributions() -> tuple[Migration, ...]:
    return (Migration("resident.v1", "resident", 1, SQL, ("team.v2",)),)


def _canonical(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _row(row) -> dict:
    value = json.loads(row["payload"])
    return {
        "kind": row["kind"], "provider_ref": row["provider_ref"],
        "target_ref": row["target_ref"], "sequence": row["sequence"],
        "state": row["state"], "observed_at": row["observed_at"],
        "payload": value, "payload_digest": row["payload_digest"],
        "reporter_principal_id": row["reporter_principal_id"],
        "idempotency_key": row["idempotency_key"], "created_at": row["created_at"],
    }


class SqlResidentReportRepository(SQLiteRepository):
    """Stores bounded facts, never provider credentials or execution output."""

    def __init__(self, *, factory, connection=None,
                 configured_bindings: tuple[tuple[str, str], ...] = ()) -> None:
        super().__init__(factory=factory, connection=connection)
        self.configured_bindings = frozenset(
            (str(provider_ref).strip(), str(principal_id).strip())
            for provider_ref, principal_id in configured_bindings
            if str(provider_ref).strip() and str(principal_id).strip()
        )

    def bind(self, provider_ref: str, principal_id: str, created_at: str) -> None:
        values = tuple(str(value or "").strip() for value in (
            provider_ref, principal_id, created_at,
        ))
        if not all(values):
            raise ValueError("complete Resident reporter binding is required")
        with self._write() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO oc_resident_reporter_binding VALUES (?,?,?)", values,
            )

    def bound(self, provider_ref: str, principal_id: str) -> bool:
        if (provider_ref, principal_id) in self.configured_bindings:
            return True
        with self._read() as connection:
            row = connection.execute(
                "SELECT 1 FROM oc_resident_reporter_binding WHERE provider_ref=? AND principal_id=?",
                (provider_ref, principal_id),
            ).fetchone()
            return row is not None

    def append(self, *, kind: str, provider_ref: str, target_ref: str,
               sequence: int, state: str, observed_at: str, payload: dict,
               principal_id: str, idempotency_key: str, created_at: str) -> dict:
        if kind not in {"provider", "definition", "run", "connection"}:
            raise ValueError("invalid Resident report kind")
        key = str(idempotency_key or "").strip()
        if not key or len(key.encode("utf-8")) > 256:
            raise ValueError("Resident report idempotency_key is required")
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
            raise ValueError("Resident report sequence must be a positive integer")
        number = sequence
        document = _canonical(payload)
        if len(document.encode("utf-8")) > 65_536:
            raise ValueError("Resident report payload is too large")
        digest = stable_digest(payload)
        with self._write() as connection:
            # Binding, replay and sequence admission share the write transaction.
            # A report is not an authority grant, even for a privileged caller.
            if (provider_ref, principal_id) not in self.configured_bindings:
                binding = connection.execute(
                    "SELECT 1 FROM oc_resident_reporter_binding WHERE provider_ref=? AND principal_id=?",
                    (provider_ref, principal_id),
                ).fetchone()
                if binding is None:
                    raise PermissionError("Resident reporter is not bound to this Provider")
            replay = connection.execute(
                "SELECT * FROM oc_resident_report WHERE reporter_principal_id=? AND idempotency_key=?",
                (principal_id, key),
            ).fetchone()
            if replay is not None:
                existing = _row(replay)
                if (existing["kind"], existing["provider_ref"], existing["target_ref"],
                    existing["sequence"], existing["payload_digest"]) != (
                        kind, provider_ref, target_ref, number, digest,
                ):
                    raise ValueError("Resident report idempotency conflict")
                return {"created": False, "report": existing}
            latest = connection.execute(
                "SELECT * FROM oc_resident_report WHERE kind=? AND target_ref=? "
                "ORDER BY sequence DESC LIMIT 1", (kind, target_ref),
            ).fetchone()
            if latest is not None:
                previous = _row(latest)
                if previous["provider_ref"] != provider_ref:
                    raise PermissionError("Resident report target belongs to another Provider")
                if number < previous["sequence"]:
                    raise ValueError("Resident report sequence is stale")
                if number == previous["sequence"]:
                    if previous["payload_digest"] != digest:
                        raise ValueError("Resident report sequence conflict")
                    return {"created": False, "report": previous}
                if number != previous["sequence"] + 1:
                    raise ValueError("Resident report sequence gap")
                if kind == "run" and previous["state"] in {"succeeded", "failed", "cancelled"}:
                    raise ValueError("terminal Resident Run cannot transition")
            elif number != 1:
                raise ValueError("Resident report sequence must start at 1")
            connection.execute(
                "INSERT INTO oc_resident_report VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (kind, provider_ref, target_ref, number, state, observed_at, document,
                 digest, principal_id, key, created_at),
            )
            stored = connection.execute(
                "SELECT * FROM oc_resident_report WHERE kind=? AND target_ref=? AND sequence=?",
                (kind, target_ref, number),
            ).fetchone()
            return {"created": True, "report": _row(stored)}

    def latest(self, kind: str, target_ref: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT * FROM oc_resident_report WHERE kind=? AND target_ref=? "
                "ORDER BY sequence DESC LIMIT 1", (kind, target_ref),
            ).fetchone()
            return _row(row) if row is not None else None

    def latest_for_provider(self, kind: str, provider_ref: str) -> list[dict]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT r.* FROM oc_resident_report r JOIN ("
                " SELECT target_ref,MAX(sequence) AS sequence FROM oc_resident_report"
                " WHERE kind=? AND provider_ref=? GROUP BY target_ref"
                ") latest ON latest.target_ref=r.target_ref AND latest.sequence=r.sequence"
                " WHERE r.kind=? AND r.provider_ref=? ORDER BY r.target_ref",
                (kind, provider_ref, kind, provider_ref),
            ).fetchall()
            return [_row(row) for row in rows]


__all__ = ["SqlResidentReportRepository", "schema_contributions"]
