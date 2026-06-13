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

# OC-only:仅 OC 工作会话(oc-cc.sh 启动、置 OC_SESSION=1)才触发;日常 plain claude 静默放过。
[ "${OC_SESSION:-}" = "1" ] || exit 0
cat <<'JSON'
{
  "hookSpecificOutput": {
    "hookEventName": "SessionStart",
    "additionalContext": "回写纪律(OC work-mode, ADR 0008):本会话每做完一张卡,立即 kanban_complete(带 expected_run_id)或对失败/阻塞 report——看板是单一真相源,做完必回写,别攒到最后。"
  }
}
JSON
