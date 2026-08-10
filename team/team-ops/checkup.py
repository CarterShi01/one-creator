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
    python3 team/team-ops/checkup.py                 # 默认只审计,零 LLM
    python3 team/team-ops/checkup.py --routing       # 快测:probe-team × 1 = 26 次 LLM
    python3 team/team-ops/checkup.py --full-routing  # 全测:probe-200(实为 208)×3 = 624 次 LLM
    python3 team/team-ops/checkup.py --repeat 5      # 兼容旧显式用法:probe-200 × 5
    python3 team/team-ops/checkup.py --usage         # 审计 + 资源治理 + 运行用量(零 LLM)
退出码:0 = 体检完成(有发现也算完成);1 = 跑不通(regen 失败 / proxy 不可达且要测)。
"""
import argparse, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = os.path.dirname(HERE)
sys.path.insert(0, TEAM)   # ADR 0055:走 materialize 公共门,不深捅内部(消除下方 ×4 重复 insert)
from materialize import api  # noqa: E402
from materialize.model import validate_roster as _V  # noqa: E402
ROUTING = os.path.join(HERE, "routing")
GEN_ROOT = os.environ.get("OC_TEAM_GEN_DIR") or os.path.join(TEAM, ".gen")
GEN = os.path.join(GEN_ROOT, "profiles")
RESULT = os.path.join(ROUTING, "score_native_result.json")
THIN = 28  # 执行型 leaf 角色 description 短于此 = 薄(启发式,Phase-0 补充信号)

import yaml


def parse_cli(argv=None):
    parser = argparse.ArgumentParser(
        description="Team 静态体检;路由 LLM 评测必须显式开启。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=("成本:--routing=26×1=26 次 completion;"
                "--full-routing=208×3=624 次 completion。"),
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--routing", action="store_true", help="26 题×1 轮路由快测(与全测同角色覆盖)")
    group.add_argument("--full-routing", action="store_true", help="208 题×3 轮完整稳定混淆评测")
    parser.add_argument("--repeat", type=int, help="显式路由轮数;单独使用时沿用 probe-200")
    parser.add_argument("--probe", help="自定义 probe CSV;提供即显式开启路由评测")
    parser.add_argument("--no-run", action="store_true", help="兼容旧命令:强制只审计")
    parser.add_argument("--usage", action="store_true", help="读取 board/资源用量,零 LLM")
    parser.add_argument("--prune", action="store_true", help="生成休眠候选,零 LLM")
    args = parser.parse_args(argv)
    if args.repeat is not None and args.repeat < 1:
        parser.error("--repeat 必须 >= 1")
    explicit = args.routing or args.full_routing or args.repeat is not None or args.probe is not None
    if args.no_run and explicit:
        parser.error("--no-run 不能与路由评测参数同时使用")
    run = explicit and not args.no_run
    if args.full_routing:
        probe, repeat = args.probe or "routing/probe-200.csv", args.repeat or 3
    elif args.routing:
        probe, repeat = args.probe or "routing/probe-team.csv", args.repeat or 1
    elif run:
        probe, repeat = args.probe or "routing/probe-200.csv", args.repeat or 1
    else:
        probe, repeat = "routing/probe-team.csv", 1
    return args, run, probe, repeat


def audit():
    """零-LLM Phase-0:regen 对齐 + 列空/薄描述的执行型角色。"""
    rc, out = api.render_profiles()   # ADR 0055:经门,不自拼 materialize 脚本路径
    if rc != 0:
        print("❌ gen-profiles 失败:\n" + out[-500:]); sys.exit(1)
    rres = api.resolver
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
    rres = api.resolver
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
        # ★ tier-0 共享货架**不算孤儿**(ADR 0051)——判据从 `validate_roster` 借,不在这里重写。
        #   2026-08-11:此前这里少了这一格,于是七个规规矩矩的 tier-0 资源
        #   (四个 oc-* 渐进式暴露 skill · records-protocol · finding-unknowns ·
        #   idea-factory-top3)被天天报成孤儿,而**权威校验器一直是绿的**。
        #   假告警比没有告警更糟:它训练人忽略这一行。
        if (kind in ("skill", "mcp", "cc-plugin") and nm not in used
                and not _V.is_shared_shelf(r)):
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
    """★STEWARDSHIP 动态信号:per-role 真实派工用量 = `api.usage.of('role')`(ADR 0059 联邦读面)。
    role 的使用 = 派卡 = 交易,看板权威(不进账本);of 内部 known_boards×list_cards.assignee。
    board 不可达 → (None, 原因)。(此前本函数自己 import kanban_tools 且迭代 list_cards dict 键 =
    静默 None,ADR 0059 实测修正并正名成 of('role')。)"""
    board = api.usage.of("role")   # {role: 派卡数} 或 None
    if board is None:
        return None, "board 不可达(裸 host/无 vendor)—— 用量需在 deploy 环境(有 Hermes board)跑"
    return {"total": board}, None


def prune_report():
    """休眠修剪信号(ADR 0059 §2):每角色 派卡数 × 绑定资源数 × 激活资源数 → 零活动 = 下线候选。
    ★只举手不开火:候选写进 .oc-suggestions.json(HITL,webui 浮现),绝不自动合/降。
    零数据诚实输出「机制就绪,全员零活动」。返回 (rows, dormant, note)。"""
    rres = api.resolver
    roster = rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    roles = [rres.role_view(x, roster) for x in roster.get("roles", [])]
    board = api.usage.of("role")                    # 派卡(看板);None=board 不可达
    res_counts = api.usage.usage_counts()           # skill/mcp 激活(账本)
    rows = []
    for rv in roles:
        name = rv["name"]
        bound = set()
        for _kind, names in rres.resolve_resources(
                rres.role_by_name(roster, name), roster).items():
            bound.update(names)
        activated = sum(1 for b in bound if res_counts.get(b, 0) > 0)
        rows.append({"role": name,
                     "dispatched": (None if board is None else board.get(name, 0)),
                     "bound": len(bound), "activated": activated})
    # 休眠规则(声明式):board 可读且零派卡 → 下线候选(建议降 tier:optional,人裁)
    dormant = ([r for r in rows if r["dispatched"] == 0] if board is not None else [])
    if board is None:
        note = "board 不可达 → 无派卡维度;机制就绪,待 deploy 环境有 board 再判休眠"
    elif not any((r["dispatched"] or 0) for r in rows):
        note = "全员零派卡(team 还没真用起来)—— 机制就绪,数据随团队跑起来自然来"
    else:
        note = f"{len(dormant)} 个零派卡角色 = 下线候选(下方,已写 .oc-suggestions 供 webui 裁决)"
    return rows, dormant, note


def write_prune_suggestions(dormant):
    """把休眠候选写进 .oc-suggestions.json(HITL 通道,gen-portal _suggestions 浮现)。
    ★合并不吞并:保留他源(team-builder LLM)建议,只替换本源 source=prune-report 的旧条目。
    经 oc_paths.oc_ledger 解析路径(绝不自拼,防写错层的历史 bug)。"""
    led = api.paths.oc_ledger(api.paths.resolve_hermes_home(TEAM), ".oc-suggestions.json", ensure_dir=True)
    existing = []
    if os.path.isfile(led):
        try:
            existing = [e for e in json.load(open(led, encoding="utf-8")) if isinstance(e, dict)]
        except Exception:  # noqa: BLE001
            existing = []
    kept = [e for e in existing if e.get("source") != "prune-report"]   # 清本源旧条,留他源
    fresh = [{"id": f"prune-{r['role']}", "source": "prune-report", "kind": "role-dormant",
              "role": r["role"], "title": f"角色 {r['role']} 零派卡 —— 下线候选(降 tier:optional 或删)",
              "signal": f"派卡 0 · 绑定资源 {r['bound']} · 激活 {r['activated']}"} for r in dormant]
    try:
        json.dump(kept + fresh, open(led, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        return led, len(fresh)
    except OSError:
        return None, 0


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
    args, run, probe, repeat = parse_cli()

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
        print(f"     → STEWARDSHIP:① 给某角色 bind/binding 用上,或 ② 从 capability catalog 下线")
    if rf["no_desc"]:
        print(f"  ❌ 资源缺 does 描述(equip 无法标注、推荐失准):{rf['no_desc']}")
    if rf["dup_desc"]:
        print(f"  ◐ 描述完全相同(潜在重复/可合并):{rf['dup_desc']}")
    if rf["sprawl"]:
        print(f"  ◐ project-scope 膨胀(单项目独占资源 > 软上限):{rf['sprawl']}")
    if not any(rf.values()):
        print("  ✓ 资源注册表健康(无孤儿/缺描述/重复/膨胀)")

    # ── 1c. 运行用量(STEWARDSHIP 动态信号;--usage 才跑,零 LLM)──
    if args.usage:
        u, err = usage()
        print("\n【运行用量】(零 LLM,读 board)")
        if err:
            print(f"  ⏭  {err}")
        else:
            rres = api.resolver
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
        oc_usage = api.usage
        rc = oc_usage.usage_counts()
        print(f"\n  资源用量(实测 popcon · {os.path.basename(oc_usage.LEDGER_NAME)}):")
        if not rc:
            print("    ⏭  台账空(写方 brain-mcp dispatch / CC hook 未上线,或本环境无用量)→ 推荐器回落 tier 先验")
        else:
            for n, c in sorted(rc.items(), key=lambda kv: -kv[1]):
                print(f"      {n:24} {c:5}  {'█' * min(c, 30)}")
            print("    → 低用量+高 tier(声明非基础)= 下线候选;高用量 = promote/加固优先(撮合在 resource_pk)")

    # ── 1d. 休眠修剪(ADR 0059;--prune 才跑,零 LLM,只举手写 suggestions)──
    if args.prune:
        rows, dormant, note = prune_report()
        print("\n【休眠修剪】(ADR 0059,零 LLM · 只举手不开火)")
        print(f"  {note}")
        ranked = sorted(rows, key=lambda r: (r["dispatched"] is None, -(r["dispatched"] or 0)))
        for r in ranked:
            d = "—" if r["dispatched"] is None else r["dispatched"]
            print(f"      {r['role']:20} 派卡 {str(d):>4} · 绑定 {r['bound']:2} · 激活 {r['activated']:2}")
        if dormant:
            led, n = write_prune_suggestions(dormant)
            print(f"  ✍ 写 {n} 条下线候选 → {os.path.basename(led) if led else '(写失败)'}"
                  f"(webui Health 浮现;合/降永远人裁)")

    # ── 2. 路由健康 + 稳定混淆 ──
    if not run:
        print("\n【路由健康】未请求(默认零 LLM;快测用 --routing,全测用 --full-routing)。")
        print("\n体检完成(仅审计)。"); return 0
    print(f"\n【路由健康】跑 {os.path.basename(probe)} × {repeat} 轮(经 cli-proxy-api,过噪声)…")
    try:
        import csv
        labeled = {row["expected_role"] for row in csv.DictReader(open(
            probe if os.path.isabs(probe) else os.path.join(HERE, probe), encoding="utf-8"))}
        roster = api.roster()
        all_roles = {row.get("name") for row in roster.get("roles", []) if row.get("name")}
        uncovered = sorted(all_roles - labeled)
        print(f"  probe 覆盖 {len(labeled)}/{len(all_roles)} 个 roster 角色;未覆盖:{uncovered}")
    except Exception:  # noqa: BLE001
        print("  ⚠ probe 覆盖率不可判")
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
