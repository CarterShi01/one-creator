"""Compile closed Hermes attempts into metadata-only Cockpit Records."""
from __future__ import annotations

import datetime
import re

import records_tools as R


_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_SAFE_REF_PART = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@+-]{0,127}$")

# Native Hermes outcomes that unambiguously close an attempt at the human
# resolution used by Records. ``blocked`` is deliberately absent: it means the
# task needs input and can be resumed, not that its result is failed.
_OUTCOME = {
    "completed": "completed",
    "reclaimed": "canceled",
    "crashed": "failed",
    "timed_out": "failed",
    "spawn_failed": "failed",
    "gave_up": "failed",
    "protocol_violation": "failed",
}


def _iso_utc(epoch):
    try:
        value = int(epoch)
        return datetime.datetime.fromtimestamp(value, datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def compile_run(raw):
    """One native closed run -> ``record_append`` payload, or ``None``.

    Unknown, blocked or malformed attempts are ignored rather than guessed.
    Hermes summary/error/metadata are never copied into the record.
    """
    item = raw if isinstance(raw, dict) else {}
    outcome = _OUTCOME.get(str(item.get("outcome") or ""))
    timestamp = _iso_utc(item.get("ended_at"))
    board = str(item.get("board") or "")
    card_id = str(item.get("card_id") or "")
    run_id = str(item.get("run_id") or "")
    if not outcome or not timestamp:
        return None
    if not all(_SAFE_REF_PART.fullmatch(value) for value in (board, card_id, run_id)):
        return None
    receipt_id = f"run:{board}:{run_id}"
    if not _SAFE_ID.fullmatch(receipt_id):
        return None
    actor = str(item.get("profile") or "hermes")
    if not _SAFE_REF_PART.fullmatch(actor):
        actor = "hermes"
    targets = [f"project://{board}"]
    created_by = str(item.get("created_by") or "")
    if created_by.startswith("oc-workitem:"):
        workitem_id = created_by[len("oc-workitem:"):]
        if _SAFE_REF_PART.fullmatch(workitem_id):
            targets.insert(0, f"workitem://{board}/{workitem_id}")
    return {
        "receipt_id": receipt_id,
        "type": "run",
        "timestamp": timestamp,
        "actor": actor,
        "target_refs": targets,
        "outcome": outcome,
        "evidence_refs": [f"kanban://{board}/{card_id}#run-{run_id}"],
    }


def sync(board=None, db_path=None, limit=2000, read_runs=None, append=None):
    """Idempotently materialize eligible native attempts into Records."""
    if read_runs is None:
        import kanban_tools as K
        read_runs = K.closed_runs
    reader = read_runs
    writer = append or R.append
    source = reader(board=board, db_path=db_path, limit=limit)
    rows = list((source or {}).get("runs") or [])
    result = {"board": (source or {}).get("board"), "scanned": len(rows),
              "eligible": 0, "appended": 0, "deduped": 0, "skipped": 0}
    for row in rows:
        record = compile_run(row)
        if record is None:
            result["skipped"] += 1
            continue
        result["eligible"] += 1
        written = writer(**record)
        if written.get("deduped"):
            result["deduped"] += 1
        else:
            result["appended"] += 1
    return result