#!/usr/bin/env python3
"""Offline selftest for brain-mcp team tools (slice 4) — reads the REAL team/roster.yaml
(default OC_TEAM_DIR = ../team). Governance 旧清单已退役;本测试只覆盖 roster/manifest 行为。"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # restructure: tests/ → brain-mcp 根(import _paths 解析)
import _paths  # noqa: F401,E402  (restructure: 子目录入 sys.path)
import team_tools as TEAM  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def main():
    # --- roster ---
    # 期望计数从 roster.yaml 实地派生(防硬编码漂移:角色增删时测试自动跟随,不再每次手改数字;
    # 仍能抓 roster_query / team_manifest / role_names 三处彼此或与文件的不一致 = 真·一致性不变量)。
    import yaml
    _team_dir = os.environ.get("OC_TEAM_DIR", os.path.join(HERE, "..", "..", "team"))
    with open(os.path.join(_team_dir, "core", "roster.yaml"), encoding="utf-8") as _rf:
        N = len(yaml.safe_load(_rf).get("roles", []))
    allr = TEAM.roster_query()
    check(f"roster_query() 计数 == roster.yaml 角色数({N})", allr.get("count") == N, str(allr.get("count")))
    cto = TEAM.roster_query(role="cto")
    check("roster_query(role=cto) 返完整记录(ADR 0034:spawn 删,编排者=有 kanban-orchestrator 能力)",
          cto.get("division") == "leadership" and cto.get("is_orchestrator") is True,
          str({"division": cto.get("division"), "is_orchestrator": cto.get("is_orchestrator")}))
    eng = TEAM.roster_query(division="engineering")
    check("roster_query(division=engineering) 有角色", eng.get("count", 0) > 0,
          str(eng.get("count")))

    # project_roster:全局角色(project 缺省 "*")必须含进项目作用域,别误剪(2026-06-22 回归:
    # 早期只判 project 为空=全局,但 v2 缺省 "*",导致 team_surface(<proj>) 返回空 → /work plan / 咨询 路由面空)
    full_r = TEAM.project_roster(None)
    oc_r = TEAM.project_roster("one-creator")
    # 健壮判定:全局角色(project ∈ {*,空})必须全在 project_roster(<proj>) 里(别误剪);
    # 他项目专属角色(如 mongolist@monge-ai)本就不该进 → 不用硬编码容差(那随项目专属角色增减而脆)。
    _proj = lambda r: (r.get("project") or "*").strip()
    global_names = {r["name"] for r in full_r if _proj(r) in ("", "*")}
    oc_names = {r["name"] for r in oc_r}
    check("project_roster(<proj>) 含全部全局角色(project='*' 算全局,非误剪)",
          global_names <= oc_names and len(oc_r) > 10,
          f"全局 {len(global_names)} ⊆ one-creator {len(oc_r)}(full={len(full_r)});缺={sorted(global_names - oc_names)[:5]}")
    check("project_roster 含 cto(全局编排器进路由面)", any(r["name"] == "cto" for r in oc_r))

    # scoped_roster:组织树子树收窄路由 roster(team_surface scope;扁平存储+scoped 路由 = 100+ 可扩展)
    eng_sub = TEAM.scoped_roster(None, "division ~ engineering")
    gtm_sub = TEAM.scoped_roster(None, "division ~ gtm-marketing")
    check("scoped_roster(division ~ engineering) 收窄 < 全量", 0 < len(eng_sub) < len(full_r),
          f"{len(eng_sub)}/{len(full_r)}")
    check("scoped_roster 子树跨部门隔离(eng ∩ gtm = ∅)",
          set(r["name"] for r in eng_sub).isdisjoint(r["name"] for r in gtm_sub))
    check("scoped_roster 子树只含该部门(engineering*)",
          all((r.get("division") or "").startswith("engineering") for r in eng_sub))
    try:
        TEAM.scoped_roster(None, "division ~~~ bad"); _bad = False
    except ValueError:
        _bad = True
    check("scoped_roster 非法 selector 明确报错(不静默返全量)", _bad)

    names = TEAM.roster_role_names()
    check(f"roster_role_names 含 cto/dev/qa,共 {N}",
          len(names) == N and {"cto", "dev", "qa"} <= set(names), str(len(names)))

    # --- 不变式:roster.yaml 的 defaults(hand: claude-code)必须被解析进每个角色 ---
    # (回归 BUG-1:执行角色靠继承默认,roster_query 曾返回 hand=null)
    hands = {r["name"]: r.get("hand") for r in allr["roles"]}
    nnull = sum(1 for v in hands.values() if v is None)
    check("defaults 已解析:执行角色 hand=claude-code(非 null)",
          hands.get("dev") == "claude-code" and hands.get("qa") == "claude-code" and nnull == 0,
          f"dev={hands.get('dev')} null数={nnull}")
    check("脑侧 hand=none 角色(显式覆盖默认):cto/team-consult/team-discuss",
          hands.get("cto") == "hermes" and hands.get("team-consult") == "hermes"
          and hands.get("team-discuss") == "hermes",
          f"cto={hands.get('cto')} team-consult={hands.get('team-consult')} team-discuss={hands.get('team-discuss')}")

    # --- ADR 0007: tools / team_manifest / executor 映射 ---
    th = TEAM._load_tools()
    thn = th.get("tools") or {}
    check("tools_view(派生自 capability catalog,ADR 0036)读到 a-browser/lark", "a-browser" in thn and "lark" in thn,
          str(list(thn.keys())[:4]))
    mani = TEAM.team_manifest()
    check(f"team_manifest roles=={N}(== roster.yaml)", mani["super_team"]["roles"] == N,
          str(mani["super_team"]["roles"]))
    check("team_manifest 默认执行器=claude-code",
          mani["super_team"]["default_executor"] == "claude-code")
    check("team_manifest 有 tool a-browser",
          any(t["name"] == "a-browser" for t in mani["tools"]))
    check("team_manifest 有 executors(claude-code/codex)",
          {"claude-code", "codex"} <= {e["name"] for e in mani["executors"]},
          str([e["name"] for e in mani["executors"]]))
    check("team_manifest 无 governance 字段(已退役)", "governance" not in mani)

    # 三只 Hand 共用统一 Runner pull/lease 面；Resident lifecycle 只负责产活。
    check("role_hand(dev)=claude-code",
          TEAM.role_hand("dev") == "claude-code", str(TEAM.role_hand("dev")))
    check("role_hand(cto)=hermes",
          TEAM.role_hand("cto") == "hermes", str(TEAM.role_hand("cto")))
    check("dev placement 保持 CC 原生、Hermes 显式 fallback",
          TEAM.role_placements("dev") == [
              {"hand": "claude-code", "kind": "native", "priority": 0},
              {"hand": "hermes", "kind": "fallback", "priority": 1},
          ], str(TEAM.role_placements("dev")))
    check("未声明 fallback 的 CTO 只有 Hermes 原生层",
          TEAM.role_placements("cto") == [
              {"hand": "hermes", "kind": "native", "priority": 0}],
          str(TEAM.role_placements("cto")))
    check("external_executor(cto)=hermes(统一 Runner 候选面)",
          TEAM.external_executor("cto") == "hermes", str(TEAM.external_executor("cto")))
    check("Domain system operator 不进 Team roster，但运行时落 Hermes",
          "team-builder" not in names
          and TEAM.role_hand("team-builder") == "hermes"
          and TEAM.role_placements("team-builder") == [
              {"hand": "hermes", "kind": "native", "priority": 0}],
          str(TEAM.role_placements("team-builder")))
    rfe = TEAM.roles_for_hand("claude-code")
    check("roles_for_hand(claude-code) 含 dev 不含 cto", "dev" in rfe and "cto" not in rfe,
          f"{len(rfe)} roles")
    # 2026-07-03 codex 席位(dev-codex/code-reviewer-codex)进 roster;旧断言"=空"随现实更新
    # (陈旧根因:roster 变更不触发 brain-mcp CI path,静默腐化;G5 碰 brain-mcp 时发现修正)
    rfx = TEAM.roles_for_hand("codex")
    check("roles_for_hand(codex) 含 dev-codex 不含 cto", "dev-codex" in rfx and "cto" not in rfx,
          f"{len(rfx)} roles")
    check("roles_for_hand(hermes) 含 business cto + system team-builder",
          {"cto", "team-builder"} <= set(TEAM.roles_for_hand("hermes")))

    # consult(ADR 0020 决策信息只读面):推荐角色 + 缺口(2026-06-15:gate_risk 已移除)
    c = TEAM.consult("市场调研和竞品分析")
    # market-researcher 已并入 researcher(2026-06-18 角色重构 29→27);调研意图现路由到 researcher。
    check("consult 调研意图→researcher 居前",
          c.get("recommended_roles") and c["recommended_roles"][0]["name"] == "researcher",
          str([x["name"] for x in c.get("recommended_roles", [])][:3]))
    wrapped = TEAM.consult("这个任务该派给谁:把乘法 bug 修好并补后端实现")
    check("consult 路由包装与实际意图分离",
          wrapped.get("recommended_roles") and wrapped["recommended_roles"][0]["name"] == "dev",
          str([x["name"] for x in wrapped.get("recommended_roles", [])][:3]))
    check("consult 不再返回 gate_risk(已移除)", "gate_risk" not in c)
    check("consult ascii 乱码→无匹配 + gap 提示(能力缺口)",
          (lambda r: not r.get("recommended_roles") and bool(r.get("gap")))(
              TEAM.consult("zzzqqq xxyy wwjj kkpp")))
    check("consult 空问题→error", "error" in TEAM.consult(""))

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp team slice: roster + manifest + hand→执行器映射 sound.")


if __name__ == "__main__":
    main()
