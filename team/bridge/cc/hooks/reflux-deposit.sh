#!/usr/bin/env bash
# Stop hook — 学习回流提示(OC work-mode, ADR 0021)。turn 结束时提醒 CC 把本次产生的、
# 「会改变未来跨任务决策」的高价值结论回流回脑,别让它只留在本地 session 随会话蒸发。
#
# 回流本身经 brain-mcp 手面(reflux_deposit,模型侧 MCP):写进**可移植**的项目记忆
# (hermes-home/projects/<slug>/memory.md,git 备份)+ 排进每周 replay 摘要(喂活 Hermes 学习闭环)。
# shell 不直接写;本 hook 只注入一条 advisory 提醒,由 CC 自己判断有没有值得存的(嘴在手上=ADR 0020,
# 学习靠这条回流回脑=ADR 0021 的对偶)。
#
# 范式 = advisory(非阻塞 additionalContext,同 report-back.sh):不打断 CC 结束,只注入提示。
# projector(project.sh cc --apply,经 bridge/cc/hooks.yaml 声明)装到 ~/.claude/hooks/oc-reflux-deposit.sh。
set -euo pipefail
cat <<'JSON'
{
  "hookSpecificOutput": {
    "hookEventName": "Stop",
    "additionalContext": "学习回流检查(OC work-mode, ADR 0021):本次是否产生了会改变未来跨任务决策的高价值结论 / 教训 / 用户偏好 / 可复用做法?若有,调用 mcp__brain-mcp__reflux_deposit(content=\"<一句话结论>\", title=\"<可选>\") 把它回流进可移植的脑记忆——别让学习只留在本地 session(只上浮结论、细节留原处)。可复用的『做法/流程』则考虑沉淀成 skill。本次确无则忽略。"
  }
}
JSON
