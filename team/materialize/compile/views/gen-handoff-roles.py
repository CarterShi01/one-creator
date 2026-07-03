#!/usr/bin/env python3
"""生成 kanban.handoff_roles —— roster 里"由外部人驱动手执行"的角色(labels.hand != none),供
hermes-home/config.yaml 用。这些角色的卡由 dispatcher 分流到 bridge(ADR bridge /
infra/build/patches/0001),而不是 LLM worker。roster 的 hand 标签改了就重跑:

    python team/materialize/compile/views/gen-handoff-roles.py [<roster.yaml>]

判定:labels.hand != none = 有 agentic 外部手(CC/Codex);③ headless 焊死后,这些只能人驱动 = bridge。
hand == none(cto 等编排者)不执行,不在列。(ADR 0034 v2:hand 移进 labels,经 roster_resolver 解析)
"""
import os
import sys

TEAM = os.path.dirname(os.path.abspath(__file__))      # 向上找 team/(深度无关)
while os.path.basename(TEAM) != "team" and TEAM != os.path.dirname(TEAM):
    TEAM = os.path.dirname(TEAM)
for _s in ("model", "compile", "state"):
    sys.path.insert(0, os.path.join(TEAM, "materialize", _s))
import roster_resolver as rres


def handoff_roles(roster_path=None):
    roster = rres.load_roster(roster_path or os.path.join(TEAM, "core", "roster.yaml"))
    defaults = roster.get("defaults", {}) or {}
    return [r["name"] for r in roster.get("roles", [])
            if rres.effective_labels(r, defaults).get("hand") != "hermes"]


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    handoff = handoff_roles(args[0] if args else None)
    sys.stdout.write(
        "# paste under `kanban:` in hermes-home/config.yaml (regenerate when roster hand labels change)\n"
        "handoff_roles: [" + ", ".join(handoff) + "]\n")
