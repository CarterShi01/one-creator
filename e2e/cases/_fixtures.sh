#!/usr/bin/env bash
# _fixtures.sh — shared helpers for case files (sourced first via glob order).
# No CASE declarations here; just functions. All read-only / safe.

# Backlog authority 的板名是 `<project>/<unit>`，旧默认 `demo` 已不是合法板。显式环境值优先；
# 否则在用例真正需要时才从公开 registry 选一块，避免 `audit/list` 仅加载目录也触网。
READ_BOARD="${OC_E2E_READ_BOARD:-}"
resolve_read_board() {
  [ -n "${READ_BOARD:-}" ] && return 0
  READ_BOARD="$(mcp_orch recall_board '{"view":"boards"}' 2>/dev/null | jval "(d.get('boards') or [{}])[0].get('slug','')")"
  [ -n "$READ_BOARD" ]
}

# jget <json> <python-path-expr>  — extract a value; prints '' on miss.
#   jget "$out" "d['count']"      jget "$out" "d['cards'][0]['id']"
jget() {
  python3 - "$2" <<PY 2>/dev/null
import json,sys
try:
    d=json.loads(sys.stdin.read())
except Exception:
    print(""); sys.exit(0)
try:
    print(eval(sys.argv[1]))
except Exception:
    print("")
PY
}
_jget() { printf '%s' "$1" | jget /dev/stdin "$2"; }   # not used; jget reads stdin below

# jq-free: pipe json into stdin, pass the python expr as argv[1] (NO quote nesting).
jval() { python3 -c '
import json,sys
try: d=json.load(sys.stdin)
except Exception: print(""); sys.exit()
try: print(eval(sys.argv[1]))
except Exception: print("")' "$1"; }

# pick_card <board> [status] -> echoes first card id matching status (or any). '' if none.
# status="" → recall_board 返回全状态(否则默认只返 ready,找不到 running/todo/done 卡)。
pick_card() {
  local board="$1" want="${2:-}"
  mcp_orch recall_board "{\"view\":\"list\",\"board\":\"$board\",\"status\":\"\"}" 2>/dev/null | python3 -c "
import json,sys
try: d=json.load(sys.stdin)
except Exception: sys.exit()
want='$want'
for c in d.get('cards',[]):
    if not want or c.get('status')==want:
        print(c['id']); break
"
}

# board_card_count <board> -> integer(全状态)
board_card_count() {
  mcp_orch recall_board "{\"view\":\"list\",\"board\":\"$1\",\"status\":\"\"}" 2>/dev/null | jval "d.get('count',0)"
}
