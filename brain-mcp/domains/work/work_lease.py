"""An optimistic acquisition lease for the work-dispatch loop.

    Fixed a real observed waste: two hands concurrently calling the
    dispatch loop each independently redid the same batch of cards in
    full — the data layer's run-id guard kept this from corrupting
    anything, but the execution layer's compute was fully wasted.

Mechanism: the first time the dispatch loop hands a card to a hand, it
records a lease for that card via a database transaction. While the
lease is valid (45 minutes by default, overridable), other dispatch
calls see that card as leased — already claimed by another hand —
rather than awaiting, so a second hand knows immediately that someone
else is working it and skips redoing the work.

Design boundary, split into two layers — don't conflate them when
reading:

- The presentation layer (the split-and-acquire functions) is an
  advisory, optimistic lock: it only affects what the dispatch loop
  presents, never writes to the board, never touches the card state
  machine.
- The authority layer (acquire / verify / held_by) enforces that no
  write happens without a lease. It's the ordering point every hand
  shares for a run, regardless of provider type.

The transaction implementation itself is unchanged — same table, same
transaction-start statement, same TTL and holder semantics. What changed
is the authorization semantics only. run_id must now always be written
(it used to always be NULL): an authoritative claim must bind the lease
to one specific run, otherwise a late-arriving completion can't be
rejected.
- TTL expiry automatically reverts to awaiting, so a dead hand doesn't
  block a card forever; any terminal work-signal state releases
  immediately.
- Storage: a dedicated table in the shared database, keyed by board and
  card id, never exported — it's transient and TTL-bound, and reviving
  an expired lease would be worse than having none at all.

## Three changes made together, in one pass

### 1. The lease now carries holder identity

An older comment described a real limitation: leases carried no holder
identity, since hands had no stable identity, so the same hand
reconnecting after a disconnect would see its own cards as leased —
leased didn't mean forbidden, just "stop and check whether this is
yours first." Once hands gained stable identity, that limitation could
actually be fixed: the same holder returning now doesn't count as
leased against itself, and it renews and continues directly.

### 2. Cross-user contention is not blocked here

The lease only prevents duplicate work between multiple hands under the
same user — it never blocked cross-user contention, since an advisory
lock can't block anything by itself. Cross-user contention is
structurally eliminated by the dispatch loop's own dispatch gate
instead — another user's cards never appear in your response at all.
The two are defense in depth, not substitutes for each other: without
the dispatch gate, the lease alone can't block cross-user access;
without the lease, two machines under the same person duplicate work.

### 3. The fail-safe direction was deliberately reversed (understand this before touching it)

The original code returned every card as fresh on any exception, with a
comment favoring duplicate work over a missed dispatch. That tradeoff
was correct under a single-user assumption: the worst case was two of
your own machines doing the same thing, wasting compute and nothing
else.

Under multiple users it's backwards. Treating every card as fresh when
the lease layer is unavailable means someone else's card could be
dispatched to you — and it wouldn't error, it would just quietly cross
wires between people.

So now: an exception dispatches nothing at all. The criterion flipped:
better to under-dispatch (someone will notice and complain that their
work didn't show up) than to mis-dispatch (nobody notices, until the
data has already crossed).

This is a deliberate, signed reversal of a tradeoff, not an oversight —
don't revert it as though fixing a bug.

### 4. Storage moved from one JSON file per board to a single shared database table

The composite board-and-card-id key is the table's primary key, semantically
identical to the old per-board file sharding — switching storage didn't
change the fact that each board has its own lease namespace, only how
that namespace is expressed (a key prefix instead of a directory path).

The fail-closed blast radius grew slightly coarser as a known tradeoff:
before, a corrupted JSON file for one board never affected other boards;
now all boards share one database connection, so a database-layer
problem (e.g. disk full) hits every board simultaneously. The
split-and-acquire path is still wrapped in a blanket exception handler
per point three above, so the behavior is unchanged — nothing is
dispatched when unavailable — only the trigger surface for
"unavailable" shifted from a single file to a single connection.

"""
import os
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = _HERE
while _BRAIN != os.path.dirname(_BRAIN) and not os.path.isfile(os.path.join(_BRAIN, "_paths.py")):
    _BRAIN = os.path.dirname(_BRAIN)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)
import _paths  # noqa: F401,E402

import oc_store  # noqa: E402

TTL = int(os.environ.get("OC_WORK_LEASE_SECS", "2700"))   # 45min: real
# single-card execution was measured taking 9+ minutes; this leaves headroom


def _conn():
    override = os.environ.get("OC_LEASE_DB")
    return oc_store.connect_closing(os.path.abspath(os.path.expanduser(override)) if override else None)


def holder_key(holder):
    """Converts an identity dict into a stable string. No identity falls back
to a placeholder, matching the old behavior.

    Combines user and hand rather than hand alone: the same person
    switching machines and continuing is a routine case, while two
    different people's machines coincidentally sharing a hand name is
    also possible — hand alone would misjudge two different people as
    the same holder.
    """
    if isinstance(holder, dict):
        user = str(holder.get("user") or "").strip()
        hand = str(holder.get("hand") or "").strip()
        key = "%s/%s" % (user or "?", hand or "?")
        return key if key != "?/?" else "?"
    text = str(holder or "").strip()
    return text or "?"


def split_and_acquire(board, cards, holder=None):
    """Splits a list of awaiting cards into fresh and leased.

    fresh is what this caller can work on — newly leased cards plus
    cards it already held; leased is cards whose lease is still alive
    and belongs to a different holder.

    fail-closed: any exception returns nothing for both. See the module
    docstring's point three above — don't revert this to dispatching
    everything. The whole operation runs inside one transaction
    (expiring stale leases, deciding, and renewing or acquiring), the
    same atomicity level as the old implementation's read-whole-file,
    mutate-in-memory, atomically-replace-whole-file approach, just with
    the granularity narrowed from an entire board's lease table down to
    the specific rows this call touches.
    """
    try:
        now = time.time()
        me = holder_key(holder)
        board_key = str(board or "")
        fresh, leased = [], []
        with _conn() as conn:
            with oc_store.txn(conn):
                # expired leases are evicted first, at the same point in
                # time as the old implementation filtered by TTL on read.
                # judged by a stored expires_at column, no longer
                # recomputed from acquired-time plus the current TTL: the
                # expires_at column had been written on every insert but
                # never actually read — recomputing from the current TTL
                # meant changing the TTL environment variable retroactively
                # changed the effective expiry of leases that already
                # existed. Judging by the value pinned at write time is
                # the entire reason that column exists
                conn.execute(
                    "DELETE FROM work_lease WHERE board=? AND expires_at < ?",
                    (board_key, now))
                for card in cards:
                    tid = card.get("id")
                    if not tid:
                        fresh.append(card)
                        continue
                    row = conn.execute(
                        "SELECT holder, acquired_at FROM work_lease WHERE board=? AND card_id=?",
                        (board_key, tid)).fetchone()
                    if row is None:
                        conn.execute(
                            "INSERT INTO work_lease(board, card_id, holder, run_id, acquired_at, expires_at)"
                            " VALUES (?,?,?,?,?,?)",
                            (board_key, tid, me, None, now, now + TTL))
                        fresh.append(card)
                    elif me != "?" and row["holder"] == me:
                        # this is my own unfinished work — renews and
                        # hands it back as fresh. This is exactly the
                        # limitation described above where a reconnecting
                        # hand used to see its own cards as leased,
                        # fixable only once hands gained stable identity
                        conn.execute(
                            "UPDATE work_lease SET acquired_at=?, expires_at=?"
                            " WHERE board=? AND card_id=?",
                            (now, now + TTL, board_key, tid))
                        fresh.append(card)
                    else:
                        leased.append({**card, "leased_ago_s": int(now - row["acquired_at"])})
        return fresh, leased
    except Exception:  # noqa: BLE001
        # fail-closed: the lease layer being unavailable means nothing
        # gets dispatched. The old behavior dispatched everything, which
        # under multiple users could hand someone else's card to you,
        # silently. Under-dispatching gets noticed and reported;
        # mis-dispatching doesn't
        return [], []


def split_and_acquire_multi(cards, holder=None, default_board=None):
    """The cross-board version: groups cards by board, runs the single-board
    version per board, then merges back in original order.

    ## Why this can't just become one whole-table operation

    Each board runs its own independent transaction rather than folding
    every board's rows into one large transaction — one board's failure
    (say, that board's own card data being malformed) shouldn't drag
    down every other board. This is the same isolation granularity
    inherited from the old per-board-file storage; the storage changed
    but the boundary didn't.

    ## The fail-closed blast radius got finer here, which is an improvement

    When the single-board function raises, only that board dispatches
    nothing; other boards proceed normally. Previously, the whole call
    dispatched nothing on any failure — one bad board would starve every
    board of dispatched work.

    A card with no board, which shouldn't happen in practice since the
    upstream source always sets one now, falls back to a default board,
    preserving byte-for-byte the same behavior as before the migration.
    """
    grouped = {}
    order = []
    for card in cards or []:
        board = str((card or {}).get("board") or default_board or "")
        if board not in grouped:
            grouped[board] = []
            order.append(board)
        grouped[board].append(card)

    fresh_by_id, leased_all = {}, []
    for board in order:
        fresh, leased = split_and_acquire(board, grouped[board], holder=holder)
        for card in fresh:
            fresh_by_id[id(card)] = card
        leased_all.extend(leased)

    # restores the original input order — grouping is an implementation
    # detail, and a caller shouldn't see cards reordered by board
    fresh_all = [card for card in (cards or []) if id(card) in fresh_by_id]
    return fresh_all, leased_all


# authoritative claims
#
# the split-and-acquire functions above are presentation-layer
# primitives: they answer "which cards should the dispatch loop hand to
# this hand" — presentation only, never writing to the board, never
# touching the state machine.
#
# the three functions below are authority-layer primitives, answering a
# different question: "can this hand actually act on this card right
# now." The criterion shifts from "stop and check whether this is yours"
# to "no lease, no write."
#
# the transaction implementation is unchanged — same table, same
# transaction-start statement. What changed is the authorization
# semantics: these are the run-ordering point every hand shares,
# regardless of provider type.
#
# run_id must always be written from here on. It used to always be NULL,
# since the presentation layer never needed it, but an authoritative
# claim must bind the lease to one specific run — otherwise a late-
# arriving completion can't be rejected: a hand that crashed and
# reconnected, reporting "I finished," can't be distinguished from
# reporting on the current run without it


def acquire(board, card_id, holder, run_id):
    """Authoritatively claims a card. Returns ok, holder, run_id, and reason.

    ok is true in three cases: no existing lease (a new claim), an
    expired lease (a takeover), or the caller already holds it (a
    renewal). ok is false in exactly one case: the lease is alive and
    belongs to someone else.

    The same holder switching to a new run also counts as a renewal,
    updating run_id to the new one — a hand crashing, reconnecting, and
    starting a new run to continue the same card is the normal path, not
    an exception. The old run_id becomes invalid immediately, so that
    hand's late-arriving completion for the old run gets rejected by
    verification — exactly the intended effect.

    fail-closed: any exception returns ok as false, the same direction as
    the dispatch-side reversal above — a failed claim gets noticed and
    reported; a wrongly-granted claim wouldn't be.
    """
    try:
        now = time.time()
        me = holder_key(holder)
        board_key = str(board or "")
        if not card_id:
            return {"ok": False, "reason": "card_id 缺失"}
        with _conn() as conn:
            with oc_store.txn(conn):
                conn.execute("DELETE FROM work_lease WHERE board=? AND expires_at < ?",
                             (board_key, now))
                row = conn.execute(
                    "SELECT holder, run_id, expires_at FROM work_lease WHERE board=? AND card_id=?",
                    (board_key, card_id)).fetchone()
                if row is not None and (me == "?" or row["holder"] != me):
                    return {"ok": False, "holder": row["holder"], "run_id": row["run_id"],
                            "reason": "租约由 %s 持有,尚未过期" % row["holder"]}
                if row is None:
                    conn.execute(
                        "INSERT INTO work_lease(board, card_id, holder, run_id, acquired_at, expires_at)"
                        " VALUES (?,?,?,?,?,?)",
                        (board_key, card_id, me, run_id, now, now + TTL))
                else:
                    conn.execute(
                        "UPDATE work_lease SET run_id=?, acquired_at=?, expires_at=?"
                        " WHERE board=? AND card_id=?",
                        (run_id, now, now + TTL, board_key, card_id))
        return {"ok": True, "holder": me, "run_id": run_id,
                "reason": "renewed" if row is not None else "acquired"}
    except Exception as exc:  # noqa: BLE001 — fail-closed, per the
    # module docstring's reversal above
        return {"ok": False, "reason": "租约不可用(%s)" % type(exc).__name__}


def verify(board, card_id, holder, run_id):
    """A write gate: can this hand, with this run, act on this card right
    now? Returns ok and reason.

    Every write to a card must pass through here first — acquire the
    lease before writing the file. Four ways to be rejected:

    1. no lease — expired, or never acquired
    2. the lease belongs to someone else
    3. the lease belongs to me, but run_id doesn't match — this is the
       late-arriving-completion case: I crashed, someone else took over,
       or I started a new run myself, and this call is coming from a
       run that's already been superseded
    4. the lease layer is unavailable — fail-closed, no write

    Read-only, never renews. Renewing as a side effect of verification
    would let a hung hand keep its lease alive forever through repeated
    retries, permanently locking other hands out of taking over.
    Renewal happens only in the claim function — an explicit "I intend
    to keep working this."
    """
    try:
        now = time.time()
        me = holder_key(holder)
        with _conn() as conn:
            row = conn.execute(
                "SELECT holder, run_id, expires_at FROM work_lease WHERE board=? AND card_id=?",
                (str(board or ""), card_id)).fetchone()
        if row is None:
            return {"ok": False, "reason": "无租约(未领取或已过期)"}
        if float(row["expires_at"] or 0) < now:
            return {"ok": False, "reason": "租约已过期"}
        if me == "?" or row["holder"] != me:
            return {"ok": False, "reason": "租约由 %s 持有" % row["holder"]}
        if str(row["run_id"]) != str(run_id):
            return {"ok": False,
                    "reason": "run 已被取代(租约上是 %s,你带的是 %s)" % (row["run_id"], run_id)}
        return {"ok": True, "reason": "held"}
    except Exception as exc:  # noqa: BLE001 — fail-closed: an
    # unavailable lease layer means no write is permitted
        return {"ok": False, "reason": "租约不可用(%s)" % type(exc).__name__}


def held_by(board, card_id):
    """A read-only projection of a card's current lease state: holder,
    run_id, and seconds until expiry. None if no lease exists.

    Used by the cockpit, which shows holder and an expiry countdown on a
    card — Backlog has no notion of a lease at all, so this column can
    only come from here.
    """
    try:
        now = time.time()
        with _conn() as conn:
            row = conn.execute(
                "SELECT holder, run_id, expires_at FROM work_lease WHERE board=? AND card_id=?",
                (str(board or ""), card_id)).fetchone()
        if row is None or float(row["expires_at"] or 0) < now:
            return None
        return {"holder": row["holder"], "run_id": row["run_id"],
                "expires_in_s": int(float(row["expires_at"]) - now)}
    except Exception:  # noqa: BLE001 — an unreadable projection is
    # treated as absent, rather than crashing the cockpit
        return None


def held_map(board):
    """Every alive lease on a board, keyed by card id, each with holder,
    run_id, and seconds until expiry.

    Used for the cockpit's own projection. One query, not one per card —
    a 200-card board queried card by card would be 200 round trips, and
    the board refreshes at full scale every time. The cockpit's cost
    sensitivity already burned this lesson once elsewhere in an adjacent
    module (a scan that grew linearly with history); not repeating it
    here.
    """
    try:
        now = time.time()
        with _conn() as conn:
            rows = conn.execute(
                "SELECT card_id, holder, run_id, expires_at FROM work_lease"
                " WHERE board=? AND expires_at >= ?", (str(board or ""), now)).fetchall()
        return {r["card_id"]: {"holder": r["holder"], "run_id": r["run_id"],
                               "expires_in_s": int(float(r["expires_at"]) - now)}
                for r in rows}
    except Exception:  # noqa: BLE001 — an unreadable projection is
    # treated as absent, rather than crashing the cockpit
        return {}


def release(board, task_id):
    """Releases a lease immediately on a terminal work-signal state
(done/blocked/failed); fails silently, with TTL expiry as the fallback."""
    try:
        with _conn() as conn:
            with oc_store.txn(conn):
                conn.execute(
                    "DELETE FROM work_lease WHERE board=? AND card_id=?",
                    (str(board or ""), task_id))
    except Exception:  # noqa: BLE001
        pass
