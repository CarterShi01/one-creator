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

# OC 上下文门(P1,gate:oc-project):cwd/祖先有 .oc-project marker = OC 项目才注入这条纪律;
# 非 OC 目录 plain claude 静默放过。OC_SESSION=1 仍作显式覆盖(向后兼容 oc-cc.sh)。
_oc_ctx() {
  [ "${OC_SESSION:-}" = "1" ] && return 0
  local d="${PWD:-$(pwd)}"
  while [ -n "$d" ] && [ "$d" != "/" ]; do
    [ -f "$d/.oc-project" ] && return 0
    d="$(dirname "$d")"
  done
  return 1
}
_oc_ctx || exit 0
cat <<'JSON'
{
  "hookSpecificOutput": {
    "hookEventName": "SessionStart",
    "additionalContext": "学习回流纪律(OC work-mode, ADR 0021):本会话进行中/结束前,若产生了会改变未来跨任务决策的高价值结论 / 教训 / 用户偏好 / 可复用做法,调用 mcp__brain-mcp__reflux_deposit(content=\"<一句话结论>\", title=\"<可选>\") 回流进可移植的脑记忆(只上浮结论、细节留原处);可复用『做法/流程』则沉淀成 skill。无则免。"
  }
}
JSON
