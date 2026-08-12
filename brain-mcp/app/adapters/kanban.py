"""brain-mcp - a read-only projection adapter for the kanban board.

Source of truth: the kanban module, which is now a facade over two
backends — Backlog for cards and the shared database for runs and
events — no longer the old Hermes backend. One function call returns
the full running/ready/blocked view plus every event since a cursor
plus the new cursor.

There's no longer a "connection" to reuse. Before this migration, the
module was full of connection-reuse calls, matching the old backend's
own SQLite semantics; the new backend reads by parsing files and writes
by spawning a process, so a connection parameter is simply ignored by
the facade now. This module always calls directly and never passes one.

A persona constraint applies: a whole-board view is denied to a hand —
full-board visibility isn't given to a worker hand by design. This
adapter bypasses the MCP intent layer and calls the native kanban module
directly, so it isn't subject to that persona gate itself — which also
means it must only ever run on a private brain host.

This module is read-only and never writes to the board. Writes are
always routed through a Brain Execution intent or a cockpit tool; the
retired claim/sweep actions have no fallback path here.

"""
import _repo


def _tools():
    _repo.ensure_brain_mcp()
    import kanban_tools as K
    return K


def scan_boards(boards=None):
    """The boards that should be scanned — the single entry point every
    fan-out goes through.

    ## A compensation layer was removed here

    Its entire reason for existing was that the old backend had no
    primitive for deleting a board, so its own board-listing function
    grew linearly with history and never shrank back down. On the new
    backend, closing a work item archives the whole unit directory
    (using an underscore-prefixed name that a plain listing naturally
    excludes), so a board genuinely disappears — the thing being
    compensated for is gone, so the compensation should go too.

    A function that also scanned bare project slugs as boards was
    removed along with it. A board on the new backend is always a two-
    segment project/unit pair; a bare project slug is one segment, which
    would raise immediately when fed to card listing — scanning it
    wasn't "one extra board scanned," it would crash the whole board-
    listing call outright.
    """
    if boards is not None:
        return list(boards)
    return list(_tools().known_boards() or [])


def digest(board=None, since_event_id=0, limit=20):
    """A whole-board snapshot plus events. Returns the board digest
unchanged; trimming is egress's responsibility."""
    K = _tools()
    return K.board_digest(board=board, since_event_id=since_event_id, limit=limit)


def boards(limit=200, board_list=None):
    """Card status and time dimensions per board.

    This fills the other half of a previously open question: an
    existing pipeline snapshot function is scoped to a single board, so
    only the one project whose board happens to match got real numbers
    back, and the remaining projects all read as zero — indistinguishable
    by type from "unknown." This function returns every board, letting
    the projection side pick each project's own board out of the result.

    Returns a mapping from board slug to its running/blocked/ready
    counts plus oldest-blocked and last-move timestamps. Raises when the
    board system is unreachable, caught by the probe layer as a source
    failure — deliberately never returns an empty dict, since an empty
    dict means "checked, and there are no boards," a different thing
    entirely from "couldn't check."
    """
    K = _tools()
    out = {}
    for slug in scan_boards(board_list):
        # one status-listing call fetches every status at once, rather
        # than querying running/blocked/ready separately. The old
        # connection-reuse optimization disappeared along with the old
        # backend — the new backend has no notion of a connection at
        # all: a read parses a file, a write spawns a process. Reducing
        # the call count still matters, since each status-listing call
        # internally reparses the whole board's cards
        grouped = K.list_cards_by_status(
            board=slug, per_status=limit,
            statuses=("running", "blocked", "ready"))["columns"]
        act = K.board_activity(board=slug)
        out[slug] = {
            "running": [c["id"] for c in grouped["running"]],
            "blocked": [c["id"] for c in grouped["blocked"]],
            "ready": [c["id"] for c in grouped["ready"]],
            "oldest_blocked_at": act.get("oldest_blocked_at"),
            "last_move_at": act.get("last_move_at"),
        }
    return out


def runs(limit=500, board_list=None):
    """Active-run metadata across every live board. The card half lives in
Backlog, the run half in the shared database; this reads and flattens
both."""
    K = _tools()
    out = []
    for slug in scan_boards(board_list):
        out.extend(K.active_runs(board=slug, limit=limit).get("runs") or [])
        if len(out) >= limit:
            break
    return out[:limit]


def blocked(board_list=None, limit=200):
    """Blocked cards across every live board, with title, assignee, and board
    attached.

    Fixes a real under-reporting bug: the cockpit inbox's decision queue
    used to fetch a single-board digest, while after the one-board-per-
    work-item migration, work item cards live on their own boards — so a
    hand's blocked card never made it into the inbox. Every other field
    in that same snapshot (boards, boards_detail, runs, board_graphs) had
    already become a full board scan; only the path feeding the inbox
    stayed single-board, a spot missed during the migration.

    Raises when the board system is unreachable, caught by the probe
    layer as a source failure; deliberately never returns an empty list,
    since an empty list means "checked, nothing blocked," a different
    thing entirely from "couldn't check."
    """
    K = _tools()
    out = []
    for slug in scan_boards(board_list):
        for card in K.list_cards(status="blocked", board=slug, limit=limit)["cards"]:
            out.append({"board": slug, "id": card.get("id"), "title": card.get("title"),
                        "assignee": card.get("assignee")})
    return out


def pending(board_list=None, limit=200):
    """Every human-in-the-loop item currently awaiting a person's answer,
    across all live boards.

    Reuses the exact same parsing and state machine as an existing
    pending-item module — the hand-facing surface and the cockpit run
    through the identical implementation. This is the standard "one
    source of truth, two trigger points" rule: writing a second parser
    here would eventually give the two surfaces different answers.

    Stale filtering — a superseded run's item never comes back from the
    dead — reuses an existing staleness check for the same reason.
    """
    K = _tools()
    _repo.ensure_brain_mcp()
    import pending as PEND
    import work_api as WORK
    out = []
    for slug in scan_boards(board_list):
        blocked_cards = K.list_cards(status="blocked", board=slug, limit=limit)["cards"]
        for card in blocked_cards:
            items, _resolved = PEND.parse(K.comments_of(card.get("id"), board=slug))
            if not items:
                continue
            obs = K.card_observation(card.get("id"), board=slug)
            live = ((obs.get("card") or {}).get("run_id")
                    if isinstance(obs, dict) else None)
            for item in items:
                if WORK.is_stale_request(item, live):
                    continue
                out.append({**item, "board": slug, "card": card.get("id"),
                            "card_title": card.get("title"), "assignee": card.get("assignee")})
    return out


def graph(root_id, board=None, limit=500):
    """One card's execution subgraph. Returns the subgraph unchanged;
trimming is egress's responsibility."""
    K = _tools()
    return K.subgraph(root_id, board=board, limit=limit)


# the six columns preserve the old backend's own original column order.
# Merging, including legacy values, is never done here — that's egress's
# job; this adapter's only responsibility is fetching all six columns in
# full. Column names must match egress's own column list exactly, guarded
# by a selftest assertion, since two independently hardcoded lists would
# eventually drift
_COLUMNS = ("triage", "todo", "ready", "running", "blocked", "done")


def board_columns(board=None, per_column=200, since_event_id=0, event_limit=50):
    """One board's six columns plus its event cursor.

    The event_limit parameter is kept but has no effect — matching the
    old behavior byte for byte. Before this migration it was passed down
    into the board digest function, which only ever used that limit to
    query the running/ready/blocked columns, while events-since always
    used a hardcoded limit internally. This function never consumed the
    digest's three columns to begin with, so event_limit had been a dead
    parameter from day one. It's kept dead here honestly, rather than
    pretending to fix something that was never actually wired up.

    Why this doesn't use the board digest function: that function only
    returns the running/ready/blocked columns, since it's meant as a
    per-turn summary injected for the model, not a board for a person to
    look at. A human-facing board needs all six columns — without triage
    and todo, "not yet triaged" and "ready" become indistinguishable.

    Fetches one extra row per column only to determine whether it was
    truncated; egress trims back to the requested count on the way out.
    The easiest way for a board to mislead someone is showing only the
    first N cards while letting them believe that's everything.

    The event kind checked here is done, not completed. The new
    execution surface's outbox publishes done; completed was the old
    backend's own word, and keeping it would silently make this column
    never match a single completion event again, with no error raised.
    """
    K = _tools()
    batch = K.list_cards_by_status(board=board, per_status=per_column, statuses=_COLUMNS)
    evs = K.events_since(since_event_id, board=board, limit=200,
                         kinds={"done", "discovery", "blocked", "fail"})
    cursor = max([e["id"] for e in evs], default=since_event_id)
    return {
        "board": batch["board"],
        "cursor": cursor,
        "columns": batch["columns"],
        "recent_events": evs,
    }


def boards_detail(per_column=200, max_boards=200, board_list=None):
    """Six-column projections across every live board.

    Raises when the board system is unreachable, caught by the probe
    layer as a source failure; deliberately never returns an empty list,
    since an empty list means "checked, there are no boards," a
    different thing entirely from "couldn't check."

    The board cap was raised from 20 to 200 once board granularity
    became one board per work item — 20 was set back when a board was
    roughly one project; now a board is roughly one work item, and 20
    would silently cut off most active work.
    A known gap: exceeding the cap still silently drops the excess. The
    probe layer's status metadata only has ok and error, no "partial"
    tier — adding one would touch the snapshot contract and the frontend
    and is out of scope for now, tracked separately. 200 means "enough
    to last until this actually gets fixed," not "enough."
    """
    K = _tools()
    out = []
    for slug in scan_boards(board_list)[:max_boards]:
        out.append(board_columns(board=slug, per_column=per_column))
    return out


def graphs(max_graphs=200, roots_per_board=20, node_limit=500, board_list=None):
    """Execution subgraphs across every live board, enumerated by sink card —
    each graph's natural root.

    Raises when the board system is unreachable, caught by the probe
    layer as a source failure; deliberately never returns an empty list,
    since an empty list means "checked, there are no graphs," a
    different thing entirely from "couldn't check" — a distinction the
    frontend relies on to decide between rendering an empty state and
    rendering a source failure.

    Two fixes made together:
      1. a shared cap used to double as both the total budget and the
         per-board root count, so a board with 20 sinks alone could
         exhaust the entire budget and starve every later board of even
         one graph — heavily favoring whichever boards happened to come
         first in an unordered listing. The per-board root cap is now
         independent of the total.
      2. the total cap was raised from 20 to 200, for the same reason as
         the six-column projection function above.
    The same known gap applies: exceeding the cap still silently
    truncates, tracked the same way as noted above.
    """
    K = _tools()
    out = []
    for slug in scan_boards(board_list):
        if len(out) >= max_graphs:
            break
        roots = K.graph_roots(board=slug, limit=roots_per_board).get("roots") or []
        for root_id in roots:
            if len(out) >= max_graphs:
                break
            out.append(K.subgraph(root_id, board=slug, limit=node_limit))
    return out
