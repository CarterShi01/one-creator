#!/usr/bin/env bash
# e2e/runner/lib/runner-common.sh — R 轴共享:OUT 目录、a()/rec() 记录、清场。
# 与 scenarios/lib/journey-common.sh 故意不共用(那份是 persona/actor 范式的桶;
# R 轴没有 actor,复用会把两种完全不同的"谁在驾驶"混进同一个 mode-b 桶里)。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUNNER_DIR="$(cd "$HERE/.." && pwd)"
E2E_DIR="$(cd "$RUNNER_DIR/.." && pwd)"
# shellcheck disable=SC1091
source "$E2E_DIR/lib/common.sh"
# shellcheck disable=SC1091
source "$HERE/producer.sh"
# shellcheck disable=SC1091
source "$HERE/observe.sh"

RID="${R_ID:?source 前先设 R_ID(如 r0)}"
RUN_TAG="${E2E_RUN_ID:-${RID}-$(date +%Y%m%d-%H%M%S)}"
REPORT_ROOT="${OC_E2E_REPORT_ROOT:-$E2E_DIR/report/runner-axis}"
OUT="$REPORT_ROOT/$RUN_TAG"
mkdir -p "$OUT"

R_PROJECT="${OC_R_PROJECT:-oc-e2e-demo}"

FAILED=0
a() { local n="$1"; shift; if "$@"; then echo "  ✅ $n"; else echo "  ❌ $n"; FAILED=1; fi; }

rec() {  # rec <step> <pass|fail|skip> <evidence>
  local step="$1" status="$2" evidence="${3:-}"
  python3 -c "
import json,sys
print(json.dumps({'step':sys.argv[1],'status':sys.argv[2],'evidence':sys.argv[3]}, ensure_ascii=False))
" "$step" "$status" "$evidence" >> "$OUT/results.jsonl"
}

# runner_cleanup_board <board> [reason] — 取消该板所有非终态卡,不阻断(失败只记录)。
runner_cleanup_board() {
  local board="$1" reason="${2:-e2e Runner 轴清场}"
  local ids
  ids="$(mcp_orch recall_board "$(python3 -c "import json,sys;print(json.dumps({'view':'list','board':sys.argv[1],'status':''}))" "$board")" 2>/dev/null \
    | python3 -c "
import json,sys
try: d=json.load(sys.stdin)
except Exception: d={}
for c in d.get('cards',[]):
    if c.get('status') not in ('done','cancelled','archived'):
        print(c['id'])
" 2>/dev/null)"
  local id
  while IFS= read -r id; do
    [ -z "$id" ] && continue
    observe_cancel "$id" "$board" "$reason" >/dev/null 2>&1 || true
  done <<<"$ids"
}

# host_workspace_path <execution receipt path> — Gateway runs in a container,
# so its `/home/hermes/.oc/...` receipt must be mapped back through the exact
# live Runner mount before host-side evidence checks.  Other Drivers already
# return host paths unchanged.
host_workspace_path() {
  local path="$1"
  case "$path" in
    /home/hermes/.oc/*)
      local source
      source="$(docker inspect oc-runner-hermes --format \
        '{{range .Mounts}}{{if eq .Destination "/home/hermes/.oc"}}{{.Source}}{{end}}{{end}}' \
        2>/dev/null)"
      [ -n "$source" ] && { printf '%s/%s\n' "$source" "${path#/home/hermes/.oc/}"; return; }
      ;;
  esac
  printf '%s\n' "$path"
}
