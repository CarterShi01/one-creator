#!/usr/bin/env bash
# journey-common.sh — 场景旅程公共骨架(source 进各 sN/journey.sh;绝不 import 主代码)。
# 提供:成本门(trap 复位)· rec 结果记录 · act 盲测调用 · has_tool · mcp Zone-0 断言。
# 约定:source 前先设 SCEN(场景名,如 s0)。E2E_RUN_ID 可外部指定以复跑。

JC_LIB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
E2E="$(cd "$JC_LIB/../.." && pwd)"
REPO="${OC_E2E_LIVE_HOME:-/home/claude-user/workspace/one-creator}"
TS_IP="${OC_TS_IP:-100.80.85.62}"
EP_COCKPIT="http://$TS_IP:8932/mcp"; EP_THIN="http://$TS_IP:8930/mcp"
export E2E_RUN_ID="${E2E_RUN_ID:-${SCEN:?source 前先设 SCEN}-$(date +%Y%m%d-%H%M%S)}"
OUT="$E2E/report/mode-b/$E2E_RUN_ID"; export MODEB_OUT="$OUT"
mkdir -p "$OUT/steps"; RESULTS="$OUT/results.jsonl"

# 成本门(同 run.sh live;wipe/纯 shell 场景不触发 actor 则零花费)
export E2E_MODE=live OC_E2E_ALLOW_CC=1
_TOGGLE="$REPO/team/.cc-allow-headless"; _TG_CREATED=0
[ -f "$_TOGGLE" ] || { touch "$_TOGGLE"; _TG_CREATED=1; }
trap '[ "$_TG_CREATED" = 1 ] && rm -f "$_TOGGLE"' EXIT INT TERM

ONLY=""; [ "${1:-}" = "--only" ] && ONLY="${2:-}"
want() { [ -z "$ONLY" ] || [[ ",$ONLY," == *",$1,"* ]]; }

mcp() { python3 "$E2E/lib/mcp_call.py" "${3:-$EP_COCKPIT}" "$1" "$2" 2>/dev/null; }
act() { "$JC_LIB/actor.sh" "$@"; }
has_tool() { python3 -c "import json,sys; s=json.load(sys.stdin); print(1 if any('$1' in t for t in s.get('tools',[])) else 0)" <<<"$2"; }
rec() { # rec <step> <pass|fail|skip> <evidence> [actor-summary-json]
  python3 - "$RESULTS" "$1" "$2" "$3" "${4:-{}}" <<'PY'
import json,sys
p,step,st,ev,summ=sys.argv[1:6]
try: s=json.loads(summ)
except Exception: s={}
row={"step":step,"status":st,"evidence":ev[:500],
     "turns":s.get("turns"),"tools":s.get("tools"),"tool_errors":s.get("tool_errors")}
open(p,"a",encoding="utf-8").write(json.dumps(row,ensure_ascii=False)+"\n")
print(f"[{step}] {st} — {ev[:160]}")
PY
}
