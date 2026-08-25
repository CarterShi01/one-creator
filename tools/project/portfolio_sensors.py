#!/usr/bin/env python3
"""The four sensor layers behind checkup.

Three hard rules:

1. No LLM. This measures, it does not judge. Any semantic judgement ("should this
   be merged / archived") appearing here is wrong — that belongs to the learner.

2. A pure derivation, never a new collector. Signals come from exactly three
   places: the snapshot, the declaration layer, and the materialization targets.
   It may not query git, ping services, or read the kanban database directly.
   Anything else is a second set of numbers, and two sets always drift.

3. Data unavailable means honest degradation, never a filled-in 0.
   `available: False` plus `reason` is the correct output; `share: 0` is wrong.
   Encoding "unknown" as 0 is exactly what makes a learner prescribe the wrong
   remedy — it reads "this goal has 0% share" and suggests cutting it, when the
   truth is only that the board is not wired up.
"""
import datetime
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
if REPO not in sys.path:
    sys.path.insert(0, REPO)
# Transitional declaration adapter root.  S1/S2 are deliberately isolated in
# these two functions and will be replaced by OC App declaration adapters; the
# rest of the portfolio algorithm has no dependency on the retired tree.
PROJECT = os.path.join(REPO, "project")


# ── Common ──────────────────────────────────────────────────────────────────

def finding(code, level, detail, target_kind=None, slug=None, evidence=None):
    """One finding. `code` is a stable identifier (`S<n>-<kebab>`) that the learner and
    threshold configuration reference."""
    f = {"code": code, "level": level, "detail": detail}
    if slug:
        f["target"] = {"kind": target_kind or "project", "slug": slug}
    if evidence:
        f["evidence"] = evidence
    return f


def degraded(reason):
    """An unavailable sensor. Never returns `{available: True, findings: []}` to pretend
    nothing is wrong."""
    return {"available": False, "reason": reason, "findings": []}


def ok(findings, reason=None):
    return {"available": True, "reason": reason, "findings": findings}


# ── S1: declaration health ──────────────────────────────────────────────────

_S1_LEVEL = {"error": "high", "warn": "warn", "info": "info"}


def s1_declaration():
    """Reuses `validate_projects.check()`; not one line of check logic is rewritten.

    That module already returns structured results with stable codes, so this only
    maps levels. To add a check, add it there — otherwise CI and the checkup tell
    different stories.
    """
    try:
        from tools.project import validate_declarations as V
    except Exception as e:
        return degraded(f"validate_projects 不可导入:{type(e).__name__}: {e}")

    out, skipped = [], []
    for f in V.check():
        if f["code"].endswith("-skipped"):
            skipped.append(f["detail"])
            continue
        out.append(finding(f["code"], _S1_LEVEL.get(f["level"], "info"), f["detail"],
                           slug=f.get("slug")))
    reason = ("部分子检查跳过:" + " · ".join(skipped)) if skipped else None
    return ok(out, reason)


# ── S2: three-layer drift ───────────────────────────────────────────────────

def s2_drift():
    """Consistency across declaration ↔ Storage `project.registry` ↔ `<workdir>/.oc/`.

    Goes through the governance-owned drift sensor, never its printed text.
    """
    try:
        import portfolio_materialization_drift as A
    except Exception as e:
        return degraded(f"materialization_drift 不可导入:{type(e).__name__}: {e}")
    try:
        bad, skipped, available, reason = A.drift_findings()
    except Exception as e:
        return degraded(f"drift 跑不起来:{type(e).__name__}: {e}")
    if not available:
        return degraded(reason)
    out = [finding(b["code"], b["level"], b["detail"], slug=b.get("slug"),
                   evidence=b.get("evidence")) for b in bad]
    return ok(out, f"跳过 {skipped} 个未物化/本机无句柄的项目" if skipped else None)


# ── Snapshot: the shared data source for S3 and S4 ──────────────────────────

def load_snapshot():
    """Fetched live through the snapshot builder. No HTTP, no bus files: checkup runs
    on the private side, where `build()` is directly available.

    Returns `(snap, None)` or `(None, reason)`. `build()` never raises (it probes
    each source with tolerance), but importing it can fail on a bare host.
    """
    try:
        from oc_app.bootstrap.services import ApplicationServices
        from oc_app.read_models.cockpit import CockpitActor
    except Exception as e:
        return None, f"projection/snapshot 不可导入:{type(e).__name__}: {e}"
    try:
        services = ApplicationServices(principal="portfolio-sensor", founder=True)
        return services.cockpit_query_api.snapshot(
            CockpitActor(principal_id="portfolio-sensor", founder=True)
        ), None
    except Exception as e:                       # build claims never to raise; don't bet on it
        return None, f"snapshot.build() 抛了:{type(e).__name__}: {e}"


# ── S3: runtime state ───────────────────────────────────────────────────────

def _iso_days_ago(s, today=None):
    """Days since an ISO timestamp; None when it cannot be parsed. Never guesses."""
    if not s:
        return None
    try:
        t = datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    now = today or datetime.datetime.now(t.tzinfo) if t.tzinfo else (today or datetime.datetime.now())
    return max(0, (now - t).days)


def s3_runtime(snap, projects, th):
    """Instance liveness, board stagnation, last activity time.

    Currently degrades by necessity: the board snapshot is whole-board and not
    sliced per project, and instances are undefined when the projection layer is
    unwired. Until per-project attribution lands, there is no trustworthy number
    here — so it says so, rather than filling every project with 0, which would
    make the learner believe everything is stalled.
    """
    if snap is None:
        return degraded("快照不可用"), {}

    boards = snap.get("boards")
    if boards is None:
        pipeline = snap.get("work_pipeline") or {}
        if not pipeline.get("board"):
            return degraded("看板未按项目切且整板快照也为空(B5 未落地),运行态信号不可信"), {}
        return degraded("看板是整板快照、未按项目切(B5 未落地),运行态信号不可信"), {}

    # instances live in the snapshot's projects[], not the declaration layer, so
    # index by slug and look up. The declaration layer is slow-changing identity;
    # instances are runtime state.
    snap_by_slug = {p.get("slug"): p for p in (snap.get("projects") or []) if p.get("slug")}

    out, per = [], {}
    for p in projects:
        slug = p["slug"]
        bs = boards.get(p.get("board") or slug)
        inst = (snap_by_slug.get(slug) or {}).get("instances")
        idle = None
        cands = [_iso_days_ago((bs or {}).get("last_move_at"))]
        for i in (inst or []):
            cands.append(_iso_days_ago(i.get("last_active_at")))
        known = [c for c in cands if c is not None]
        if known:
            idle = min(known)
        per[slug] = {
            "idle_days": idle,
            "running": len((bs or {}).get("running") or []) if bs else None,
            "blocked": len((bs or {}).get("blocked") or []) if bs else None,
        }
        # none of the three available → idle_days=None and no stagnation report:
        # unknown is not stalled
        if idle is not None:
            if idle > th["idle_high"]:
                out.append(finding("S3-idle-long", "high",
                                   f"{idle} 天零动静(> {th['idle_high']})", slug=slug,
                                   evidence={"idle_days": idle}))
            elif idle > th["idle_warn"]:
                out.append(finding("S3-idle", "warn",
                                   f"{idle} 天零动静(> {th['idle_warn']})", slug=slug,
                                   evidence={"idle_days": idle}))
        for i in (inst or []):
            if i.get("state") == "dead":
                out.append(finding("S3-instance-dead", "high",
                                   f"实例 {i.get('kind')}/{i.get('name')} 已死", slug=slug,
                                   evidence={"instance": i}))
        if bs and bs.get("oldest_blocked_at"):
            d = _iso_days_ago(bs["oldest_blocked_at"])
            if d is not None and d > th["blocked_days"]:
                out.append(finding("S3-blocked-stale", "warn",
                                   f"最老一张 blocked 卡已 {d} 天(> {th['blocked_days']})",
                                   slug=slug, evidence={"days": d}))
    return ok(out), per


# ── S4: portfolio layer ─────────────────────────────────────────────────────

def _norm(d):
    """Min-max normalize to [0,1]. All equal → all 0.5, so no false differences are invented."""
    if not d:
        return {}
    lo, hi = min(d.values()), max(d.values())
    if hi == lo:
        return {k: 0.5 for k in d}
    return {k: (v - lo) / (hi - lo) for k, v in d.items()}


def _horizon_expired(h, today=None):
    """Whether the horizon has passed. Format YYYY-Qn or YYYY-MM-DD; unparseable → False,
    so nothing is falsely reported."""
    today = today or datetime.date.today()
    s = str(h or "")
    try:
        if "-Q" in s:
            y, q = s.split("-Q")
            end = {1: (3, 31), 2: (6, 30), 3: (9, 30), 4: (12, 31)}[int(q)]
            return today > datetime.date(int(y), end[0], end[1])
        return today > datetime.date.fromisoformat(s)
    except (ValueError, KeyError):
        return False


def s4_portfolio(snap, projects, areas, goals, per_project, th):
    """Attention share and misallocation. Misallocation is computed on areas, because
    the quota lives there.

    Share is the sum of weights aggregated by each project's single-valued `area`;
    misallocation is |actual share − budget|. Single-valued ownership removes the
    old even-split approximation entirely, so share is exact.

    That fixes ownership precision only; data-source precision is the `basis`:

    | basis | when | meaning |
    |---|---|---|
    | `cost+cards` | `cost.by_project` exists | α·cost + β·card activity |
    | `cards-only` | it does not, but the board works | card activity only — coarser,
                                                        but a real signal |

    `cards-only` does not degrade to unavailable, because card activity does
    reflect attention and is more useful than a blacked-out layer. But `basis` and
    `reason` must be carried out with it, or a reader takes it for a token share —
    an estimate read as a measurement, which is worse than nothing.

    `horizon_expired` hangs on goals, not areas (an area never ends and has no
    horizon), and does not depend on the snapshot: it reads the goals declaration
    and today's date. Even when this sensor degrades entirely, the expiry check
    still reports.
    """
    active = [a for a in areas if a.get("status") == "active"]
    rows = []
    for a in active:
        rows.append({"slug": a["slug"], "budget": a.get("budget"),
                     "actual_share": None, "mismatch": None, "level": None,
                     "basis": None,
                     "horizon": None, "horizon_expired": False})
    by_slug = {r["slug"]: r for r in rows}

    # expiry check: on goals (areas have no horizon), independent of share, always computable
    expired = [finding("S4-horizon-expired", "high",
                       f"horizon {g.get('horizon')} 已过 —— 续期 / 改目标 / 标 done,三选一",
                       target_kind="goal", slug=g["slug"])
               for g in goals
               if g.get("status") == "active" and _horizon_expired(g.get("horizon"))]

    cost = (snap or {}).get("cost") or {}
    by_project = cost.get("by_project")

    cards = {p["slug"]: float((per_project.get(p["slug"]) or {}).get("running") or 0)
             + float((per_project.get(p["slug"]) or {}).get("blocked") or 0)
             for p in projects}
    have_cards = any((per_project.get(p["slug"]) or {}).get("running") is not None
                     for p in projects)

    if by_project:
        basis = "cost+cards"
        tokens = {p["slug"]: float((by_project.get(p["slug"]) or {}).get("tokens") or 0)
                  for p in projects}
        nt, nc = _norm(tokens), _norm(cards)
        w = {s: th["weight_cost"] * nt.get(s, 0) + th["weight_cards"] * nc.get(s, 0)
             for s in tokens}
        basis_note = None
    elif have_cards:
        basis = "cards-only"
        tokens = {}
        w = _norm(cards)
        basis_note = ("无 per-project 成本源(usage/sweep 采的是 skill 激活计数与网关指标,"
                      "不是 token)—— 份额仅按**卡动**估算,精度低于设计值,别当 token 份额读")
    else:
        return degraded("既无 per-project 成本源、看板也不可用 —— 份额无从计算"), rows, expired

    for r in rows:
        r["basis"] = basis

    # Ownership is single-valued: a project's whole weight counts toward its area, never split.
    raw = {r["slug"]: 0.0 for r in rows}
    for p in projects:
        a = p.get("area")
        if a in by_slug:
            raw[a] += w.get(p["slug"], 0.0)

    total = sum(raw.values())
    out = list(expired)
    if total <= 0:
        return degraded(f"全部项目权重为 0(基准 {basis})—— 份额无从计算"), rows, expired

    for r in rows:
        r["actual_share"] = round(raw[r["slug"]] / total * 100, 1)
        if r["budget"] is not None:
            r["mismatch"] = round(abs(r["actual_share"] - r["budget"]), 1)
            r["level"] = ("high" if r["mismatch"] > th["mismatch_high"]
                          else "warn" if r["mismatch"] > th["mismatch_warn"] else "ok")
            if r["level"] in ("high", "warn"):
                direction = "under" if r["actual_share"] < r["budget"] else "over"
                verb = "欠投" if direction == "under" else "过投"
                out.append(finding(
                    f"S4-mismatch-{r['level']}", r["level"],
                    f"{verb}:budget {r['budget']} vs 实际 {r['actual_share']}"
                    f"(错配 {r['mismatch']}pt,基准 {basis})",
                    target_kind="area", slug=r["slug"],
                    evidence={"direction": direction, "budget": r["budget"],
                              "actual_share": r["actual_share"], "mismatch": r["mismatch"],
                              "basis": basis}))

    # Ownership quality: with too much unattributed weight the shares above are
    # themselves untrustworthy. Fix ownership before prescribing from dirty data.
    un = (cost.get("unattributed") or {}).get("tokens")
    if un and tokens:
        ratio = float(un) / max(1.0, float(un) + sum(tokens.values()))
        if ratio > th["attribution_warn_ratio"]:
            out.append(finding("S3-attribution-poor", "warn",
                               f"{ratio:.0%} 的成本归不到任何项目 —— 份额计算不可信,"
                               f"先修归属规则",
                               evidence={"unattributed_ratio": round(ratio, 3)}))
    # basis_note must be carried out: under cards-only it is the only thing telling
    # the reader this is an estimate, not a measurement.
    return ok(out, basis_note), rows, expired
