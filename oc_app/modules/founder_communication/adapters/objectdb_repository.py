"""Object DB adapter for the durable Founder inbox."""

from __future__ import annotations

import base64
import json

from storage.relational import SQLiteFactory, SQLiteRepository
from oc_app.bootstrap.storage import repository_factory

from ..api import FounderSignalConflict
from ..domain import resolve_signal


_SEVERITY_RANK = {"ok": 0, "info": 1, "high": 2, "critical": 3}


def _encode_cursor(signal: dict) -> str:
    value = [
        1 if signal.get("blocking") else 0,
        _SEVERITY_RANK.get(str(signal.get("severity")), -1),
        str(signal.get("occurred_at") or ""),
        str(signal.get("signal_id") or ""),
    ]
    raw = json.dumps(value, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_cursor(cursor: str) -> tuple[int, int, str, str] | None:
    selected = str(cursor or "").strip()
    if not selected:
        return None
    try:
        raw = base64.urlsafe_b64decode(selected + "=" * (-len(selected) % 4))
        value = json.loads(raw)
    except Exception as error:
        raise ValueError("invalid FounderSignal cursor") from error
    if (
        not isinstance(value, list) or len(value) != 4
        or type(value[0]) is not int or type(value[1]) is not int
        or not isinstance(value[2], str) or not isinstance(value[3], str)
    ):
        raise ValueError("invalid FounderSignal cursor")
    return value[0], value[1], value[2], value[3]


class ObjectDbFounderSignalRepository(SQLiteRepository):
    def __init__(self, path=None, *, factory: SQLiteFactory | None = None, connection=None) -> None:
        super().__init__(factory=repository_factory(path, factory=factory), connection=connection)

    @staticmethod
    def _encode(signal: dict) -> str:
        return json.dumps(signal, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def put(self, signal: dict) -> dict:
        encoded = self._encode(signal)
        with self._write() as connection:
            row = connection.execute(
                "SELECT payload_digest,doc FROM founder_signal "
                "WHERE producer_id=? AND source_event_id=?",
                (signal["producer_id"], signal["source_event_id"]),
            ).fetchone()
            if row is not None:
                if str(row["payload_digest"]) != signal["payload_digest"]:
                    raise FounderSignalConflict(
                        "FounderSignal idempotency conflict: " + signal["signal_id"]
                    )
                return {"created": False, "signal": json.loads(row["doc"])}
            connection.execute(
                "INSERT INTO founder_signal("
                "signal_id,producer_id,source_event_id,signal_type,group_name,severity,"
                "blocking,state,occurred_at,received_at,resolved_at,payload_digest,doc"
                ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    signal["signal_id"], signal["producer_id"], signal["source_event_id"],
                    signal["signal_type"], signal["group"], signal["severity"],
                    1 if signal["blocking"] else 0, signal["state"],
                    signal["occurred_at"], signal["received_at"], signal["resolved_at"],
                    signal["payload_digest"], encoded,
                ),
            )
        return {"created": True, "signal": signal}

    def get(self, signal_id: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM founder_signal WHERE signal_id=?", (signal_id,),
            ).fetchone()
        return json.loads(row["doc"]) if row is not None else None

    def get_by_source(self, producer_id: str, source_event_id: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM founder_signal WHERE producer_id=? AND source_event_id=?",
                (producer_id, source_event_id),
            ).fetchone()
        return json.loads(row["doc"]) if row is not None else None

    def resolve(self, signal_id: str, producer_id: str, resolved_at: str) -> dict:
        with self._write() as connection:
            row = connection.execute(
                "SELECT producer_id,doc FROM founder_signal WHERE signal_id=?", (signal_id,),
            ).fetchone()
            if row is None:
                raise KeyError(signal_id)
            if str(row["producer_id"]) != producer_id:
                raise PermissionError("producer cannot resolve another producer's signal")
            current = json.loads(row["doc"])
            if current.get("state") == "resolved":
                return {"changed": False, "signal": current}
            updated = resolve_signal(current, now=resolved_at)
            connection.execute(
                "UPDATE founder_signal SET state='resolved',resolved_at=?,doc=? "
                "WHERE signal_id=?",
                (updated["resolved_at"], self._encode(updated), signal_id),
            )
        return {"changed": True, "signal": updated}

    def list(self, state: str = "open", group: str = "", limit: int = 100,
             cursor: str = "") -> tuple[list[dict], str]:
        bounded = max(1, min(int(limit), 200))
        after = _decode_cursor(cursor)
        clauses: list[str] = []
        values: list[object] = []
        if state != "all":
            clauses.append("state=?")
            values.append(state)
        if group:
            clauses.append("group_name=?")
            values.append(group)
        rank_sql = (
            "CASE severity WHEN 'critical' THEN 3 WHEN 'high' THEN 2 "
            "WHEN 'info' THEN 1 WHEN 'ok' THEN 0 ELSE -1 END"
        )
        if after is not None:
            blocking, severity_rank, occurred_at, signal_id = after
            clauses.append(
                "(blocking < ? OR (blocking = ? AND (" + rank_sql + " < ? OR (" +
                rank_sql + " = ? AND (occurred_at < ? OR "
                "(occurred_at = ? AND signal_id > ?))))))"
            )
            values.extend((blocking, blocking, severity_rank, severity_rank,
                           occurred_at, occurred_at, signal_id))
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        query = (
            "SELECT doc FROM founder_signal" + where +
            " ORDER BY blocking DESC," + rank_sql +
            " DESC,occurred_at DESC,signal_id ASC LIMIT ?"
        )
        values.append(bounded + 1)
        with self._read() as connection:
            rows = connection.execute(query, tuple(values)).fetchall()
        signals = [json.loads(row["doc"]) for row in rows[:bounded]]
        next_cursor = _encode_cursor(signals[-1]) if len(rows) > bounded and signals else ""
        return signals, next_cursor

    def open_for(self, producer_id: str, signal_type: str,
                 subject_ref: str) -> tuple[dict, ...]:
        if not producer_id or not signal_type or not subject_ref:
            raise ValueError("producer_id, signal_type and subject_ref are required")
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM founder_signal WHERE producer_id=? AND signal_type=? "
                "AND state='open' ORDER BY occurred_at DESC,signal_id",
                (producer_id, signal_type),
            ).fetchall()
        return tuple(
            signal for row in rows
            if subject_ref in (signal := json.loads(row["doc"])).get("subject_refs", [])
        )

    def open(self, producer_id: str, signal_type: str) -> tuple[dict, ...]:
        if not producer_id or not signal_type:
            raise ValueError("producer_id and signal_type are required")
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM founder_signal WHERE producer_id=? AND signal_type=? "
                "AND state='open' ORDER BY occurred_at DESC,signal_id",
                (producer_id, signal_type),
            ).fetchall()
        return tuple(json.loads(row["doc"]) for row in rows)


__all__ = ["FounderSignalConflict", "ObjectDbFounderSignalRepository"]
