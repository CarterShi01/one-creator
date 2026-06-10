#!/usr/bin/env bash
# Stop hook — 安全网:turn 结束时提醒 CC 把做完的卡回写看板(OC work-mode, ADR 0013)。
#
# 回写本身经 brain-mcp(kanban_complete/report,模型侧 MCP),shell 不直接写;故本 hook 注入一条
# 提醒,兜底"边做边写"纪律(防止 subagent 做完没回写 → 看板与现实脱节,ADR 0006/0008)。
#
# ⚠️ STUB:模板。理想用 PostToolUse(matcher=Task) 在每个 subagent 完成时触发;当前 CC 无 SubagentStop,
# 故先用 Stop 兜底(ADR 0013)。projector 装到 ~/.claude/hooks/ 并接进 settings。
set -euo pipefail
cat <<'JSON'
{
  "hookSpecificOutput": {
    "hookEventName": "Stop",
    "additionalContext": "回写检查(OC work-mode):刚才做完的卡是否已 kanban_complete(带 expected_run_id)或对失败/阻塞 report?未回写的现在补上——看板是单一真相源,做完必回写(ADR 0008)。"
  }
}
JSON
