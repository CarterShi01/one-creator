"""card_mailbox: a card is a mailbox — four communication edges on one
card.

Communication within a work item is cut along edges, not document
types. An earlier decision split by document type (spec/plan/
acceptance/report/tasks), borrowed from an external documentation
standard's own ontology; but the mission statement talks about managing
context at every boundary in human-agent collaboration — a boundary,
not a document type.

Exhaustively, there are exactly four edges within a work item:

    INHERITED   upstream card -> this card    agent    compiled by Brain, derived
    NOTES       hand -> next hand             agent    held by whichever hand has the lease
    FINDING     hand -> human + downstream    human    held by the lease holder, append-only
    ACCEPTANCE  hand -> human                 human    criteria fixed at card creation, evidence filled by a hand

Intent isn't at this layer: asking is the top-left cell of the command
surface's 2x2, with zero storage, and its artifact attaches to the
WorkItem, never to a Card. Planning isn't here either: a plan isn't
communication, a plan is the card decomposition itself — the graph.

## Two of the four edges are fully native (glue-only; only built after checking)

| edge | landing spot | built here? |
|---|---|---|
| NOTES | native NOTES section, via --notes / --append-notes | no — not even the section name differs |
| ACCEPTANCE | native AC:BEGIN/END, via --ac / --check-ac | no |
| INHERITED | custom section | yes — a derived artifact upstream has no concept of |
| FINDING | custom section | yes — append-only, guaranteed by Brain |

A native final-summary section exists but isn't used to carry FINDING:
it's a replace-semantics wrap-up, while FINDING is an ongoing append of
discoveries made while working. Different semantics — don't merge them
just because they look similar in shape.

## Write authority: every write passes through the lease first

Lease verification is the only ordering point. A lock directory is not
— it prevents two writes corrupting one file simultaneously, not two
hands both believing they've claimed the same card.

Custom sections are edited directly by Brain (the CLI doesn't recognize
them), so this must share the exact same write lock as the backlog
backend: serialized within this process, with Backlog's own lock
directory providing a second layer across processes.

"""
import os
import re

from . import backlog as _BACKLOG
from . import lease as LEASE

# card backend port
#
# an earlier version imported the execution domain's backend module
# directly, violating a structural invariant that domains never import
# each other and only cross domain boundaries through a ref.
#
#   the coupling ran deeper than a single import too: two of the four
# things used were private members — this domain was reaching into
# execution's internals and holding onto its write lock directly. That
# was an implicit contract: "whoever edits a card must serialize with
# the backend's own writes." Turning this into a port doesn't dodge the
# coupling, it makes that implicit contract explicit as four named slots:
#
#       get_card / list_cards  reads
#       run_cli                writes, through the backend's own CLI
#       write_lock              serializes with the backend's writes — must
#                                be the exact same lock, never a separate one
#
#   wired in the composition layer. Failing to inject it fails loudly,
#   with no default implementation given
_BACKEND = {}
_OUTBOX = {}


def register_card_backend(*, get_card=None, list_cards=None, run_cli=None, write_lock=None):
    """Injected by the composition layer with a card backend, today the
execution domain's own backlog backend."""
    _BACKEND.update({k: v for k, v in
                     {"get_card": get_card, "list_cards": list_cards,
                      "run_cli": run_cli, "write_lock": write_lock}.items()
                     if v is not None})


def register_outbox(emit):
    """Injected by the composition layer with an outbox, today a work-domain
    module — optional.

    Exists for exactly one purpose: leaving a trace whenever notes or a
    finding is written, so a change-detection function knows there's new
    content. If not injected, this silently emits nothing — missing a
    "there's new content" hint should never turn an otherwise-successful
    card write into a failure, the same discipline used for receipt-
    writing elsewhere.
    """
    if emit is not None:
        _OUTBOX["emit"] = emit


def _emit_note(project, unit, card_id, holder, edge, text):
    emit = _OUTBOX.get("emit")
    if emit is None:
        return
    try:
        preview = str(text or "").strip().replace("\n", " ")[:200]
        emit("%s/%s" % (project, unit), card_id, "note",
            payload={"edge": edge, "by": holder, "preview": preview})
    except Exception:  # noqa: BLE001 — failing to record a "new
    # content" hint should never drag down an otherwise-successful write
        pass


def _backend(name):
    port = _BACKEND.get(name)
    if port is not None:
        return port
    # Mailbox and Backlog now share the WorkExecution boundary.  Native
    # defaults eliminate the old Brain composition dependency; explicit ports
    # remain only as an isolated-test seam during the compatibility window.
    native = {
        "get_card": _BACKLOG.get_card,
        "list_cards": _BACKLOG.list_cards,
        "run_cli": _BACKLOG._cli,
        "write_lock": _BACKLOG._WRITE_LOCK,
    }.get(name)
    if native is None:
        raise RuntimeError("unknown WorkExecution card backend port: %s" % name)
    return native


class _B:
    """Wraps the port back into the old backend-module call shape — call
sites need zero changes, and reading the code still looks like asking
the backend directly."""

    @staticmethod
    def get_card(*a, **kw):
        return _backend("get_card")(*a, **kw)

    @staticmethod
    def list_cards(*a, **kw):
        return _backend("list_cards")(*a, **kw)

    @staticmethod
    def _cli(*a, **kw):
        return _backend("run_cli")(*a, **kw)

    @property
    def _WRITE_LOCK(self):
        return _backend("write_lock")


B = _B()

# each edge's audience resolution. One card, two projections, zero
# duplicated truth: a hand only ever consumes the agent half (intent
# preserved, unswamped by process noise); a person only ever sees the
# human half (exception-first, a glance is enough to decide)
AUDIENCE = {
    "INHERITED": "agent",
    "NOTES": "agent",
    "FINDING": "human",
    "ACCEPTANCE": "human",
}
NATIVE = {"NOTES", "ACCEPTANCE"}          # carried natively upstream, never built by OC
DERIVED = {"INHERITED"}                    # a derived artifact:
# hand-edited content gets overwritten the next time it's recomputed
APPEND_ONLY = {"FINDING"}

_AC = re.compile(r"<!--\s*AC:BEGIN\s*-->(.*?)<!--\s*AC:END\s*-->", re.S)


class WriteRefused(PermissionError):
    """Raised when the write gate refuses. Carries a reason — a hand needs
to know whether it's a missing lease or a superseded run, since the
next step differs between the two."""


# reads: four edges, two projections

def edges(project, unit, card_id):
    """A card's four edges: INHERITED, NOTES, FINDING, ACCEPTANCE — a
missing one reads as an empty string."""
    card = B.get_card(project, unit, card_id)
    if not card:
        return None
    sec = card.get("sections") or {}
    out = {k: (sec.get(k) or "").strip() for k in ("INHERITED", "NOTES", "FINDING")}
    with open(card["path"], encoding="utf-8") as fh:
        text = fh.read()
    m = _AC.search(text)
    out["ACCEPTANCE"] = (m.group(1).strip() if m else "")
    return out


def project_for(project, unit, card_id, audience):
    """Projects by audience, either agent or human.

    The two projections are disjoint and their union is all four edges
    — a machine-checkable expression of "one card, two resolutions." Any
    edge appearing in both would mean one piece of truth was duplicated,
    and duplication is exactly where drift begins.
    """
    all_edges = edges(project, unit, card_id)
    if all_edges is None:
        return None
    return {k: v for k, v in all_edges.items() if AUDIENCE.get(k) == audience}


# writes: every one passes through the lease first

def _gate(project, unit, card_id, holder, run_id, section):
    """The write gate. Returns the card path; raises WriteRefused when denied."""
    if section in DERIVED:
        raise WriteRefused("`%s` 是派生物,只有编译器能写(手写了下次重算即覆盖)" % section)
    board = "%s/%s" % (project, unit)
    v = LEASE.verify(board, card_id, holder, run_id)
    if not v.get("ok"):
        raise WriteRefused("没有有效租约,拒绝写 `%s`:%s" % (section, v.get("reason")))
    card = B.get_card(project, unit, card_id)
    if not card:
        raise WriteRefused("卡不存在:%s" % card_id)
    return card["path"]


def append_finding(project, unit, card_id, holder, run_id, text):
    """Appends one entry to FINDING. Append-only: only ever adds, never
    edits — existing content is never touched.

    This is the only one of the four edges both a person and downstream
    code read, and the sole input to closing-time triage.
    """
    path = _gate(project, unit, card_id, holder, run_id, "FINDING")
    line = "- " + str(text).strip().replace("\n", " ")
    with B._WRITE_LOCK:
        with open(path, encoding="utf-8") as fh:
            body = fh.read()
        body = _append_section(body, "FINDING", line, audience="human", append_only=True)
        _atomic_write(path, body)
    _emit_note(project, unit, card_id, holder, "FINDING", text)
    return {"ok": True}


def append_override_finding(project, unit, card_id, actor, text):
    """把控制面的作废理由追加到 `FINDING`，不冒充一只持 lease 的手。

    这是 `kanban_cancel` 唯一的越权写口：cancel 本来就是创始人接管动作，成功后租约
    已释放，若仍要求旧 holder/run_id，作废理由将永远无法落盘。它只允许 append、
    只写人侧可见的 FINDING，并带明确 actor；不能改 NOTES/INHERITED/ACCEPTANCE。
    """
    card = B.get_card(project, unit, card_id)
    if not card:
        return {"ok": False, "error": "卡不存在:%s" % card_id}
    # 两条合法的无 lease 控制面路径:
    #   1) blocked:人回答 HITL；2) archived/cancelled:cancel 已先释放 lease、再补作废理由。
    # 后者正是 cockpit_api._override_trace 的调用顺序。只允许这些非执行态，避免
    # 控制面借旁路给 ready/running Card 写 worker FINDING。
    status = str(card.get("status") or "").strip().lower()
    # Backlog 的 archived 是目录位置，不是 status；归档文件仍保留原来的 To Do/Done。
    # 因此必须看 parse_card 保留的权威 path，不能发明一个永远不存在的 archived 状态。
    archived = (os.sep + "archive" + os.sep + "tasks" + os.sep) in str(card.get("path") or "")
    if status != "blocked" and not archived:
        return {"ok": False, "error": "控制面只可给 blocked/archived Card 追加 HITL/作废理由"}
    reason = str(text or "").strip().replace("\n", " ")
    if not reason:
        return {"ok": False, "error": "作废理由不能为空"}
    who = str(actor or "unknown").strip().replace("\n", " ")
    line = "- 【作废 · %s】%s" % (who, reason)
    with B._WRITE_LOCK:
        with open(card["path"], encoding="utf-8") as fh:
            body = fh.read()
        body = _append_section(body, "FINDING", line, audience="human", append_only=True)
        _atomic_write(card["path"], body)
    _emit_note(project, unit, card_id, who, "FINDING", reason)
    return {"ok": True}


def write_notes(project, unit, card_id, holder, run_id, text, append=True):
    """The NOTES edge — goes through the upstream CLI's own append flag,
    never edits the file directly.

    Reused rather than rebuilt: upstream's own section is even named
    NOTES, and its append flag is exactly the append semantics needed
    here. Writing the file directly would only add one more place that
    has to stay aligned with upstream.
    """
    _gate(project, unit, card_id, holder, run_id, "NOTES")
    flag = "--append-notes" if append else "--notes"
    with B._WRITE_LOCK:
        proc = B._cli(project, unit, ["task", "edit", str(card_id), flag, str(text)])
    if proc.returncode != 0:
        return {"ok": False, "error": (proc.stderr or proc.stdout)[-300:]}
    _emit_note(project, unit, card_id, holder, "NOTES", text)
    return {"ok": True}


def _board_parts(board):
    project, sep, unit = str(board or "").partition("/")
    if not sep or not project.strip() or not unit.strip():
        raise ValueError("board 必须是 project/unit")
    return project.strip(), unit.strip()


def pending_rows(board, card_id):
    """Return the whole NOTES edge in the row shape consumed by pending.parse.

    A NOTES section can contain multiple fenced HITL entries, so it must stay a
    single body.  Splitting it into lines destroys the JSON fences.
    """
    project, unit = _board_parts(board)
    found = edges(project, unit, card_id)
    if found is None:
        return []
    body = str(found.get("NOTES") or "")
    return [{"id": None, "card": card_id, "author": None,
             "body": body, "created_at": None}] if body else []


def append_runner_notes(board, card_id, holder, run_id, text):
    """Board-shaped wrapper for a lease-fenced Runner NOTES append."""
    project, unit = _board_parts(board)
    return write_notes(project, unit, card_id, holder, run_id, text, append=True)


def append_control_notes(board, card_id, actor, text):
    """Append a validated control-plane answer to NOTES after a Card is blocked.

    A blocked Card no longer has a live worker lease, so a human answer cannot
    pass ``write_notes``.  This is the narrow counterpart of
    ``append_override_finding``: callers must authenticate the actor and
    validate the pending request before invoking it.  It is not exposed as a
    generic MCP comment or note mutation.
    """
    project, unit = _board_parts(board)
    card = B.get_card(project, unit, card_id)
    if not card:
        return {"ok": False, "error": "卡不存在:%s" % card_id}
    body = str(text or "").strip()
    who = str(actor or "").strip()
    if not body or not who:
        return {"ok": False, "error": "actor 与正文不能为空"}
    with B._WRITE_LOCK:
        proc = B._cli(project, unit, ["task", "edit", str(card_id),
                                      "--append-notes", body])
    if proc.returncode != 0:
        return {"ok": False, "error": (proc.stderr or proc.stdout)[-300:]}
    _emit_note(project, unit, card_id, who, "NOTES", body)
    return {"ok": True}


def set_inherited(project, unit, card_id, text):
    """Writes INHERITED. Replaces the whole section rather than merging —
    it's a derived artifact, not a ledger.

    Takes no holder or run_id parameter: this edge belongs to no hand at
    all, and is written by the compiler instead.
    """
    card = B.get_card(project, unit, card_id)
    if not card:
        return {"ok": False, "error": "卡不存在:%s" % card_id}
    with B._WRITE_LOCK:
        with open(card["path"], encoding="utf-8") as fh:
            body = fh.read()
        body = _append_section(body, "INHERITED", str(text).strip(),
                               audience="agent", derived=True, replace=True)
        _atomic_write(card["path"], body)
    return {"ok": True}


def _append_section(body, name, text, audience="agent", append_only=False,
                    derived=False, replace=False):
    pat = re.compile(r"(<!--\s*SECTION:%s:BEGIN\s*-->)(.*?)(<!--\s*SECTION:%s:END\s*-->)"
                     % (name, name), re.S)
    m = pat.search(body)
    if m:
        old = m.group(2).strip()
        new = text if replace else ((old + "\n" + text).strip() if old else text)
        return body[:m.start(2)] + "\n" + new + "\n" + body[m.end(2):]
    marks = "audience:%s" % audience
    if append_only:
        marks += " append-only:true"
    if derived:
        marks += " derived:true"
    # the marker sits outside the BEGIN line, a gap actually hit in
    # practice: placing it on the same line as BEGIN gets captured along
    # with the body by the section regex, so compiling INHERITED would
    # mix an upstream section's own metadata line into the downstream
    # body — metadata mistaken for content, and a downstream agent would
    # read a nonsensical stray line
    return body.rstrip() + (
        "\n\n## %s\n<!-- %s -->\n<!-- SECTION:%s:BEGIN -->\n%s\n<!-- SECTION:%s:END -->\n"
        % (name.title(), marks, name, text, name))


def _atomic_write(path, body):
    """Writes via a temp file plus rename.

    Upstream writes a card in place, so it has to compensate with
    retries on its own watcher when a reader catches it mid-write. This
    deliberately doesn't copy that approach — Brain is the only writer
    here, so making the write atomic costs little and removes an entire
    class of failure a reader would otherwise have to guard against.
    """
    tmp = path + ".oc-tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(body)
    os.replace(tmp, path)


# compiling FINDING along the dependency graph into a downstream card's INHERITED

def compile_inherited(project, unit, card_id, compiler=None):
    """Reads the FINDING sections of every card this card directly depends
    on, trims, and replaces this card's whole INHERITED section with the
    result.

    Triggered in the same call that hands a downstream card its lease —
    after acquiring it, before returning — adding no extra round trip.

    A compiler function can be injected. The default is deterministic
    pass-through, carrying everything with its source attached, calling
    no model. The reasoning matches why planning itself stays pluggable:
    compilation strategy is a strategy, not core logic, and core logic
    shouldn't contain a model — putting a model inside a coordination
    loop makes it unreplayable. In production, Brain injects an LLM-based
    compiler instead.

    Only consumes direct dependencies, never a transitive closure. Whether
    multi-hop propagation distorts meaning hasn't been verified yet, a
    known limitation — the radius isn't widened until that's checked.
    """
    card = B.get_card(project, unit, card_id)
    if not card:
        return {"ok": False, "error": "卡不存在:%s" % card_id}
    findings = []
    for dep in card.get("dependencies") or []:
        up = B.get_card(project, unit, dep)
        if not up:
            continue
        text = ((up.get("sections") or {}).get("FINDING") or "").strip()
        if text:
            findings.append({"card": up.get("id"), "title": up.get("title"), "text": text})
    if not findings:
        set_inherited(project, unit, card_id, "（上游没有留下 FINDING。）")
        return {"ok": True, "kept": 0, "candidates": 0}
    candidates = sum(1 for f in findings for ln in f["text"].splitlines()
                     if ln.strip() and not ln.strip().startswith("<!--"))
    body = (compiler or _passthrough)(card, findings)
    set_inherited(project, unit, card_id, body)
    kept = sum(1 for ln in body.splitlines()
               if ln.strip() and not ln.strip().startswith("<!--"))
    # kept/candidates are the input to a separate partition-correctness
    # acceptance check: this doesn't measure whether the trimming ratio
    # is good, it lets a person see at a glance how much was dropped
    # versus kept, then go question individual drops for correctness
    return {"ok": True, "kept": kept, "candidates": candidates}


def _passthrough(card, findings):
    """The default compiler: everything, with its source attached. Never
    trims — trimming requires judgment, judgment requires a model, and
    this module must be able to run in an environment with no model
    available (selftest, offline, degraded).
    """
    out = []
    for f in findings:
        out.append("<!-- from:%s -->" % f["card"])
        out.extend(line for line in f["text"].splitlines() if line.strip())
    return "\n".join(out)


# closing-time triage

HARVEST_TARGETS = ("adr", "design", "memory", "archive")


def harvest_list(project, unit):
    """The closing checklist: every card's FINDING flattened into individual
    entries, each awaiting one of four human decisions.

    Only FINDING is asked — never the other three sections. It's
    inherently "discovered only by actually doing the work," an
    already-filtered candidate set; the other three sections are known
    to be irrelevant at closing time (INHERITED is derived, NOTES is
    process chatter, ACCEPTANCE has already been consumed by the gate
    decision).

    This is the shape-level fix for closing-time review never having
    worked in practice: the input shrinks from "reread every card" down
    to "the list of FINDING entries."

    No hard gate here — judgment stays with a person. This function only
    produces the checklist, never decides on a person's behalf and never
    blocks closing. A hard gate would force a perfunctory "none" through
    it, which is worse than no gate at all.
    """
    items = []
    for card in B.list_cards(project, unit, include_archive=True):
        text = ((card.get("sections") or {}).get("FINDING") or "").strip()
        for line in text.splitlines():
            line = line.strip().lstrip("-").strip()
            if line and not line.startswith("<!--"):
                items.append({"card": card.get("id"), "title": card.get("title"),
                              "finding": line, "targets": list(HARVEST_TARGETS)})
    return items


__all__ = ["AUDIENCE", "NATIVE", "DERIVED", "APPEND_ONLY", "HARVEST_TARGETS",
           "WriteRefused", "register_card_backend", "register_outbox", "edges", "project_for",
           "append_finding", "append_override_finding", "write_notes", "pending_rows",
           "append_runner_notes", "append_control_notes", "set_inherited",
           "compile_inherited", "harvest_list"]
