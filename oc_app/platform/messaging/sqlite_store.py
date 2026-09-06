"""SQLite Outbox/Inbox adapter with claim fencing and idempotent inserts."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
from typing import Sequence

from .model import OutboxMessage, utc_now


_SCHEMA = """
CREATE TABLE IF NOT EXISTS oc_outbox (
    message_id TEXT PRIMARY KEY,
    topic TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    state TEXT NOT NULL DEFAULT 'pending',
    claimed_by TEXT,
    claimed_at TEXT,
    sent_at TEXT,
    last_error TEXT
);
CREATE INDEX IF NOT EXISTS oc_outbox_delivery
    ON oc_outbox(state, created_at, message_id);
CREATE TABLE IF NOT EXISTS oc_inbox (
    consumer TEXT NOT NULL,
    message_id TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    received_at TEXT NOT NULL,
    PRIMARY KEY (consumer, message_id)
);
"""


class SqliteMessageStore:
    """Open and initialize only when explicitly constructed at runtime."""

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        with self._connect() as connection:
            connection.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        return connection

    def append(self, message: OutboxMessage) -> bool:
        payload = message.canonical_payload()
        with self._connect() as connection:
            existing = connection.execute(
                "SELECT topic, payload_json FROM oc_outbox WHERE message_id = ?",
                (message.message_id,),
            ).fetchone()
            if existing is not None:
                if existing["topic"] != message.topic or existing["payload_json"] != payload:
                    raise ValueError(f"outbox idempotency conflict: {message.message_id}")
                return False
            connection.execute(
                "INSERT INTO oc_outbox(message_id, topic, payload_json, created_at, attempts) "
                "VALUES (?, ?, ?, ?, ?)",
                (message.message_id, message.topic, payload, message.created_at, message.attempts),
            )
        return True

    def claim(self, *, worker_id: str, limit: int = 50) -> Sequence[OutboxMessage]:
        if not worker_id.strip() or limit <= 0:
            raise ValueError("worker_id and a positive claim limit are required")
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            # A worker may die after claiming and before releasing. Reclaim the
            # lease after five minutes so a restart cannot strand a delivery.
            connection.execute(
                "UPDATE oc_outbox SET state = 'pending', claimed_by = NULL, claimed_at = NULL "
                "WHERE state = 'claimed' AND julianday(claimed_at) < julianday('now', '-5 minutes')"
            )
            rows = connection.execute(
                "SELECT message_id, topic, payload_json, created_at, attempts "
                "FROM oc_outbox WHERE state = 'pending' "
                "ORDER BY created_at, message_id LIMIT ?",
                (limit,),
            ).fetchall()
            ids = [row["message_id"] for row in rows]
            if ids:
                placeholders = ",".join("?" for _ in ids)
                connection.execute(
                    f"UPDATE oc_outbox SET state = 'claimed', claimed_by = ?, claimed_at = ? "
                    f"WHERE state = 'pending' AND message_id IN ({placeholders})",
                    (worker_id, utc_now(), *ids),
                )
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()
        return tuple(
            OutboxMessage(
                message_id=row["message_id"],
                topic=row["topic"],
                payload=json.loads(row["payload_json"]),
                created_at=row["created_at"],
                attempts=int(row["attempts"]),
            )
            for row in rows
        )

    def mark_sent(self, *, message_id: str, worker_id: str) -> None:
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE oc_outbox SET state = 'sent', sent_at = ?, claimed_by = NULL, claimed_at = NULL "
                "WHERE message_id = ? AND state = 'claimed' AND claimed_by = ?",
                (utc_now(), message_id, worker_id),
            )
            if cursor.rowcount != 1:
                raise RuntimeError(f"outbox claim fence rejected mark_sent for {message_id}")

    def release(self, *, message_id: str, worker_id: str, error: str) -> None:
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE oc_outbox SET state = 'pending', attempts = attempts + 1, "
                "last_error = ?, claimed_by = NULL, claimed_at = NULL "
                "WHERE message_id = ? AND state = 'claimed' AND claimed_by = ?",
                (error[:2000], message_id, worker_id),
            )
            if cursor.rowcount != 1:
                raise RuntimeError(f"outbox claim fence rejected release for {message_id}")

    def record(self, *, consumer: str, message_id: str, payload_hash: str) -> bool:
        if not consumer.strip() or not message_id.strip() or not payload_hash.strip():
            raise ValueError("consumer, message_id, and payload_hash are required")
        with self._connect() as connection:
            existing = connection.execute(
                "SELECT payload_hash FROM oc_inbox WHERE consumer = ? AND message_id = ?",
                (consumer, message_id),
            ).fetchone()
            if existing is not None:
                if existing["payload_hash"] != payload_hash:
                    raise ValueError(f"inbox idempotency conflict: {consumer}/{message_id}")
                return False
            connection.execute(
                "INSERT INTO oc_inbox(consumer, message_id, payload_hash, received_at) "
                "VALUES (?, ?, ?, ?)",
                (consumer, message_id, payload_hash, utc_now()),
            )
        return True


__all__ = ["SqliteMessageStore"]
