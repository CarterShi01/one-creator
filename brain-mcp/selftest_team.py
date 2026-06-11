#!/usr/bin/env python3
"""Offline selftest for brain-mcp team tools (slice 4) — reads the REAL team/roster.yaml
(default OC_TEAM_DIR = ../team). Governance(7 硬门)已退役为 SOUL+CC-permission(ADR 0016),不在此测。"""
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

    # --- ADR 0007: tools / team_manifest / executor 映射 ---
    th = TEAM._load_tools()
    thn = th.get("tools") or {}
    check("tools.yaml 读到 a-browser/lark", "a-browser" in thn and "lark" in thn,
          str(list(thn.keys())[:4]))
    mani = TEAM.team_manifest()
    check("team_manifest roles=23", mani["super_team"]["roles"] == 23,
          str(mani["super_team"]["roles"]))
    check("team_manifest 默认执行器=claude-code",
          mani["super_team"]["default_executor"] == "claude-code")
    check("team_manifest 有 tool a-browser",
          any(t["name"] == "a-browser" for t in mani["tools"]))
    check("team_manifest 有 executors(claude-code/codex)",
          {"claude-code", "codex"} <= {e["name"] for e in mani["executors"]},
          str([e["name"] for e in mani["executors"]]))
    check("team_manifest 无 governance 字段(已退役)", "governance" not in mani)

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

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp team slice: roster + manifest + hand→执行器映射 sound.")


if __name__ == "__main__":
    main()
