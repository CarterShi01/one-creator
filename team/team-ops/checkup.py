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
    r = subprocess.run([sys.executable, os.path.join(TEAM, "scripts", "gen-profiles.py")],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print("❌ gen-profiles 失败:\n" + (r.stderr or r.stdout)[-500:]); sys.exit(1)
    roster = yaml.safe_load(open(os.path.join(TEAM, "roster.yaml"), encoding="utf-8"))
    d = roster.get("defaults", {})
    empty, thin, missing = [], [], []
    for x in roster.get("roles", []):
        n = x["name"]
        hand = x.get("hand", d.get("hand")); spawn = x.get("spawn", d.get("spawn"))
        exec_leaf = hand != "none" and spawn == "leaf"   # 真正执行、需被路由认出的角色
        desc = (x.get("description") or "").strip()
        if not os.path.isfile(os.path.join(GEN, n, "profile.yaml")):
            missing.append(n)
        if exec_leaf and not desc:
            empty.append(n)
        elif exec_leaf and len(desc) < THIN:
            thin.append((n, len(desc), desc))
    return empty, thin, missing


def capability_health():
    """零-LLM:1.5 公民(skill/tool)能力健康——scope 一致性 + 孤儿 skill + 别铺平超阈值。"""
    sys.path.insert(0, os.path.join(TEAM, "scripts"))
    try:
        import capability_scope as cs
    except Exception as e:
        return {"ok": False, "err": f"import capability_scope 失败:{e}"}
    scope = cs.load_scope()
    roster = yaml.safe_load(open(os.path.join(TEAM, "roster.yaml"), encoding="utf-8")) or {}
    used_sk, used_tl = set(), set()
    for x in roster.get("roles", []):
        used_sk |= set(x.get("skills", []) or [])
        used_tl |= set(x.get("mcp", []) or [])
    all_sk, all_tl = set(cs.all_skills()), set(cs.all_tools())
    scoped_sk = set((scope.get("skills", {}) or {}).keys())
    # 孤儿 skill:既没角色用、也没在 scope 里特别声明 → 确认是 equip-only 还是该退
    orphan_sk = sorted((all_sk - used_sk) - scoped_sk)
    # scope 一致性(列的名字必须存在)= 复用 selftest 的不变量
    drift = ([f"scope.skills 列了不存在的: {n}" for n in scoped_sk if n not in all_sk]
             + [f"scope.tools 列了不存在的: {n}" for n in (scope.get("tools", {}) or {}) if n not in all_tl])
    # 别铺平:每个出现过的 project 的 in-scope tool 数 vs 软上限
    cap = (scope.get("defaults", {}) or {}).get("flat_expose_max", 12)
    projects = set()
    for kind in ("skills", "tools"):
        for raw in (scope.get(kind, {}) or {}).values():
            if isinstance(raw, dict):
                projects |= set(raw.get("projects", []) or [])
    sprawl = []
    for proj in list(sorted(projects)) + [None]:
        n = len(cs.resolve(proj, None, scope)["tools"])
        if n > cap:
            sprawl.append((proj or "<global>", n, cap))
    return {"ok": True, "orphan_sk": orphan_sk, "drift": drift, "sprawl": sprawl,
            "n_sk": len(all_sk), "n_tl": len(all_tl), "cap": cap}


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

    # ── 1.5 能力健康(skill/tool,1.5 公民;零 LLM)──
    ch = capability_health()
    print("\n【能力健康 · 1.5 公民】(零 LLM)")
    if not ch.get("ok"):
        print(f"  ⚠ 跳过:{ch.get('err')}")
    else:
        if ch["drift"]:
            for d in ch["drift"]:
                print(f"  ❌ scope 漂移:{d} → 改 capability-scope.yaml 或补能力定义")
        if ch["sprawl"]:
            for proj, n, cap in ch["sprawl"]:
                print(f"  ⚠ 别铺平:scope '{proj}' 暴露 {n} 个 tool > 软上限 {cap}(会拖累推理)→ 收窄 scope")
        if ch["orphan_sk"]:
            print(f"  ◐ 孤儿 skill(没角色用、也没 scope 声明,确认 equip-only 还是该退):{ch['orphan_sk']}")
        if not (ch["drift"] or ch["sprawl"] or ch["orphan_sk"]):
            print(f"  ✓ skill={ch['n_sk']}/tool={ch['n_tl']}:scope 一致、无孤儿、无铺平超阈值")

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
    print("  体检完成。判断(合并/sharpen/加角色)→ 走 team-ops/STEWARDSHIP.md")
    print("=" * 66)
    return 0


if __name__ == "__main__":
    sys.exit(main())
