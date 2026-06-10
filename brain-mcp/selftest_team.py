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

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    if ok != n:
        sys.exit(1)
    print("✅ brain-mcp team slice: roster + governance sound (real roster).")


if __name__ == "__main__":
    main()
