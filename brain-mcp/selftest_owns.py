#!/usr/bin/env python3
"""Offline selftest for ADR 0012 — roster owns/does_not boundary. No network/model."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# resolve team/ dir (worktree: ../team ; merged: <repo>/team)
for c in (os.path.join(HERE, "..", "team"), os.path.join(HERE, "..", "..", "one-creator", "team")):
    if os.path.exists(os.path.join(c, "roster.yaml")):
        os.environ["OC_TEAM_DIR"] = c
        break
import team_tools as T  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def main():
    full = {r["name"]: r for r in T._load_roster()}
    # core build-flow roles carry owns + does_not
    for role in ("cto", "architect", "dev", "frontend", "qa", "security",
                 "code-reviewer", "devops", "mongolist", "pm"):
        r = full.get(role, {})
        check(f"{role} 有 owns+does_not", bool(r.get("owns")) and bool(r.get("does_not")),
              f"owns={r.get('owns')}")
    # the key conflict resolution: 写测试 = qa owns, dev does_not
    check("写测试 唯一 owner=qa", "测试" in full["qa"]["owns"])
    check("dev does_not 写测试(消除 dev↔qa 重叠)", "写测试" in full["dev"]["does_not"])
    # orchestrator roles own routing, not execution
    check("cto does_not 执行(orchestrator 不执行)", "执行" in full["cto"]["does_not"])
    check("pm does_not 实现", "实现" in full["pm"]["does_not"])
    # merge is nobody's (创始人门)
    check("merge 在多个角色 does_not(merge=创始人)",
          all("merge" in full[x]["does_not"] for x in ("dev", "qa", "architect")))
    # roster_query brief surfaces owns/does_not (so OC can carve disjoint cards)
    brief = next(r for r in T.roster_query(division="engineering")["roles"] if r["name"] == "dev")
    check("roster_query brief 带 owns/does_not", "owns" in brief and "does_not" in brief)

    ok, n = sum(results), len(results)
    print(f"\n== {ok}/{n} checks passed ==")
    sys.exit(0 if ok == n else 1)


if __name__ == "__main__":
    main()
