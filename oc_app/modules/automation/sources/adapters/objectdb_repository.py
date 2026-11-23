"""Object DB adapter for the canonical Information event timeline."""

from __future__ import annotations

import json

from storage.relational import SQLiteFactory, SQLiteRepository
from oc_app.bootstrap.storage import repository_factory


class ObjectDbInformationRepository(SQLiteRepository):
    def __init__(self, path=None, *, factory: SQLiteFactory | None = None, connection=None) -> None:
        super().__init__(factory=repository_factory(path, factory=factory), connection=connection)

    @staticmethod
    def _encode(event: dict) -> str:
        return json.dumps(event, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    def put(self, event: dict) -> dict:
        encoded = self._encode(event)
        with self._write() as connection:
            existing = connection.execute(
                "SELECT doc FROM information_event WHERE event_id=?", (event["event_id"],)
            ).fetchone()
            if existing is not None:
                current = json.loads(existing["doc"])
                if current.get("payload_digest") != event.get("payload_digest"):
                    raise ValueError(f"information idempotency conflict: {event['event_id']}")
                return {"created": False, "event": current}
            connection.execute(
                "INSERT INTO information_event(event_id,source,kind,stage,priority,received_at,updated_at,doc) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (event["event_id"], event["source"], event["kind"], event["stage"],
                 event["priority"], event["received_at"], event["updated_at"], encoded),
            )
        return {"created": True, "event": event}

    def get(self, event_id: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM information_event WHERE event_id=?", (event_id,)
            ).fetchone()
        return json.loads(row["doc"]) if row is not None else None

    def save(self, event: dict, *, expected_updated_at: str) -> dict:
        encoded = self._encode(event)
        with self._write() as connection:
            cursor = connection.execute(
                "UPDATE information_event SET stage=?,priority=?,updated_at=?,doc=? "
                "WHERE event_id=? AND updated_at=?",
                (event["stage"], event["priority"], event["updated_at"], encoded,
                 event["event_id"], expected_updated_at),
            )
            if cursor.rowcount != 1:
                if connection.execute(
                    "SELECT 1 FROM information_event WHERE event_id=?", (event["event_id"],)
                ).fetchone() is None:
                    raise KeyError(event["event_id"])
                raise RuntimeError(f"information revision conflict: {event['event_id']}")
        return event

    def list(self, stage: str = "", limit: int = 100) -> list[dict]:
        bounded = max(1, min(int(limit), 500))
        with self._read() as connection:
            if stage:
                rows = connection.execute(
                    "SELECT doc FROM information_event WHERE stage=? "
                    "ORDER BY received_at DESC,event_id LIMIT ?", (stage, bounded),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT doc FROM information_event ORDER BY received_at DESC,event_id LIMIT ?",
                    (bounded,),
                ).fetchall()
        return [json.loads(row["doc"]) for row in rows]

    def counts(self) -> dict[str, int]:
        with self._read() as connection:
            rows = connection.execute(
                "SELECT stage,COUNT(*) AS count FROM information_event GROUP BY stage"
            ).fetchall()
        return {str(row["stage"]): int(row["count"]) for row in rows}


__all__ = ["ObjectDbInformationRepository"]
