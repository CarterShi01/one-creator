#!/usr/bin/env python3
"""checkup.py — team-ops 的机械脊柱:一键团队体检(STEWARDSHIP.md 的 Phase-0 + 传感器)。

把"上次还债时手动跑的那套"固化成随时能跑的接口。它**只做机械、确定性的部分**(审计 + 测量);
判断(该不该合并/怎么改)留给你 / STEWARDSHIP.md。

跑什么:
  1. 审计(零 LLM,秒级):regen profiles → 列空/薄描述的执行型角色(Phase 0)。
  2. 路由健康(LLM,经 cli-proxy-api):score_native --repeat N → 均值±std(噪声带)
     + **稳定混淆对**(出现于【全部】N 轮 = 真信号,非噪声 = 合并/sharpen 候选)。
  3. 出一份"该治理什么"的报告,每条带 STEWARDSHIP.md 的动作指针。

用法:
  python3 team/team-ops/checkup.py                 # 默认 probe-200 × 3 轮
  python3 team/team-ops/checkup.py --repeat 5
  python3 team/team-ops/checkup.py --probe routing/probe-20.csv --repeat 3
  python3 team/team-ops/checkup.py --no-run        # 只审计(不打 LLM,proxy 不可达也能跑)
  python3 team/team-ops/checkup.py --no-run --usage # 审计 + 资源治理 + 运行用量(读 board,零 LLM)
退出码:0 = 体检完成(有发现也算完成);1 = 跑不通(regen 失败 / proxy 不可达且要测)。
"""
import json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = os.path.dirname(HERE)
ROUTING = os.path.join(HERE, "routing")
GEN = os.path.join(TEAM, ".gen", "profiles")
RESULT = os.path.join(ROUTING, "score_native_result.json")
THIN = 28  # 执行型 leaf 角色 description 短于此 = 薄(启发式,Phase-0 补充信号)

import yaml


def _arg(name, default=None):
    a = sys.argv
    return a[a.index(name) + 1] if name in a else default


def audit():
    """零-LLM Phase-0:regen 对齐 + 列空/薄描述的执行型角色。"""
    r = subprocess.run([sys.executable, os.path.join(TEAM, "materialize", "render", "hermes", "gen-profiles.py")],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print("❌ gen-profiles 失败:\n" + (r.stderr or r.stdout)[-500:]); sys.exit(1)
    sys.path.insert(0, os.path.join(TEAM, "materialize", "resolve"))
    import roster_resolver as rres
    roster = rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    empty, thin, missing = [], [], []
    for x in roster.get("roles", []):
        v = rres.role_view(x, roster)
        n = v["name"]
        exec_leaf = v["hand"] != "hermes"   # ADR 0034:spawn 删,hand!=none 即外部执行 leaf(需被路由认出)
        desc = v["description"]
        if not os.path.isfile(os.path.join(GEN, n, "profile.yaml")):
            missing.append(n)
        if exec_leaf and not desc:
            empty.append(n)
        elif exec_leaf and len(desc) < THIN:
            thin.append((n, len(desc), desc))
    return empty, thin, missing


def resource_health():
    """★资源注册表治理(零 LLM;ADR 0036 底座对称:治理对象从 profile 扩到 resource)★。
    孤儿(注册但无 profile 绑的 citizen=skill/mcp/cc-plugin;toolset/cli 已非资源 kind,ADR 0047/0048)/
    缺描述 / 重复描述(潜在 merge)/ project-scope 膨胀。orphan 口径对齐 validate_roster 4d(E5)。"""
    sys.path.insert(0, os.path.join(TEAM, "materialize", "resolve"))
    import roster_resolver as rres
    from collections import defaultdict
    roster = rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    resources = rres.load_resources().get("resources", [])
    defaults = roster.get("defaults", {}) or {}
    used = set()
    for x in roster.get("roles", []):
        for _kind, names in rres.resolve_resources(x, roster).items():
            used.update(names)
    for b in roster.get("bindings", []) or []:          # 声明即绑(=E5 口径):give 引用即归属,哪怕 selector 匹配 0 角色
        used.update(n for _k, n in rres._as_refs(b["give"]))
    for x in roster.get("roles", []):
        for it in (x.get("bind") or []):
            used.update(n for _k, n in rres._as_refs(it))
    f = {"orphan": [], "no_desc": [], "dup_desc": [], "sprawl": []}
    by_desc = defaultdict(list)
    for r in resources:
        nm, kind = r["name"], r.get("kind")
        # 孤儿 = citizen(skill/mcp/cc-plugin)无任何 binding give(=E5 口径;toolset/cli 已非资源 kind)
        if kind in ("skill", "mcp", "cc-plugin") and nm not in used:
            f["orphan"].append(f"{kind}:{nm}")
        if not (r.get("description") or "").strip():
            f["no_desc"].append(nm)
        d = (r.get("description") or "").strip()
        if d:
            by_desc[d].append(nm)
    f["dup_desc"] = [v for v in by_desc.values() if len(v) > 1]
    # project-scope 膨胀:单项目独占(labels.project==<slug>)资源数 > 软上限(全局 project:* 不计)
    CAP = 20
    proj_count = defaultdict(int)
    for r in resources:
        p = (r.get("labels") or {}).get("project")
        if p and p != "*":
            proj_count[p] += 1
    f["sprawl"] = [(p, n) for p, n in sorted(proj_count.items()) if n > CAP]
    return f, len(resources), len(used)


def usage(days=None):
    """★STEWARDSHIP 动态信号(ADR 0025 · ecosystem-glue-plan ⑨):per-role 真实派工用量。
    零新依赖:复用 brain-mcp/kanban_tools 的安全读 API(known_boards/list_cards,内部走 kb.list_tasks)
    聚合 board 上每 assignee 的派工数 × 状态 → 谁在被用、谁 0 派工(动态下线候选,补静态'孤儿'缺的运行维度)。
    board 不可达(裸 host/无 vendor)→ 返回 (None, 原因),不影响 checkup 其余部分。
    注:v1 用 task 级 status;task_runs.outcome 的成功率维度留 deploy 环境(有 live board)再加。"""
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(TEAM), "brain-mcp"))
        import kanban_tools as kt   # 注:kanban_tools 在 import 时 eager kb()=hermes_native.kb();裸 host 抛 ImportError
    except Exception as e:
        return None, f"board 不可达(裸 host/无 vendor:{type(e).__name__})—— 用量需在 deploy 环境(有 Hermes board)跑"
    from collections import defaultdict
    counts = defaultdict(lambda: defaultdict(int))   # assignee -> status -> n
    total = defaultdict(int)
    try:
        for b in kt.known_boards():
            for c in kt.list_cards(board=b, limit=1000):
                a = (c.get("assignee") or "(未指派)")
                counts[a][c.get("status") or "?"] += 1
                total[a] += 1
    except Exception as e:
        return None, f"board 查询失败:{type(e).__name__}: {e}"
    return {"counts": counts, "total": dict(total)}, None


def measure(probe, repeat):
    """跑 score_native --repeat → 解析稳定混淆。需 proxy。"""
    scorer = os.path.join(ROUTING, "score_native.py")
    pp = probe if os.path.isabs(probe) else os.path.join(HERE, probe)
    if not os.path.isfile(pp):
        pp = os.path.join(ROUTING, os.path.basename(probe))
    r = subprocess.run([sys.executable, scorer, pp, "--repeat", str(repeat)], cwd=ROUTING,
                       capture_output=True, text=True)
    if r.returncode != 0:
        print("❌ score_native 没跑通(多半 proxy:8317 不可达 / .gen 没生成):\n" + (r.stderr or "")[-400:])
        sys.exit(1)
    res = json.load(open(RESULT, encoding="utf-8"))
    return res


def main():
    repeat = int(_arg("--repeat", "3"))
    probe = _arg("--probe", "routing/probe-200.csv")
    run = "--no-run" not in sys.argv

    print("=" * 66)
    print("  team-ops 体检(checkup) —— Phase-0 审计 + 路由传感器")
    print("=" * 66)

    # ── 1. 审计 ──
    empty, thin, missing = audit()
    print("\n【审计 Phase-0】(零 LLM)")
    if missing:
        print(f"  ⚠ roster 有角色未生成 profile:{missing} → 查 gen-profiles")
    if empty:
        print(f"  ❌ 执行型角色 description 为空(原生会标 ⚠undescribed,必路由失败):{empty}")
        print(f"     → STEWARDSHIP「改角色」:补写 description(skill-writing-guide 原则)")
    if thin:
        print(f"  ◐ 执行型角色 description 偏薄(<{THIN} 字,易被混淆):")
        for n, l, dsc in thin:
            print(f"      {n:18}({l}字) {dsc}")
        print(f"     → 候选 sharpen;但先看下面【稳定混淆】决定是 sharpen 还是合并")
    if not (missing or empty or thin):
        print("  ✓ 所有执行型角色都有像样的 description")

    # ── 1b. 资源注册表治理(ADR 0036 底座对称:resource 与 role 同族治理)──
    rf, n_res, n_used = resource_health()
    print(f"\n【资源治理】(零 LLM)注册 {n_res} 资源 · 角色实际用到 {n_used}")
    if rf["orphan"]:
        print(f"  ◐ 孤儿(注册但无角色 resolve 到的 skill/plugin):{rf['orphan']}")
        print(f"     → STEWARDSHIP:① 给某角色 bind/binding 用上,或 ② 从 resources.yaml 下线")
    if rf["no_desc"]:
        print(f"  ❌ 资源缺 does 描述(equip 无法标注、推荐失准):{rf['no_desc']}")
    if rf["dup_desc"]:
        print(f"  ◐ 描述完全相同(潜在重复/可合并):{rf['dup_desc']}")
    if rf["sprawl"]:
        print(f"  ◐ project-scope 膨胀(单项目独占资源 > 软上限):{rf['sprawl']}")
    if not any(rf.values()):
        print("  ✓ 资源注册表健康(无孤儿/缺描述/重复/膨胀)")

    # ── 1c. 运行用量(STEWARDSHIP 动态信号;--usage 才跑,零 LLM)──
    if "--usage" in sys.argv:
        u, err = usage()
        print("\n【运行用量】(零 LLM,读 board)")
        if err:
            print(f"  ⏭  {err}")
        else:
            sys.path.insert(0, os.path.join(TEAM, "materialize", "resolve"))
            import roster_resolver as rres
            roster = rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
            names = [rres.role_view(x, roster)["name"] for x in roster.get("roles", [])]
            tot = u["total"]
            ranked = sorted(((n, tot.get(n, 0)) for n in names), key=lambda kv: -kv[1])
            print(f"  派工量(按 assignee,跨全部 board):")
            for n, c in ranked:
                bar = "█" * min(c, 30)
                print(f"      {n:18} {c:4}  {bar}")
            zero = [n for n, c in ranked if c == 0]
            if zero:
                print(f"  ◐ 0 派工角色(动态下线候选,结合静态'孤儿'判断):{zero}")
                print(f"     → STEWARDSHIP「下线=disable或删」:软 disable=roster 改 tier:optional / 解 binding;")
                print(f"       硬删=删 roster 条目(+roles/<role>.md)→ git diff 留痕 → install-team 自动 prune")
            extra = [a for a in tot if a not in names and a != "(未指派)"]
            if extra:
                print(f"  ⚠ board 上有 roster 外的 assignee(漂移?):{extra}")

        # 资源级用量(ADR 0051/E11:popcon 台账;裸 host 即可读,不需 board —— 补 role 级的缺)
        sys.path.insert(0, os.path.join(TEAM, "materialize", "resolve"))
        import oc_usage
        rc = oc_usage.usage_counts()
        print(f"\n  资源用量(实测 popcon · {os.path.basename(oc_usage.LEDGER_NAME)}):")
        if not rc:
            print("    ⏭  台账空(写方 brain-mcp dispatch / CC hook 未上线,或本环境无用量)→ 推荐器回落 tier 先验")
        else:
            for n, c in sorted(rc.items(), key=lambda kv: -kv[1]):
                print(f"      {n:24} {c:5}  {'█' * min(c, 30)}")
            print("    → 低用量+高 tier(声明非基础)= 下线候选;高用量 = promote/加固优先(撮合在 resource_pk)")

    # ── 2. 路由健康 + 稳定混淆 ──
    if not run:
        print("\n【路由健康】跳过(--no-run);只做了审计。")
        print("\n体检完成(仅审计)。"); return 0
    print(f"\n【路由健康】跑 {os.path.basename(probe)} × {repeat} 轮(经 cli-proxy-api,过噪声)…")
    res = measure(probe, repeat)
    mean, std = res["acc_mean"], res["acc_std"]
    print(f"  准确率 {mean:.1%} ± {std:.1%}(N={res['n']}, repeat={repeat}) · 噪声带 ±{std:.1%}")

    # 稳定混淆 = 出现于【全部】N 轮(runs==of);只出现 1 轮 = 噪声,丢弃
    stable = [c for c in res["confusions"] if c["runs"] == c["of"] and c["of"] > 1]
    noisy = [c for c in res["confusions"] if c["runs"] < c["of"]]
    print(f"\n【稳定混淆对】(全 {repeat} 轮都误判 = 真团队设计债,非噪声):")
    if not stable:
        print("  ✓ 无稳定混淆(repeat=1 时无法分辨噪声,建议 --repeat≥3)" if repeat == 1
              else "  ✓ 无稳定混淆——团队边界清晰")
    else:
        # 聚类:谁是"磁铁"(被很多角色误投向它)
        from collections import Counter
        magnet = Counter(c["pred"] for c in stable)
        for c in sorted(stable, key=lambda c: -c["runs"]):
            print(f"  {c['gold']:18} → {c['pred']:18} (全 {c['runs']}/{c['of']} 轮)")
        mags = [f"{k}(被 {v} 个角色误投)" for k, v in magnet.most_common() if v >= 2]
        if mags:
            print(f"\n  🧲 磁铁角色(吸收多个角色的活,优先处理):{', '.join(mags)}")
        print(f"\n  → STEWARDSHIP「定期体检」反馈路由表:稳定互混 = **先想合并/重切(4 轴重判)**,")
        print(f"     措辞 sharpen 是次选(实测在 ±{std:.1%} 噪声内)。")
    if noisy:
        print(f"\n  (另有 {len(noisy)} 个混淆对只出现于部分轮 = 噪声,已忽略)")

    print("\n" + "=" * 66)
    print("  体检完成。判断(合并/sharpen/加角色)→ 走 team-ops/methodology/STEWARDSHIP.md")
    print("=" * 66)
    return 0


if __name__ == "__main__":
    sys.exit(main())
