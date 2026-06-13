#!/usr/bin/env python3
"""Offline selftest for brain-mcp team tools (slice 4) — reads the REAL team/roster.yaml
(default OC_TEAM_DIR = ../team) + the rule-based governance check."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import team_tools as TEAM  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def main():
    # --- roster ---
    allr = TEAM.roster_query()
    check("roster_query() = 23 角色", allr.get("count") == 23, str(allr.get("count")))
    cto = TEAM.roster_query(role="cto")
    check("roster_query(role=cto) 返完整记录",
          cto.get("division") == "leadership" and cto.get("spawn") == "orchestrator",
          str(cto.get("division")))
    eng = TEAM.roster_query(division="engineering")
    check("roster_query(division=engineering) 有角色", eng.get("count", 0) > 0,
          str(eng.get("count")))
    names = TEAM.roster_role_names()
    check("roster_role_names 含 cto/dev/qa,共 23",
          len(names) == 23 and {"cto", "dev", "qa"} <= set(names), str(len(names)))

    # --- governance (7 hard gates, rule-based) ---
    g1 = TEAM.governance_check("把这个 PR 合并并 push 到 main 主干")
    check("governance: merge/push → blocked",
          g1.get("blocked") and any("merge" in x["gate"] for x in g1["gates"]),
          str(g1["gates"]))
    g2 = TEAM.governance_check("rm -rf 删库跑路")
    check("governance: 删数据 → blocked",
          g2.get("blocked") and any("删数据" in x["gate"] for x in g2["gates"]))
    g3 = TEAM.governance_check("读一下 README 并总结一下")
    check("governance: 只读动作 → 不 blocked", not g3.get("blocked"), str(g3.get("gates")))
    g4 = TEAM.governance_check("docker compose 部署上线生产")
    check("governance: 改运行栈/上线 → blocked",
          g4.get("blocked") and any("运行栈" in x["gate"] for x in g4["gates"]))
    check("governance 空动作 → error", "error" in TEAM.governance_check(""))

    # --- ADR 0007: toolhands / team_manifest / executor 映射 ---
    th = TEAM._load_toolhands()
    thn = th.get("toolhands") or {}
    check("toolhands.yaml 读到 a-browser/lark", "a-browser" in thn and "lark" in thn,
          str(list(thn.keys())[:4]))
    mani = TEAM.team_manifest()
    check("team_manifest roles=23", mani["super_team"]["roles"] == 23,
          str(mani["super_team"]["roles"]))
    check("team_manifest 默认执行器=claude-code",
          mani["super_team"]["default_executor"] == "claude-code")
    check("team_manifest 有 toolhand a-browser",
          any(t["name"] == "a-browser" for t in mani["toolhands"]))
    check("team_manifest 有 executors(claude-code/codex)",
          {"claude-code", "codex"} <= {e["name"] for e in mani["executors"]},
          str([e["name"] for e in mani["executors"]]))
    check("team_manifest governance 7 硬门", len(mani["governance"]["hard_gates"]) == 7)

    # 执行器映射(roster.hand:未设→默认 claude-code;none→orchestrator)
    check("role_executor(dev)=claude-code(未设 hand→默认活跃引擎)",
          TEAM.role_executor("dev") == "claude-code", str(TEAM.role_executor("dev")))
    check("role_executor(cto)=None(hand:none orchestrator)",
          TEAM.role_executor("cto") is None, str(TEAM.role_executor("cto")))
    rfe = TEAM.roles_for_executor("claude-code")
    check("roles_for_executor(claude-code) 含 dev 不含 cto", "dev" in rfe and "cto" not in rfe,
          f"{len(rfe)} roles")
    check("roles_for_executor(codex)=空(暂无 codex-hand 角色)",
          TEAM.roles_for_executor("codex") == [])

    # consult(ADR 0017 决策信息只读面):推荐角色 + 硬门 + 缺口
    c = TEAM.consult("市场调研和竞品分析")
    check("consult 调研意图→market-researcher 居前",
          c.get("recommended_roles") and c["recommended_roles"][0]["name"] == "market-researcher",
          str([x["name"] for x in c.get("recommended_roles", [])][:3]))
    check("consult 撞硬门意图被标(删库=删数据)",
          TEAM.consult("把数据库删库跑路")["gate_risk"]["blocked"])
    check("consult ascii 乱码→无匹配 + gap 提示(能力缺口)",
          (lambda r: not r.get("recommended_roles") and bool(r.get("gap")))(
              TEAM.consult("zzzqqq xxyy wwjj kkpp")))
    check("consult 空问题→error", "error" in TEAM.consult(""))

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp team slice: roster + governance + manifest + hand→执行器映射 sound.")


if __name__ == "__main__":
    main()
