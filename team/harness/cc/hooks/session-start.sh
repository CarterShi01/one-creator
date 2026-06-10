#!/usr/bin/env bash
# SessionStart hook — 开 CC 自动 surface 我的队列 + 待审硬门(OC work-mode, ADR 0013 pull 模型)。
#
# 注:board 经 brain-mcp(MCP,模型侧)读,shell hook 不直接拿数据;故本 hook 用 additionalContext
# 注入一条指令,让 CC 一开场就自己去 my_work + 列待审硬门。这是"零命令看全局"的实现。
#
# ⚠️ STUB:模板。projector(team/scripts/project.sh cc --apply)装到 ~/.claude/hooks/ 并接进 settings。
set -euo pipefail
cat <<'JSON'
{
  "hookSpecificOutput": {
    "hookEventName": "SessionStart",
    "additionalContext": "OC work-mode:本会话开始先调 brain-mcp my_work(executor=\"claude-code\") 列出派给我的 ready 卡,并列出『待我 YES 的硬门(blocked)』,一句话报给我;不要自动执行硬门卡。然后等我说 /work 或具体指示。"
  }
}
JSON
