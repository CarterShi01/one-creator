"""Transactional Object DB repository for Message and per-principal disposition."""

from __future__ import annotations

import base64
import hashlib
import json

from storage.relational import SQLiteFactory, SQLiteRepository
from oc_app.bootstrap.storage import repository_factory

from ..api import MessageConflict
from ..domain import transition


_PRIORITY_RANK = {"low": 0, "normal": 1, "high": 2, "urgent": 3}


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _encode_cursor(principal_ref: str, state: str, kind: str, priority: str,
                   message: dict) -> str:
    value = {
        "v": 1, "p": principal_ref, "s": state, "k": kind, "r": priority,
        "after": [
            _PRIORITY_RANK.get(str(message.get("priority")), -1),
            str(message.get("occurred_at") or ""), str(message.get("message_id") or ""),
        ],
    }
    return base64.urlsafe_b64encode(_json(value).encode()).decode().rstrip("=")


def _decode_cursor(cursor: str, principal_ref: str, state: str, kind: str,
                   priority: str) -> tuple[int, str, str] | None:
    selected = str(cursor or "").strip()
    if not selected:
        return None
    try:
        raw = base64.urlsafe_b64decode(selected + "=" * (-len(selected) % 4))
        value = json.loads(raw)
        after = value["after"]
    except Exception as error:
        raise ValueError("invalid Message cursor") from error
    if (
        not isinstance(value, dict) or value.get("v") != 1
        or value.get("p") != principal_ref or value.get("s") != state
        or value.get("k") != kind or value.get("r") != priority
        or not isinstance(after, list) or len(after) != 3
        or type(after[0]) is not int or not all(isinstance(item, str) for item in after[1:])
    ):
        raise ValueError("Message cursor does not match the current principal and filters")
    return after[0], after[1], after[2]


class ObjectDbMessageRepository(SQLiteRepository):
    def __init__(self, path=None, *, factory: SQLiteFactory | None = None, connection=None) -> None:
        super().__init__(factory=repository_factory(path, factory=factory), connection=connection)

    def put(self, message: dict) -> dict:
        encoded = _json(message)
        with self._write() as connection:
            row = connection.execute(
                "SELECT payload_digest,doc FROM message WHERE producer_id=? AND source_event_key=?",
                (message["producer_id"], message["source_event_key"]),
            ).fetchone()
            if row is not None:
                if str(row["payload_digest"]) != message["payload_digest"]:
                    raise MessageConflict("Message idempotency conflict: " + message["message_id"])
                return {"created": False, "message": json.loads(row["doc"])}
            connection.execute(
                "INSERT INTO message(message_id,recipient_ref,producer_id,source_event_key,"
                "message_type,kind,priority,completion_policy,state,occurred_at,received_at,"
                "resolved_at,withdrawn_at,revision,payload_digest,doc) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    message["message_id"], message["recipient_ref"], message["producer_id"],
                    message["source_event_key"], message["message_type"], message["kind"],
                    message["priority"], message["completion_policy"], message["state"],
                    message["occurred_at"], message["received_at"], message["resolved_at"],
                    message["withdrawn_at"], message["revision"], message["payload_digest"], encoded,
                ),
            )
        return {"created": True, "message": message}

    def get(self, message_id: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM message WHERE message_id=?", (message_id,),
            ).fetchone()
        return json.loads(row["doc"]) if row is not None else None

    def get_by_source(self, producer_id: str, source_event_key: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM message WHERE producer_id=? AND source_event_key=?",
                (producer_id, source_event_key),
            ).fetchone()
        return json.loads(row["doc"]) if row is not None else None

    def transition(self, message_id: str, producer_id: str, state: str,
                   at: str, reason_code: str = "") -> dict:
        with self._write() as connection:
            row = connection.execute(
                "SELECT producer_id,revision,doc FROM message WHERE message_id=?", (message_id,),
            ).fetchone()
            if row is None:
                raise KeyError(message_id)
            if str(row["producer_id"]) != producer_id:
                raise PermissionError("producer cannot transition another producer's Message")
            current = json.loads(row["doc"])
            if current.get("state") == state:
                return {"changed": False, "message": current}
            updated = transition(current, state=state, now=at, reason_code=reason_code)
            changed = connection.execute(
                "UPDATE message SET state=?,resolved_at=?,withdrawn_at=?,revision=?,doc=? "
                "WHERE message_id=? AND revision=?",
                (updated["state"], updated["resolved_at"], updated["withdrawn_at"],
                 updated["revision"], _json(updated), message_id, row["revision"]),
            ).rowcount
            if changed != 1:
                raise MessageConflict("Message revision conflict")
        return {"changed": True, "message": updated}

    def disposition(self, message_id: str, principal_ref: str) -> dict | None:
        with self._read() as connection:
            row = connection.execute(
                "SELECT doc FROM message_disposition WHERE message_id=? AND principal_ref=?",
                (message_id, principal_ref),
            ).fetchone()
        return json.loads(row["doc"]) if row is not None else None

    def list(self, principal_ref: str, state: str, kind: str, priority: str,
             limit: int, cursor: str, include_snoozed: bool,
             now: str) -> tuple[list[tuple[dict, dict | None]], str]:
        bounded = max(1, min(int(limit), 200))
        after = _decode_cursor(cursor, principal_ref, state, kind, priority)
        clauses = ["m.recipient_ref=?"]
        values: list[object] = [principal_ref]
        if state != "all":
            clauses.append("m.state=?")
            values.append(state)
        if kind:
            clauses.append("m.kind=?")
            values.append(kind)
        if priority:
            clauses.append("m.priority=?")
            values.append(priority)
        if not include_snoozed:
            clauses.append("(d.snoozed_until IS NULL OR d.snoozed_until<=?)")
            values.append(now)
        rank_sql = (
            "CASE m.priority WHEN 'urgent' THEN 3 WHEN 'high' THEN 2 "
            "WHEN 'normal' THEN 1 WHEN 'low' THEN 0 ELSE -1 END"
        )
        if after is not None:
            rank, occurred_at, identity = after
            clauses.append(
                "(" + rank_sql + " < ? OR (" + rank_sql + " = ? AND "
                "(m.occurred_at < ? OR (m.occurred_at = ? AND m.message_id > ?))))"
            )
            values.extend((rank, rank, occurred_at, occurred_at, identity))
        values.append(bounded + 1)
        with self._read() as connection:
            rows = connection.execute(
                "SELECT m.doc AS message_doc,d.doc AS disposition_doc FROM message m "
                "LEFT JOIN message_disposition d ON d.message_id=m.message_id "
                "AND d.principal_ref=m.recipient_ref WHERE " + " AND ".join(clauses) +
                " ORDER BY " + rank_sql + " DESC,m.occurred_at DESC,m.message_id ASC LIMIT ?",
                tuple(values),
            ).fetchall()
        selected = [
            (json.loads(row["message_doc"]),
             json.loads(row["disposition_doc"]) if row["disposition_doc"] else None)
            for row in rows[:bounded]
        ]
        next_cursor = (
            _encode_cursor(principal_ref, state, kind, priority, selected[-1][0])
            if len(rows) > bounded and selected else ""
        )
        return selected, next_cursor

    def apply_disposition(self, message_id: str, principal_ref: str, operation: str,
                          expected_revision: int, idempotency_key: str, now: str,
                          until: str = "") -> dict:
        if operation not in {"read", "snooze", "acknowledge"}:
            raise ValueError("unknown Message disposition operation")
        if type(expected_revision) is not int or expected_revision < 0:
            raise ValueError("expected_revision must be a non-negative integer")
        if not idempotency_key or len(idempotency_key) > 128:
            raise ValueError("idempotency_key is required and must not exceed 128 characters")
        request_digest = hashlib.sha256(_json({
            "message_id": message_id, "operation": operation,
            "expected_revision": expected_revision, "until": until,
        }).encode()).hexdigest()
        receipt_ref = "message-receipt://" + hashlib.sha256(
            f"{principal_ref}\0{idempotency_key}".encode()
        ).hexdigest()[:32]
        with self._write() as connection:
            prior = connection.execute(
                "SELECT request_digest,result_doc FROM message_command_receipt "
                "WHERE principal_ref=? AND idempotency_key=?",
                (principal_ref, idempotency_key),
            ).fetchone()
            if prior is not None:
                if prior["request_digest"] != request_digest:
                    raise MessageConflict("idempotency key was reused for a different command")
                result = json.loads(prior["result_doc"])
                return {**result, "replayed": True}
            row = connection.execute(
                "SELECT revision,recipient_ref,completion_policy,state,doc FROM message WHERE message_id=?",
                (message_id,),
            ).fetchone()
            if row is None or row["recipient_ref"] != principal_ref:
                raise KeyError(message_id)
            message = json.loads(row["doc"])
            disposition_row = connection.execute(
                "SELECT revision,doc FROM message_disposition WHERE message_id=? AND principal_ref=?",
                (message_id, principal_ref),
            ).fetchone()
            current_revision = int(disposition_row["revision"]) if disposition_row else 0
            if current_revision != expected_revision:
                raise MessageConflict("Message disposition revision conflict")
            disposition = json.loads(disposition_row["doc"]) if disposition_row else {
                "schema": "oc.message-disposition/1", "message_ref": message["ref"],
                "principal_ref": principal_ref, "read_at": None, "snoozed_until": None,
                "acknowledged_at": None, "updated_at": now, "revision": 0,
            }
            before = _json(disposition)
            if operation == "read":
                disposition["read_at"] = disposition.get("read_at") or now
            elif operation == "snooze":
                disposition["snoozed_until"] = until
            else:
                if row["completion_policy"] != "acknowledge":
                    raise PermissionError("source-completed Message cannot be acknowledged as resolved")
                if row["state"] != "open":
                    raise ValueError("only an open Message can be acknowledged")
                disposition["read_at"] = disposition.get("read_at") or now
                disposition["acknowledged_at"] = disposition.get("acknowledged_at") or now
                message = transition(message, state="resolved", now=now)
                changed = connection.execute(
                    "UPDATE message SET state='resolved',resolved_at=?,revision=?,doc=? "
                    "WHERE message_id=? AND revision=? AND state='open'",
                    (message["resolved_at"], message["revision"], _json(message),
                     message_id, row["revision"]),
                ).rowcount
                if changed != 1:
                    raise MessageConflict("Message revision conflict")
            changed = _json(disposition) != before
            if changed:
                disposition["updated_at"] = now
                disposition["revision"] = current_revision + 1
                if disposition_row is None:
                    connection.execute(
                        "INSERT INTO message_disposition(message_id,principal_ref,read_at,"
                        "snoozed_until,acknowledged_at,updated_at,revision,doc) VALUES(?,?,?,?,?,?,?,?)",
                        (message_id, principal_ref, disposition["read_at"],
                         disposition["snoozed_until"], disposition["acknowledged_at"], now,
                         disposition["revision"], _json(disposition)),
                    )
                else:
                    count = connection.execute(
                        "UPDATE message_disposition SET read_at=?,snoozed_until=?,acknowledged_at=?,"
                        "updated_at=?,revision=?,doc=? WHERE message_id=? AND principal_ref=? AND revision=?",
                        (disposition["read_at"], disposition["snoozed_until"],
                         disposition["acknowledged_at"], now, disposition["revision"],
                         _json(disposition), message_id, principal_ref, current_revision),
                    ).rowcount
                    if count != 1:
                        raise MessageConflict("Message disposition revision conflict")
            result = {
                "changed": changed, "message": message, "disposition": disposition,
                "receipt_ref": receipt_ref, "replayed": False,
            }
            connection.execute(
                "INSERT INTO message_command_receipt(receipt_ref,principal_ref,idempotency_key,"
                "message_id,operation,request_digest,created_at,result_doc) VALUES(?,?,?,?,?,?,?,?)",
                (receipt_ref, principal_ref, idempotency_key, message_id, operation,
                 request_digest, now, _json(result)),
            )
        return result

    def open_for(self, producer_id: str, message_type: str,
                 subject_ref: str) -> tuple[dict, ...]:
        if not producer_id or not message_type or not subject_ref:
            raise ValueError("producer_id, message_type and subject_ref are required")
        return tuple(
            message for message in self.open(producer_id, message_type)
            if subject_ref in message.get("subject_refs", [])
        )

    def open(self, producer_id: str, message_type: str) -> tuple[dict, ...]:
        if not producer_id or not message_type:
            raise ValueError("producer_id and message_type are required")
        with self._read() as connection:
            rows = connection.execute(
                "SELECT doc FROM message WHERE producer_id=? AND message_type=? "
                "AND state='open' ORDER BY occurred_at DESC,message_id",
                (producer_id, message_type),
            ).fetchall()
        return tuple(json.loads(row["doc"]) for row in rows)


__all__ = ["ObjectDbMessageRepository"]
