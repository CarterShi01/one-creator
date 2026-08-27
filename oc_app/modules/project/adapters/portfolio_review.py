#!/usr/bin/env python3
"""Repository-backed Project portfolio review adapter.

Finding is mechanical (this file: no LLM, seconds, free, deterministic);
explaining is the learner's job. This answers which numbers are wrong, never what
to do about it — the latter needs cross-dimensional synthesis, judging which
finding is real structural debt and which share a root cause, and a mechanical
script cannot reach that.

A pure derivation with no new collection: project signals come from on-demand
OC App application queries.

Usage:
  checkup.py                                    # whole portfolio (cron sentinel)
  checkup.py --goal venture --since <ISO-date>   # one goal plus a time window
  checkup.py --project one-creator              # one project
  checkup.py --no-runtime-facts                    # S1+S2 only; skips runtime queries
  checkup.py --json                             # machine-readable
  checkup.py --selftest                         # offline, never touches real data

The slice parameters are not garnish: the cockpit bot compiles the founder's
natural language into exactly these three, and on-demand consultation has nowhere
to land without them.

Exit codes:
  0 = the checkup completed — findings still count as completion. This is a sensor,
      not a gate; red lights belong to CI's validate
  1 = could not run (declaration layer unreadable, bad argument, missing fixture)
  2 = runtime facts unavailable without --no-runtime-facts (an environment problem, distinct
      from 1)
"""
import argparse
import datetime
import json
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
GEN = os.path.join(REPO, ".gen", "oc-app-project-declarations.v1.json")

from . import portfolio_sensors as S

SCHEMA_VERSION = 1
LEVELS = ("high", "warn", "info")


def load_thresholds():
    p = os.path.join(os.path.dirname(HERE), "domain", "portfolio_thresholds.yaml")
    return yaml.safe_load(open(p, encoding="utf-8")) or {}


def load_declarations():
    """Reads `.gen` only, never `core/`, so the normalization logic is written once.

    Returns (projects, areas, goals, err). Two declaration tables: areas hold the
    quota, so misallocation is computed on them, and goals hold the horizon, so
    expiry is computed on them.
    """
    if not os.path.isfile(GEN):
        return None, None, None, f"{os.path.relpath(GEN, REPO)} 不存在 —— 请先跑 tools/project/generate_declaration_view.py(B1)"
    d = json.load(open(GEN, encoding="utf-8"))
    return d.get("projects") or [], d.get("areas"), d.get("goals"), None


def parse_args(argv=None):
    ap = argparse.ArgumentParser(add_help=True, description="project 组合层体检(零 LLM)")
    ap.add_argument("--area", help="只看归属该领域的项目")
    ap.add_argument("--goal", help="只看服务该目标的项目")
    ap.add_argument("--project", help="只看该项目")
    ap.add_argument("--since", help="观察窗起点 YYYY-MM-DD(默认:今天往前 window_days)")
    ap.add_argument("--no-runtime-facts", action="store_true", help="跳过 S3/S4")
    ap.add_argument("--json", action="store_true", help="机器可读输出")
    ap.add_argument("--selftest", action="store_true", help="离线自检")
    return ap.parse_args(argv)


def validate_scope(args, projects, areas, goals):
    """Fail early. A slug is only used to filter an in-memory list and never enters a
    file path: on the cockpit-bot route the slug comes from the public side."""
    if getattr(args, "area", None) is not None:
        closed = sorted(a["slug"] for a in (areas or []))
        if args.area not in closed:
            return f"未知领域 '{args.area}',闭集: {closed}"
    if args.goal is not None:
        closed = sorted(g["slug"] for g in (goals or []))
        if args.goal not in closed:
            return f"未知目标 '{args.goal}',闭集: {closed}"
    if args.project is not None:
        closed = sorted(p["slug"] for p in projects)
        if args.project not in closed:
            return f"未知项目 '{args.project}',闭集: {closed}"
    if args.since is not None:
        try:
            d = datetime.date.fromisoformat(args.since)
        except ValueError:
            return "--since 格式应为 YYYY-MM-DD 且不得晚于今天"
        if d > datetime.date.today():
            return "--since 格式应为 YYYY-MM-DD 且不得晚于今天"
    return None


def slice_projects(projects, args):
    out = projects
    if args.project:
        out = [p for p in out if p["slug"] == args.project]
    if getattr(args, "area", None):
        out = [p for p in out if p.get("area") == args.area]
    if args.goal:
        out = [p for p in out if args.goal in (p.get("goals") or [])]
    return out


def run(args):
    th = load_thresholds()
    projects, areas, goals, err = load_declarations()
    if err:
        return None, 1, err
    if areas is None:
        areas = []
    if goals is None:
        goals = []

    bad = validate_scope(args, projects, areas, goals)
    if bad:
        return None, 1, bad

    mine = slice_projects(projects, args)
    scoped = {p["slug"] for p in mine}

    until = datetime.date.today()
    since = (datetime.date.fromisoformat(args.since) if args.since
             else until - datetime.timedelta(days=int(th.get("window_days", 28))))

    s1 = S.s1_declaration()
    s2 = S.s2_drift()

    if args.no_runtime_facts:
        s3 = S.degraded("--no-runtime-facts")
        s4 = S.degraded("--no-runtime-facts")
        per, rows, expired = {}, [], []
        # the expiry check does not need runtime facts; it runs in reduced mode too
        _, rows, expired = S.s4_portfolio(None, mine, areas, goals, {}, th)
    else:
        facts, why = S.load_runtime_facts()
        if facts is None:
            return None, 2, why
        s3, per = S.s3_runtime(facts, mine, th)
        s4, rows, expired = S.s4_portfolio(facts, mine, areas, goals, per, th)

    # scope filter: keep findings inside the slice; global findings with no target always stay
    def in_scope(f):
        t = f.get("target")
        if not t:
            return True
        if t["kind"] == "project":
            return t["slug"] in scoped
        if t["kind"] == "goal" and args.goal:
            return t["slug"] == args.goal
        return True

    sensors = {"s1_declaration": s1, "s2_drift": s2, "s3_runtime": s3, "s4_portfolio": s4}
    for v in sensors.values():
        v["findings"] = [f for f in v["findings"] if in_scope(f)]

    # when S4 degrades the expiry findings have nowhere to go, so they attach to s1,
    # which does not depend on runtime facts
    if not s4["available"] and expired:
        s1["findings"] = list(s1["findings"]) + [f for f in expired if in_scope(f)]

    goal_rows = [r for r in rows if (not args.goal or r["slug"] == args.goal)]
    proj_rows = [{"slug": p["slug"], "goals": p.get("goals") or [],
                  "idle_days": (per.get(p["slug"]) or {}).get("idle_days"),
                  "findings": [f["code"] for v in sensors.values() for f in v["findings"]
                               if (f.get("target") or {}).get("slug") == p["slug"]]}
                 for p in mine]

    allf = [f for v in sensors.values() for f in v["findings"]]
    out = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.datetime.now().astimezone().replace(microsecond=0).isoformat(),
        "window": {"since": since.isoformat(), "until": until.isoformat(),
                   "days": (until - since).days},
        "scope": {"goal": args.goal, "project": args.project},
        "sensors": sensors,
        "goals": goal_rows,
        "projects": proj_rows,
        "summary": {"total": len(allf),
                    **{lv: sum(1 for f in allf if f["level"] == lv) for lv in LEVELS}},
    }
    return out, 0, None


# ── Human-readable output ───────────────────────────────────────────────────

_ICON = {"high": "❌ high", "warn": "⚠️ warn", "info": "ℹ️ info"}
_TITLE = {"s1_declaration": "S1 声明健康", "s2_drift": "S2 三层漂移",
          "s3_runtime": "S3 运行态", "s4_portfolio": "S4 组合层"}


def render(out):
    w, sc = out["window"], out["scope"]
    scope = ("全部" if not (sc["goal"] or sc["project"])
             else " · ".join(f"{k}={v}" for k, v in sc.items() if v))
    lines = [f"project 体检 · 窗口 {w['since']} → {w['until']}({w['days']} 天)· 作用域 {scope}", ""]
    for key, sen in out["sensors"].items():
        head = f"【{_TITLE[key]}】"
        if not sen["available"]:
            lines.append(f"{head} ⏭️ 不可用 —— {sen['reason']}")
        elif not sen["findings"]:
            lines.append(f"{head} 全绿" + (f"({sen['reason']})" if sen.get("reason") else ""))
        else:
            lines.append(f"{head} {len(sen['findings'])} 条")
            for f in sen["findings"]:
                t = (f.get("target") or {}).get("slug", "(全局)")
                lines.append(f"  {_ICON[f['level']]}  {t:<18} {f['detail']}")
        lines.append("")
    if out["goals"]:
        basis = next((g.get("basis") for g in out["goals"] if g.get("basis")), None)
        head = "【目标配额】"
        if basis == "cards-only":
            # The basis must be printed: unlabelled, a card-activity estimate reads
            # as a token share.
            head += "  ⚠ 基准 cards-only(无 per-project 成本源,仅按卡动估算,精度低)"
        elif basis:
            head += f"  基准 {basis}"
        lines.append(head)
        for g in out["goals"]:
            a = "—" if g["actual_share"] is None else f"{g['actual_share']}"
            m = "—" if g["mismatch"] is None else f"{g['mismatch']}pt"
            exp = "  ⚠ horizon 已过" if g["horizon_expired"] else ""
            lines.append(f"  {g['slug']:<12} budget {g['budget']:<4} 实际 {a:<6} 错配 {m}{exp}")
        lines.append("")
    s = out["summary"]
    lines.append(f"合计:high {s['high']} · warn {s['warn']} · info {s['info']}")
    return "\n".join(lines)


# ── selftest ─────────────────────────────────────────────────────────────────

def _hydrate(obj, today=None):
    """Expand `{{DAYS_AGO:n}}` in a fixture into an ISO timestamp n days ago.

    Not a hardcoded date: a 45-day idle fixture becomes idle-long a couple of
    months later and the test turns red with nobody having changed any code. A test
    that rots is worse than no test, because it trains people to ignore red.
    """
    now = today or datetime.datetime.now().astimezone().replace(microsecond=0)
    if isinstance(obj, dict):
        return {k: _hydrate(v, now) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_hydrate(v, now) for v in obj]
    if isinstance(obj, str) and obj.startswith("{{DAYS_AGO:") and obj.endswith("}}"):
        n = int(obj[len("{{DAYS_AGO:"):-2])
        return (now - datetime.timedelta(days=n)).isoformat()
    return obj


def selftest():
    """Run every sensor against fixtures, touching no real data.

    The S3/S4 code assertions are equality, not containment, so both missed and
    spurious findings are caught.
    """
    fx = os.path.join(REPO, "oc_app", "tests", "fixtures", "project_portfolio")
    exp_path = os.path.join(fx, "expected.json")
    if not os.path.isfile(exp_path):
        print(f"✗ fixture 缺失:{exp_path}", file=sys.stderr)
        return 1
    expected = json.load(open(exp_path, encoding="utf-8"))
    projects = json.load(open(os.path.join(fx, "projects.v1.json"), encoding="utf-8"))
    facts = _hydrate(json.load(open(os.path.join(fx, "runtime-facts.json"), encoding="utf-8")))
    th = load_thresholds()

    ok, fail = 0, []

    def chk(name, cond, got=None):
        nonlocal ok
        if cond:
            ok += 1
        else:
            fail.append(f"{name}" + (f" | got: {got!r}" if got is not None else ""))

    ps, ars, gs = projects["projects"], projects["areas"], projects["goals"]

    s3, per = S.s3_runtime(facts, ps, th)
    s4, rows, expired = S.s4_portfolio(facts, ps, ars, gs, per, th)
    chk("S3 可用", s3["available"], s3.get("reason"))
    chk("S4 可用", s4["available"], s4.get("reason"))
    codes = sorted({f["code"] for f in (s3["findings"] + s4["findings"])})
    chk(f"S3/S4 code 全等(期望 {expected['codes']})", codes == expected["codes"], codes)

    # The most important group: a degraded path must yield null, not 0
    s3d, _perd = S.s3_runtime({"work_pipeline": {"board": None}}, ps, th)
    s4d, rowsd, expd = S.s4_portfolio({}, ps, ars, gs, {}, th)
    chk("看板未切时 S3 降级", s3d["available"] is False and bool(s3d["reason"]), s3d)
    chk("cost 未聚合时 S4 降级", s4d["available"] is False and bool(s4d["reason"]), s4d)
    chk("S4 降级时 actual_share 是 null 不是 0",
        all(r["actual_share"] is None for r in rowsd), rowsd)
    chk("S4 降级时 mismatch 是 null 不是 0",
        all(r["mismatch"] is None for r in rowsd), rowsd)
    chk("降级的传感器不许带 findings", s3d["findings"] == [] and s4d["findings"] == [])
    chk("horizon 到期不依赖运行态事实（S4 降级时照常输出）",
        [f["code"] for f in expd] == ["S4-horizon-expired"], [f["code"] for f in expd])

    # "exactly balanced (0)" and "not computable (null)" must stay distinguishable —
    # the point of every degradation path in this file
    chk("可用时 mismatch 全是数字(与 null 可区分)",
        all(r["mismatch"] is not None for r in rows),
        [(r["slug"], r["mismatch"]) for r in rows])
    chk("空事实与正常事实给出不同结论（降级不是静默全绿）",
        [r["actual_share"] for r in rows] != [r["actual_share"] for r in rowsd])

    # basis must be labelled, or a card-activity estimate reads as a token share
    chk("有成本源时 basis == cost+cards",
        all(r["basis"] == "cost+cards" for r in rows), [r["basis"] for r in rows])
    facts_without_cost = {k: v for k, v in facts.items() if k != "cost"}
    s4c, rowsc, _ = S.s4_portfolio(facts_without_cost, ps, ars, gs, per, th)
    chk("无成本源时不降级、而是退到 cards-only",
        s4c["available"] and all(r["basis"] == "cards-only" for r in rowsc),
        (s4c.get("reason"), [r["basis"] for r in rowsc]))
    chk("cards-only 必须带 reason 说明精度低",
        s4c.get("reason") and "卡动" in s4c["reason"], s4c.get("reason"))

    print(f"✅ selftest: {ok}/{ok + len(fail)} 过" if not fail
          else f"❌ selftest: {ok}/{ok + len(fail)} 过,{len(fail)} 条失败")
    for f in fail:
        print(f"  ✗ {f}", file=sys.stderr)
    return 1 if fail else 0


def main(argv=None):
    args = parse_args(argv)
    if args.selftest:
        return selftest()
    out, rc, err = run(args)
    if rc:
        print(f"✗ {err}", file=sys.stderr)
        return rc
    print(json.dumps(out, ensure_ascii=False, indent=2) if args.json else render(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
