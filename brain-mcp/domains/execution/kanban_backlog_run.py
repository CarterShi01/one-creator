"""kanban_backlog_run - the new execution surface's implementation of
kanban_tools's nine run-semantic functions plus nine mixed ones.

Division of labor with the sibling facade module: that one owns the 18
card-semantic functions, landing in the backlog's own markdown; this
module owns the nine run-semantic and nine mixed functions, landing in
the runtime database (lease sequencing plus run events) plus the card.

kanban_tools imports both with a star import, facade first and this
module second - the order matters: board_activity exists in both, and
the correct one is this module's own (see below).

How the sequencing law lands here concretely: every write function is
the same two-step sequence, and the order can never be reversed - verify
the run in the runtime database first, and only write the card second.
Reversed, this becomes a concurrency bug: writing the card first and
checking the lease after means two hands could both write the card
before either discovers it wasn't entitled to.

verify is read-only and never renews the lease - a hung hand retrying
repeatedly could otherwise hold a lease forever, locking every other
hand out permanently.

Why holder entered these four functions' signatures: the lease verifier
needs a holder, while complete/block/unblock/cancel originally carried
only an expected run id, no holder. Of three options, adding the
parameter was chosen, on this basis: the write gate must live on the
write primitives themselves. Putting it at a higher layer would leave
kanban_tools as an ungated public write surface that anyone calling it
directly could bypass sequencing on - relying on discipline rather than
structure to hold, exactly the class of trap most easily fallen into
according to a prior handoff document. The cost turned out far smaller
than expected: these four functions have only eight non-test call sites
total, not seventeen, a number that had accidentally included tests.
And it doesn't collide with the facade's own signature-alignment gate,
which covers only the 18 card-semantic functions, not these nine mixed ones.

holder=None rejects the write, fail-closed. Never falls back to an
anonymous holder - that would silently turn a forgotten holder argument
into "anyone can write," discarding the sequencing guarantee that was
just established.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import backlog_backend as B  # noqa: E402
import kanban_backlog_facade as F  # noqa: E402

# the run-surface port - execution never imports the work domain directly,
# a structural invariant.
#
# what's needed isn't the lease or outbox modules themselves, it's the
# abstract notions of a sequencing point and an event stream. Same shape
# as other cross-domain registrations elsewhere, wired up in one central place
_PLANE = {}


def register_run_plane(*, lease=None, outbox=None, external_executor=None, records=None):
    """The four things the assembly layer injects into the run surface.

    records is optional - a failed closing receipt must never drag down
    a closing action that already succeeded, the same discipline applied elsewhere.
    """
    _PLANE.update({k: v for k, v in
                   {"lease": lease, "outbox": outbox, "external_executor": external_executor,
                    "records": records}.items()
                   if v is not None})


def _plane(name):
    port = _PLANE.get(name)
    if port is None:
        raise RuntimeError(
            "run 面的 %s 端口未注入 —— execution 不直接依赖 work 域,"
            "brain-mcp 应在 wiring 里 register_run_plane(%s=…)" % (name, name))
    return port


def _lease():
    return _plane("lease")


def _outbox():
    return _plane("outbox")


def _external_executor(role):
    fn = _PLANE.get("external_executor")
    return fn(role) if (fn and role) else None


def _write_run_receipt(board, task_id, holder, outcome):
    """Closing means a receipt: once a closing action (completing or canceling
a card) succeeds, this writes a record directly.

    Replaces an earlier mechanism that periodically scanned an outbox and
    translated an older vocabulary - that mechanism had been running
    entirely idle, its vocabulary no longer matching the new outbox's
    done/fail values or timestamp format, and its own trigger point had
    already retired. Replaced instead with a direct write at the one
    place that actually knows the outcome, no translation table needed:
    complete/cancel already know the result the moment they write, with
    no reason to wait for an after-the-fact scan to guess it. The older
    vocabulary's blocked state deliberately produced no receipt - it's
    resumable, not a close - and that same criterion is preserved
    unchanged: this function is only called from complete/cancel, never from block.

    A failed receipt write never rolls back the business write, the same
    discipline used elsewhere - by the time this runs, the card is
    already closed, and rolling back an already-successful close because
    a ledger write failed would be wildly disproportionate.
    """
    writer = _PLANE.get("records")
    if writer is None:
        return
    try:
        import time
        ref = "kanban://%s/%s" % (board, task_id)
        receipt_id = "run:%s:%s" % (str(board or "").replace("/", ":"), task_id)
        # cancel is a takeover action that doesn't require holding the
        # lease (see its own docstring), so it often has no holder — a
        # generic actor is written instead, more honest than skipping the
        # receipt entirely for lack of one
        writer(receipt_id, "run", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              str(holder) if holder else "system", [ref], outcome, [ref])
    except Exception:  # noqa: BLE001 — a failed receipt write must never
    # drag down a closing action that already succeeded
        pass


BRIDGE_SKILL = "external-bridge"
_TERMINAL = frozenset(("done", "archived"))


def _gate(board, card_id, holder, run_id):
    """The write gate, shared by all four write functions. Returns None to
allow the write, otherwise returns a rejection payload.

    holder is None rejects immediately - see the module docstring: never
    falls back to an anonymous holder.
    """
    if holder is None:
        return {"ok": False, "error": "no-holder",
                "reason": "写卡必须带 holder(定序点在 oc.db 的租约上;"
                          "无 holder 无法判定这只手是否仍持有这张卡)"}
    verdict = _lease().verify(board, card_id, holder, run_id)
    if not verdict.get("ok"):
        # stale: True always forbids automatic retry — swallowing it to
        # retry anyway would discard the concurrency protection entirely
        return {"ok": False, "stale": True, "reason": verdict.get("reason")}
    return None


# the nine run-semantic functions

def emit_event(card, kind, payload=None, by=None, crosses=None, suggest_role=None,
               target_project=None, idempotency_key=None, run_id=None, board=None,
               db_path=None):
    """Converts an inner-loop outbox report into a run event in the runtime
database.

    Existence is checked at this layer, the same division of labor used
    elsewhere: a missing card means no event is emitted, avoiding an
    event stream littered with records pointing at cards that don't exist.
    """
    if F.get(card, board=board).get("error"):
        return {"error": "unknown card %s" % card}
    return _outbox().emit(board, card, kind, payload=payload, by=by, crosses=crosses,
                          suggest_role=suggest_role, target_project=target_project,
                          idempotency_key=idempotency_key, run_id=run_id)


def events_since(since_id=0, board=None, db_path=None, limit=500, kinds=None, conn=None):
    """conn/db_path are ignored — the new backend has no notion of a connection at all."""
    return _outbox().events_since(board, since_id=since_id, limit=limit, kinds=kinds)


def events_after(since, board=None, db_path=None, limit=500, kinds=None):
    return _outbox().events_after(board, since, limit=limit, kinds=kinds)


def signal(card, run_id, sig, result=None, summary=None, reason=None, by="claude-code",
           board=None, db_path=None):
    """A signal from an external hand to the bridge. The division of labor
between the result and summary channels is unchanged."""
    if F.get(card, board=board).get("error"):
        return {"error": "unknown card %s" % card}
    return _outbox().signal(board, card, run_id, sig, result=result, summary=summary,
                            reason=reason, by=by)


def read_signal(card, run_id, board=None, db_path=None):
    return _outbox().read_signal(board, card, run_id)


def check_run(task_id, run_id, board=None, db_path=None):
    """A cooperative-cancel probe for an external hand, scoped to a run.

    The criterion changed its source without changing its meaning. An
    earlier version checked a field on the card itself; a backlog card
    has no such field and shouldn't - writing runtime facts into markdown
    would conflict with the runtime database. The new authority is the
    lease: still held by me, with a matching run, means continue;
    otherwise, stop.
    """
    card = F.get(task_id, board=board)
    if card.get("error"):
        return {"alive": False, "reason": "task gone (deleted)"}
    status = card.get("status")
    held = _lease().held_by(board, task_id)
    current = (held or {}).get("run_id")
    alive = bool(status not in _TERMINAL and run_id is not None
                 and current is not None and str(current) == str(run_id))
    return {"alive": alive, "status": status, "current_run_id": current,
            "reason": ("ok — 继续" if alive else
                       "superseded: status=%s, current_run_id=%s≠你的 %s → 停手"
                       % (status, current, run_id))}


def active_runs(board=None, db_path=None, limit=500, conn=None):
    """The cockpit's read-only run projection source: active cards, run
leases, dependencies, and recent real events.

    The holder three-way classification matches the same logic used
    elsewhere exactly, judged only from structural fact, never by
    interpreting body text: blocked means human, running with an
    external hand or bridge means external, everything else means system.
    """
    maximum = max(1, min(int(limit), 5000))
    project, unit = F._split(board)
    cards = B.list_cards(project, unit)
    ready = {c["id"] for c in B.ready_cards(project, unit)}

    live = [c for c in cards if F._status_of(c, ready) in ("running", "ready", "blocked")]
    order = {"running": 0, "ready": 1, "blocked": 2}
    live.sort(key=lambda c: order.get(F._status_of(c, ready), 3))
    live = live[:maximum]

    ids = [c["id"] for c in live]
    held = _lease().held_map(board) or {}
    events = _outbox().latest_events(board, ids)

    unlocks = {}
    for c in cards:
        for dep in (c.get("dependencies") or []):
            unlocks.setdefault(dep, []).append(c["id"])

    out = []
    for c in live:
        status = F._status_of(c, ready)
        skills = c.get("skills") or []
        # normalized through the facade's own assignee helper: this function
        # reads the raw card from the list-cards call, bypassing the
        # facade's own summary shaping. A backlog card's assignee is a
        # list, and looking that up directly against the role table would
        # never match, so "external hand" would always resolve to system
        # and the cockpit's in-flight ownership would be silently wrong
        # across the board — exactly what a dedicated selftest case caught
        assignee = F._assignee(c)
        # "in flight" is judged by the lease, never by the card's own status.
        # An earlier version could check status == running, since a
        # dispatcher set that status. The new execution surface has no
        # dispatcher — a ready card claimed by a hand keeps its status
        # unchanged, and what actually changes is that it gains a lease in
        # the runtime database. Copying the old criterion verbatim would
        # leave the cockpit's "in flight" view permanently empty
        in_flight = c["id"] in held
        external = in_flight and (BRIDGE_SKILL in skills
                                  or _external_executor(assignee) is not None)
        out.append({
            "board": board,
            "card_id": c["id"],
            "run_id": (held.get(c["id"]) or {}).get("run_id"),
            "title": c.get("title"),
            "assignee": assignee,
            "status": status,
            "holder": ("human" if status == "blocked" else
                       "external" if external else "system"),
            "depends_on": list(c.get("dependencies") or []),
            "unlocks": unlocks.get(c["id"], []),
            "last_event": events.get(c["id"]),
        })
    return {"board": board, "runs": out}


def closed_runs(board=None, db_path=None, limit=2000):
    return _outbox().closed_runs(board, limit=limit)


# the nine mixed functions — the two-step pattern

def complete(task_id, result, summary=None, expected_run_id=None, board=None, db_path=None,
             holder=None):
    """Closes a card, moving it to done. A late-arriving complete call must be
rejected right here.

    The most frequently called function in this whole table, and the
    most important instance of the two-step pattern: verify the lease
    first, then write the card.
    """
    bad = _gate(board, task_id, holder, expected_run_id)
    if bad:
        bad.setdefault("reason", "")
        return {"ok": False, "stale": True,
                "reason": "run superseded — %s(无过期写入)" % bad.get("reason")} \
            if bad.get("stale") else bad
    res = F.set_status(task_id, "done", board=board)
    if res.get("ok"):
        _outbox().emit(board, task_id, "done",
                       payload={"result": result, "summary": summary},
                       run_id=expected_run_id)
        # a terminal state releases the lease immediately, rather than
        # waiting for it to expire naturally, so another hand isn't left
        # waiting the full TTL
        _lease().release(board, task_id)
        _write_run_receipt(board, task_id, holder, "completed")
    return {"ok": bool(res.get("ok")), **({} if res.get("ok") else {"error": res.get("error")})}


def block(task_id, reason, expected_run_id=None, board=None, db_path=None, holder=None):
    """Suspends a card pending a person, moving it to blocked. Guarded the
same way as complete — never allowed to block a run you no longer hold."""
    bad = _gate(board, task_id, holder, expected_run_id)
    if bad:
        return {"ok": False, "stale": True,
                "reason": "run superseded — block 被租约守卫拒绝(%s)" % bad.get("reason")} \
            if bad.get("stale") else bad
    res = F.set_status(task_id, "blocked", board=board)
    if res.get("ok"):
        _outbox().emit(board, task_id, "blocked", payload={"reason": reason},
                       run_id=expected_run_id)
        # releases the lease. blocked isn't a terminal state for the card
        # itself, since a person can still release it — but it is terminal
        # for this hand's run, which has handed control back. Without
        # releasing it, the card would sit idle for the full lease TTL
        # before the next hand could claim it, when it should be claimable
        # the instant it's unblocked. An earlier model did this implicitly
        # when the bridge process exited
        _lease().release(board, task_id)
    return {"ok": bool(res.get("ok")), **({} if res.get("ok") else {"error": res.get("error")})}


def unblock(task_id, reason=None, expected_run_id=None, board=None, db_path=None, holder=None):
    """Releases a card, sending it back for ready recomputation.

    This function never writes ready itself. In the new backend, ready
    is a computed value - a to-do whose dependencies are all terminal -
    and storing a separate ready value would put the stored and computed
    versions at odds. So this only returns the card to to-do; whether it
    becomes ready is decided the next time the dependency graph is
    recomputed, the same meaning as deferring the judgment to a separate
    recomputation elsewhere.

    Guard: the state must still be blocked - a card can be pushed forward
    in the time between a person reading the board and clicking the button.
    """
    card = F.get(task_id, board=board)
    if card.get("error"):
        return {"ok": False, "error": "unknown task %s" % task_id}
    if card.get("status") != "blocked":
        return {"ok": False, "stale": True, "status": card.get("status"),
                "reason": "卡现在是 %s,不是 blocked —— 它已经被推走了,不重复放行"
                          % card.get("status")}
    bad = _gate(board, task_id, holder, expected_run_id)
    if bad:
        return bad
    res = F.set_status(task_id, "todo", board=board)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error")}
    _outbox().emit(board, task_id, "status",
                   payload={"from": "blocked", "to": "todo", "reason": reason},
                   run_id=expected_run_id)
    after = F.get(task_id, board=board).get("status")
    return {"ok": True, "status": after, "promoted": [],
            "note": ("已放行 → ready，等对应 Hand 领取或 resident trigger 启动" if after == "ready" else
                     "已解阻,当前 %s —— 还有未完成的父卡;依赖满足后自动进 ready" % after)}


def cancel(task_id, board=None, db_path=None, holder=None):
    """Voids a card, moving it to archived: closes its run, so a late-arriving
completion from an in-flight external hand will bounce off the guard.

    cancel does not go through the shared write gate. It's a takeover
    action - the founder or cockpit pulling a card someone else is
    running out from under them - and requiring "you must already hold
    this card" would make it permanently impossible to cancel a hung
    hand, exactly the reason cancel exists. Its safety comes from
    elsewhere: once the lease is released, the original holder's own
    verify call is guaranteed to fail, and its write can never get through.
    """
    # uses an archive call, not a status write — archived isn't a status,
    # it's a location, meaning "inside the archive directory." It isn't
    # even part of the closed set of states
    project, unit = F._split(board)
    res = B.archive_card(project, unit, task_id)
    if not res.get("ok"):
        return {"ok": False, "note": "卡不存在或已 archived", "error": res.get("error")}
    _lease().release(board, task_id)          # closes the run — equivalent
    # to clearing the current run id
    _outbox().emit(board, task_id, "status", payload={"to": "archived", "by": "cancel"})
    _write_run_receipt(board, task_id, holder, "canceled")
    return {"ok": True,
            "note": "已 supersede(archived);run 关闭,过期完成将被拒。外部手靠 check_run 自停。"}


def card_observation(task_id, board=None, db_path=None, conn=None):
    """One card plus its latest event cursor. The card half reads the
backlog, the event half reads the runtime database."""
    card = F.get(task_id, board=board)
    if card.get("error"):
        return {"error": "unknown task %s" % task_id}
    event = _outbox().latest_event(board, task_id)
    held = _lease().held_by(board, task_id) or {}
    return {
        "board": board,
        "card": {"id": card.get("id"), "title": card.get("title"),
                 "body": card.get("body"), "assignee": card.get("assignee"),
                 "status": card.get("status"),
                 "created_by": card.get("created_by"),
                 "run_id": held.get("run_id"), "result": card.get("result")},
        "cursor": (str(event["id"]) if event else None),
        "last_event": ({"id": event["id"], "kind": event["kind"],
                        "created_at": event["created_at"], "run_id": event.get("run_id")}
                       if event else None),
    }


def board_digest(board=None, since_event_id=0, db_path=None, limit=20):
    """A compact snapshot refreshed from the board every turn. The card half
reads the backlog, the event half reads the runtime database's outbox."""
    running = F.list_cards(status="running", board=board, limit=limit)["cards"]
    ready = F.list_cards(status="ready", board=board, limit=limit)["cards"]
    blocked = F.list_cards(status="blocked", board=board, limit=limit)["cards"]
    evs = _outbox().events_since(board, since_id=since_event_id, limit=200,
                                 kinds={"done", "discovery", "blocked", "fail"})
    cursor = max([e["id"] for e in evs], default=since_event_id)

    def _line(c):
        return "  · %s [%s] %s" % (c["id"], c.get("assignee") or "-", c.get("title"))

    parts = ["看板快照(%s):" % board]
    parts.append("在飞 running(%d):\n" % len(running) +
                 ("\n".join(_line(c) for c in running) or "  (无)"))
    parts.append("就绪 ready(%d):\n" % len(ready) +
                 ("\n".join(_line(c) for c in ready) or "  (无)"))
    if blocked:
        parts.append("⚠ 等审批 blocked(%d):\n" % len(blocked) +
                     "\n".join(_line(c) for c in blocked))
    if evs:
        parts.append("自上次的变化:\n" + "\n".join(
            "  · %s ← %s" % (e["kind"], e["card"]) +
            ((" (%s)" % (e["payload"] or {}).get("need", "")) if e["kind"] == "discovery" else "")
            for e in evs))
    return {"board": board, "running": running, "ready": ready, "blocked": blocked,
            "recent_events": evs, "cursor": cursor, "text": "\n".join(parts)}


def board_activity(board=None, db_path=None, conn=None):
    """A board's time-dimension summary — must override the facade's own
version, which is why this module is imported after the facade.

    The facade also defines a function with this same name, but it
    returns a raw modified-time float under a different key, while both
    real consumers read a different key entirely. A key mismatch means a
    None value, means that cockpit column goes silently empty with no
    error - exactly the class of silent distortion this migration most
    needs to guard against, so this version matches the shape the two
    real consumers actually expect, with times as ISO strings rather than
    a raw modified-time float.

    This was always mixed, not card-semantic, in the first place - an
    earlier version's whole implementation read from a separate task-events table.
    """
    stats = _outbox().board_activity(board)
    # "the oldest card still blocked" — joining on current state is
    # required: a card blocked in the past and since released must not
    # count toward backlog buildup
    still = [c["id"] for c in F.list_cards(status="blocked", board=board, limit=500)["cards"]]
    oldest = min(_outbox().blocked_since(board, still).values(), default=None)
    return {"board": board,
            "last_move_at": stats.get("last_move_at"),
            "oldest_blocked_at": oldest,
            "event_count": stats.get("event_count", 0)}


_PICKABLE = ("ready", "running")


def awaiting_hand(board=None, db_path=None, limit=50):
    """The external-hand claim surface: cards an external hand may pick up,
plus a run id.

    A card qualifies if its assignee is a hand that requires external
    pulling, or if it carries an external-bridge skill. Every card must
    carry its board, needed for ownership resolution, cross-board
    claiming, and writing back.

    Why this filters ready-or-running, when an earlier version filtered
    running alone: in that earlier system, a card was already claimed as
    running by a dispatcher, with the bridge holding the run on its
    behalf, before it was ever listed - so "waiting on an external hand"
    simply meant running. The new execution surface has no dispatcher at
    all - nothing ever sets a card to running - so filtering by running
    alone would leave this claim surface permanently empty, and silently
    so: returning zero cards looks exactly like "no work available."

    In the new model, who's in flight is answered by the lease in the
    runtime database, never by the card's own status. So what's returned
    here is a set of candidates: ready means dependencies are satisfied
    and nobody has claimed it, so the caller can pick it up and act; running
    means already in flight, judged fresh if it's held by the caller
    itself (a reconnect continuing the same work) or leased and excluded
    if it's held by someone else.

    This function never writes the card and never sets running — being
    in flight belongs to the lease. Storing it as a card state too would
    be a second source of truth, exactly what deriving a value and
    separately storing it as state is meant to avoid: the two can
    disagree.
    """
    held = _lease().held_map(board) or {}
    out = []
    for status in _PICKABLE:
        for c in F.list_cards(status=status, board=board, limit=200)["cards"]:
            skills = c.get("skills") or []
            if BRIDGE_SKILL in skills or _external_executor(c.get("assignee")) is not None:
                out.append({"id": c["id"], "title": c.get("title"),
                            "assignee": c.get("assignee"),
                            "run_id": (held.get(c["id"]) or {}).get("run_id"),
                            "board": board})
    return {"board": board, "count": len(out), "awaiting": out[:limit]}


def awaiting_hand_multi(boards, db_path=None, limit=50):
    """The cross-board claim surface, an inevitable consequence of each
WorkItem having its own board. limit is a per-board cap.

    A nonexistent board is skipped, never created - the same discipline
    used elsewhere: there it guarded against silently creating an empty
    database, here it guards against silently seeding a pile of empty projects.
    """
    seen, ordered = set(), []
    for value in boards or ():
        slug = str(value or "").strip()
        if slug and slug not in seen:
            seen.add(slug)
            ordered.append(slug)

    cards, scanned, skipped, failed = [], [], [], []
    for slug in ordered:
        if not F.board_known(slug):
            skipped.append(slug)
            continue
        try:
            one = awaiting_hand(board=slug, limit=limit)
        except Exception as error:  # noqa: BLE001 — one broken board must
        # never fail the whole claim attempt
            failed.append({"board": slug,
                           "error": "%s: %s" % (type(error).__name__, str(error)[:120])})
            continue
        scanned.append(slug)
        cards.extend(one.get("awaiting") or [])

    out = {"boards": scanned, "count": len(cards), "awaiting": cards}
    if skipped:
        out["skipped_boards"] = skipped
    if failed:
        out["failed_boards"] = failed
    return out


def cancel_subgraph(root_id, board=None, db_path=None, limit=1000):
    """Voids an entire subgraph, deepest cards first. The execution half of a
full WorkItem cancel.

    An earlier audit misclassified this as dead code with zero call
    sites - incorrect: it's wired up as the cancel-subgraph port used by
    the full cancel flow, which relies on it to clean up every card.
    Deleting it as dead code would leave canceling a WorkItem changing
    only its own status while every one of its cards kept running on the board.

    A truncated graph must be treated as an error: exceeding the graph
    limit means it wasn't fully seen, and voiding without seeing it fully
    would leave live cards behind.
    """
    graph = F.subgraph(root_id, board=board, limit=limit)
    if graph.get("error") or graph.get("truncated"):
        return {"error": graph.get("error") or "WorkItem graph exceeds cancellation limit"}
    project, unit = F._split(board)
    active = [c for c in graph.get("cards") or []
              if c.get("status") not in ("done", "archived")]
    archived, failed = [], []
    # deepest cards archive first — archiving a parent first would
    # briefly orphan its children, gone parent, still-running child
    for card in sorted(active, key=lambda i: (i.get("depth", 0), str(i["id"])), reverse=True):
        if B.archive_card(project, unit, card["id"]).get("ok"):
            archived.append(card["id"])
        else:
            failed.append(card["id"])
        _lease().release(board, card["id"])      # voiding closes the run, so
        # the lease doesn't linger until it expires
    return {"ok": not failed, "root_id": root_id, "archived": archived, "failed": failed}


def find_by_created_by(created_by, board=None, db_path=None, include_archived=True):
    """Finds a card by its creator marker - the crash-recovery entry point
for the root-binding saga.

    Also misclassified as dead code by the same audit; its real caller
    is the WorkItem service's own root-binding function. It answers "have
    I already created a root card for this work" — without it, a retry
    that crashes between creating the card and recording the binding
    would create a second root card, both legal, silently forking.

    An earlier system stored this marker in its own dedicated column;
    the backlog has no such column, so it's stored in the body text
    instead, and recovered from there here.
    """
    marker = str(created_by or "").strip()
    if not marker:
        return {"error": "created_by is required"}
    project, unit = F._split(board)
    ready = {c["id"] for c in B.ready_cards(project, unit)}
    out = []
    for card in B.list_cards(project, unit, include_archive=bool(include_archived)):
        if F.created_by_of(card) != marker:
            continue
        out.append({"id": card.get("id"), "title": card.get("title"),
                    "assignee": F._assignee(card),
                    "status": F._status_of(card, ready),
                    "created_by": marker, "board": board})
    return {"board": board, "created_by": marker, "count": len(out), "cards": out}


def attachment_get(task_id, filename, board=None, db_path=None, max_bytes=None):
    """Deliberately unimplemented, failing loudly.

    An earlier handoff document assumed the backlog tool had an assets
    directory; the deployed version doesn't. Verified directly: its
    task subcommands cover only create/list/edit/view/archive/complete/
    demote, nothing attachment-related; the directory layout after init
    has no assets directory at all.

    Why this raises rather than returning empty: an attachment is
    content, and silently returning "no attachments" would let a
    downstream hand assume the card genuinely has none and proceed
    normally - wrong without ever raising an error. The gap must stay visible.

    Where this should eventually land is undecided, but it can only be
    an extension of the storage work-unit contract, never inside a
    provider-specific home directory.
    """
    raise NotImplementedError(
        "attachment_get 在 Backlog 后端下无落点 —— Backlog 1.50.1 没有 assets/,"
        "附件存放位置尚未裁决；必须位于 Storage work.unit 边界"
        "(见 handoff 2026-08-11-kanban-authority-swap/032)")
