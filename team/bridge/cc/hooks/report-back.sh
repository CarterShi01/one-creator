#!/usr/bin/env bash
# SessionStart hook — 回写纪律(OC work-mode, ADR 0008/0013)。开场注入一条 standing 纪律:
# 本会话每做完一张卡就回写看板(kanban_complete 带 run_id / 失败阻塞 report),别攒到最后。
#
# 为什么 SessionStart 而非 Stop:`additionalContext` 在 CC 里**只对 SessionStart/UserPromptSubmit/
# PostToolUse 合法,Stop 不合法**(Stop 输出 additionalContext 会报 "Invalid input")。故落 SessionStart
# 当 standing 纪律(整会话有效)。要"结束前强制"再考虑 Stop 的 decision:block(会打断,本目录暂不用)。
#
# 回写本身经 brain-mcp(模型侧 MCP),shell 不直接写;本 hook 只注入纪律提示。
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
    "additionalContext": "回写纪律(OC work-mode, ADR 0008):本会话每做完一张卡,立即 kanban_complete(带 expected_run_id)或对失败/阻塞 report——看板是单一真相源,做完必回写,别攒到最后。"
  }
}
JSON
