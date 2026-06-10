#!/usr/bin/env python3
"""生成 kanban.handoff_roles —— roster 里"由外部人驱动手执行"的角色(hand != none),供
hermes-home/config.yaml 用。这些角色的卡由 dispatcher 分流到 bridge(ADR bridge /
hermes-patches/0001),而不是 LLM worker。roster.hand 改了就重跑:

    python team/scripts/gen-handoff-roles.py

判定:hand != none = 有 agentic 外部手(CC/Codex);③ headless 焊死后,这些只能人驱动 = bridge。
hand == none(cto/chief-of-staff 编排者)不执行,不在列。
"""
import os
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
roster = yaml.safe_load(open(os.path.join(HERE, "..", "roster.yaml"), encoding="utf-8"))
default_hand = (roster.get("defaults") or {}).get("hand", "claude-code")
handoff = [r["name"] for r in roster.get("roles", [])
           if (r.get("hand", default_hand) or "") != "none"]
sys.stdout.write(
    "# paste under `kanban:` in hermes-home/config.yaml (regenerate when roster.hand changes)\n"
    "handoff_roles: [" + ", ".join(handoff) + "]\n")
