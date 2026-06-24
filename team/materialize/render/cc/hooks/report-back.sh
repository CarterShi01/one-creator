#!/usr/bin/env bash
# SessionStart hook — 回写纪律(OC work-mode, ADR 0008/0013)。开场注入一条 standing 纪律:
# 本会话每做完一张卡就回写看板(work_signal 带 run_id;失败/阻塞同样 work_signal),别攒到最后。
#
# 为什么 SessionStart 而非 Stop:`additionalContext` 在 CC 里**只对 SessionStart/UserPromptSubmit/
# PostToolUse 合法,Stop 不合法**(Stop 输出 additionalContext 会报 "Invalid input")。故落 SessionStart
# 当 standing 纪律(整会话有效)。要"结束前强制"再考虑 Stop 的 decision:block(会打断,本目录暂不用)。
#
# 回写本身经 brain-mcp(模型侧 MCP),shell 不直接写;本 hook 只注入纪律提示。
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
    "additionalContext": "回写纪律(OC work-mode, ADR 0008):本会话每做完一张卡,立即 work_signal(sig=done,带 run_id);失败/阻塞 work_signal(sig=failed/blocked);跨界发现 work_report——看板是单一真相源(bridge 据 signal 原生 complete/block),做完必回写,别攒到最后。"
  }
}
JSON
