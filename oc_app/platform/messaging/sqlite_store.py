"""SQLite Outbox/Inbox adapter with claim fencing and idempotent inserts."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
from uuid import uuid4
from typing import Sequence

from storage.api import Migration, SQLiteFactory
from storage.relational import TransactionError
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


def schema_contributions() -> tuple[Migration, ...]:
    return (
        Migration("messaging.v1", "messaging", 1, _SCHEMA, baseline=True),
        Migration("messaging.v2", "messaging", 2, _LEASE_SCHEMA,
                  dependencies=("messaging.v1",)),
    )


# Append-only migration. Stop all old workers before upgrade: pending rows stay
# pending; legacy claimed rows are deliberately requeued (at-least-once).
# v1 is frozen, including its checksum. Never permit old/new workers to mix.
_LEASE_SCHEMA = """
ALTER TABLE oc_outbox ADD COLUMN lease_token TEXT;
UPDATE oc_outbox SET state='pending', claimed_by=NULL, claimed_at=NULL
WHERE state='claimed';
"""


class SqliteMessageStore:
    """Cold adapter. Messaging owns queries; Storage owns handles/transactions.

    Inject a factory and explicitly borrow an active UoW connection for append/record.
    Path-only construction remains a compatibility seam, not auto-init.
    """

    def __init__(self, path: str | Path | None = None, *, factory: SQLiteFactory | None = None,
                 connection: sqlite3.Connection | None = None) -> None:
        from oc_app.bootstrap.storage import repository_factory
        self._factory = repository_factory(path, factory=factory)
        self.path = str(self._factory.path)
        self._connection = connection

    def _connect(self):
        return self._factory.transaction(connection=self._connection)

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
        if self._connection is not None:
            raise TransactionError("claim must commit before dispatch; do not borrow an application UoW")
        if not worker_id.strip() or limit <= 0:
            raise ValueError("worker_id and a positive claim limit are required")
        with self._connect() as connection:
            # A worker may die after claiming and before releasing. Reclaim the
            # lease after five minutes so a restart cannot strand a delivery.
            connection.execute(
                "UPDATE oc_outbox SET state = 'pending', claimed_by = NULL, claimed_at = NULL, lease_token = NULL "
                "WHERE state = 'claimed' AND julianday(claimed_at) < julianday('now', '-5 minutes')"
            )
            rows = connection.execute(
                "SELECT message_id, topic, payload_json, created_at, attempts "
                "FROM oc_outbox WHERE state = 'pending' "
                "ORDER BY created_at, message_id LIMIT ?",
                (limit,),
            ).fetchall()
            ids = [row["message_id"] for row in rows]
            lease_token = uuid4().hex
            if ids:
                placeholders = ",".join("?" for _ in ids)
                connection.execute(
                    f"UPDATE oc_outbox SET state = 'claimed', claimed_by = ?, claimed_at = ?, lease_token = ? "
                    f"WHERE state = 'pending' AND message_id IN ({placeholders})",
                    (worker_id, utc_now(), lease_token, *ids),
                )
        return tuple(
            OutboxMessage(
                message_id=row["message_id"],
                topic=row["topic"],
                payload=json.loads(row["payload_json"]),
                created_at=row["created_at"],
                attempts=int(row["attempts"]),
                lease_token=lease_token,
            )
            for row in rows
        )

    def mark_sent(self, *, message_id: str, worker_id: str, lease_token: str) -> None:
        if not lease_token:
            raise ValueError("claim lease_token required")
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE oc_outbox SET state = 'sent', sent_at = ?, claimed_by = NULL, claimed_at = NULL, lease_token = NULL "
                "WHERE message_id = ? AND state = 'claimed' AND claimed_by = ? AND lease_token = ? "
                "AND julianday(claimed_at) >= julianday('now', '-5 minutes')",
                (utc_now(), message_id, worker_id, lease_token),
            )
            if cursor.rowcount != 1:
                raise RuntimeError(f"outbox claim fence rejected mark_sent for {message_id}")

    def release(self, *, message_id: str, worker_id: str, lease_token: str, error: str) -> None:
        if not lease_token:
            raise ValueError("claim lease_token required")
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE oc_outbox SET state = 'pending', attempts = attempts + 1, "
                "last_error = ?, claimed_by = NULL, claimed_at = NULL, lease_token = NULL "
                "WHERE message_id = ? AND state = 'claimed' AND claimed_by = ? AND lease_token = ? "
                "AND julianday(claimed_at) >= julianday('now', '-5 minutes')",
                (error[:2000], message_id, worker_id, lease_token),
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
