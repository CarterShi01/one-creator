#!/usr/bin/env bash
# PreToolUse hook — squad 硬门(ADR 0038,选 B)。matcher=Agent|Task(只在子代理调用时触发,零额外开销)。
# 把 stdin 的 PreToolUse JSON 交给 squad_gate.py 判定:非本项目 squad 的 OC 角色 → permissionDecision:deny。
# enable/disable 改 squad 缓存即即时生效(门每次 live 读)。fail-open:门自身出错绝不卡正常工具。
SCRIPT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_GATE="$SCRIPT_ROOT/lib/squad_gate.py"
if [ -f "$_GATE" ] && command -v python3 >/dev/null 2>&1; then
  exec python3 "$_GATE"
fi
exit 0   # 门不在/无 python → 放行(fail-open)
