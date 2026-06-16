#!/usr/bin/env bash
# SessionStart hook — 学习回流纪律(OC work-mode, ADR 0021)。开场注入一条 standing 纪律:本会话若
# 产生「会改变未来跨任务决策」的高价值结论,用 reflux_deposit 回流回脑,别让它只留在本地 session。
#
# 为什么 SessionStart 而非 Stop:`additionalContext` 在 CC 里**只对 SessionStart/UserPromptSubmit/
# PostToolUse 合法,Stop 不合法**(实测 Stop 输出 additionalContext 报 "Invalid input")。故落 SessionStart
# 当 standing 纪律(整会话有效、非阻塞)。要"结束前强制存"再考虑 Stop 的 decision:block(会打断,暂不用)。
#
# 回流经 brain-mcp 手面(reflux_deposit,模型侧 MCP):写进**可移植**项目记忆
# (hermes-home/projects/<slug>/memory.md,git 备份)+ 排进每周 replay 摘要(喂活 Hermes 学习闭环)。
set -euo pipefail

# gate-B(#1):board 有活卡才注入这条纪律,否则静默(= 原生 CC)。helper 由 projector 装到 hooks/lib/oc-gate.py。
_OC_GATE="${HOME}/.claude/hooks/lib/oc-gate.py"
if command -v python3 >/dev/null 2>&1 && [ -f "$_OC_GATE" ]; then
  python3 "$_OC_GATE" || exit 0
else
  [ "${OC_SESSION:-}" = "1" ] || exit 0
fi
cat <<'JSON'
{
  "hookSpecificOutput": {
    "hookEventName": "SessionStart",
    "additionalContext": "学习回流纪律(OC work-mode, ADR 0021):本会话进行中/结束前,若产生了会改变未来跨任务决策的高价值结论 / 教训 / 用户偏好 / 可复用做法,调用 mcp__brain-mcp__reflux_deposit(content=\"<一句话结论>\", title=\"<可选>\") 回流进可移植的脑记忆(只上浮结论、细节留原处);可复用『做法/流程』则沉淀成 skill。无则免。"
  }
}
JSON
