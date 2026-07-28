#!/usr/bin/env python3
"""checkup.py — project 组合层体检的机械脊柱(ADR 0074 · brief B2)。

**发现靠机械(本文件,零 LLM、秒级、免费、确定性),解释靠 LLM(project-learner,brief B3)。**

它只回答"哪些数不对",不回答"该怎么办"。后者需要跨维度综合、判断哪条是真结构债、
哪些同根因该合成一条 —— 那是 profile 的活,机械脚本抓不到。

对照 team:`team/team-ops/checkup.py` 必须自建采集器(路由混淆矩阵没有现成数据源);
project 的信号已在 `brain-mcp/projection/snapshot.py` 的各源里,所以本文件是**纯派生器**,零新采集。

用法:
  checkup.py                                  # 全组合(cron 哨兵用)
  checkup.py --goal venture --since 2026-07-01  # 单目标 + 时间窗
  checkup.py --project one-creator             # 单项目
  checkup.py --no-snapshot                     # 只跑 S1+S2(快照不可达也能跑)
  checkup.py --json                            # 机器可读(learner / bot 用)
  checkup.py --selftest                        # 离线自检,不碰真数据

★ 切片参数(--goal/--project/--since)不是锦上添花:ADR 0075 的座舱 bot 把创始人的
  自然语言**编译成的就是这三个参数**。没有它们,按需咨询无从落地。

退出码:
  0 = 体检完成(**有发现也算完成** —— checkup 是传感器不是闸,红灯归 CI 的 validate)
  1 = 跑不通(声明层读不到 / 参数非法 / fixture 缺失)
  2 = 快照不可达且未加 --no-snapshot(环境问题,区别于 1)
"""
import argparse
import datetime
import json
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
REPO = os.path.dirname(PROJECT)
GEN = os.path.join(PROJECT, ".gen", "projects.v1.json")

sys.path.insert(0, HERE)
import sensors as S  # noqa: E402

SCHEMA_VERSION = 1
LEVELS = ("high", "warn", "info")


def load_thresholds():
    p = os.path.join(HERE, "thresholds.yaml")
    return yaml.safe_load(open(p, encoding="utf-8")) or {}


def load_declarations():
    """只读 `.gen`,不读 `core/` —— 与 projects_registry 同一条纪律(归一逻辑只写一次)。

    返回 (projects, areas, goals, err)。ADR 0076 后是**两张声明表**:
    领域(持配额,错配度算在它上)与目标(持 horizon,到期检查算在它上)。
    """
    if not os.path.isfile(GEN):
        return None, None, None, f"{os.path.relpath(GEN, REPO)} 不存在 —— 请先跑 gen-projects-view.py(B1)"
    d = json.load(open(GEN, encoding="utf-8"))
    return d.get("projects") or [], d.get("areas"), d.get("goals"), None


def parse_args(argv=None):
    ap = argparse.ArgumentParser(add_help=True, description="project 组合层体检(零 LLM)")
    ap.add_argument("--area", help="只看归属该领域的项目")
    ap.add_argument("--goal", help="只看服务该目标的项目")
    ap.add_argument("--project", help="只看该项目")
    ap.add_argument("--since", help="观察窗起点 YYYY-MM-DD(默认:今天往前 window_days)")
    ap.add_argument("--no-snapshot", action="store_true", help="跳过 S3/S4")
    ap.add_argument("--json", action="store_true", help="机器可读输出")
    ap.add_argument("--selftest", action="store_true", help="离线自检")
    return ap.parse_args(argv)


def validate_scope(args, projects, areas, goals):
    """早失败。**slug 只用于过滤内存里的列表,不参与任何文件路径构造** ——
    这条是给 ADR 0075 打的地基:那条路上 slug 来自公网。"""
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

    if args.no_snapshot:
        s3 = S.degraded("--no-snapshot")
        s4 = S.degraded("--no-snapshot")
        per, rows, expired = {}, [], []
        # 到期检查不依赖快照 —— 即使 --no-snapshot 也照常算
        _, rows, expired = S.s4_portfolio(None, mine, areas, goals, {}, th)
    else:
        snap, why = S.load_snapshot()
        if snap is None:
            return None, 2, why
        s3, per = S.s3_runtime(snap, mine, th)
        s4, rows, expired = S.s4_portfolio(snap, mine, areas, goals, per, th)

    # 作用域过滤:只留下落在切片内的发现(无 target 的全局发现一律保留)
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

    # S4 降级时,到期发现无处可去 —— 挂到 s1(它不依赖快照,ADR 0074 §S4)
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


# ── 人读输出 ─────────────────────────────────────────────────────────────────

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
            # ★ 基准必须显式打出来 —— 不标的话读的人会把卡动估算当成 token 份额读。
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
    """把 fixture 里的 `{{DAYS_AGO:n}}` 注水成 n 天前的 ISO 时间戳。

    为什么不写死日期:45 天的 idle fixture 过两个月自己就变成 idle-long,
    测试会在没人改代码的情况下变红 —— **会腐烂的测试比没有测试更糟**,
    因为它训练人忽略红灯。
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
    """用 fixture 跑一遍全部传感器,不碰真数据(CI 与裸 host 都能跑)。

    S3/S4 的 code 断言是**全等**而非包含 —— 漏报和误报都要被抓到。
    """
    fx = os.path.join(HERE, "fixtures")
    exp_path = os.path.join(fx, "expected.json")
    if not os.path.isfile(exp_path):
        print(f"✗ fixture 缺失:{exp_path}", file=sys.stderr)
        return 1
    expected = json.load(open(exp_path, encoding="utf-8"))
    projects = json.load(open(os.path.join(fx, "projects.v1.json"), encoding="utf-8"))
    snap = _hydrate(json.load(open(os.path.join(fx, "snapshot.json"), encoding="utf-8")))
    th = load_thresholds()

    ok, fail = 0, []

    def chk(name, cond, got=None):
        nonlocal ok
        if cond:
            ok += 1
        else:
            fail.append(f"{name}" + (f" | got: {got!r}" if got is not None else ""))

    ps, ars, gs = projects["projects"], projects["areas"], projects["goals"]

    s3, per = S.s3_runtime(snap, ps, th)
    s4, rows, expired = S.s4_portfolio(snap, ps, ars, gs, per, th)
    chk("S3 可用", s3["available"], s3.get("reason"))
    chk("S4 可用", s4["available"], s4.get("reason"))
    codes = sorted({f["code"] for f in (s3["findings"] + s4["findings"])})
    chk(f"S3/S4 code 全等(期望 {expected['codes']})", codes == expected["codes"], codes)

    # ★ 最重要的一组:降级路径必须给 null,不是 0
    s3d, _perd = S.s3_runtime({"work_pipeline": {"board": None}}, ps, th)
    s4d, rowsd, expd = S.s4_portfolio({}, ps, ars, gs, {}, th)
    chk("看板未切时 S3 降级", s3d["available"] is False and bool(s3d["reason"]), s3d)
    chk("cost 未聚合时 S4 降级", s4d["available"] is False and bool(s4d["reason"]), s4d)
    chk("S4 降级时 actual_share 是 null 不是 0",
        all(r["actual_share"] is None for r in rowsd), rowsd)
    chk("S4 降级时 mismatch 是 null 不是 0",
        all(r["mismatch"] is None for r in rowsd), rowsd)
    chk("降级的传感器不许带 findings", s3d["findings"] == [] and s4d["findings"] == [])
    chk("horizon 到期不依赖快照(S4 降级时照常输出)",
        [f["code"] for f in expd] == ["S4-horizon-expired"], [f["code"] for f in expd])

    # "配得刚好(0)"与"算不出来(null)"必须能区分 —— 这是本文件全部降级逻辑的意义所在
    chk("可用时 mismatch 全是数字(与 null 可区分)",
        all(r["mismatch"] is not None for r in rows),
        [(r["slug"], r["mismatch"]) for r in rows])
    chk("零快照与正常快照给出不同结论(降级不是静默全绿)",
        [r["actual_share"] for r in rows] != [r["actual_share"] for r in rowsd])

    # ★ basis 必须被标出来 —— 否则卡动估算会被当成 token 份额读(把估算当测量)
    chk("有成本源时 basis == cost+cards",
        all(r["basis"] == "cost+cards" for r in rows), [r["basis"] for r in rows])
    snap_nocost = {k: v for k, v in snap.items() if k != "cost"}
    s4c, rowsc, _ = S.s4_portfolio(snap_nocost, ps, ars, gs, per, th)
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
