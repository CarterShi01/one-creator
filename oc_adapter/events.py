"""Kanboard comment projection of Prefect/Card events for frozen cursors."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from . import kanboard as KB


MARK = "OC_EVENT "


def _event(row, card):
    body = str(row.get("comment") or "")
    position = body.find(MARK)
    if position < 0:
        return None
    try:
        value = json.loads(body[position + len(MARK):])
    except ValueError:
        return None
    return {"id": int(row.get("id") or 0), "card": str(card),
            "kind": value.get("kind"), "payload": value.get("payload") or {},
            "run_id": value.get("run_id"),
            "created_at": datetime.fromtimestamp(int(row.get("date_creation") or 0), timezone.utc).isoformat()}


def append(board, card_id, kind, payload=None, run_id=None):
    value = {"kind": kind, "payload": payload or {}, "run_id": run_id}
    result = KB.add_comment(board, card_id, MARK + json.dumps(value, sort_keys=True), "prefect")
    return {"ok": bool(result.get("ok")), "id": result.get("id"), **value}


def emit(board, card_id, kind, payload=None, by=None, crosses=None, suggest_role=None,
         target_project=None, idempotency_key=None, run_id=None):
    extra = {"by": by, "crosses": crosses, "suggest_role": suggest_role,
             "target_project": target_project, "idempotency_key": idempotency_key}
    return append(board, card_id, kind, {**(payload or {}),
                  **{k: v for k, v in extra.items() if v is not None}}, run_id)


def _all(board):
    project, unit = str(board).split("/", 1)
    rows = []
    for card in KB.list_cards(project, unit, include_archive=True):
        rows += [event for raw in KB.comments(board, card["id"])
                 if (event := _event(raw, card["id"]))]
    return sorted(rows, key=lambda row: row["id"])


def events_since(board, since_id=0, limit=500, kinds=None):
    return [row for row in _all(board) if row["id"] > int(since_id or 0)
            and (not kinds or row["kind"] in kinds)][:limit]


def events_after(board, since, limit=500, kinds=None):
    return events_since(board, since_id=since, limit=limit, kinds=kinds)


def latest_event(board, card_id):
    rows = [row for row in _all(board) if row["card"] == str(card_id)]
    return rows[-1] if rows else None


def latest_events(board, card_ids):
    return {str(card): latest_event(board, card) for card in card_ids if latest_event(board, card)}


def signal(board, card_id, run_id, sig, result=None, summary=None, reason=None, by=None):
    return emit(board, card_id, "signal", {"sig": sig, "result": result,
                "summary": summary, "reason": reason}, by=by, run_id=run_id)


def read_signal(board, card_id, run_id):
    rows = [row for row in _all(board) if row["card"] == str(card_id)
            and row["kind"] == "signal" and str(row.get("run_id")) == str(run_id)]
    return rows[-1] if rows else None


def latest_signals(board, card_ids):
    out = {}
    rows = _all(board)
    for card in card_ids:
        found = [row for row in rows if row["card"] == str(card) and row["kind"] == "signal"]
        if found:
            out[str(card)] = found[-1]
    return out


def board_activity(board):
    rows = _all(board)
    return {"last_move_at": rows[-1]["created_at"] if rows else None,
            "event_count": len(rows)}


def blocked_since(board, card_ids):
    return {str(card): row["created_at"] for card in card_ids
            for row in [next((e for e in _all(board) if e["card"] == str(card)
                             and e["kind"] == "blocked"), None)] if row}


def closed_runs(board, limit=2000):
    return [row for row in _all(board) if row["kind"] in {"done", "cancelled"}][-limit:]
