"""Durable replay fence for Runner machine commands."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from oc_app.persistence.object_db import connect, immediate_transaction


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def begin(owner: str, request_id: str, route: str, request_hash: str) -> dict | None:
    with connect() as connection, immediate_transaction(connection):
        row = connection.execute(
            "SELECT route,request_hash,state,response FROM runner_http_request WHERE owner_ref=? AND request_id=?",
            (owner, request_id),
        ).fetchone()
        if row is not None:
            if row["route"] != route or row["request_hash"] != request_hash:
                raise ValueError("idempotency_key_reused_with_different_request")
            if row["state"] == "completed":
                return json.loads(row["response"])
            raise RuntimeError("idempotency_request_in_progress")
        connection.execute(
            "INSERT INTO runner_http_request(owner_ref,request_id,route,request_hash,state,response,updated_at) VALUES(?,?,?,?,?,?,?)",
            (owner, request_id, route, request_hash, "pending", None, _now()),
        )
    return None


def complete(owner: str, request_id: str, response: dict) -> None:
    encoded = json.dumps(response, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    with connect() as connection, immediate_transaction(connection):
        connection.execute(
            "UPDATE runner_http_request SET state='completed',response=?,updated_at=? WHERE owner_ref=? AND request_id=?",
            (encoded, _now(), owner, request_id),
        )


def abandon(owner: str, request_id: str) -> None:
    with connect() as connection, immediate_transaction(connection):
        connection.execute(
            "DELETE FROM runner_http_request WHERE owner_ref=? AND request_id=? AND state='pending'",
            (owner, request_id),
        )


__all__ = ["abandon", "begin", "complete"]
