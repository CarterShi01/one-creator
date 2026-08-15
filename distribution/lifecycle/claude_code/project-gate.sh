#!/usr/bin/env bash
# PreToolUse hook — **项目边界门**(2026-08-06)。matcher 只挑领卡/收件箱三件入口。
#
# 保证「一个会话只消费它所在项目的卡」:比对 `.oc/project` 锚与请求里的 project。
#   · 不一致 → permissionDecision:deny(说清"换到那个项目的目录再开会话")
#   · 没传   → 注入锚(顺带绕开 registry/project.py 那条已废弃的 MCP roots 回落)
#   · 没锚   → deny(与 hooks 既有的「没锚 = 硬静默」一致)
#
# ⚠️ **防误伤的闸,不是安全边界** —— 判据与理由全在 project_gate.py 的 docstring。
# fail-open:门自身出错绝不卡正常工具(同 squad-gate)。
SCRIPT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_GATE="$SCRIPT_ROOT/lib/project_gate.py"
if [ -f "$_GATE" ] && command -v python3 >/dev/null 2>&1; then
  exec python3 "$_GATE"
fi
exit 0   # 门不在/无 python → 放行(fail-open)
