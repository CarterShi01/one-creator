"""The Backlog implementation of the 18 card-semantics functions a facade
module re-exports.

## Why a separate module instead of editing the facade directly

The old facade used to fail to load on a bare host, since its import
chain depended on a runtime that isn't always present there; this
implementation is independently testable from the start. Two now-removed
pieces of that old chain were deleted once the migration completed —
editing dozens of functions on a machine that can't run the regression
suite is a blind edit.

So the migration splits into two steps: the implementation lives here,
independently testable with no dependency on the old runtime, and the
facade module keeps only a one-line selection. The cutover collapses into
a single reviewable, revertible change instead of a thousand-line rewrite.

The backend-selection switch has since been removed entirely — the old
backend is fully retired, there's no second path to choose between
anymore, and the facade unconditionally imports this module plus its
run-semantics counterpart. Leaving a switch with only one legal value
would just make people think a rollback path still exists. This module
stays separate not for that switch, but for a division of labor that's
still true: the facade only promises the public surface; how the backend
is split up is an implementation detail that can be redrawn any time.

## The signature matches byte for byte; three semantic gaps are intentional (don't mistake these for bugs)

1. A connection parameter is always ignored. It carried connection-reuse
   semantics for the old backend. The new backend has no notion of a
   connection: a read parses a file directly, a write spawns a process.
   The parameter is kept only for signature compatibility — it's not an
   unfinished implementation.
2. A board's shape changed: the old backend used a bare slug; here it's
   `"<project>/<unit>"` — one work item, one board, which on the new
   backend means one unit maps to one Backlog project.
3. Ready and archived are computed, never stored. Backlog's own config
   only stores five raw statuses; ready is computed from the dependency
   graph (all dependencies reaching a terminal to-do state), and archived
   means "sitting in the archive directory." Storing a derived value as
   stored state is exactly how "stored disagrees with computed" bugs that
   can never be fully tracked down get created.

## Status vocabulary intentionally doesn't align with A2A

OC's eight status values are kept as-is. Two of them have no A2A
counterpart (A2A has no dependency graph), and unknown is OC's honest
value for that gap. The alignment point is the egress boundary, not here.

"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import backlog_backend as B  # noqa: E402

# Backlog's own stored status mapped to OC vocabulary. ready is absent
# from this table on purpose — it's computed, not stored
_STATUS = {
    "triage": "triage",
    "to do": "todo",
    "todo": "todo",
    "in progress": "running",
    "blocked": "blocked",
    "done": "done",
    "draft": "triage",
}
_OC_TO_BACKLOG = {
    "triage": "Triage", "todo": "To Do", "ready": "To Do",
    "running": "In Progress", "blocked": "Blocked", "done": "Done",
}


def _split(board):
    """Splits a board string into its project and unit halves. Raises if
either half is missing — never guesses.

    Guessing a default project would turn "wrote the wrong board name"
    into "silently wrote into a different project," one of the hardest
    classes of bug to ever track down.
    """
    parts = str(board or "").split("/", 1)
    if len(parts) != 2 or not all(parts):
        raise ValueError("board 必须是 '<project>/<unit>',实得 %r" % board)
    return parts[0], parts[1]


def _status_of(card, ready_ids):
    raw = str(card.get("status") or "").strip().lower()
    if card.get("id") in ready_ids:
        return "ready"
    return _STATUS.get(raw, "unknown")     # an unrecognized status
    # becomes unknown, and is never folded into ready


def _assignee(card):
    """Backlog's own assignee field is a list; OC's is a single string —
reconciled right here.

    Takes the first entry, never joins them: downstream code looks the
    result up against a role table, and a joined string like "a,b" would
    match no role at all, silently presenting as "no external hand."
    Multiple assignment isn't a legal OC state to begin with (one card,
    one executor), so extra entries are a data problem that shouldn't be
    quietly merged away here.
    """
    raw = card.get("assignee")
    if isinstance(raw, (list, tuple)):
        return str(raw[0]) if raw else None
    text = str(raw).strip() if raw is not None else ""
    return text or None


def _brief(card, ready_ids):
    return {"id": card.get("id"), "title": card.get("title"),
            "assignee": _assignee(card), "status": _status_of(card, ready_ids),
            "board": None, "dependencies": card.get("dependencies") or [],
            "parent_task_id": card.get("parent_task_id"),
            "milestone": card.get("milestone"), "ordinal": card.get("ordinal")}


def _all(board, include_archive=False):
    project, unit = _split(board)
    cards = B.list_cards(project, unit, include_archive=include_archive)
    ready = {c.get("id") for c in B.ready_cards(project, unit)}
    out = []
    for c in cards:
        b = _brief(c, ready)
        b["board"] = board
        out.append(b)
    return out


# read-only

def board_known(slug):
    try:
        project, unit = _split(slug)
    except ValueError:
        return False
    return os.path.isdir(B.tasks_dir(project, unit))


def known_boards():
    """Scans every project/unit pair under the central memory root for one
carrying a backlog tasks directory.

    Under the old backend this function grew linearly with history and
    never shrank back down, since there was no primitive for deleting a
    board — a separate live-boards compensation layer was written for
    exactly that reason. On the new backend, closing a work item archives
    the whole unit directory, so a board genuinely disappears — meaning
    that compensation layer can now be removed.
    """
    # obtained through the backend's own memory-space port, never by
    # importing the memory domain directly
    out = []
    for project in B.projects():
        for unit in B.units(project):
            if os.path.isdir(B.tasks_dir(project, unit)):
                out.append("%s/%s" % (project, unit))
    return sorted(out)


def boards():
    known = known_boards()
    # OC has no provider-global "current board" notion. The current
    # project/work item is always given explicitly by the calling
    # context; reading a provider-local environment variable here would
    # leak a provider's private choice into brain business state
    return {"boards": known, "current": None}


def ensure_board(slug):
    """Ensures this board's Backlog project has been initialized. Idempotent.

    Called explicitly when a work item binds its root card, so the saga's
    failure point stays clear and recordable. Card creation also keeps a
    lazy-initialization path, as a single-write boundary safeguard for
    other legitimate card producers; both paths share the same
    tasks-directory existence check, so no second board authority is
    created.

    Already-initialized is let through immediately, based on whether the
    tasks directory already exists — init is never called a second time,
    since the underlying init command's behavior on an already-initialized
    directory has never been verified, and this doesn't bet on it being
    idempotent.
    """
    project, unit = _split(slug)
    if os.path.isdir(B.tasks_dir(project, unit)):
        return {"ok": True, "already": True}
    return B.init_unit(project, unit)


# the return shape must match the facade byte for byte, not only the
# parameter names
#
# the signature-alignment selftest gate only compares parameter names and
# order — it's blind to the return value. This whole layer once drifted
# silently as a result: a listing function on the facade side returned a
# structured envelope, while this side returned a bare list, so every
# call site indexing into the envelope crashed with a type error the
# moment the backend was switched.
#
# this isn't pedantry: the entire migration strategy — keep the
# signature, swap the implementation, sixteen call sites change zero
# lines — is a bet that the return shape also matches. If the shape
# drifts, that promise is false. A dedicated return-shape selftest gate
# now covers this

def _cards_envelope(board, cards, status=None):
    return {"board": board, "status": status or "all",
            "count": len(cards), "cards": cards}


def list_cards(status=None, board=None, assignee=None, limit=50, db_path=None, conn=None):
    cards = _all(board)
    if status:
        cards = [c for c in cards if c["status"] == status]
    if assignee:
        cards = [c for c in cards if c.get("assignee") == assignee]
    return _cards_envelope(board, cards[:limit], status)


def list_ready(board=None, assignee=None, limit=20, db_path=None):
    """The key is ready, not cards — matching the facade's own listing
function exactly."""
    cards = [c for c in _all(board) if c["status"] == "ready"]
    if assignee:
        cards = [c for c in cards if c.get("assignee") == assignee]
    return {"board": board, "ready": cards[:limit]}


def list_cards_by_status(board=None, db_path=None, conn=None, per_status=200,
                         statuses=("triage", "todo", "ready", "running", "blocked", "done")):
    """Buckets are wrapped inside a columns key, matching the facade's own
envelope shape exactly."""
    full = {s: [] for s in statuses}
    for card in _all(board):
        if card["status"] in full:
            full[card["status"]].append(card)
    # truncated isn't optional decoration: the cockpit relies on it to
    # know whether a column has more rows it isn't showing — omitting it
    # would display a truncated column as though it were complete
    return {"board": board,
            "columns": {s: rows[:per_status] for s, rows in full.items()},
            "truncated": {s: len(rows) > per_status for s, rows in full.items()}}


def blocked_cards(board=None, db_path=None, limit=200):
    """A bare list — this one genuinely is a list on the facade side too;
don't wrap it."""
    return [c for c in _all(board) if c["status"] == "blocked"][:limit]


def list_for_roles(roles, status="ready", board=None, db_path=None, limit=50):
    wanted = {str(r) for r in (roles or [])}
    out = [c for c in _all(board)
           if c["status"] == status and c.get("assignee") in wanted][:limit]
    return {"board": board, "roles": sorted(wanted), "status": status,
            "count": len(out), "cards": out}


def get(task_id, board=None, db_path=None):
    project, unit = _split(board)
    card = B.get_card(project, unit, task_id)
    if not card:
        # returns a structured error envelope, never None — the facade's
        # own get contract. Callers routinely index into the error key
        # directly; returning None would make them crash with an
        # attribute error instead of taking the normal "card doesn't
        # exist" branch
        return {"error": "unknown task %s" % task_id}
    ready = {c.get("id") for c in B.ready_cards(project, unit)}
    out = _brief(card, ready)
    out["board"] = board
    out["sections"] = card.get("sections") or {}
    # body is the free-text section; the old backend's get exposed it
    # too, and callers such as card-observation code read it directly
    out["body"] = (card.get("sections") or {}).get("DESCRIPTION") or None
    return out


def subgraph(root_id, board=None, db_path=None, limit=1000, conn=None):
    """A root card's full dependency closure, following both its declared
dependencies and parent-task links downward.

    Same meaning as the old backend: an execution card is a dependency of
    its root, and task links eventually converge back onto the root along
    the execution flow.
    """
    cards = {c["id"]: c for c in _all(board)}
    if root_id not in cards:
        return {"error": "unknown task %s" % root_id}
    seen, stack, out, links = set(), [root_id], [], []
    depth = {root_id: 0}
    truncated = False
    while stack:
        cid = stack.pop()
        if cid in seen or cid not in cards:
            continue
        if len(out) >= limit:
            truncated = True          # makes clear there's more left,
            # rather than displaying a truncated result as complete
            break
        seen.add(cid)
        card = dict(cards[cid])
        card["depth"] = depth.get(cid, 0)
        out.append(card)
        for dep in (card.get("dependencies") or []):
            links.append({"parent": dep, "child": cid})
            depth.setdefault(dep, depth.get(cid, 0) + 1)
            stack.append(dep)
        for kid in [c["id"] for c in cards.values() if c.get("parent_task_id") == cid]:
            links.append({"parent": cid, "child": kid})
            depth.setdefault(kid, depth.get(cid, 0) + 1)
            stack.append(kid)
    return {"board": board, "root_id": root_id, "cards": out,
            "links": links, "truncated": truncated}


def graph_roots(board=None, db_path=None, limit=50, conn=None):
    """A sink of the graph: depended on by no card and the parent of no
card — the natural root of an execution graph."""
    cards = _all(board)
    depended = set()
    for c in cards:
        depended.update(c.get("dependencies") or [])
        if c.get("parent_task_id"):
            depended.add(c["parent_task_id"])
    # roots is a list of ids, not a list of card objects, matching the
    # facade's own comprehension exactly
    return {"board": board, "roots": [c["id"] for c in cards if c["id"] not in depended][:limit]}


# board activity is not in this module — it was moved to the run-
# semantics module.
#
# an early classification of the 18 card-semantics functions placed it
# here by mistake: the old backend's version of this function read
# purely from an events table and never touched the cards table at all —
# it's an event function through and through, belonging to run
# semantics, not card semantics.
#
# a version once lived here that computed activity from card mtime,
# returning a float-timestamp field, while the two real consumers both
# read a differently-named ISO-string field instead. Key name and type
# both mismatched, so both consumers silently got None back, and the
# cockpit column went silently blank. The correct implementation lives in
# the run-semantics module's own board_activity, sourced from the
# database outbox, with a contract that matches the old backend's byte
# for byte


def comments_of(task_id, board=None, db_path=None, limit=500, conn=None):
    """Backlog comments live as one section inside the card. An empty list is
    itself a valid answer, distinct from "this card doesn't exist" —
    callers determine existence through get(), never by this function
    returning empty.
"""
    project, unit = _split(board)
    card = B.get_card(project, unit, task_id)
    if not card:
        return []
    text = (card.get("sections") or {}).get("COMMENTS") or ""
    # keys match the facade's own comments function exactly. id, author,
    # and created_at are given as None, since markdown has none of the
    # three — None is given rather than a fabricated value, since
    # inventing an author would make a caller believe it genuinely knows
    # who wrote it
    return [{"id": None, "card": task_id, "author": None,
             "body": ln.strip(), "created_at": None}
            for ln in text.splitlines() if ln.strip()][:limit]


def comments_since(since, board=None, db_path=None, limit=500):
    """Deliberately not implemented. It read board-wide comments by a wall-
    clock cursor, which is really an outer-loop reconciliation consumer
    cursor — run semantics (events and cursors belong in the database),
    not card semantics. Implementing it here would create a second event
    source. Callers should read the database outbox instead.
"""
    raise NotImplementedError(
        "comments_since 是 run 语义(reconcile 游标),归 oc.db 的 OUTBOX,不在卡语义后端")


# writes
#
# writes here carry no ordering guarantee of their own. Ordering is the
# caller's responsibility: acquire or verify a lease first, then call
# here (lease is the lock, the file is the content). The facade never
# takes a lease itself — that would scatter "who's responsible for
# ordering" across two places

# the creator marker. It's the saga's idempotency anchor, not
# decoration.
#
# binding a work item's root card is a saga with crash recovery: create
# the root card, then write the manifest binding. If it crashes between
# the two steps, a retry has to first ask "did I already create this?" —
# answered by this exact marker. The old backend stored it in a dedicated
# column; Backlog has no such column, and card creation doesn't accept
# custom frontmatter either.
#
# so it's embedded in the body instead, since the body is something this
# code writes itself and can always read back. Losing it isn't "one
# fewer field" — it's a crash retry creating a second root card, and
# silently: both cards are individually legal, the work item has just
# forked
_MARKER = "<!-- oc:created_by="


def _marked_body(body, created_by):
    marker = str(created_by or "").strip()
    if not marker:
        return body
    return "%s%s -->\n\n%s" % (_MARKER, marker, body or "")


def created_by_of(card):
    """Reads the creator marker back out of a card's body; None if absent.
Paired with the function that writes it — don't reimplement either side
independently."""
    text = (card.get("sections") or {}).get("DESCRIPTION") or ""
    if _MARKER not in text:
        return None
    rest = text.split(_MARKER, 1)[1]
    return rest.split("-->", 1)[0].strip() or None


def create(title, assignee=None, body=None, board=None, db_path=None, skills=None,
           created_by=None, idempotency_key=None, triage=False):
    if not str(title or "").strip():
        return {"error": "empty title"}
    project, unit = _split(board)
    res = B.create_card(project, unit, title, body=_marked_body(body, created_by),
                        assignee=assignee)
    if not res.get("ok"):
        return {"error": res.get("error") or "create failed"}
    if triage and res.get("id"):
        B.edit_card(project, unit, res["id"], status="Triage")
    return {"ok": True, "id": res.get("id"), "assignee": assignee,
            "skills": list(skills or []), "created_by": created_by, "board": board,
            "triage": bool(triage)}


def comment(task_id, body, board=None, author="claude-code", db_path=None):
    """Deliberately not implemented. Comments in the new model are replaced by
    two dedicated append channels: progress goes to a notes channel, and
    findings go to an append-only findings channel. Leaving a free-text
    stream that's neither would reopen the exact question those two
    channels were built to answer: where does a note on a card belong.
"""
    raise NotImplementedError(
        "comment 已被四条边取代:进展走 card_mailbox.write_notes,发现走 append_finding")


def reassign(task_id, assignee, expected_run_id=None, board=None, db_path=None):
    """A card in the running state rejects a reassignment — the same
    criterion the facade's own reassign function uses: an in-flight
    hand still holds that run, so changing the assignee label alone
    wouldn't change actual ownership, producing a card that appears to
    belong to one hand while another is actually running it. Reassigning
    requires canceling or waiting for it to stop first.
    """
    who = str(assignee or "").strip()
    if not who:
        return {"ok": False, "error": "empty assignee"}
    project, unit = _split(board)
    before = get(task_id, board=board)
    if before.get("error"):
        return {"ok": False, "error": before["error"]}
    if before.get("status") == "running":
        return {"ok": False, "status": "running",
                "reason": "running 卡不改指派 —— 在飞的手仍持着这个 run,改了会造出"
                          "「看起来归 A、实际 B 在跑」的卡;先 cancel 或等它停"}
    res = B.edit_card(project, unit, task_id, assignee=who)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error")}
    return {"ok": True, "assignee": who, "previous": before.get("assignee"),
            "status": before.get("status")}


# card-level priority was retired: the setter, the range constant, the
# two mapping tables, the int-coercion helper, and the field on the
# brief were all deleted.
#
# the reasoning, each point independently verified:
#   1. none of this module's own listing/readiness functions sort by
#      priority — the old backend's ORDER BY on priority was never
#      carried forward. It was written but never read.
#   2. the cockpit deliberately doesn't render it — an existing cockpit
#      comment states the type was intentionally kept narrow so that
#      whoever eventually renders a priority field would have it compile
#      cleanly and then render blank for every card sourced from the
#      graph, rather than silently doing the wrong thing.
#   3. the axis that actually drives sorting lives one layer up: a
#      computed work-item priority combining impact and urgency, which
#      the cockpit sorts by. The card-level field was a duplicate concept.
#   4. this also retires a standing inconsistency: Backlog has only three
#      priority tiers while OC has six, making the mapping lossy in
#      both directions. An old comment acknowledged the lossiness as "a
#      fact of the upstream data model that should be recorded and
#      reported" — and it was recorded, just onto a field nobody read.
#      Retiring the field retires the inconsistency along with it.
#
# Backlog's own native priority frontmatter on a card is unaffected — a
# person can still set it through the Backlog UI or CLI. OC simply no
# longer parses, writes, or exposes it; the stable-fields list was
# updated to match, since parsing a field with no consumer would only
# make the next reader assume it's still in use


def set_status(task_id, oc_status, board=None):
    """Maps OC vocabulary back to Backlog vocabulary before writing. ready
    maps to To Do — since ready is computed, storing a literal "Ready"
    status would make stored and computed disagree.
"""
    project, unit = _split(board)
    mapped = _OC_TO_BACKLOG.get(str(oc_status).lower())
    if not mapped:
        return {"ok": False, "error": "未知状态 %r(OC 闭集:%s)" % (oc_status, sorted(_OC_TO_BACKLOG))}
    return B.edit_card(project, unit, task_id, status=mapped)
