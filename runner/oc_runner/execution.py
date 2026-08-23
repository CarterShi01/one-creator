"""Durable checkpoints for external Runner executions."""

from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager

from oc_app.persistence.object_db import connect, immediate_transaction


ACTIVE_STATES = frozenset({"starting", "running", "waiting_human", "recovering"})
STATES = ACTIVE_STATES | frozenset({"terminal", "cancelled", "lost"})


@contextmanager
def _conn():
    """Open the declared central Object DB, with an explicit legacy test seam."""
    override = os.environ.get("OC_LEASE_DB")
    path = os.path.abspath(os.path.expanduser(override)) if override else None
    connection = connect(path)
    try:
        yield connection
    finally:
        connection.close()


def _owner_ref(value):
    text = str(value or "anonymous").strip().lower()
    return text if text.startswith("principal://") else "principal://%s" % text


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _json(value, default):
    try:
        parsed = json.loads(value) if value else default
    except (TypeError, ValueError):
        parsed = default
    return parsed


def _row(row):
    if row is None:
        return None
    return {
        "execution_id": row["execution_id"], "board": row["board"],
        "card_id": row["card_id"], "runner_id": row["runner_id"],
        "driver": row["driver"], "executor": row["executor"],
        "claim_run_id": row["claim_run_id"], "state": row["state"],
        "external_handle": _json(row["external_handle"], {}),
        "cursor": row["cursor"], "pending_request_id": row["pending_request_id"],
        "pending_answer": _json(row["pending_answer"], None),
        "attempt_no": int(row["attempt_no"] or 1),
        "started_at": row["started_at"], "updated_at": row["updated_at"],
    }


def checkpoint(*, execution_id, board, card_id, owner, runner_id, driver, executor,
               claim_run_id, state, external_handle=None, cursor=None,
               pending_request_id=None):
    if state not in STATES:
        return {"ok": False, "error": "invalid-state", "allowed": sorted(STATES)}
    required = (execution_id, board, card_id, owner, runner_id, driver, executor)
    if not all(str(value or "").strip() for value in required):
        return {"ok": False, "error": "missing-execution-identity"}
    now = _now()
    owner_key = _owner_ref(owner)
    encoded_handle = json.dumps(external_handle or {}, ensure_ascii=False, sort_keys=True)
    with _conn() as conn:
        with immediate_transaction(conn):
            old = conn.execute(
                "SELECT board,card_id,owner_ref,runner_id,driver,executor,claim_run_id,state,"
                "attempt_no,pending_request_id,pending_answer FROM runner_execution "
                "WHERE execution_id=?", (execution_id,)).fetchone()
            if old is None:
                conn.execute(
                    "INSERT INTO runner_execution(execution_id,board,card_id,owner_ref,runner_id,driver,"
                    "executor,claim_run_id,state,external_handle,cursor,pending_request_id,attempt_no,"
                    "started_at,doc,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (execution_id, board, card_id, owner_key, runner_id, driver, executor,
                     str(claim_run_id or ""), state, encoded_handle,
                     str(cursor) if cursor is not None else None, pending_request_id, 1, now, "{}", now))
            else:
                immutable = ("board", "card_id", "owner_ref", "runner_id", "driver", "executor")
                expected = (board, card_id, owner_key, runner_id, driver, executor)
                if any(str(old[key]) != str(value) for key, value in zip(immutable, expected)):
                    return {"ok": False, "error": "execution-identity-conflict"}
                changed_run = str(old["claim_run_id"] or "") != str(claim_run_id or "")
                attempt = int(old["attempt_no"] or 1) + (1 if changed_run else 0)
                # A new pending request invalidates any answer to the previous one.
                clear_answer = (pending_request_id and
                                str(pending_request_id) != str(old["pending_request_id"] or ""))
                consumed_answer = (state in {"running", "terminal", "cancelled", "lost"}
                                   and pending_request_id is None
                                   and old["pending_answer"] is not None)
                conn.execute(
                    "UPDATE runner_execution SET claim_run_id=?,state=?,external_handle=?,cursor=?,"
                    "pending_request_id=?,pending_answer=?,attempt_no=?,updated_at=? "
                    "WHERE execution_id=? AND owner_ref=?",
                    (str(claim_run_id or ""), state, encoded_handle,
                     str(cursor) if cursor is not None else None, pending_request_id,
                     None if (clear_answer or consumed_answer) else old["pending_answer"],
                     attempt, now, execution_id, owner_key))
        row = conn.execute("SELECT * FROM runner_execution WHERE execution_id=? AND owner_ref=?",
                           (execution_id, owner_key)).fetchone()
    return {"ok": True, "execution": _row(row)}


def latest(board, card_id, owner):
    owner_key = _owner_ref(owner)
    with _conn() as conn:
        row = conn.execute(
            "SELECT * FROM runner_execution WHERE board=? AND card_id=? AND owner_ref=?"
            " ORDER BY updated_at DESC,rowid DESC LIMIT 1",
            (board, card_id, owner_key)).fetchone()
    return _row(row)


def list_active(owner, runner_id=None, limit=100):
    sql = ("SELECT * FROM runner_execution WHERE owner_ref=? AND state IN (?,?,?,?)")
    args = [_owner_ref(owner), *sorted(ACTIVE_STATES)]
    if runner_id:
        sql += " AND runner_id=?"
        args.append(runner_id)
    sql += " ORDER BY updated_at ASC LIMIT ?"
    args.append(max(1, min(500, int(limit or 100))))
    with _conn() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [_row(row) for row in rows]


def resolve_pending(board, card_id, request_id, answer, owner=None):
    """Attach the durable human answer to the matching waiting checkpoint."""
    now = _now()
    encoded = json.dumps(answer or {}, ensure_ascii=False, sort_keys=True)
    owner_key = _owner_ref(owner)
    with _conn() as conn:
        with immediate_transaction(conn):
            cur = conn.execute(
                "UPDATE runner_execution SET pending_answer=?,updated_at=?"
                " WHERE board=? AND card_id=? AND pending_request_id=?"
                " AND state='waiting_human' AND owner_ref=?",
                (encoded, now, board, card_id, str(request_id), owner_key))
    return int(cur.rowcount or 0)


def abandon(*, execution_id, board, card_id, owner, runner_id, driver, executor,
            claim_run_id, state="lost"):
    """Close a stale active checkpoint after its Card lease is already gone.

    Normal checkpoint writes remain lease-fenced.  Cancellation is the one
    unavoidable inverse: by the time a Runner observes ``work_alive=false``,
    the authoritative lease has already disappeared, so requiring that lease
    would make ``running`` records immortal.  This transition only permits
    ``cancelled|lost`` and matches the complete immutable execution identity
    plus the exact old claim token; it cannot mutate the Card or revive work.
    """
    if state not in {"cancelled", "lost"}:
        return {"ok": False, "error": "invalid-abandon-state"}
    now = _now()
    owner_key = _owner_ref(owner)
    with _conn() as conn:
        with immediate_transaction(conn):
            row = conn.execute(
                "SELECT * FROM runner_execution WHERE execution_id=? AND owner_ref=?",
                (str(execution_id or ""), owner_key)).fetchone()
            if row is None:
                return {"ok": False, "error": "execution-not-found"}
            expected = (board, card_id, owner_key, runner_id, driver, executor,
                        str(claim_run_id or ""))
            actual = (row["board"], row["card_id"], row["owner_ref"], row["runner_id"],
                      row["driver"], row["executor"], str(row["claim_run_id"] or ""))
            if any(str(left) != str(right) for left, right in zip(actual, expected)):
                return {"ok": False, "error": "execution-identity-conflict"}
            if str(row["state"] or "") not in ACTIVE_STATES:
                return {"ok": False, "error": "execution-not-active",
                        "state": str(row["state"] or "")}
            conn.execute(
                "UPDATE runner_execution SET state=?,updated_at=? "
                "WHERE execution_id=? AND owner_ref=?",
                (state, now, str(execution_id), owner_key))
        closed = conn.execute(
            "SELECT * FROM runner_execution WHERE execution_id=? AND owner_ref=?",
            (str(execution_id), owner_key)).fetchone()
    return {"ok": True, "execution": _row(closed)}


def acknowledge_terminal(board, card_id, owner, runner_id, claim_run_id):
    """Clear the retry-only terminal outcome after Brain accepted the Card terminal.

    Runner persists ``external_handle.terminal_outcome`` *before* ``work_signal`` so
    a transport failure can be retried without re-running the external Agent.  Once
    the fenced Card mutation succeeds, retaining that payload would be dangerous:
    an intentionally reopened Card gets a new claim and must not inherit an old
    delivery.  Match the exact owner/Runner/claim tuple and keep the remaining
    recovery evidence (Gateway handle and workspace).
    """
    now = _now()
    owner_key = _owner_ref(owner)
    with _conn() as conn:
        with immediate_transaction(conn):
            row = conn.execute(
                "SELECT execution_id,external_handle FROM runner_execution"
                " WHERE board=? AND card_id=? AND owner_ref=? AND runner_id=?"
                " AND claim_run_id=? AND state='terminal'"
                " ORDER BY updated_at DESC,rowid DESC LIMIT 1",
                (board, card_id, owner_key, runner_id, str(claim_run_id or ""))).fetchone()
            if row is None:
                return 0
            handle = _json(row["external_handle"], {})
            if not isinstance(handle, dict) or "terminal_outcome" not in handle:
                return 0
            handle.pop("terminal_outcome", None)
            cur = conn.execute(
                "UPDATE runner_execution SET external_handle=?,updated_at=?"
                " WHERE execution_id=? AND owner_ref=?",
                (json.dumps(handle, ensure_ascii=False, sort_keys=True), now,
                 row["execution_id"], owner_key))
    return int(cur.rowcount or 0)


__all__ = ["ACTIVE_STATES", "STATES", "checkpoint", "latest", "list_active",
           "resolve_pending", "abandon", "acknowledge_terminal"]
