"""brain-mcp - app/snapshot: the cockpit's human-facing projection, reading
12 sources, aggregating them, and tolerating each one's failure
independently.

Two invariants land here: availability never multiplies - each source runs
and is marked ok independently, so one source failing only affects its own
piece, and every other field is still produced normally. Even a bare host
with everything down still produces a structurally complete snapshot. And
construction only happens through the allowlist - this module never places
a raw underlying object into the snapshot directly, always through egress.
"""
import datetime
import os
import sys

# this file can be run directly, at which point only its own directory is
# on sys.path, so it walks upward to find the brain-mcp root before
# importing _paths - the same pattern used elsewhere, independent of
# directory depth
_R = os.path.dirname(os.path.abspath(__file__))
while _R != os.path.dirname(_R) and not os.path.isfile(os.path.join(_R, "_paths.py")):
    _R = os.path.dirname(_R)
if _R not in sys.path:
    sys.path.insert(0, _R)
import _paths  # noqa: F401,E402 — adds every brain-mcp subdirectory to the path

import _repo  # noqa: E402
import egress as W  # noqa: E402
from adapters import focus as A_focus
from adapters import cron_adapter as A_cron
from adapters import health as A_health
from adapters import infra as A_infra
from adapters import kanban as A_kanban
from adapters import memory as A_memory
from adapters import notebook as A_notebook
from adapters import projects as A_projects
from adapters import records as A_records
from adapters import resources as A_resources
from adapters import team_projection as A_team
from adapters import usage as A_usage
from adapters import workitems as A_workitems

SCHEMA_VERSION = 1

# cross-process reentry protection, added after a real fork bomb incident.
#
# that incident's cycle was: snapshot to health to doctor to a subprocess
# call to selftest and back to snapshot. Two links in that chain are
# already broken (health no longer calls doctor, and doctor refuses to
# self-invoke), but both of those guard specific known paths. This guard
# doesn't look at paths at all: if you're a subprocess descended from a
# build, you're never allowed to build again.
#
# uses a PID rather than a boolean, since a subprocess inherits environment
# variables - comparing PIDs is the only way to distinguish "I inherited
# this from an ancestor's build" (reject) from "I set this myself" (allow,
# so multiple threads in the same process aren't falsely caught)
_REENTRY_ENV = "OC_SNAPSHOT_BUILD_PID"


class SnapshotReentry(RuntimeError):
    """Raised when a snapshot build's own subprocess tries to build a snapshot again."""


def _now():
    return datetime.datetime.now().astimezone().replace(microsecond=0).isoformat()


def probe(fn, *a, **kw):
    """Runs a read-only probe, never raising. Returns (payload_or_None, meta).

    The shape deliberately matches the underlying per-probe fault
    tolerance used elsewhere: a failure there fills in an error marker
    rather than raising as a whole; a failure here fills in ok:false. The
    same philosophy.
    """
    t = _now()
    try:
        return fn(*a, **kw), {"ok": True, "fetched_at": t, "error": None}
    except Exception as e:
        return None, {"ok": False, "fetched_at": t,
                      "error": W.error_text(f"{type(e).__name__}: {e}")}


EMPTY_PIPELINE = {"board": None, "cursor": 0, "ready": [], "running": [],
                  "blocked": [], "recent_events": []}
EMPTY_FOCUS = {"main_thread": "", "week_top": [], "not_doing": []}


def _attn_of(table, slug):
    """A project's ownership keys (a single area plus multiple goals). Adds no
key at all when the declaration layer is unreachable.

    Never fills in an empty value: area being null and this source being
    unreachable are two different things to the frontend, and must not be
    conflated.
    """
    row = (table or {}).get(slug)
    if not row:
        return {}
    out = {"goals": list(row.get("goals") or [])}
    if row.get("area"):
        out["area"] = row["area"]
    return out


def build(board=None, since_event_id=0, generator="brain-projection", applied_intents=None,
          principal=None):
    """Produces a complete snapshot. No single source failing ever makes this
function raise.

    The one exception: detecting cross-process reentry raises
    SnapshotReentry immediately - that isn't "a source went down," it's a
    broken call topology, and it must fail loudly rather than degrade silently.
    """
    owner, mine = os.environ.get(_REENTRY_ENV), str(os.getpid())
    if owner and owner != mine:
        raise SnapshotReentry(
            f"本进程(pid={mine})是 snapshot 构建(pid={owner})派生的子进程,拒绝再次构建。"
            " 检查是谁在 build 期间拉起了会建 snapshot 的子进程。")
    os.environ[_REENTRY_ENV] = mine
    try:
        return _build(board, since_event_id, generator, applied_intents, principal)
    finally:
        if os.environ.get(_REENTRY_ENV) == mine:
            os.environ.pop(_REENTRY_ENV, None)


# decision_queue's severity input axis, matching the same impact/urgency
# weighting the cockpit uses, compressed into three tiers
_IMPACT_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1, "negligible": 0}
_URGENCY_RANK = {"immediate": 3, "soon": 2, "normal": 1, "whenever": 0}


def _severity_lookup(raw_workitems):
    """Converts raw_workitems, already fetched once for this snapshot, into a
severity_of(board) -> str callback.

    Never opens a second WorkItem store scan - the same data already read
    for the snapshot's own workitems section is simply read again from
    memory here. The board projection layer keeps its constructive-
    allowlist, zero-cross-domain-dependency rule intact; the lookup step
    stays in this layer, where the data already lives.
    """
    table = {}
    for item in raw_workitems or []:
        runtime = item.get("runtime") or {}
        board_ref = str(runtime.get("board_ref") or "")
        if not board_ref.startswith("kanban://"):
            continue
        labels = item.get("labels") or {}
        impact = _IMPACT_RANK.get(labels.get("impact"))
        urgency = _URGENCY_RANK.get(labels.get("urgency"))
        if impact is None or urgency is None:
            continue          # unlabeled work: unresolvable, decision_queue
            # falls back to its own default tier
        score = impact * 4 + urgency
        severity = "high" if score >= 12 else "medium" if score >= 6 else "low"
        table[board_ref[len("kanban://"):]] = severity

    def severity_of(board):
        return table.get(str(board or ""))
    return severity_of


def _owner_of_ref(ref):
    """Extracts x from a principal or agent reference; any other shape
returns an empty string (unresolvable)."""
    text = str(ref or "")
    for scheme in ("principal://", "agent://"):
        if text.startswith(scheme):
            return text[len(scheme):]
    return ""


def _visibility(principal):
    """Returns a can_see(board) -> bool function, cached, since one snapshot
asks about the same board dozens of times.

    Returns None when upstream is unreachable, meaning visibility is
    unresolvable. The caller chooses not to filter in that case - better
    to leave things uncut than let one import failure blank a person's
    entire board, which would look like "all my work is gone," the
    scariest and hardest kind of failure to trace back.
    """
    if not principal:
        return None
    try:
        _repo.ensure_brain_mcp()
        import workitem_dispatch as DISPATCH
    except Exception:  # noqa: BLE001
        return None
    cache = {}

    def can_see(slug):
        key = str(slug or "")
        if key not in cache:
            try:
                cache[key] = bool(DISPATCH.can_see(key, principal))
            except Exception:  # noqa: BLE001 — a board that can't be judged is
            # treated as visible, never swallowing the whole set
                cache[key] = True
        return cache[key]
    return can_see


def _scope_to_principal(snap, principal):
    """Scopes runtime resources down to this principal; declaration-period ones
are never touched.

    The partitioning rule is copied verbatim from the standing project
    convention: declaration-period data is unpartitioned (projects, areas,
    goals, team, infra, health, notebook); runtime data belongs to a
    person (WorkItem, Card, Run, pending items, cron).

    The visibility criterion reuses the same function the dispatch layer
    uses - the same rule a hand's own commands go through: a work-item
    board scopes by owner, a project board scopes by its declared members
    (undeclared means unpartitioned, so visible). Writing a second
    criterion here would produce the hardest kind of inconsistency to
    debug - a hand can claim it but the cockpit can't see it.
    """
    can_see = _visibility(principal)
    if can_see is None:
        return snap                      # no identity or unresolvable — no scoping applied

    who = str(principal)
    if isinstance(snap.get("workitems"), list):
        snap["workitems"] = [w for w in snap["workitems"]
                             if _owner_of_ref(w.get("created_by_ref")) == who]
    # the four board-dimension fields: an invisible board means the whole
    # entry is excluded — all four carry a board, one shared criterion
    if isinstance(snap.get("boards"), dict):
        snap["boards"] = {k: v for k, v in snap["boards"].items() if can_see(k)}
    for key in ("boards_detail", "board_graphs", "runs", "pending"):
        if isinstance(snap.get(key), list):
            snap[key] = [x for x in snap[key] if can_see(x.get("board"))]
    if isinstance(snap.get("decision_queue"), list):
        snap["decision_queue"] = [d for d in snap["decision_queue"] if can_see(d.get("board"))]
    # work_pipeline is a single-board summary — an invisible board clears
    # it entirely, never leaving a partial count
    pipe = snap.get("work_pipeline")
    if isinstance(pipe, dict) and pipe.get("board") and not can_see(pipe["board"]):
        snap["work_pipeline"] = dict(EMPTY_PIPELINE)
    return snap


def _build(board=None, since_event_id=0, generator="brain-projection", applied_intents=None,
           principal=None):
    """principal decides who this snapshot is for, and it now genuinely
filters.

    This used to be a real vulnerability, born from two layers each
    blaming the other for filtering. Before the fix, this function's own
    comment claimed filtering happened at the presentation layer, while
    that presentation-layer function had already been collapsed into an
    identity function on the argument that the snapshot itself was
    already scoped by principal on this side.

    Both comments pointed at the other layer as the one doing the
    filtering, and neither actually filtered. The result: the public
    cockpit returned every WorkItem, card, and record to any
    authenticated user - a non-founder could see all of the founder's own
    work, a direct violation of the rule that a runtime resource always
    has exactly one owner, and that ownership is never shared.

    The fix follows that same rule's own spirit: one truth keeps one
    implementation. Filtering was pulled back into this single layer, and
    reuses the exact rule the execution surface already uses, rather than
    writing a second criterion.

    principal=None (private-side local stdio, single user) applies no
    filtering, unchanged from before.
    """
    sources = {}

    digest, sources["kanban"] = probe(A_kanban.digest, board=board, since_event_id=since_event_id)
    # the inbox must span every board. The digest is single-board, meant
    # for per-turn model injection, and after each work item got its own
    # board, deriving the decision queue from it alone meant only the
    # project's own board was ever seen — a blocked card on any other
    # board could never reach the inbox. Every other source in this same
    # snapshot already scans across all boards
    blocked_all, sources["blocked"] = probe(A_kanban.blocked)
    pending_all, sources["pending"] = probe(A_kanban.pending)
    all_boards, sources["boards"] = probe(A_kanban.boards)
    active_runs, sources["runs"] = probe(A_kanban.runs)
    board_graphs, sources["board_graphs"] = probe(A_kanban.graphs)
    boards_detail, sources["boards_detail"] = probe(A_kanban.boards_detail)
    cron_jobs, sources["cron"] = probe(A_cron.jobs)
    raw_workitems, sources["workitems"] = probe(A_workitems.read)
    usage_doc, sources["usage"] = probe(A_usage.read)
    comps, sources["health"] = probe(A_health.components)
    infra_buckets, sources["infra"] = probe(A_infra.buckets)
    # structural findings are probed independently: they only read
    # declarations and need no health-check run, so this still comes back
    # even when buckets itself raises for lack of one — exactly when it
    # most needs to be visible, not less
    infra_findings, _ = probe(A_infra.findings)
    projects, sources["projects"] = probe(A_projects.index)
    areas, sources["areas"] = probe(A_projects.areas)
    goals, sources["goals"] = probe(A_projects.goals)
    proj_attn, _ = probe(A_projects.project_attention)
    records, sources["records"] = probe(A_records.index)
    team_view, sources["team"] = probe(A_team.view)
    mem, sources["memory"] = probe(A_memory.index)
    nb, sources["notebook"] = probe(A_notebook.index)
    resources, sources["resources"] = probe(A_resources.index)
    foc, sources["focus"] = probe(A_focus.read)

    snap = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": _now(),
        "generator": generator,
        "applied_intents": list(applied_intents or []),
        "sources": sources,

        # the top line, the one field with no system source — unreadable
        # means an empty state, and the frontend must never fake data to fill it
        "focus": foc or EMPTY_FOCUS,

        # the highest-value field: a deterministic derivation of blocked
        # cards, spanning every board (see above). When the source is
        # unreachable, this falls back to the single-board digest — a
        # fallback, not the norm, but still better than blanking the whole
        # field. Severity is wired to WorkItem impact/urgency; when
        # raw_workitems can't be read, the lookup returns an empty table
        # and decision_queue falls back to its own default tier — the
        # fallback path is identical to before this change
        "decision_queue": W.decision_queue(
            blocked_all if blocked_all is not None else digest,
            severity_of=_severity_lookup(raw_workitems),
        ) if (blocked_all is not None or digest) else [],

        "work_pipeline": W.pipeline(digest) if digest else dict(EMPTY_PIPELINE),

        # per-board state: work_pipeline is a single board's snapshot, so
        # only the one project that happens to match pipeline.board got a
        # real number, and every other project got zero — indistinguishable
        # in type from "unknown." This gives every board, and the
        # projection side reads whichever board matches its own project.
        # Unreachable is None, never an empty dict — an empty dict means
        # "checked, genuinely no boards," a different thing from "couldn't
        # check." Downstream consumers rely on that distinction to decide
        # between zero and null
        "boards": W.boards(all_boards),

        "cost": W.cost(usage_doc["results"]) if usage_doc else {},
        "health": {"components": comps or [], "summary": A_health.summary(comps or [])},

        # the capacity view: same underlying source as health, a different
        # projection — that one organizes by layer for the health checker,
        # this one by category and domain for the infra channel. Two
        # organizations, never merged. findings means a declaration is
        # sick (edit the YAML); buckets health means a service is sick
        # (restart it) — the fix locations are entirely different, so they
        # stay side by side rather than mixed together
        "infra": {"buckets": infra_buckets or {}, "findings": infra_findings or []},

        # per-project dimension: only an identity index leaves, never a
        # body or a private-side path. area (single-valued ownership) and
        # goal references (many-to-many) are merged in from the
        # declaration layer's own derived view — the registry is a
        # materialization layer and should never know which area a
        # project belongs to or which goals it serves; that's a
        # declaration, kept in its own layer
        "projects": [{**p, **_attn_of(proj_attn, p.get("slug"))}
                     for p in (projects or [])],
        "learning": {"memory": mem or [], "notebook": nb or [], "resources": resources or []},
        # team is an object domain: a complete source needs both the shallow
        # roster and the resource portal. When the portal is missing, the
        # source is marked down rather than faking a usable object view
        # with a role count
        "team": team_view or {"roster": []},

        # a standing ruling: with no underlying source of truth, this stays a
        # permanent empty placeholder until one exists. Not a bug, a constitution.
        "opportunity": [],
    }
    # an active run is a read-only projection of a backlog card plus a
    # runtime-database lease/event. A source failure omits the key,
    # never faked with [] standing in for "no runs"
    if active_runs is not None:
        snap["runs"] = W.runs(active_runs)
    # the card execution subgraph: metadata-only, body via an on-demand
    # endpoint. Same rule on source failure — key omitted. [] means
    # "checked, genuinely no graphs" (frontend renders an empty state);
    # absent means "couldn't check" (frontend renders a source failure)
    if board_graphs is not None:
        snap["board_graphs"] = W.card_graphs(board_graphs)
    # the six-column board sits alongside work_pipeline (a single-board,
    # three-column summary for model injection) rather than replacing it —
    # that one is a summary, this is the board a person actually acts on;
    # without the triage/todo columns, "untriaged" and "ready" become
    # indistinguishable
    if boards_detail is not None:
        snap["boards_detail"] = W.boards_detail(boards_detail)
    # scheduled jobs: read-only. prompt/script bodies are constructively
    # blocked at egress, an otherwise uncontrolled surface
    if cron_jobs is not None:
        snap["cron"] = W.cron_jobs(cron_jobs)
    if raw_workitems is not None:
        snap["workitems"] = W.workitems(raw_workitems)
    # pending items (human-in-the-loop). A source failure omits the key,
    # never faked with [] standing in for "nothing needs you" — the worst
    # kind of lie this could tell
    if pending_all is not None:
        snap["pending"] = W.pending(pending_all)
    # records is a metadata-only, authoritative index. A source failure
    # omits the key, never faked with [] standing in for "confirmed no history"
    if records is not None:
        snap["records"] = W.records(records)
    # the area layer and the goal layer. Unreachable omits the key
    # entirely, never []: absent means this layer isn't wired up yet (the
    # cockpit degrades gracefully); an empty array means you genuinely set
    # none, and that's worth reporting
    if areas is not None:
        snap["areas"] = areas
    if goals is not None:
        snap["goals"] = goals
    _scope_to_principal(snap, principal)
    if usage_doc:
        # these three keys are added after the allowlist, the same treatment
        # as the probe results — all numeric or boolean, no string ever
        # leaves. Usage is collected by cron, not real time, so its
        # freshness must travel with the data, or the panel would mistake
        # last collection cycle's cost for right-now's cost
        snap["cost"]["_probes"] = A_usage.probe_status(usage_doc["results"])
        snap["cost"]["_collected_at"] = usage_doc["at"]
        snap["cost"]["_stale"] = usage_doc["stale"]
    return snap


def selftest():
    """Even on a bare host with nothing running, this must pass entirely green
— exactly the acceptance test for availability never multiplying."""
    ok, fail = 0, []

    def chk(name, cond):
        nonlocal ok
        if cond:
            ok += 1
        else:
            fail.append(name)

    snap = build()
    chk("build 不抛", isinstance(snap, dict))
    chk("schema_version", snap["schema_version"] == SCHEMA_VERSION)
    # the source list is hardcoded into this assertion specifically to make
    # "added a source but never thought through its degraded semantics" a
    # failing test. Adding a source requires updating this and confirming:
    # on that source's failure, is the top-level key absent, None, or an
    # empty container? The three mean different things — for boards, None
    # means unreachable and {} means genuinely no boards; for areas/goals,
    # absent means the layer isn't wired up (the cockpit degrades) and []
    # means you set none (worth reporting). blocked and pending were added
    # later: blocked failing falls decision_queue back to the single-board
    # digest, a fallback not the norm; pending failing leaves the
    # top-level key absent, never [], since [] would mean "checked,
    # nothing needs you," the worst kind of lie
    expected = {"kanban", "blocked", "pending", "boards", "boards_detail", "runs",
                "board_graphs", "workitems",
                "records", "cron", "usage", "health", "infra", "projects", "areas", "goals",
                "team", "memory", "notebook", "resources", "focus"}
    # boards_detail and cron were added later, and this assertion wasn't
    # updated at the time — exactly the failure the discipline above
    # exists to catch. Fixed by thinking through degraded semantics for
    # both, and both take absent: boards_detail failing leaves the
    # top-level key absent, cron failing does the same. Both mean "this
    # layer couldn't be checked" rather than "this layer is empty," the
    # same meaning as boards:None — deliberately different from areas/
    # goals's [] meaning "you set none," which is worth reporting while this isn't
    chk(f"{len(expected)} 个源都有 ok 标记", set(snap["sources"]) == expected
        and all("ok" in v for v in snap["sources"].values()))
    chk("deprecated tasks 兼容字段已删除", "tasks" not in snap and "tasks" not in snap["sources"])
    chk("opportunity 恒空(裁决 A)", snap["opportunity"] == [])
    chk("单源失败不影响结构", all(k in snap for k in
        ("focus", "decision_queue", "work_pipeline", "cost", "health", "infra", "projects",
         "learning", "team")))

    # the allowlist: a constructive guarantee — feed it dirty data and an
    # extra field still can't get out
    dirty = {"board": "b", "cursor": 1, "ready": [], "running": [], "blocked": [
        {"id": 1, "title": "t", "assignee": "a", "status": "blocked",
         "secret": "SHOULD-NOT-LEAK", "body": "正文不许出"}],
        "recent_events": [], "text": "预渲染大段中文不许出"}
    pipe = W.pipeline(dirty)
    chk("卡只出五字段", set(pipe["blocked"][0]) == set(W.CARD_KEYS))
    chk("digest 的 text 不出", "text" not in pipe)

    dirty_portal = {
        "stats": {"roles": 1, "resources": 1, "by_kind": {"skill": 1}},
        "roles": [{"name": "dev", "division": "engineering", "hand": "claude-code",
                   "does": "实现", "resources": {"skill": ["coding"]}, "prompt": "不许出"}],
        "resources": [{"name": "coding", "kind": "skill", "does": "编码",
                       "labels": {"division": "engineering", "secret": "不许出"},
                       "consumers": ["dev"], "note": "不许出"}],
        "health": {"orphans": [], "thin_roles": [], "no_desc": [], "dup_desc": []},
        "planes": [{"does": "不许出"}], "candidates": [{"note": "不许出"}],
        "suggestions": [{"body": "不许出"}],
    }
    picked_portal = W.team_portal(dirty_portal)
    chk("Team portal 只出四镜头", set(picked_portal) == set(W.TEAM_PORTAL_KEYS))
    chk("Team role/resource 内层同为构造式白名单",
        "prompt" not in picked_portal["roles"][0]
        and "note" not in picked_portal["resources"][0]
        and "secret" not in picked_portal["resources"][0]["labels"])

    run = W.runs([{
        "board": "b", "card_id": 7, "run_id": 11, "title": "t", "assignee": "dev",
        "status": "running", "holder": "INVALID", "depends_on": [3],
        "unlocks": [8],
        "last_event": {"id": 9, "kind": "status", "created_at": "2026-07-28T01:00:00+08:00",
                       "payload": {"secret": "SHOULD-NOT-LEAK"}},
        "body": "正文不许出", "result": "结果正文不许出",
    }])[0]
    chk("run_id/card 引用保持原生类型且 holder 非闭集降 unknown",
        run["run_id"] == 11 and run["card_id"] == 7
        and run["depends_on"] == [3] and run["unlocks"] == [8]
        and run["holder"] == "unknown")
    chk("Run 只出白名单字段,event payload/正文/result 不出",
        set(run) == {"board", "card_id", "run_id", "title", "assignee", "status",
                     "holder", "depends_on", "unlocks", "last_event"}
        and set(run["last_event"]) == {"id", "kind", "created_at"})
    run_text_id = W.runs([{
        "board": "b", "card_id": "t_7", "run_id": 12, "title": "t", "assignee": "dev",
        "status": "ready", "holder": "system", "depends_on": ["t_3"],
        "unlocks": ["t_8"],
    }])[0]
    chk("Run 支持 Hermes 字符串 card id",
        run_text_id["card_id"] == "t_7"
        and run_text_id["depends_on"] == ["t_3"]
        and run_text_id["unlocks"] == ["t_8"])

    rec = W.records([{
        "schema_version": 1, "receipt_id": "cmd-1", "type": "change",
        "timestamp": "2026-07-28T10:00:00+08:00", "actor": "cockpit",
        "target_refs": ["goal://north-star"], "outcome": "applied",
        "evidence_refs": ["intent://intent-1", "https://evil.test/?token=SHOULD-NOT-LEAK"],
        "memory_ref": "memory://project/one-creator",
        "body": "正文不许出", "result": {"secret": "SHOULD-NOT-LEAK"},
    }])[0]
    chk("Record 只出索引字段,正文/result 不出",
        set(rec) == {"schema_version", "receipt_id", "type", "timestamp", "actor",
                     "target_refs", "outcome", "evidence_refs", "memory_ref"}
        and rec["evidence_refs"] == ["intent://intent-1"])
    workitem_rec = W.records([{
        "schema_version": 1, "receipt_id": "workitem:wi_opaque:accepted", "type": "workitem",
        "timestamp": "2026-07-28T10:01:00+08:00", "actor": "principal://founder",
        "target_refs": ["workitem://one-creator/wi_opaque", "project://one-creator"],
        "outcome": "accepted",
        "evidence_refs": ["artifact://wi_opaque/release", "records://run:one-creator:7"],
        "body": "正文不许出",
    }])[0]
    chk("WorkItem Record 保留业务/Artifact/Run 引用且不出正文",
        workitem_rec["type"] == "workitem"
        and workitem_rec["target_refs"][0] == "workitem://one-creator/wi_opaque"
        and workitem_rec["evidence_refs"][-1] == "records://run:one-creator:7"
        and "body" not in workitem_rec)

    chk("成本只留数值", W.numbers_only({"a": 1, "b": "字符串不许出", "c": {"d": 2.5}})
        == {"a": 1, "c": {"d": 2.5}})
    chk("探头失败只留布尔", W.numbers_only({"p": {"__error__": "boom"}})
        == {"p": {"__failed__": True}})
    bs = W.board_state({"running": [], "blocked": [], "ready": [],
                        "last_move_at": 1785224414, "oldest_blocked_at": "bad"})
    chk("board 时间戳兼容 kanban Unix 秒并出境为 ISO",
        bs["last_move_at"] == "2026-07-28T07:40:14Z"
        and bs["oldest_blocked_at"] is None)

    dq = W.decision_queue(dirty)
    chk("blocked 卡进待裁决队列", len(dq) == 1 and dq[0]["kind"] == "blocked")
    chk("队列条目守四字段契约",
        all(k in dq[0] for k in ("summary", "evidence_ref", "action_ref", "guide")))

    # ownership scoping — the fix for the double-blame filtering
    # vulnerability described above.
    #
    # this must be a behavioral assertion: before the fix, each of two
    # layers' comments claimed the other was filtering, and reading either
    # comment alone would never reveal that — only feeding in a snapshot
    # mixing two people's data would
    def _scoped(principal, allow):
        snap_in = {
            "workitems": [{"id": "a", "created_by_ref": "principal://alice"},
                          {"id": "b", "created_by_ref": "principal://bob"},
                          {"id": "c"}],
            "boards": {"wi_a": {}, "wi_b": {}},
            "pending": [{"board": "wi_a", "request_id": "p1"},
                        {"board": "wi_b", "request_id": "p2"}],
            "decision_queue": [{"board": "wi_a"}, {"board": "wi_b"}],
            "runs": [{"board": "wi_a"}, {"board": "wi_b"}],
            "boards_detail": [{"board": "wi_a"}, {"board": "wi_b"}],
            "board_graphs": [{"board": "wi_a"}, {"board": "wi_b"}],
            "work_pipeline": {"board": "wi_b", "ready": [1]},
            # the three declaration-period fields: must never be scoped
            "projects": [{"slug": "p"}], "goals": [{"slug": "g"}], "team": {"roster": [1]},
        }
        orig = globals()["_visibility"]
        globals()["_visibility"] = lambda who: (lambda slug: slug in allow)
        try:
            return _scope_to_principal(snap_in, principal)
        finally:
            globals()["_visibility"] = orig

    s = _scoped("alice", {"wi_a"})
    chk("运行期:别人的 WorkItem 不出境", [w["id"] for w in s["workitems"]] == ["a"])
    chk("运行期:看不见的板整块不出(boards/pending/queue/runs/detail/graphs)",
        list(s["boards"]) == ["wi_a"]
        and [x["request_id"] for x in s["pending"]] == ["p1"]
        and [x["board"] for x in s["decision_queue"]] == ["wi_a"]
        and [x["board"] for x in s["runs"]] == ["wi_a"]
        and [x["board"] for x in s["boards_detail"]] == ["wi_a"]
        and [x["board"] for x in s["board_graphs"]] == ["wi_a"])
    chk("看不见的单板摘要整块清空,不留半截计数", s["work_pipeline"]["ready"] == [])
    chk("声明期的一律不裁(projects/goals/team)",
        s["projects"] and s["goals"] and s["team"]["roster"])

    orig_vis = _visibility
    globals()["_visibility"] = lambda who: None
    try:
        wide = _scope_to_principal({"workitems": [{"id": "a", "created_by_ref": "principal://bob"}]},
                                   "alice")
    finally:
        globals()["_visibility"] = orig_vis
    chk("判不出可见性 → **不裁**(宁可不裁,也不要把人的看板整片变空)",
        [w["id"] for w in wide["workitems"]] == ["a"])
    chk("无 principal(私域本地)→ 不裁",
        _scope_to_principal({"workitems": [{"id": "a"}]}, None)["workitems"])

    # error strings leave too: a host's absolute path is topology, not
    # state, and must never leak through a source's error field
    posix = W.error_text("FileNotFoundError: 记忆根不存在:/home/alice/oc/hermes-home/memories")
    win = W.error_text("FileNotFoundError: notebook 不存在:C:\\Users\\bob\\kexing_work\\one-creator\\notebook")
    chk("错误串抹掉 posix 绝对路径", "/home/alice" not in posix and "hermes-home/memories" in posix)
    chk("错误串抹掉 windows 绝对路径", "bob" not in win and "notebook" in win)
    chk("错误串保留诊断信息", "FileNotFoundError" in posix)

    # request-path discipline — a behavioral assertion, not a code read.
    #
    # two invariants, both verified by stubbing: building a snapshot must
    # never probe the system (health-check runs like docker ps/exec or git
    # log carry operational cost that, pressed onto a page request, is the
    # same ground the fork bomb incident grew from); and building a
    # snapshot must never have a side effect (a usage sweep advances a
    # last-seen cursor, so opening the panel would race the accounting
    # cron for the same increment and undercount it).
    #
    # stubbing is used rather than scanning source text for those calls,
    # since an indirect call slips past a text scan but not a stub — and
    # both of these are reached only through several layers of indirection
    probed, swept = [], []
    _repo.ensure_infra_ops()
    _repo.ensure_usage()
    import doctor as _D
    import sweep as _S
    _o_check, _o_sweep = _D.run_check, _S.sweep
    _D.run_check = lambda *a, **kw: (probed.append(a), ("ok", "stub"))[1]
    _S.sweep = lambda *a, **kw: (swept.append(a), {})[1]
    try:
        build()
    finally:
        _D.run_check, _S.sweep = _o_check, _o_sweep
    chk(f"构建快照不跑 doctor 探测(实际 {len(probed)} 次)", not probed)
    chk(f"构建快照不推进 usage 游标(实际 {len(swept)} 次)", not swept)

    # each adapter's own contract test — only runs once wired in here.
    # One of these once called a function that had already been removed,
    # undetected because nothing ever invoked it. A contract test that
    # never runs is worse than none at all — it gives false confidence
    for name, mod in (("health", A_health), ("infra", A_infra), ("usage", A_usage), ("team", A_team)):
        try:
            chk(f"adapters/{name} 契约测试", mod.selftest() is True)
        except Exception as e:                       # noqa: BLE001
            chk(f"adapters/{name} 契约测试({type(e).__name__}: {e})", False)

    print(f"snapshot selftest: {ok} 过 · {len(fail)} 败")
    for f in fail:
        print(f"  ✗ {f}")
    return not fail


# CLI, folded in from a since-removed module.
#
# that module was originally the entry point for "read the source of
# truth, write it to a file, push it to the bus." The bus was fully
# retired, leaving the push half dead code; only the selftest and dry-run
# local diagnostic entry points were still alive, so they were folded into
# the builder itself. The name was corrected too — this was never a dump,
# it's a projection.
#
#   python3 brain-mcp/app/snapshot.py --selftest    # self-check
#   python3 brain-mcp/app/snapshot.py --dry-run     # print the snapshot (works on a bare host too)
#
# this module having a __main__ means running it bare builds a snapshot.
# The fork-bomb entrypoint registry must include this file's path, or the
# defense built after that incident has a blind spot on this path
def main(argv=None):
    import argparse
    import json

    ap = argparse.ArgumentParser(description="座舱人面投影(snapshot)—— 本机诊断入口")
    ap.add_argument("--board", default=None)
    ap.add_argument("--since", type=int, default=0, help="事件游标")
    ap.add_argument("--dry-run", action="store_true", help="打印快照 JSON")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)

    if a.selftest:
        return 0 if selftest() else 1

    snap = build(board=a.board, since_event_id=a.since)
    if a.dry_run:
        print(json.dumps(snap, ensure_ascii=False, indent=2))
        dead = [k for k, v in snap["sources"].items() if not v["ok"]]
        if dead:
            print(f"\n· 失联的源({len(dead)}/{len(snap['sources'])}):{', '.join(dead)}",
                  file=sys.stderr)
        return 0

    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
