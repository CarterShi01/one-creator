"""run_outbox: the event surface for run semantics, written into the
shared database.

## Why this module has to exist

Before switching backends, a comment on the old kanban module held
true: task events were already an append-only event log, so it could
be used directly as an outbox. That was borrowing an existing table
from the old backend to serve as the event stream. Once cards moved to
the new backend, that borrowing stopped working — the new backend has
no concept of an event at all (its CLI only offers create, list, edit,
view, archive, complete, demote, and its markdown cards have no event
section). Without a new home for the event stream, a card living on the
new backend would have zero events in the old system entirely, so a
board digest's recent-events field would always read empty and a card
observation's cursor would always read None — no error, just silent
distortion, and a board digest's whole purpose is refreshing from the
board every round rather than trusting a stale board cached in
conversation memory. That would make it refresh into a blank slate
every round while looking completely normal.

So the event stream moved into the shared database alongside ordering:
a card's content lives in the new backend, while ordering and events —
the truth — live in the shared database.

## Three structural differences from the old backend, the easiest to trip on during migration

1. Every query always carries a board. The old backend was one SQLite
   file per board, so a board-wide read meant reading the whole file
   with no board predicate needed in the SQL at all; the shared database
   is one global store, so omitting a board filter would leak events
   from a different board, even a different project, to the caller.
2. id is a globally incrementing sequence, not per-board. A cursor is
   only comparable within the same board — comparing across boards is
   meaningless (the old backend's per-file sequences each started at 1
   too, so cross-board comparison was equally meaningless there — same
   semantics, different origin).
3. A run's authority is the lease, not a current-run-id field on the
   card. A Backlog card has no such field and shouldn't — that's a
   runtime fact, and writing it into markdown would conflict with the
   shared database. So run checking asks the lease mechanism instead.

## Boundary: this module only handles events and runs, never touching a card

Writing a card is the backend module's job. Ordering between the two is
always the same direction: here first, then the card — acquire the
lease before writing the file.

"""
import json
import os
import time
from contextlib import contextmanager

from oc_app.persistence.object_db import connect


# two closed sets kept identical to the facade module byte for byte —
# switching backends is not the moment to also change vocabulary
OUTBOX_KINDS = {"status", "done", "fail", "blocked", "discovery", "note"}
SIGNAL_KINDS = {"done", "blocked", "failed"}


@contextmanager
def _conn():
    override = os.environ.get("OC_LEASE_DB")
    connection = connect(os.path.abspath(os.path.expanduser(override)) if override else None)
    try:
        yield connection
    finally:
        connection.close()


def _owner_ref(value=None):
    text = str(value or "anonymous").strip().lower()
    return text if text.startswith("principal://") else "principal://%s" % text


def _now():
    """ISO-8601 UTC, second precision — matching the shape of the record
table's own timestamp column, so the two tables align by time easily."""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _board(board):
    """Normalizes board to a string, always. An empty board raises directly,
    never falling back to an empty string.

    Falling back to an empty string would turn "forgot to pass a board"
    into "wrote into a board literally named empty string," and that
    board's events would never be read back, since a read always carries
    a real board — silently losing events.
    """
    text = str(board or "").strip()
    if not text:
        raise ValueError("run_outbox 的每次读写都必须带 board(oc.db 是全局库,不带就会串板)")
    return text


def _row(r):
    try:
        payload = json.loads(r["payload"]) if r["payload"] else None
    except Exception:  # noqa: BLE001 — one malformed payload
    # shouldn't crash the whole read
        payload = None
    return {"id": r["id"], "card": r["card_id"], "kind": r["kind"],
            "payload": payload, "created_at": r["created_at"]}


# writes

def append(board, card_id, kind, payload=None, run_id=None):
    """Appends one event, returning its id. Append-only — never edited, never
    deleted.

    Existence checking doesn't happen here — the card lives on the new
    backend, and checking it means spawning a process or reading a file;
    doing that inside this function would add an extra IO cost to every
    single event, and it still wouldn't close the time-of-check-to-time-
    of-use gap, since the card could be archived between the check and
    the write. The caller judges existence at its own layer instead, the
    same division of labor used by the old backend.
    """
    board = _board(board)
    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO run_event(owner_ref,board,card_id,kind,payload,run_id,created_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (_owner_ref(), board, str(card_id), str(kind),
             json.dumps(payload, ensure_ascii=False) if payload else None,
             (str(run_id) if run_id is not None else None), _now()))
        return int(cur.lastrowid)


def emit(board, card_id, kind, payload=None, by=None, crosses=None, suggest_role=None,
         target_project=None, idempotency_key=None, run_id=None):
    """Inner-loop outbox reporting. Semantics match the facade module's own
    event-emission function byte for byte, including idempotency.

    The idempotency criterion matches the old implementation: the same
    idempotency key appearing on the same card is a no-op. The
    idempotency check and the insert happen inside the same connection,
    the same implicit transaction — splitting them across two separate
    connections would leave a time-of-check-to-time-of-use window, where
    two concurrent retries could each see "never sent" and each write
    their own duplicate.
    """
    if kind not in OUTBOX_KINDS:
        return {"error": "kind must be one of %s" % sorted(OUTBOX_KINDS)}
    board = _board(board)
    pl = dict(payload or {})
    for key, value in (("by", by), ("crosses", crosses), ("suggest_role", suggest_role),
                       ("target_project", target_project),
                       ("idempotency_key", idempotency_key)):
        if value is not None:
            pl[key] = value
    with _conn() as conn:
        if idempotency_key:
            for r in conn.execute(
                    "SELECT id,payload FROM run_event WHERE owner_ref=? AND board=? AND card_id=? "
                    "ORDER BY id DESC", (_owner_ref(), board, str(card_id))).fetchall():
                try:
                    old = json.loads(r["payload"]) if r["payload"] else {}
                except Exception:  # noqa: BLE001
                    continue
                if (old or {}).get("idempotency_key") == idempotency_key:
                    return {"ok": True, "event_id": r["id"], "kind": kind, "dedup": True}
        cur = conn.execute(
            "INSERT INTO run_event(owner_ref,board,card_id,kind,payload,run_id,created_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (_owner_ref(), board, str(card_id), str(kind),
             json.dumps(pl, ensure_ascii=False) if pl else None,
             (str(run_id) if run_id is not None else None), _now()))
        eid = int(cur.lastrowid)
    return {"ok": True, "event_id": eid, "kind": kind, "run_id": run_id}


def signal(board, card_id, run_id, sig, result=None, summary=None, reason=None,
           by="claude-code"):
    """A signal from an external hand to the bridge. Semantics match the
    facade module's own signal function byte for byte.

    The result-versus-summary split is preserved unchanged, and the two
    shouldn't be conflated: result is this card's own deliverable or
    conclusion; summary is the handoff meant for downstream child cards.
    An explanatory comment in the old implementation covers why both
    channels are needed.
    """
    if sig not in SIGNAL_KINDS:
        return {"error": "sig must be one of %s" % sorted(SIGNAL_KINDS)}
    payload = {"sig": sig, "run_id": run_id, "by": by}
    for key, value in (("result", result), ("summary", summary), ("reason", reason)):
        if value is not None:
            payload[key] = value
    append(board, card_id, "signal", payload, run_id=run_id)
    return {"ok": True, "card": card_id, "run_id": run_id, "sig": sig}


def read_signal(board, card_id, run_id):
    """Fetches the latest signal for a given card and run_id pair; None if
absent. Run-scoped — only recognizes this run's own signal."""
    board = _board(board)
    with _conn() as conn:
        rows = conn.execute(
            "SELECT payload FROM run_event WHERE owner_ref=? AND board=? AND card_id=? "
            "AND kind='signal' ORDER BY id DESC",
            (_owner_ref(), board, str(card_id))).fetchall()
    for r in rows:
        try:
            pl = json.loads(r["payload"]) if r["payload"] else None
        except Exception:  # noqa: BLE001
            continue
        if pl and str(pl.get("run_id")) == str(run_id):
            return pl
    return None


# reads

def events_since(board, since_id=0, limit=500, kinds=None):
    """Events with id greater than since_id, oldest first — the outer-loop
    reconciliation's own consumer cursor.

    A kinds filter is applied after the SQL query, matching the old
    implementation: limit slices the window first, then filtering by
    kind happens on top of it, so passing kinds can return fewer rows
    than limit. This is not a bug, it's cursor semantics — a cursor must
    advance monotonically, and it can't be allowed to skip over the
    non-matching ids sitting in between just because they were filtered
    out.
    """
    board = _board(board)
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, card_id, kind, payload, created_at FROM run_event "
            "WHERE owner_ref=? AND board=? AND id > ? ORDER BY id ASC LIMIT ?",
            (_owner_ref(), board, int(since_id), int(limit))).fetchall()
    return [_row(r) for r in rows if not kinds or r["kind"] in kinds]


def events_after(board, since, limit=500, kinds=None):
    """Reads by wall clock: created_at strictly later than since."""
    board = _board(board)
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, card_id, kind, payload, created_at FROM run_event "
            "WHERE owner_ref=? AND board=? AND created_at > ? "
            "ORDER BY created_at ASC,id ASC LIMIT ?",
            (_owner_ref(), board, str(since or ""), int(limit))).fetchall()
    return [_row(r) for r in rows if not kinds or r["kind"] in kinds]


def latest_event(board, card_id):
    """The latest event on one card — the cursor a card observation reads;
None if absent."""
    board = _board(board)
    with _conn() as conn:
        r = conn.execute(
            "SELECT id, card_id, kind, payload, created_at, run_id FROM run_event "
            "WHERE owner_ref=? AND board=? AND card_id=? ORDER BY id DESC LIMIT 1",
            (_owner_ref(), board, str(card_id))).fetchone()
    if r is None:
        return None
    out = _row(r)
    out["run_id"] = r["run_id"]
    return out


def latest_events(board, card_ids):
    """Fetches multiple cards' latest events in one call, keyed by card id.

    Used by an active-runs listing. Querying card by card is an N+1
    pattern that turns into hundreds of round trips on a large board —
    the exact same reasoning already applied to a held-map lookup
    elsewhere in the boundary.
    """
    board = _board(board)
    ids = [str(c) for c in (card_ids or [])]
    if not ids:
        return {}
    marks = ",".join("?" for _ in ids)
    with _conn() as conn:
        rows = conn.execute(
            "SELECT e.id, e.card_id, e.kind, e.payload, e.created_at FROM run_event e "
            "JOIN (SELECT card_id, MAX(id) AS id FROM run_event "
            "      WHERE owner_ref=? AND board=? AND card_id IN (%s) GROUP BY card_id) latest "
            "ON latest.id = e.id" % marks, (_owner_ref(), board, *ids)).fetchall()
    return {r["card_id"]: _row(r) for r in rows}


def latest_signals(board, card_ids):
    """一次拿多张卡各自最新的一条 signal → ``{card_id: event}``。

    下游 completion sink 只需要它的直接依赖交接。不能用
    ``events_since(..., limit=N)`` 从事件流头部扫：大板超过 N 条事件后，最新交接会
    被窗口截掉。这里在 SQL 内按 card 收窄，再从 newest-first 结果中各取第一条。
    """
    board = _board(board)
    ids = [str(c) for c in (card_ids or [])]
    if not ids:
        return {}
    marks = ",".join("?" for _ in ids)
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, card_id, kind, payload, created_at FROM run_event "
            "WHERE owner_ref=? AND board=? AND kind='signal' AND card_id IN (%s) "
            "ORDER BY id DESC" % marks, (_owner_ref(), board, *ids)).fetchall()
    out = {}
    for row in rows:
        card_id = str(row["card_id"])
        if card_id not in out:
            out[card_id] = _row(row)
    return out


def board_activity(board):
    """A board's own time-dimension summary: last-move time, oldest-blocked
    time, and event count.

    An empty board returns None for every time field — never 0, never
    today, since no events means the board's state is unknown, not that
    it was just touched.

    One necessary difference from the old backend: there, the oldest-
    blocked timestamp joined against current card status to exclude
    cards that were blocked historically and later released. There's no
    table to join against here, since cards live on the new backend, so
    this can only ever return "the oldest blocked event on record." A
    caller wanting the precise value has to filter using the current set
    of blocked cards itself — see the pattern an existing board-activity
    function already follows.
    """
    board = _board(board)
    with _conn() as conn:
        row = conn.execute(
            "SELECT MAX(created_at) AS last_move,COUNT(*) AS n FROM run_event "
            "WHERE owner_ref=? AND board=?", (_owner_ref(), board)).fetchone()
        oldest = conn.execute(
            "SELECT MIN(created_at) AS oldest FROM run_event "
            "WHERE owner_ref=? AND board=? AND kind='blocked'",
            (_owner_ref(), board)).fetchone()
    return {"board": board,
            "last_move_at": (row["last_move"] if row else None),
            "oldest_blocked_at": (oldest["oldest"] if oldest else None),
            "event_count": int(row["n"]) if row and row["n"] is not None else 0}


def blocked_since(board, card_ids):
    """The earliest blocked-event timestamp for each card in a given set,
    keyed by card id.

    This patches the gap noted above: a caller feeding in the current
    set of still-blocked cards can compute an oldest-blocked value
    equivalent to the old backend's own, without needing a tasks table
    ported over too.
    """
    board = _board(board)
    ids = [str(c) for c in (card_ids or [])]
    if not ids:
        return {}
    marks = ",".join("?" for _ in ids)
    with _conn() as conn:
        rows = conn.execute(
            "SELECT card_id, MIN(created_at) AS at FROM run_event "
            "WHERE owner_ref=? AND board=? AND kind='blocked' AND card_id IN (%s) "
            "GROUP BY card_id" % marks, (_owner_ref(), board, *ids)).fetchall()
    return {r["card_id"]: r["at"] for r in rows}


def closed_runs(board, limit=2000):
    """Closed execution attempts — the deterministic source for the Records
    projection.

    This deliberately isn't a like-for-like port of the old backend's
    own structure; know the difference before reading further. The old
    backend had a dedicated table recording each attempt's profile,
    outcome, and end time; the shared database has no such table, and
    deliberately doesn't get one — an attempt's start is already recorded
    by the lease, and its end by a terminal event, so adding a third
    table would create a third source of run truth, exactly the shape a
    cross-machine handoff document warns against most strongly.

    So this is derived from the outbox's own terminal events (done/fail)
    instead: one terminal event equals one closed attempt. profile is
    always None here — it was a concept belonging to the old backend's
    own worker model, and the new execution surface has no equivalent.
    """
    board = _board(board)
    maximum = max(1, min(int(limit), 5000))
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, card_id, kind, run_id, created_at, payload FROM run_event "
            "WHERE owner_ref=? AND board=? AND kind IN ('done','fail') "
            "ORDER BY id DESC LIMIT ?", (_owner_ref(), board, maximum)).fetchall()
    out = []
    for r in reversed(rows):
        try:
            pl = json.loads(r["payload"]) if r["payload"] else {}
        except Exception:  # noqa: BLE001
            pl = {}
        out.append({"board": board,
                    "run_id": r["run_id"],
                    "card_id": r["card_id"],
                    "profile": None,
                    "outcome": ("done" if r["kind"] == "done" else "fail"),
                    "ended_at": r["created_at"],
                    "created_by": (pl or {}).get("by")})
    return {"board": board, "runs": out}


__all__ = ["OUTBOX_KINDS", "SIGNAL_KINDS", "append", "emit", "signal", "read_signal",
           "events_since", "events_after", "latest_event", "latest_events", "latest_signals",
           "board_activity", "blocked_since", "closed_runs"]
