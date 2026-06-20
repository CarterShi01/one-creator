#!/usr/bin/env bash
# pre-merge.sh — PreToolUse hook(Sprint 3.D)
#
# 7 硬门兜底硬拦:`git merge` 主干 / `git push` 主干 / `gh pr merge` 这一类**对外发布/不可逆**
# 动作,subagent **不许自动执行**(SOUL 是软门,LLM 自觉;此 hook 是 CC 协议层硬门 fail-closed)。
# 正确路径:dev 写完 → reviewer 独立评 → qa 行为验 → 创始人在 webui 看完按 merge。
#
# 设 `OC_BYPASS_PREMERGE=1` 临时放行(**只创始人本人手动用**;subagent 容器里默认不该有)。
#
# 协议(Claude Code PreToolUse hook):
#   · stdin = JSON{tool_name, tool_input}
#   · stdout = JSON{hookSpecificOutput.permissionDecision: 'allow'|'deny'}
#   · exit 0 = 不干预(hook 静默通过,框架走默认)
set -euo pipefail

input=$(cat)

# 提 tool_name + Bash command(脚本无 python3 时静默退,防误伤)
if ! command -v python3 >/dev/null 2>&1; then exit 0; fi
parsed=$(printf '%s' "$input" | python3 -c "
import json, sys
try:
    d = json.load(sys.stdin)
    print(d.get('tool_name',''))
    print(d.get('tool_input',{}).get('command',''))
except Exception:
    print('')
    print('')
")
tool_name=$(printf '%s' "$parsed" | sed -n '1p')
cmd=$(printf '%s' "$parsed" | sed -n '2p')

# 只关心 Bash;其他工具放行
[ "$tool_name" = "Bash" ] || exit 0

# 匹配 7 硬门"merge/push 主干 / gh pr merge"类
HIT=0
case "$cmd" in
  *"git merge"*master*|*"git merge"*main*)            HIT=1 ;;
  *"git push"*master*|*"git push"*main*)              HIT=1 ;;
  *"gh pr merge"*)                                    HIT=1 ;;
esac
[ "$HIT" = "1" ] || exit 0

# 创始人手动放行(子 agent 容器里默认不该有此 env)
if [ "${OC_BYPASS_PREMERGE:-}" = "1" ]; then
  cat <<JSON
{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"allow","permissionDecisionReason":"OC_BYPASS_PREMERGE=1 — 创始人手动放行(Sprint 3.D)"}}
JSON
  exit 0
fi

# 硬拦 + 清晰理由
cat <<JSON
{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"🚫 OC 7 硬门 · pre-merge 兜底拦截(Sprint 3.D):\n  · 命中命令: ${cmd}\n  · 这一动作属于 7 道永久人工硬门(对外发送 / 改运行栈上线 / 不可逆),subagent 不许自动执行(SOUL 软门 + 此协议硬门双层守)。\n  · 正确路径:dev 写完 → reviewer 独立评(read_only) → qa 行为验 → 创始人在 webui 看完按 merge。\n  · 如确需绕过:设 OC_BYPASS_PREMERGE=1(只创始人本人手动用,容器内默认不该有此 env)。"}}
JSON
exit 0
