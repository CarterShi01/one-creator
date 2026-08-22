#!/usr/bin/env python3
"""The Team governance entrypoint: a one-command team checkup.

It does the mechanical, deterministic part only — auditing and measuring. The
judgement (whether to merge, how to change) stays with a person and STEWARDSHIP.md.

What it runs:
  1. audit (no LLM, seconds): regenerate profiles, then list execution roles with an
     empty or thin description
  2. routing health (LLM): repeated scoring → mean ± std (the noise band) plus the
     *stable* confusion pairs — those appearing in every round are real signal rather
     than noise, and are merge or sharpen candidates
  3. a report of what needs governing, each item pointing at its action

Usage:
    python3 team/governance/checkup.py                 # audit only, no LLM
    python3 team/governance/checkup.py --routing       # quick routing probe
    python3 team/governance/checkup.py --full-routing  # full routing probe
    python3 team/governance/checkup.py --repeat 5      # explicit repeat count
    python3 team/governance/checkup.py --usage         # audit + resource governance + usage

Exit codes: 0 = the checkup completed (findings still count as completion);
1 = it could not run.
"""
import argparse, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = os.path.dirname(HERE)
REPO = os.path.dirname(TEAM)
sys.path.insert(0, TEAM)
sys.path.insert(0, os.path.join(TEAM, "team-ops"))
import api  # noqa: E402
import usage as team_usage  # noqa: E402
import validate as _V  # noqa: E402
if REPO not in sys.path:
    sys.path.append(REPO)
from storage import paths as storage_paths  # noqa: E402
ROUTING = os.path.join(HERE, "routing")
PROFILE_RELEASE = os.path.join(REPO, "agent-profile", ".gen", "release", "catalog.json")
RESULT = os.path.join(ROUTING, "score_native_result.json")
THIN = 28  # an execution leaf role's description shorter than this counts as thin (a heuristic)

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
    """Phase 0, no LLM: compile Agent Profile, then list execution roles with an empty
    or thin description."""
    result = subprocess.run(
        [sys.executable, os.path.join(REPO, "agent-profile", "ops", "compile.py")],
        capture_output=True, text=True)
    if result.returncode != 0:
        out = (result.stdout or "") + (result.stderr or "")
        print("❌ Agent Profile compile 失败:\n" + out[-500:]); sys.exit(1)
    rres = api.resolver
    roster = rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    release = json.load(open(PROFILE_RELEASE, encoding="utf-8"))
    published = {p["ref"].rsplit("/", 1)[-1] for p in release.get("profiles", [])
                 if p.get("kind") == "business"}
    empty, thin, missing = [], [], []
    for x in roster.get("roles", []):
        v = rres.role_view(x, roster)
        n = v["name"]
        exec_leaf = v["hand"] != "hermes"   # an external execution leaf must be recognizable to routing
        desc = v["description"]
        if n not in published:
            missing.append(n)
        if exec_leaf and not desc:
            empty.append(n)
        elif exec_leaf and len(desc) < THIN:
            thin.append((n, len(desc), desc))
    return empty, thin, missing


def resource_health():
    """Resource-registry governance, no LLM: orphans (a registered resource no binding
    gives out), missing descriptions, duplicate descriptions (a merge candidate), and
    project-scope bloat. The orphan criterion matches validate_roster's."""
    rres = api.resolver
    from collections import defaultdict
    roster = rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    resources = rres.load_resources().get("resources", [])
    defaults = roster.get("defaults", {}) or {}
    used = set()
    for x in roster.get("roles", []):
        for _kind, names in rres.resolve_resources(x, roster).items():
            used.update(names)
    for b in roster.get("bindings", []) or []:          # declaring is binding, even when the selector matches zero roles
        used.update(n for _k, n in rres._as_refs(b["give"]))
    for x in roster.get("roles", []):
        for it in (x.get("bind") or []):
            used.update(n for _k, n in rres._as_refs(it))
    f = {"orphan": [], "no_desc": [], "dup_desc": [], "sprawl": []}
    by_desc = defaultdict(list)
    for r in resources:
        nm, kind = r["name"], r.get("kind")
        # An orphan is a resource no binding gives out. A tier-0 shared shelf is not
        #   an orphan — the criterion is borrowed from `validate_roster` rather than
        #   rewritten here. Without that case, perfectly ordinary shelf resources are
        #   reported as orphans every day while the authoritative validator stays
        #   green, and a false alert is worse than none: it trains people to ignore
        #   this line.
        if (kind in ("skill", "mcp", "cc-plugin") and nm not in used
                and not _V.is_shared_shelf(r)):
            f["orphan"].append(f"{kind}:{nm}")
        if not (r.get("description") or "").strip():
            f["no_desc"].append(nm)
        d = (r.get("description") or "").strip()
        if d:
            by_desc[d].append(nm)
    f["dup_desc"] = [v for v in by_desc.values() if len(v) > 1]
    # project-scope bloat: a single project's exclusive resources exceed the soft cap
    CAP = 20
    proj_count = defaultdict(int)
    for r in resources:
        p = (r.get("labels") or {}).get("project")
        if p and p != "*":
            proj_count[p] += 1
    f["sprawl"] = [(p, n) for p, n in sorted(proj_count.items()) if n > CAP]
    return f, len(resources), len(used)


def usage(days=None):
    """The dynamic stewardship signal: real per-role assignment usage through the
    federated read surface. A role's usage is card assignment, which is a
    transaction, so `of` counts by assignee over the backing store. Board unreachable
    → (None, reason)."""
    board = team_usage.of("role")   # {role: card count}, or None
    if board is None:
        return None, "board 不可达——检查 Brain MCP 与 Storage `work.unit` 激活状态"
    return {"total": board}, None


def prune_report():
    """The dormancy pruning signal: per role, card count × bound resources × activated
    resources; zero activity makes it a retirement candidate.

    It raises a hand and never fires: candidates go into the suggestions ledger for a
    human to decide, and nothing is merged or demoted automatically. With no data it
    says so honestly rather than implying everyone is dormant. Returns
    (rows, dormant, note)."""
    rres = api.resolver
    roster = rres.load_roster(os.path.join(TEAM, "core", "roster.yaml"))
    roles = [rres.role_view(x, roster) for x in roster.get("roles", [])]
    board = team_usage.of("role")                    # card counts from the board; None if unreachable
    res_counts = team_usage.usage_counts()           # skill/mcp activations from the ledger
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
    # dormancy rule: board readable and zero cards assigned makes it a candidate, for a person to decide
    dormant = ([r for r in rows if r["dispatched"] == 0] if board is not None else [])
    if board is None:
        note = "board 不可达 → 无派卡维度;机制就绪,待 deploy 环境有 board 再判休眠"
    elif not any((r["dispatched"] or 0) for r in rows):
        note = "全员零派卡(team 还没真用起来)—— 机制就绪,数据随团队跑起来自然来"
    else:
        note = f"{len(dormant)} 个零派卡角色 = 下线候选(下方,已写 .oc-suggestions 供 webui 裁决)"
    return rows, dormant, note


def write_prune_suggestions(dormant):
    """Write the dormancy candidates into the suggestions ledger, the human-in-the-loop
    channel. Merge without annexing: other sources' suggestions are preserved and only
    this source's previous entries are replaced. The path is resolved through
    oc_paths, never assembled by hand."""
    led = storage_paths.oc_ledger(".oc-suggestions.json", ensure_dir=True)
    existing = []
    if os.path.isfile(led):
        try:
            existing = [e for e in json.load(open(led, encoding="utf-8")) if isinstance(e, dict)]
        except Exception:  # noqa: BLE001
            existing = []
    kept = [e for e in existing if e.get("source") != "prune-report"]   # drop this source's old entries, keep others'
    fresh = [{"id": f"prune-{r['role']}", "source": "prune-report", "kind": "role-dormant",
              "role": r["role"], "title": f"角色 {r['role']} 零派卡 —— 下线候选(降 tier:optional 或删)",
              "signal": f"派卡 0 · 绑定资源 {r['bound']} · 激活 {r['activated']}"} for r in dormant]
    try:
        json.dump(kept + fresh, open(led, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        return led, len(fresh)
    except OSError:
        return None, 0


def measure(probe, repeat):
    """Run the scorer repeatedly and parse out the stable confusions. Requires the proxy."""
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

    # ── 1. Audit ──
    empty, thin, missing = audit()
    print("\n【审计 Phase-0】(零 LLM)")
    if missing:
        print(f"  ⚠ roster 有角色未进入 Business Profile release:{missing} → 查 agent-profile compile")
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

    # ── 1b. Resource-registry governance: resources are governed like roles ──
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

    # ── 1c. Runtime usage, the dynamic stewardship signal; only under --usage ──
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
                print(f"       硬删=删 roster 条目(+roles/<role>.md)→ 编译 release → Distribution ledger 自动 prune")
            extra = [a for a in tot if a not in names and a != "(未指派)"]
            if extra:
                print(f"  ⚠ board 上有 roster 外的 assignee(漂移?):{extra}")

        # resource-level usage from the ledger: readable on a bare host with no board
        oc_usage = team_usage
        rc = oc_usage.usage_counts()
        print(f"\n  资源用量(实测 popcon · {os.path.basename(oc_usage.LEDGER_NAME)}):")
        if not rc:
            print("    ⏭  台账空(写方 brain-mcp dispatch / CC hook 未上线,或本环境无用量)→ 推荐器回落 tier 先验")
        else:
            for n, c in sorted(rc.items(), key=lambda kv: -kv[1]):
                print(f"      {n:24} {c:5}  {'█' * min(c, 30)}")
            print("    → 低用量+高 tier(声明非基础)= 下线候选;高用量 = promote/加固优先(撮合在 resource_pk)")

    # ── 1d. Dormancy pruning; only under --prune, and it only writes suggestions ──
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

    # ── 2. Routing health and stable confusions ──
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

    # a stable confusion appears in every round; one appearing once is noise and is discarded
    stable = [c for c in res["confusions"] if c["runs"] == c["of"] and c["of"] > 1]
    noisy = [c for c in res["confusions"] if c["runs"] < c["of"]]
    print(f"\n【稳定混淆对】(全 {repeat} 轮都误判 = 真团队设计债,非噪声):")
    if not stable:
        print("  ✓ 无稳定混淆(repeat=1 时无法分辨噪声,建议 --repeat≥3)" if repeat == 1
              else "  ✓ 无稳定混淆——团队边界清晰")
    else:
        # cluster: which role is the magnet many others are misrouted to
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
    print("  体检完成。判断(合并/sharpen/加角色)→ 走 team/governance/methodology/STEWARDSHIP.md")
    print("=" * 66)
    return 0


if __name__ == "__main__":
    sys.exit(main())
