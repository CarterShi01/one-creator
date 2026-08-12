#!/usr/bin/env python3
"""Command prompt UX invariants for manual-first `/do` and `/next`.

These are text-level guards because CC/Codex commands are markdown prompts. The goal is
to prevent future edits from drifting back to runner-first or lease-before-preview UX.
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CMD = os.path.join(ROOT, "team", "core", "commands")
DESIGN = os.path.join(ROOT, "docs", "design", "command-surface.md")

results = []


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


do = read(os.path.join(CMD, "do.md"))
next_ = read(os.path.join(CMD, "next.md"))
readme = read(os.path.join(CMD, "README.md"))
design = read(DESIGN)

check("/do 点头后当前 session 立即推进是主路径",
      "当前 session 能做 → 直接推进" in do
      and "当前 session 立即推进" in readme
      and "当前 session 先推" in design)
check("/do 不把 runner 当当前默认承诺",
      "当前阶段人工优先" in do
      and "runner 是未来低成本 ACP 执行底座" in do
      and "不作为主路径承诺" in design)
# The read-only-preview intent hasn't changed, but the data source behind it
# has: pending items no longer come from scanning comments by hand, they come
# from `work_pending` (an execution-substrate-agnostic authoritative read
# endpoint). The assertions track the contract, not a relaxation of it -- they
# still pin down the two real guardrails: "preview is read-only" and
# "work_next only after confirmation."
#
# The inbox later grew a second read-only data path: unacknowledged `broken`
# ledger entries surfaced by `workitem_list` (a prior verdict has been
# overturned -- the fifth attention category). The assertions again track the
# contract rather than pinning the exact wording of that line (which has
# changed twice); they now pin three real guardrails instead: all three
# read-only sources present, preview stays read-only, and `work_next` only
# fires after confirmation.
#
# The manual-card preview entrypoint later collapsed from a tool name into
# the `board://{project}/mine` resource, so the test pins the resource
# entrypoint instead of the older `recall_board(view=mine)` call shape.
check("/next 预览 inbox 必须只读(经 work_pending),确认后才 work_next",
      all(tool in next_ for tool in ("work_pending", "workitem_list", "board://{project}/mine"))
      and "预览永远只读" in next_
      and "只有用户确认" in next_
      and next_.find("board://{project}/mine") < next_.find("`work_next` 取实际可执行卡"))
check("/next 第 5 类:被推翻的判断必须上浮且只能由人裁决",
      "verdict==\"broken\"" in next_
      and "workitem_ledger" in next_
      and "它要你**改主意**" in next_
      # ack only means "I've seen it" -- it must never be read as "problem solved," or the ledger would silently empty out
      and "不是\"问题解决了\"" in next_)
check("/next README 明确 board resource 是 inbox 预览入口",
      "`work_changes` · `board://{project}/mine`" in readme
      and "用户确认后才领取执行" in readme)
check("长规格同步 manual-first / future runner",
      "manual-first UX polishing is current priority" in read(os.path.join(
          ROOT, "docs", "briefs", "command-surface-v2-do-next-spec-and-plan.md"))
      and "未来有 runner 时" in read(os.path.join(
          ROOT, "docs", "briefs", "command-surface-v2-do-next-spec-and-plan.md")))

ok, total = sum(results), len(results)
print(f"\n== {ok}/{total} checks passed ==")
sys.exit(0 if ok == total else 1)
