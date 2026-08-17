#!/usr/bin/env python3
"""Command prompt UX invariants for manual-first `/do` and `/next`.

These are text-level guards because CC/Codex commands are markdown prompts. The goal is
to prevent future edits from drifting back to runner-first or lease-before-preview UX.
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CMD = os.path.join(ROOT, "distribution", "entrypoints", "specs")
CMD_README = os.path.join(ROOT, "distribution", "entrypoints", "README.md")
DESIGN = os.path.join(ROOT, "docs", "design", "5-surfaces", "cockpit.md")

results = []


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def check(name, cond, detail=""):
    results.append(bool(cond))
    print(("✅" if cond else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


do = read(os.path.join(CMD, "do.md"))
next_ = read(os.path.join(CMD, "next.md"))
readme = read(CMD_README)
design = read(DESIGN)

check("/do 点头后当前 session 立即推进是主路径",
      "当前 session 能做 → 直接推进" in do
      and "当前 session 立即推进" in readme
      and "当前 session 先推" in design)
check("/do 只在健康覆盖时承诺 runner，并用 Brain kick 而非本机命令",
      "有覆盖才承诺自动化" in do
      and "work_runner_nodes" in do
      and "work_runner_kick" in do
      and "oc run once" not in do
      and "不作为主路径承诺" in design)
# 2026-08-06:只读预览这条**意图不变**,但取数换了 —— 待人项从"自己扫评论"改成
# `work_pending`(执行体无关的权威读端点)。断言跟着契约走,不是放宽:
# 仍然钉住「预览只读」+「work_next 在确认之后」这两条真正的护栏。
# 2026-08-06(ADR 0095):inbox 又多一路只读取数 —— `workitem_list` 里未 ack 的 `broken`
# 台账条目(「你当初的一条判断被推翻了」= 第 5 类注意力)。断言跟着契约走:
# 不再钉死那一行的**逐字拼写**(它已经改过两次),改为钉住三条真护栏 ——
# 只读收件面都在 · 预览只读 · `work_next` 在确认之后。
# 2026-08-08(disclosure plane):人工卡预览入口从工具名收敛成 `board://{project}/mine`
# resource,测试钉资源入口而不是旧 `recall_board(view=mine)` 拼法。
check("/next 预览 inbox 必须只读(含 team draft),确认后才 work_next",
      all(tool in next_ for tool in (
          "work_pending", "workitem_list", "team_draft_list", "board://{project}/mine"))
      and "预览永远只读" in next_
      and "只有用户确认" in next_
      and next_.find("board://{project}/mine") < next_.find("`work_next` 取实际可执行卡"))
check("/next team draft 接统一队列,确认后带回执走同一 decide",
      all(tool in next_ for tool in (
          "team_draft_list(status=pending", "team_draft_list(status=failed",
          "team_draft_get", "approval_prepare(source=\"command:/next\"",
          "team_draft_decide"))
      and "Team draft 不转任务" in next_
      and "team_suggestion" in next_
      and "不要直接调用 `team_draft_apply`" in next_
      and next_.find("team_draft_list(status=pending")
          < next_.find("team_draft_decide(draft_id, decision=\"approve\""))
check("/next 第 5 类:被推翻的判断必须上浮且只能由人裁决",
      "verdict==\"broken\"" in next_
      and "workitem_ledger" in next_
      and "它要你**改主意**" in next_
      # ack 只是"我看过了" —— 不许被写成"问题解决了",否则台账会静默清空
      and "不是\"问题解决了\"" in next_)
check("/next README 明确 board resource 与 team draft 是 inbox 入口",
      "`board://{project}/mine`" in readme and "`work_changes`" in readme
      and "用户确认后才行动" in readme
      and "team_draft_list" in readme and "team_draft_decide" in readme)
check("长规格同步 manual-first / future runner",
      "manual-first UX polishing is current priority" in read(os.path.join(
          ROOT, "docs", "briefs", "command-surface-v2-do-next-spec-and-plan.md"))
      and "未来有 runner 时" in read(os.path.join(
          ROOT, "docs", "briefs", "command-surface-v2-do-next-spec-and-plan.md")))

ok, total = sum(results), len(results)
print(f"\n== {ok}/{total} checks passed ==")
sys.exit(0 if ok == total else 1)
