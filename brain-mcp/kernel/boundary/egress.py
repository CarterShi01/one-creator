"""brain-mcp · kernel/boundary/egress — an explicit field allowlist. The
snapshot can only be constructed by this module.

Invariant: never "serialize the object then delete a few fields" — what
this module picks is all the snapshot ever has. An extra field cannot get
in; that is a constructive guarantee, not a filtering one.

Two content boundaries: counts only, never content — cost data keeps
numeric leaves only, every string is dropped; and declarations may leave,
runtime bodies never do — memory/notebook expose only their index, team may
expose responsibilities, resource declarations, and resolved bindings, but
a prompt/note/candidate/suggestion/conversation/credential never leaves.
"""
import datetime
import re

# board
CARD_KEYS = ("id", "title", "assignee", "status")
EVENT_KEYS = ("id", "card", "kind", "created_at")

# after card-level priority was removed, severity lost its original input
# axis and defaulted to medium for a while. Now wired to the real axis: a
# WorkItem's impact/urgency labels, the same weighting the cockpit uses,
# compressed from a raw score into a three-tier enum (high/medium/low, not
# a score).
#
# decision_queue itself never queries WorkItem — that would violate the
# rule that the board projection is a constructive allowlist with no
# cross-domain reach (see the module docstring). Instead the caller
# (snapshot.py) passes in a severity_of(board) -> str callback; when it
# can't resolve one, this falls back to the default severity — identical
# to the behavior before this change when no callback is passed.
_DEFAULT_SEVERITY = "medium"


def card(c):
    return {k: c.get(k) for k in CARD_KEYS}


def event(e):
    out = {k: e.get(k) for k in EVENT_KEYS}
    # the payload as a whole never leaves; only the discovery/gate need key
    # is allowed through (the digest itself only uses that one)
    need = (e.get("payload") or {}).get("need") if isinstance(e.get("payload"), dict) else None
    if need:
        out["need"] = str(need)[:200]
    return out


def pipeline(digest):
    """board_digest() to work_pipeline. Note: digest's text field is a
pre-rendered prose block and never leaves."""
    d = digest or {}
    return {
        "board": d.get("board"),
        "cursor": d.get("cursor"),
        "ready": [card(c) for c in (d.get("ready") or [])],
        "running": [card(c) for c in (d.get("running") or [])],
        "blocked": [card(c) for c in (d.get("blocked") or [])],
        "recent_events": [event(e) for e in (d.get("recent_events") or [])],
    }


def _sev(board, severity_of):
    if severity_of is None:
        return _DEFAULT_SEVERITY
    try:
        value = severity_of(board)
    except Exception:  # noqa: BLE001 — a lookup failure falls back to the
    # default tier; one failed query should never take down the whole queue
        return _DEFAULT_SEVERITY
    return value if value in ("high", "medium", "low") else _DEFAULT_SEVERITY


def decision_queue(digest, severity_of=None):
    """Derives "waiting on your yes."

    No dedicated status exists downstream, but the meaning is already
    there: the blocked column's own label in the board digest is literally
    "waiting for approval." So a blocked card is the pending-decision
    queue; the derivation is deterministic. Blocked means a hand can't
    proceed and needs something from you or a direction, not a risk
    approval.

    Cost anomalies don't enter this queue yet — no threshold is settled,
    and a guessed one would false-positive daily, the worst possible cost
    to attention.

    action_ref points to the cockpit's own release action rather than an
    external tool address, since the external one was a dead end — bound
    to a loopback address and tailnet-only, while this queue is exactly the
    public cockpit's exception-first surface, pushing "this is waiting on
    you" in front of a person and then giving them an address a public
    terminal can't reach, at a time when the cockpit had no unblock action
    of its own either. The unblock action is now in the release closed set
    and points back to itself.

    This reference must also carry its own board. The first version
    carried only a card id, forcing the cockpit to dig the board back out
    of the evidence reference when releasing — reconstructing something
    that could have been stated here directly, and two independent
    reconstructions that ever disagree is another source of silent drift.
    An action reference is self-contained: looking at it alone tells you
    which board's which card to act on.
    """
    out = []
    for c in _blocked_rows(digest):
        board = c.get("board")
        out.append({
            "id": f"card-{c.get('id')}",
            "kind": "blocked",
            "severity": _sev(board, severity_of),
            "board": board,
            "card": str(c.get("id")),
            "summary": f"卡 {c.get('id')}「{c.get('title')}」被阻塞,等你裁决",
            "evidence_ref": f"kanban://{board}/{c.get('id')}",
            "action_ref": f"cockpit://board/unblock?board={board}&card={c.get('id')}",
            "guide": "在座舱看板上放行该卡(kanban_unblock);解阻后按依赖自动进 ready。"
                     "要改人用 kanban_reassign。",
        })
    return out


def _blocked_rows(source):
    """Accepts two input shapes: an all-boards blocked list (current) or a
single board's digest (legacy).

    The caller now passes the all-boards list. The legacy shape is still
    recognized rather than removed — this function is fed a digest
    directly in a selftest, and accepting both shapes is unambiguous here
    since one is a list and the other a dict.
    """
    if isinstance(source, list):
        return source
    d = source or {}
    board = d.get("board")
    return [{**c, "board": board} for c in (d.get("blocked") or [])]


# the pending-item constructive allowlist. The body never leaves: question
# is what a person needs to read and must go out, but a card's own
# body/result/comment text never does — the cockpit stays metadata-only always
PENDING_KEYS = ("request_id", "kind", "source", "question", "options", "tool_call",
                "card", "card_title", "board", "run_id", "asked_at", "assignee")


def pending(raw, limit=100):
    """Pending items. Source unreachable returns None (the snapshot omits the
key), never faked as [] standing in for "nothing needs you." """
    if raw is None:
        return None
    out = []
    for item in (raw or [])[:limit]:
        options = []
        for opt in (item.get("options") or [])[:8]:
            if not isinstance(opt, dict):
                continue
            options.append({"optionId": str(opt.get("optionId") or "")[:64],
                            "name": str(opt.get("name") or "")[:64],
                            "kind": str(opt.get("kind") or "")[:32]})
        tool = item.get("tool_call") if isinstance(item.get("tool_call"), dict) else {}
        out.append({
            "request_id": str(item.get("request_id") or "")[:128],
            "kind": str(item.get("kind") or "")[:32],
            "source": str(item.get("source") or "")[:32],
            "question": str(item.get("question") or "")[:2000],
            "options": options,
            # the ACP tool-call summary is "what it wants to do," the basis for
            # a person's judgment call — only three fields are allowed through
            "tool_call": {"title": str(tool.get("title") or "")[:200],
                          "kind": str(tool.get("kind") or "")[:32]} if tool else {},
            "card": str(item.get("card") or "")[:64],
            "card_title": str(item.get("card_title") or "")[:160],
            "board": str(item.get("board") or "")[:255],
            "run_id": item.get("run_id"),
            "asked_at": item.get("asked_at"),
            "assignee": str(item.get("assignee") or "")[:80] or None,
        })
    return out


# cost: numeric values only, every string discarded
def numbers_only(obj, _depth=0):
    """Recursively keeps only numeric leaves (int/float/bool); strings and every
other type are discarded.

    This makes "counts only, never content" a constructive guarantee: no
    matter how the underlying usage probe's shape changes or what fields
    it grows later, a string can never leave. The depth cap guards against
    a pathological structure.
    """
    if _depth > 6:
        return None
    if isinstance(obj, bool) or isinstance(obj, (int, float)):
        return obj
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k == "__error__":          # probe-failure marker: keeps the fact
                # as a boolean, never the raw text
                out["__failed__"] = True
                continue
            got = numbers_only(v, _depth + 1)
            if got is not None and got != {}:
                out[str(k)[:64]] = got
        return out
    if isinstance(obj, (list, tuple)):
        # a list keeps only its length, never its contents
        return {"count": len(obj)}
    return None


def cost(sweep_out):
    return numbers_only(sweep_out or {})


# per-board state — only card id and timestamp leave, never title/body/
# assignee. The project channel needs "how many, how long untouched," not
# "who's doing what" (that's the board's own surface). Constructive: only
# what's picked exists
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]?[\d:.+-]*Z?$")


def _ts(v):
    """Timestamps leave normalized as an ISO string; unrecognized means None,
never guessed, never filled with today."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        # a run event may be Unix seconds or milliseconds; normalized to ISO on the way out
        ts = float(v)/1000 if float(v) > 100000000000 else float(v)
        try:
            return datetime.datetime.fromtimestamp(
                ts, datetime.timezone.utc
            ).isoformat().replace("+00:00", "Z")
        except (OSError, OverflowError, ValueError):
            return None
    s = str(v or "").strip()
    return s[:40] if s and _ISO.match(s) else None


def board_state(bs):
    """One board to a snapshot entry. Counted via an id list — downstream only
calls len() on it, but the ids are kept to allow linking back."""
    b = bs or {}
    out = {}
    for k in ("running", "blocked", "ready"):
        out[k] = [str(x)[:64] for x in (b.get(k) or [])][:500]
    out["oldest_blocked_at"] = _ts(b.get("oldest_blocked_at"))
    out["last_move_at"] = _ts(b.get("last_move_at"))
    return out


def boards(raw):
    """The whole board-to-state map passes through the allowlist. None (board
unreachable) passes through unchanged — a different meaning from {}."""
    if raw is None:
        return None
    return {str(k)[:255]: board_state(v) for k, v in (raw or {}).items()}


# active runs — a read-only projection of the execution domain
RUN_STATUS = frozenset(("running", "ready", "blocked"))
RUN_HOLDER = frozenset(("human", "system", "external", "unknown"))


def _run_ref(value):
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    text = str(value or "").strip()
    return text[:64]


def run_item(raw):
    """One native run to a metadata-only snapshot entry. Body/result/event
payload never leaves."""
    r = raw or {}
    status = str(r.get("status") or "")
    holder = str(r.get("holder") or "unknown")
    event_raw = r.get("last_event") if isinstance(r.get("last_event"), dict) else None
    event_out = None
    if event_raw:
        event_out = {
            "id": int(event_raw.get("id")),
            "kind": str(event_raw.get("kind") or "")[:40],
            "created_at": _ts(event_raw.get("created_at")),
        }
    run_id = r.get("run_id")
    return {
        "board": str(r.get("board") or "")[:255],
        "card_id": _run_ref(r.get("card_id")),
        "run_id": int(run_id) if run_id is not None else None,
        "title": str(r.get("title") or "")[:160],
        "assignee": str(r.get("assignee") or "")[:80] or None,
        "status": status if status in RUN_STATUS else "unknown",
        "holder": holder if holder in RUN_HOLDER else "unknown",
        "depends_on": [_run_ref(x) for x in (r.get("depends_on") or [])][:100],
        "unlocks": [_run_ref(x) for x in (r.get("unlocks") or [])][:100],
        "last_event": event_out,
    }


def runs(raw):
    """Runs source unreachable makes the snapshot omit the key; [] is emitted
only when confirmed empty."""
    return [run_item(item) for item in (raw or [])][:500]


# the card execution subgraph — a root card plus every ancestor it depends
# on. Only metadata leaves: id/title/assignee/status/depth plus edges.
# Bodies (body/comments/result) never leave, that's an on-demand
# endpoint's job.
#
# revision: the board renders natively in the cockpit, so its columns must
# match the backlog contract exactly — six columns: triage/todo/ready/
# running/blocked/done. Folding triage/todo into ready would put
# "untriaged" and "ready" in the same column, and a person couldn't tell
# which items had never been looked at — that fold was a simplification I
# made, not a real requirement. archived is not a column (it's an exit
# state) but stays as a status color for coloring graph nodes
BOARD_CARD_STATUS = frozenset((
    "triage", "todo", "ready", "running", "blocked", "done", "archived", "unknown",
))

# column order matches the backlog's own contract order. archived and
# unknown are deliberately not columns: the former is an exit state
# (archives are queried on demand), the latter means "we didn't recognize
# it" — giving it a column would normalize a failure as routine
BOARD_COLUMNS = ("triage", "todo", "ready", "running", "blocked", "done")

# only maps legacy values that genuinely occurred on older boards. The six
# production states all map identically to themselves — folding exists
# only to erase legacy leftovers, never to compress meaning
_BOARD_STATUS_ALIAS = {
    "triage": "triage",
    "todo": "todo",
    "scheduled": "todo",     # legacy: scheduled is roughly todo (not yet in the ready queue)
    "ready": "ready",
    "running": "running",
    "blocked": "blocked",
    "review": "blocked",     # legacy: awaiting review means waiting on a
    # person, synonymous with blocked (both mean "waiting on you")
    "done": "done",
    "archived": "archived",
}


def board_status(raw):
    """Backlog/legacy status to the contract's closed set. Unrecognized means
unknown, never guessed.

    Deliberately does not fall back to ready for an unrecognized value:
    showing a done card as todo is far more dangerous than showing it as unknown.
    """
    return _BOARD_STATUS_ALIAS.get(str(raw or "").strip().lower(), "unknown")


def board_card(raw):
    """A card in a board column, metadata-only. Constructive allowlist: nothing
exists unless picked.

    run_id must leave unchanged — write actions use it as a run-id guard.
    Missing means None, never 0 — 0 is a legitimate run id shape and would
    make the guard misjudge that a run exists.
    """
    c = raw or {}
    run_id = c.get("run_id", c.get("current_run_id"))
    return {
        "id": str(c.get("id"))[:64],
        "title": str(c.get("title") or "")[:160],
        "assignee": str(c.get("assignee") or "")[:80] or None,
        "status": board_status(c.get("status")),
        "run_id": int(run_id) if isinstance(run_id, int) and not isinstance(run_id, bool) else None,
        "lease": _lease(c.get("lease")),
    }


def _lease(raw):
    """A lease projection: {holder, expires_in_s}, or None if there is none.

    This column can only be produced by OC — the backlog has no lease
    concept, and holder comes from the runtime-database principal. "Who
    holds this card right now, and how long until it expires" is the first
    thing a person needs to judge whether to step in.

    This function only projects, it never queries — the caller fetches
    every board's leases once via a single held-map call and feeds them
    in. A per-card query would be N+1, and the board is fetched in full on
    every refresh — a scan-cost lesson already learned the hard way once.

    run_id is deliberately excluded here: the card already carries its own
    run_id for the run-id guard, and a second one from the lease would
    leave a consumer unsure which to trust. The lease's own run_id is for
    internal ordering only, never meant to be shown to a person.
    """
    if not isinstance(raw, dict):
        return None
    holder = str(raw.get("holder") or "").strip()
    if not holder:
        return None
    expires = raw.get("expires_in_s")
    return {"holder": holder[:80],
            "expires_in_s": int(expires) if isinstance(expires, int) else None}


def board(raw, per_column=200):
    """One board to a six-column projection. None (unavailable) passes through
unchanged, a different thing from "checked, this board is empty."

    Each column truncates independently and honestly reports truncated —
    the easiest way for a board to lie is showing only the first N cards
    while implying the whole set, letting someone decide from an
    incomplete board.
    """
    if raw is None:
        return None
    b = raw or {}
    columns = {}
    truncated = {}
    for name in BOARD_COLUMNS:
        items = list((b.get("columns") or {}).get(name) or [])
        columns[name] = [board_card(c) for c in items[:per_column]]
        truncated[name] = len(items) > per_column
    return {
        "board": str(b.get("board") or "")[:255],
        "cursor": int(b.get("cursor") or 0),
        "columns": columns,
        "truncated": truncated,
        # events reuse the existing event allowlist (the payload never leaves
        # as a whole; only discovery/gate's need field is allowed through)
        "recent_events": [event(e) for e in (b.get("recent_events") or [])][:50],
    }


def boards_detail(raw, per_column=200):
    """Multiple boards. Source unreachable returns None (the snapshot omits the
key); a board that individually fails to fetch is skipped, never
placeholder-filled."""
    if raw is None:
        return None
    out = []
    for item in (raw or []):
        got = board(item, per_column=per_column)
        if got is not None:
            out.append(got)
    return out



def graph_node(raw):
    """A card node in the subgraph. Constructive allowlist: nothing exists
unless picked."""
    n = raw or {}
    run_id = n.get("run_id")
    try:
        depth = int(n.get("depth"))
    except (TypeError, ValueError):
        depth = 0
    return {
        "id": str(n.get("id"))[:64],
        "title": str(n.get("title") or "")[:160],
        "assignee": str(n.get("assignee") or "")[:80] or None,
        "status": board_status(n.get("status")),
        # write actions echo it back as a run-id guard; missing means None, never 0
        "run_id": int(run_id) if isinstance(run_id, int) and not isinstance(run_id, bool) else None,
        "lease": _lease(n.get("lease")),
        "depth": max(0, depth),
    }


def card_graph(raw, limit=500):
    """subgraph() to a snapshot entry. None (unavailable) passes through
unchanged, a different thing from "checked, there is no graph."

    truncated must leave unchanged: when a graph is truncated, the
    frontend must show that explicitly — pretending it's complete lets
    someone decide from an incomplete graph.
    """
    if raw is None:
        return None
    g = raw or {}
    if g.get("error"):                      # unknown root: not "empty graph," but "no such card"
        return None
    nodes = [graph_node(c) for c in (g.get("cards") or [])][:limit]
    known = {n["id"] for n in nodes}
    links = []
    for e in (g.get("links") or []):
        parent, child = str(e.get("parent_id"))[:64], str(e.get("child_id"))[:64]
        # only edges whose both ends are in this graph leave — a dangling edge
        # would make the frontend draw a line to nowhere
        if parent in known and child in known:
            links.append({"parent": parent, "child": child})
    return {
        "board": str(g.get("board") or "")[:255],
        "root_id": str(g.get("root_id"))[:64],
        "cards": nodes,
        "links": links[:limit * 4],
        "truncated": bool(g.get("truncated")) or len(g.get("cards") or []) > limit,
    }


def card_graphs(raw, limit=500):
    """A set of subgraphs. Source unreachable returns None (the snapshot omits
the key); a graph that individually fails to fetch is skipped, never
placeholder-filled."""
    if raw is None:
        return None
    out = []
    for item in (raw or []):
        got = card_graph(item, limit=limit)
        if got is not None:
            out.append(got)
    return out


# scheduled jobs: a read-only projection, answering "what is the system
# doing on its own while I'm not watching" — a production fact the founder
# must see.
#
# the constructive allowlist here carries a security responsibility, not
# just tidiness: a job's prompt/script is free text that becomes an
# agent's instruction on a timer with no human in the loop. The snapshot
# is standing and reachable by every cockpit consumer — projecting the
# body in would mean an agent instruction sitting persistently in a public
# panel's memory, leaking intent and offering an injection target. So only
# existence (has_prompt/has_script) and scheduling facts leave, never a
# single character of the body. Seeing the body goes through an on-demand
# detail endpoint, founder-cockpit-only, the sole exit for the body, the
# same discipline applied to a board card's own body.
#
# for the same reason, never leaving: workdir (a private-side absolute
# path), toast_notifications (a UI preference irrelevant to the cockpit)
CRON_STATE = frozenset(("idle", "running", "disabled", "error", "unknown"))
_CRON_STATE_ALIAS = {
    "idle": "idle", "ok": "idle", "scheduled": "idle", "waiting": "idle",
    "running": "running", "active": "running",
    "disabled": "disabled", "paused": "disabled", "off": "disabled",
    "error": "error", "failed": "error", "failure": "error",
}


def cron_state(raw, enabled=True):
    """A job's run state to the contract's closed set. Unrecognized means
unknown.

    enabled=False overrides everything: a disabled job is disabled right
    now regardless of how it last ran — showing it as idle would suggest
    it will still run tonight.
    """
    if not enabled:
        return "disabled"
    return _CRON_STATE_ALIAS.get(str(raw or "").strip().lower(), "unknown")


def cron_job(raw):
    """One cron job to a metadata-only projection."""
    j = raw or {}
    enabled = bool(j.get("enabled", True))
    prompt = j.get("prompt")
    script = j.get("script")
    skills = [str(s)[:64] for s in (j.get("skills") or []) if str(s or "").strip()][:32]
    return {
        "id": str(j.get("id") or "")[:64],
        "name": str(j.get("name") or "")[:160],
        # schedule is a cron expression — a structured scheduling fact, not the body
        "schedule": str(j.get("schedule") or "")[:120],
        "schedule_display": str(j.get("schedule_display") or "")[:160] or None,
        "enabled": enabled,
        "state": cron_state(j.get("state") or j.get("last_status"), enabled=enabled),
        "next_run_at": _ts(j.get("next_run_at")),
        "last_run_at": _ts(j.get("last_run_at")),
        "last_status": str(j.get("last_status") or "")[:40] or None,
        # error text leaves only after its absolute paths are stripped, since
        # it may carry a private-side directory
        "last_error": error_text(j.get("last_error"), limit=200) if j.get("last_error") else None,
        "profile": str(j.get("profile") or "")[:64] or None,
        "model": str(j.get("model") or "")[:64] or None,
        "provider": str(j.get("provider") or "")[:64] or None,
        "skills": skills,
        "deliver": str(j.get("deliver") or "")[:64] or None,
        "repeat": bool(j.get("repeat")) if j.get("repeat") is not None else None,
        # no_agent=True means a plain script never fed to the model — a
        # controlled tier worth distinguishing in the UI
        "no_agent": bool(j.get("no_agent")),
        # only existence leaves, never the body — see the top of this section
        "has_prompt": bool(str(prompt or "").strip()),
        "has_script": bool(str(script or "").strip()),
    }


def cron_jobs(raw, limit=200):
    """All jobs. Source unreachable returns None (the snapshot omits the key);
[] means checked, genuinely none."""
    if raw is None:
        return None
    return [cron_job(j) for j in (raw or [])][:limit]

# WorkItem refs — adding a scheme requires updating five places at once, or
# it fails silently: the registry templates, the ref parser, the context
# reader's handler table, this allowlist, and the resources API. The
# "work" scheme fell into exactly this trap once — the schema took effect
# but this allowlist wasn't updated, so the ref builder returned None and
# every new WorkItem's context ref was permanently null in the cockpit,
# with no error raised. Completeness is now guarded exhaustively by a
# dedicated selftest
WORKITEM_REF_SCHEMES = frozenset((
    "agent", "artifact", "brain-mcp", "external", "goal", "hand", "hermes-webui",
    "https", "infra", "kanban", "memory", "principal", "project", "records", "repo",
    # runlog is a second case caught by that same guard: a legal read scheme
    # in the registry that was never in this allowlist — the same class of
    # silent failure as work, just not yet triggered since nobody had put
    # a runlog ref into a WorkItem field. Fixed, so it isn't a second bug
    # waiting to happen
    "desk", "runlog", "work", "workitem", "workflow",
))


def _workitem_ref(value):
    text = str(value or "").strip()
    match = re.match(r"^([a-z][a-z0-9+.-]*)://[^\s]{1,2048}$", text)
    return text if match and match.group(1) in WORKITEM_REF_SCHEMES else None


def _workitem_refs(values, limit=100):
    refs = []
    for value in values or []:
        ref = _workitem_ref(value)
        if ref and ref not in refs:
            refs.append(ref)
    return refs[:limit]


# WorkItems — business/context, the overall acceptance boundary
WORKITEM_BUSINESS_STATUS = frozenset(("active", "accepted", "canceled"))
WORKITEM_EXECUTION_STATE = frozenset((
    "pending", "ready", "running", "blocked", "awaiting-acceptance",
    "completed", "canceled", "unknown",
))
WORKITEM_EXCEPTION_KIND = frozenset((
    "binding-failed", "graph-unavailable", "blocked-cards", "graph-truncated",
    "unknown-card-status",
))
WORKITEM_LABEL_VALUES = {
    "kind": frozenset((
        "requirement", "feature", "bugfix", "research", "experiment", "decision",
        "operation", "maintenance", "migration", "incident", "security", "compliance",
        "documentation", "refactor", "performance", "quality", "support", "content",
        "growth", "integration", "automation", "deprecation", "procurement", "governance",
    )),
    "intent": frozenset((
        "build", "repair", "validate", "learn", "decide", "operate", "protect",
        "simplify", "communicate", "grow",
    )),
    "source": frozenset((
        "founder", "customer", "partner", "agent", "monitor", "schedule", "workflow",
        "incident", "external",
    )),
    "impact": frozenset(("critical", "high", "medium", "low", "negligible")),
    "urgency": frozenset(("immediate", "soon", "normal", "whenever")),
    "risk": frozenset(("critical", "high", "medium", "low", "none")),
    "horizon": frozenset(("today", "this-week", "this-cycle", "this-quarter", "later")),
}


def _workitem_labels(raw):
    source = raw if isinstance(raw, dict) else {}
    labels = {}
    for name, allowed in WORKITEM_LABEL_VALUES.items():
        value = str(source.get(name) or "")
        if value in allowed:
            labels[name] = value
    tags = []
    for value in source.get("tags") or []:
        tag = str(value or "")[:64]
        if re.fullmatch(r"[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?", tag) and tag not in tags:
            tags.append(tag)
    labels["tags"] = tags[:32]
    return labels


def _workitem_summary(raw):
    source = raw if isinstance(raw, dict) else {}
    out = {"complete": bool(source.get("complete"))}
    for key in ("total", "done", "running", "blocked", "ready"):
        value = source.get(key)
        out[key] = (max(0, int(value))
                    if isinstance(value, int) and not isinstance(value, bool) else None)
    return out


def _workitem_exceptions(raw):
    output = []
    for source in raw or []:
        if not isinstance(source, dict):
            continue
        kind = str(source.get("kind") or "")
        if kind not in WORKITEM_EXCEPTION_KIND:
            continue
        count = source.get("count")
        output.append({
            "kind": kind,
            "count": max(1, int(count)) if isinstance(count, int) and not isinstance(count, bool) else 1,
            "summary": str(source.get("summary") or "")[:240],
        })
    return output[:20]


def workitem_item(raw):
    """One WorkItem -> bounded business metadata; Card bodies and graph members never leave."""
    item = raw if isinstance(raw, dict) else {}
    execution = item.get("_execution") if isinstance(item.get("_execution"), dict) else {}
    policy = item.get("execution_policy") if isinstance(item.get("execution_policy"), dict) else {}
    context = item.get("context") if isinstance(item.get("context"), dict) else {}
    runtime = item.get("runtime") if isinstance(item.get("runtime"), dict) else {}
    business_status = str(item.get("status") or "")
    execution_state = str(execution.get("state") or "")
    hands = execution.get("current_hand_refs")
    return {
        "id": str(item.get("id") or "")[:160],
        "project_ref": _workitem_ref(item.get("project_ref")) or "project://unknown",
        "title": str(item.get("title") or "Untitled WorkItem")[:160],
        "objective": str(item.get("objective") or "")[:8000],
        "goal_refs": _workitem_refs(item.get("goal_refs"), 64),
        "success_criteria": [str(value)[:2000] for value in
                             (item.get("success_criteria") or [])][:64],
        "constraints": [str(value)[:2000] for value in (item.get("constraints") or [])][:64],
        "labels": _workitem_labels(item.get("labels")),
        "business_status": (business_status if business_status in WORKITEM_BUSINESS_STATUS
                            else "active"),
        "execution_state": (execution_state if execution_state in WORKITEM_EXECUTION_STATE
                             else "unknown"),
        "execution_summary": _workitem_summary(execution.get("summary")),
        "current_role_refs": (_workitem_refs(execution.get("current_role_refs"), 64)
                              if execution.get("current_role_refs") is not None else None),
        "current_hand_refs": (_workitem_refs(hands, 32) if hands is not None else None),
        "exceptions": _workitem_exceptions(execution.get("exceptions")),
        "context_ref": _workitem_ref(context.get("root_ref")),
        "context_revision": str(context.get("revision"))[:160] if context.get("revision") else None,
        "artifact_index_ref": _workitem_ref(item.get("artifact_index_ref")),
        "coordinator_role_ref": _workitem_ref(policy.get("coordinator_role_ref")),
        "required_role_refs": _workitem_refs(policy.get("required_role_refs"), 64),
        "allowed_role_refs": _workitem_refs(policy.get("allowed_role_refs"), 128),
        "preferred_hand_refs": _workitem_refs(policy.get("preferred_hand_refs"), 32),
        "allowed_hand_refs": _workitem_refs(policy.get("allowed_hand_refs"), 64),
        "workflow_ref": _workitem_ref(policy.get("workflow_ref")),
        "root_card_ref": _workitem_ref(runtime.get("root_card_ref")),
        # the board name must leave. It used to be dropped, forcing the
        # cockpit to dig it out of the root-card reference — which is null
        # while binding is incomplete, leaving freshly created work with no
        # board handle at all. The gap shows immediately once boards are
        # split per work item: the cockpit needs this to match a board to
        # its work, and a non-founder's visible board set is rebuilt from
        # it too
        "board_ref": _workitem_ref(runtime.get("board_ref")),
        "execution_surface_ref": "cockpit://workitems/board",
        "created_by_ref": _workitem_ref(item.get("created_by_ref")),
        "created_at": _ts(item.get("created_at")),
        "updated_at": _ts(item.get("updated_at")),
    }


def workitems(raw):
    """WorkItem source unavailable is key absence; a known-empty Store is `[]`."""
    return [workitem_item(item) for item in (raw or [])][:1000]


# records — the authoritative, metadata-only receipt index
RECORD_TYPE = frozenset(("answer", "change", "run", "workitem"))
RECORD_OUTCOME = frozenset(("answered", "degraded", "applied", "staged", "completed",
                            "accepted", "failed", "canceled", "rejected"))
RECORD_REF_SCHEMES = frozenset(("cockpit", "area", "goal", "project", "team", "memory",
                                "infra", "message", "snapshot", "profile", "intent", "kanban",
                                "repo", "work", "brain-mcp", "records", "workitem",
                                # a cron write action's receipt points to a
                                # cron reference. Miss this entry and the
                                # ref-builder silently drops it — the
                                # receipt still gets written, just with
                                # empty targets, and an audit entry with
                                # empty targets is one nobody thinks to check
                                "cron",
                                "artifact", "https"))


def _record_ref(value):
    text = str(value or "").strip()
    match = re.match(r"^([a-z][a-z0-9+.-]*)://[A-Za-z0-9][A-Za-z0-9._~:/#@+-]{0,497}$", text)
    return text if match and match.group(1) in RECORD_REF_SCHEMES else None


def record_item(raw):
    """One durable receipt -> outbound metadata. Body/result fields cannot cross."""
    item = raw or {}
    kind = str(item.get("type") or "")
    outcome = str(item.get("outcome") or "")
    out = {
        "schema_version": 1,
        "receipt_id": str(item.get("receipt_id") or "")[:128],
        "type": kind if kind in RECORD_TYPE else "unknown",
        "timestamp": _ts(item.get("timestamp")),
        "actor": str(item.get("actor") or "")[:128],
        "target_refs": [ref for ref in (_record_ref(v) for v in item.get("target_refs") or [])
                        if ref][:20],
        "outcome": outcome if outcome in RECORD_OUTCOME else "unknown",
        "evidence_refs": [ref for ref in
                          (_record_ref(v) for v in item.get("evidence_refs") or []) if ref][:20],
    }
    memory = _record_ref(item.get("memory_ref"))
    if memory and memory.startswith("memory://"):
        out["memory_ref"] = memory
    return out


def records(raw):
    """Records source unreachable makes the snapshot omit the key; [] is
emitted only when confirmed empty."""
    return [record_item(item) for item in (raw or [])][:500]


# health
def health_component(name, comp, state, detail):
    return {
        "name": name,
        "layer": (comp or {}).get("layer"),
        "area": (comp or {}).get("area"),
        "critical": bool((comp or {}).get("critical")),
        "state": state,                      # ok | red | skip
        "detail": (detail or "")[:200],
    }


# the capability registry, a capacity view — two isomorphic field groups:
# static description plus management-inventory metrics
INFRA_KEYS = ("name", "ref", "title", "description", "category", "domain", "layer",
              "platform", "engine", "machine_ref", "status", "modes", "declared_in",
              "recover_how", "presence", "health", "health_detail", "critical",
              "freshness_hours",
              # two relation-derived fields
              "expectations", "impacted_capabilities")


def infra_capability(atom):
    """One capability atom to a snapshot entry. Constructive: only what's picked
exists.

    presence is a human-written free-text note in the declaration; only a
    boolean leaves here — the note may carry undecided information, and
    the panel only needs "is it in hand." The raw string never leaves the
    private side.
    """
    a = atom or {}
    out = {}
    for k in ("name", "ref", "title", "category", "domain", "layer", "platform", "engine",
              "machine_ref", "status", "declared_in", "recover_how"):
        v = a.get(k)
        if v is not None:
            out[k] = str(v)[:200]
    if a.get("description") is not None:
        out["description"] = " ".join(str(a["description"]).split())[:1200]
    if isinstance(a.get("modes"), list):
        out["modes"] = [value for value in a["modes"]
                        if value in ("interactive", "headless", "service")]
    out["presence"] = _presence(a.get("presence"))
    out["health"] = a.get("health") if a.get("health") in ("ok", "red", "skip") else "skip"
    out["health_detail"] = str(a.get("health_detail") or "")[:200]
    out["critical"] = bool(a.get("critical"))
    fh = a.get("freshness_hours")
    if isinstance(fh, (int, float)):
        out["freshness_hours"] = round(float(fh), 2)
    # per-expectation detail — the aggregated one-line summary gets stitched
    # into a long string once an object carries two expectations, and a
    # person can't tell which one is red, exactly the information that
    # decides what to fix. Still constructive: only picked fields exist
    out["expectations"] = [
        {"name": str(e.get("name") or "")[:80],
         "severity": e.get("severity") if e.get("severity") in ("critical", "warn") else "warn",
         "state": e.get("state") if e.get("state") in ("ok", "red", "skip") else "skip",
         "detail": str(e.get("detail") or "")[:200],
         "source": e.get("source") if e.get("source") in ("declared", "derived") else "derived"}
        for e in (a.get("expectations") or [])[:12] if isinstance(e, dict)
    ]
    # blast radius — which capabilities this red disables. Counted by
    # capability, not reachable node count: all components run on the same
    # single host, so node count has no discriminating power, while
    # capability is what a person actually loses
    out["impacted_capabilities"] = [str(x)[:80] for x
                                    in (a.get("impacted_capabilities") or [])[:32]]
    return out


def _presence(v):
    """Absent defaults to present (an existing entry with no presence field
means already running); TODO/planned means not yet realized."""
    if v is None:
        return True
    s = str(v).strip().lower()
    return not (s.startswith("todo") or s.startswith("planned")
                or s in ("", "no", "false", "offline", "retired"))


# the project identity index — deliberately excludes the local workdir,
# git remote, and remote host, since private-side paths and repo addresses
# never leave. Also excludes note, a private-side free-text annotation
# that never leaves either
PROJECT_KEYS = ("slug", "board", "title", "category", "area", "description",
                "substrate", "remote", "exposure")


def project_record(rec):
    """One project record to a snapshot entry. Constructive: only what's picked
exists.

    exposure defaults to private — the default never leaves, leaving must
    be explicit, so a missing configuration errs conservative rather than leaky.

    description (the sole routing surface) is exposure-tiered: it leaves
    only for exposure=public projects. Different treatment from title is
    deliberate — title is a short identifying label, description is a
    hand-written paragraph often carrying stage/risk/compliance judgments,
    ready-made reconnaissance if a public machine is compromised. This is
    the direct application of the rule that leaving must be explicit:
    loosening is easy, recalling is not (exposure is a one-way door), so
    the default takes the conservative side.
    """
    r = rec or {}
    out = {"slug": str(r.get("slug") or "")[:200]}
    for k in ("board", "title", "category", "area"):
        v = r.get(k)
        if v is not None:
            out[k] = str(v)[:200]
    sub = r.get("substrate")
    if sub in ("t0", "t1", "t2"):
        out["substrate"] = sub
    out["remote"] = bool(r.get("remote"))
    out["exposure"] = "public" if str(r.get("exposure") or "").strip() == "public" else "private"
    if out["exposure"] == "public":
        d = r.get("description")
        if d:
            out["description"] = " ".join(str(d).split())[:400]   # folds a
            # block scalar's line wraps into a single line
    return out


# area declarations, the denominator of attention quota — why/standard/
# objects are all defining information for an area, explicitly ruled
# disclosable by the founder. Still goes through a constructive allowlist
# with length limits: allowing these three fields is not the same as
# serializing the whole private-side declaration
AREA_KEYS = ("slug", "title", "why", "standard", "budget", "status", "objects")

_AREA_STATUS = ("active", "paused", "archived")


def area_record(rec):
    """One area declaration to a snapshot entry. Constructive: only what's
picked exists."""
    r = rec or {}
    out = {"slug": str(r.get("slug") or "")[:64],
           "title": str(r.get("title") or "")[:60]}
    for k, limit in (("why", 1200), ("standard", 400)):
        v = r.get(k)
        normalized = " ".join(str(v or "").split())[:limit]
        if not normalized:
            raise ValueError(f"area.{k} 是对象定义必填字段")
        out[k] = normalized
    try:
        out["budget"] = max(0, min(100, int(r.get("budget") or 0)))
    except (TypeError, ValueError):
        out["budget"] = 0
    st = str(r.get("status") or "").strip()
    out["status"] = st if st in _AREA_STATUS else "paused"   # unrecognized
    # falls back to the most conservative value
    objs = r.get("objects")
    if isinstance(objs, (list, tuple)):
        out["objects"] = [str(o)[:32] for o in objs][:12]
    return out


# goal declarations — why/success are indispensable defining information
# for a goal, explicitly ruled disclosable by the founder. The
# constructive allowlist allows only these two known fields, capping
# success's count and length at the same boundary the intent layer uses.
#
# budget moved away from here entirely, since quota now lives on the area.
# A goal only answers "what to land this season" — the denominator isn't
# on it. area was added instead — a goal always belongs to exactly one area
GOAL_KEYS = ("slug", "title", "why", "area", "horizon", "success", "status")

_GOAL_STATUS = ("active", "done", "dropped")


def goal_record(rec):
    """One goal declaration to a snapshot entry. Constructive: only what's
picked exists."""
    r = rec or {}
    out = {"slug": str(r.get("slug") or "")[:64],
           "title": str(r.get("title") or "")[:60]}
    why = " ".join(str(r.get("why") or "").split())[:1200]
    if not why:
        raise ValueError("goal.why 是对象定义必填字段")
    out["why"] = why
    a = str(r.get("area") or "").strip()
    if a:
        out["area"] = a[:64]
    h = str(r.get("horizon") or "").strip()
    if h:
        out["horizon"] = h[:12]
    st = str(r.get("status") or "").strip()
    # unrecognized falls back to dropped: never faked as active (which
    # would pollute share and derived top-line numbers), never faked as
    # achieved either. It used to fall back to paused, but a goal no
    # longer has that tier — that one now belongs only to an area
    out["status"] = st if st in _GOAL_STATUS else "dropped"
    success = r.get("success")
    if not isinstance(success, (list, tuple)):
        raise ValueError("goal.success 是对象定义必填数组")
    out["success"] = [" ".join(str(item).split())[:200] for item in success
                      if " ".join(str(item).split())][:10]
    if not out["success"]:
        raise ValueError("goal.success 至少需要一条成功判据")
    return out


# error strings: host absolute paths are stripped before they leave
_ABS_PATH = re.compile(r"(?:[A-Za-z]:\\|/)(?:[\w .~@+-]+[\\/]){1,}[\w .~@+-]*")


def error_text(msg, limit=300):
    """A probe-failure error string, converted to an exportable version.

    The snapshot is metadata-only: status, time, counts, references. A
    host's absolute path isn't status, it's topology — it leaks the
    private-side machine's directory layout, username, and deployment
    structure, ready-made reconnaissance for an attacker and useless to
    the panel (the founder needs "which source is down," not "at which
    absolute path").

    Only the last two path segments are kept for diagnosis.
    """
    def _shorten(m):
        parts = [p for p in re.split(r"[\\/]", m.group(0)) if p]
        return "…/" + "/".join(parts[-2:]) if len(parts) > 2 else m.group(0)

    return _ABS_PATH.sub(_shorten, str(msg or ""))[:limit]


# team resource portal: only the four declared lenses leave
TEAM_PORTAL_KEYS = ("stats", "roles", "resources", "health")


def _portal_text(value, limit):
    return " ".join(str(value or "").split())[:limit]


def _portal_names(values, limit=200):
    return [_portal_text(value, 200) for value in (values or [])[:limit]
            if _portal_text(value, 200)]


def team_portal(doc):
    """The generated portal file to the cockpit's four-lens constructive
allowlist.

    Only stats/roles/resources/health are allowed through. The source
    file's marketplace detail, planes, lifecycle, candidates, and
    suggestions are all never picked, so none of them can ever leave with
    the snapshot.
    """
    raw = doc or {}
    raw_stats = raw.get("stats") if isinstance(raw.get("stats"), dict) else {}
    by_kind = raw_stats.get("by_kind") if isinstance(raw_stats.get("by_kind"), dict) else {}
    stats = {}
    for key in ("resources", "roles", "marketplaces", "orphans", "thin_roles"):
        try:
            stats[key] = max(0, int(raw_stats.get(key) or 0))
        except (TypeError, ValueError):
            stats[key] = 0
    stats["by_kind"] = {}
    for key, value in list(by_kind.items())[:32]:
        try:
            stats["by_kind"][_portal_text(key, 64)] = max(0, int(value or 0))
        except (TypeError, ValueError):
            continue

    roles = []
    for item in (raw.get("roles") or [])[:200]:
        if not isinstance(item, dict):
            continue
        name = _portal_text(item.get("name"), 200)
        if not name:
            continue
        role = {"name": name}
        for key in ("division", "hand", "project"):
            value = _portal_text(item.get(key), 200)
            if value:
                role[key] = value
        role["is_orchestrator"] = item.get("is_orchestrator") is True
        role["does"] = _portal_text(item.get("does"), 1200)
        raw_resources = item.get("resources") if isinstance(item.get("resources"), dict) else {}
        role["resources"] = {
            _portal_text(kind, 64): _portal_names(names)
            for kind, names in list(raw_resources.items())[:32]
            if isinstance(names, (list, tuple)) and _portal_text(kind, 64)
        }
        roles.append(role)

    resources = []
    for item in (raw.get("resources") or [])[:500]:
        if not isinstance(item, dict):
            continue
        name = _portal_text(item.get("name"), 200)
        if not name:
            continue
        resource = {"name": name, "kind": _portal_text(item.get("kind"), 64)}
        does = _portal_text(item.get("does"), 1200)
        source = _portal_text(item.get("source"), 200)
        if does:
            resource["does"] = does
        if source:
            resource["source"] = source
        labels = item.get("labels") if isinstance(item.get("labels"), dict) else {}
        resource["labels"] = {
            key: _portal_text(labels.get(key), 200)
            for key in ("kind", "hand", "project", "division")
            if _portal_text(labels.get(key), 200)
        }
        resource["consumers"] = _portal_names(item.get("consumers"))
        resource["consumers_direct"] = _portal_names(item.get("consumers_direct"))
        resource["consumers_inherited"] = _portal_names(item.get("consumers_inherited"))
        try:
            resource["consumer_count"] = max(0, int(item.get("consumer_count") or 0))
        except (TypeError, ValueError):
            resource["consumer_count"] = len(resource["consumers"])
        resource["health"] = _portal_names(item.get("health"), limit=20)
        resources.append(resource)

    raw_health = raw.get("health") if isinstance(raw.get("health"), dict) else {}
    thin_roles = []
    for item in (raw_health.get("thin_roles") or [])[:200]:
        if not isinstance(item, dict):
            continue
        name = _portal_text(item.get("name"), 200)
        if not name:
            continue
        try:
            length = max(0, int(item.get("len") or 0))
        except (TypeError, ValueError):
            length = 0
        thin_roles.append({"name": name, "len": length})
    health = {
        "orphans": _portal_names(raw_health.get("orphans")),
        "thin_roles": thin_roles,
        "no_desc": _portal_names(raw_health.get("no_desc")),
        "dup_desc": _portal_names(raw_health.get("dup_desc")),
    }
    return {"stats": stats, "roles": roles, "resources": resources, "health": health}


# index-only entries: name and time leave, the body never does
def index_entry(e):
    """Entries for memory/notebook/team — index only.

    The body never enters the snapshot. The panel changes memory by
    writing an intent, never by first displaying the body.
    """
    if isinstance(e, str):
        return {"name": e[:200]}
    e = e or {}
    out = {}
    for k in ("name", "title", "slug", "path", "scope", "role", "division",
              "kind", "project", "ref",
              "updated_at", "mtime", "size", "bytes", "remote"):
        v = e.get(k)
        if v is not None:
            out[k] = v if isinstance(v, (int, float)) else str(v)[:200]
    return out or {"name": str(e)[:200]}


def index(items, limit=200):
    return [index_entry(e) for e in (items or [])[:limit]]
