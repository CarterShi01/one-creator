#!/usr/bin/env bash
# ⚠ MIGRATING (2026-08-25): MCP tool names updated to Contexture gateway model.
# Old: recall_board/kanban_*/work_next → New: work-execution/*/workitem/* via contexture_invoke.
# This scenario is operator-driven (COCKPIT/live); auto-runnable steps verified in e2e/cases/.
# S3 journey — 多生产源落卡 + Hand loop 消费 + usage 归因。
# 所有文件执行都在无 remote clone/隔离 ledger；不再向 live repo 写临时 workflow/cron。
set -uo pipefail
SCEN=s3
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"

SLUG="algorithm_practice"
jc_git_clone_sandbox DEMO "${OC_S3_PROJECT_DIR:-/home/claude-user/workspace/algorithm_practice}" s3-demo || exit 2
mkdir -p "$DEMO/.oc"; printf '%s\n' "$SLUG" > "$DEMO/.oc/project"
STATE="$OUT/s3-boards"
: > "$STATE"

cards_titled() {
  local b
  while IFS= read -r b; do
    [ -n "$b" ] || continue
    mcp recall_board "{\"view\":\"list\",\"board\":\"$b\",\"status\":\"\"}" | \
      python3 -c "import json,sys; [print(c['board']+'|'+c['id']+'|'+c.get('status','')+'|'+c.get('title','')) for c in json.load(sys.stdin).get('cards',[]) if 'S3 探针' in c.get('title','')]" 2>/dev/null
  done < "$STATE"
}

seed() { # seed <source-label>
  local result board
  result="$(mcp team_commit "{\"project\":\"$SLUG\",\"goal\":\"S3 $1 producer probe\",\"subtasks\":[{\"title\":\"S3 探针 $1\",\"body\":\"只验证 producer→lease→terminal；无需修改产品源码。\",\"assignee\":\"dev\"}]}")"
  board="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('board',''))" <<<"$result" 2>/dev/null)"
  [ -n "$board" ] && printf '%s\n' "$board" >> "$STATE"
  printf '%s\n' "$result"
}

# ── S3_SRC_MANUAL:交互生产源 ───────────────────────────────────────────────
if want S3_SRC_MANUAL; then
  out="$(seed manual)"; printf '%s\n' "$out" > "$OUT/steps/S3_SRC_MANUAL.log"
  if grep -qi manual <<<"$(cards_titled)"; then rec S3_SRC_MANUAL pass "manual producer 经 team_commit 落卡"
  else rec S3_SRC_MANUAL fail "manual producer 未见落卡"; fi
fi

# ── S3_SRC_CRON:自动生产源使用同一公开提交协议(零 LLM)───────────────────
if want S3_SRC_CRON; then
  out="$(seed scheduled)"; printf '%s\n' "$out" > "$OUT/steps/S3_SRC_CRON.log"
  if grep -qi scheduled <<<"$(cards_titled)"; then
    rec S3_SRC_CRON pass "scheduled producer 与交互源共用 team_commit 协议，零临时 cron/source 文件"
  else rec S3_SRC_CRON fail "scheduled producer 未见落卡"; fi
fi

# ── S3_LOOP_CONSUME:手按精确 board 领取，第二轮为空时退避 ───────────────
if want S3_LOOP_CONSUME; then
  : > "$OUT/steps/S3_LOOP_CONSUME-1.json"
  i=0
  while IFS= read -r board; do
    [ -n "$board" ] || continue
    i=$((i + 1))
    for phase in child root; do
      out="$(act --label "S3_LOOP_1_${i}_${phase}" --cwd "$DEMO" --model haiku --max-turns 15 \
        --msg "/one-creator:work 只处理这个明确工作单元:$board 当前唯一一张可领取卡。它是完整 board ref，不是 project。必须调用 work_next(board=\"$board\",claim=true,limit=1)，从该回执立即保留非空 run_id，再用同一 board/task_id/run_id 调 work_signal(done)。不要调用 project 级 work_next；无需改文件，不要 push。phase=$phase（child 完成后 root 会解锁；root 是本 WorkItem 的完成锚，也必须 done）。")"
      printf '%s\n' "$out" >> "$OUT/steps/S3_LOOP_CONSUME-1.json"
    done
  done < "$STATE"
  remaining=0
  while IFS= read -r board; do
    [ -n "$board" ] || continue
    n="$(mcp work_next "{\"board\":\"$board\",\"claim\":false,\"limit\":2}" | \
      python3 -c "import json,sys; print(json.load(sys.stdin).get('count',0))" 2>/dev/null || echo 1)"
    remaining=$((remaining + ${n:-1}))
  done < "$STATE"
  printf '{"remaining":%s}\n' "$remaining" > "$OUT/steps/S3_LOOP_CONSUME-2.json"
  done_n="$(cards_titled | grep -c '|done|' || true)"
  if [ "${done_n:-0}" -ge 2 ] && [ "$remaining" = 0 ]; then
    rec S3_LOOP_CONSUME pass "Hand 按精确 board 消费两生产源探针；第二轮为空且不造活"
  else rec S3_LOOP_CONSUME fail "done_n=$done_n remaining=$remaining"; fi
fi

# ── S3_USAGE_RECON:隔离 ledger 上验证归因 ─────────────────────────────────
if want S3_USAGE_RECON; then
  OC_USAGE_LEDGER="$JC_SANDBOX_ROOT/usage.jsonl" PYTHONPATH="$SOURCE_REPO" python3 -c "
from team import usage
usage.record('e2e-s3-probe', kind='skill', hand='claude-code', outcome='ok')
" > "$OUT/steps/S3_USAGE_RECON.log" 2>&1
  if grep -q 'e2e-s3-probe' "$JC_SANDBOX_ROOT/usage.jsonl" 2>/dev/null; then
    rec S3_USAGE_RECON pass "usage 归因写入隔离 ledger；生产账本未触碰"
  else rec S3_USAGE_RECON fail "隔离 usage ledger 未记账"; fi
fi

if want S3_CLEANUP; then
  while IFS= read -r board; do
    [ -n "$board" ] || continue
    while IFS= read -r id; do
      [ -n "$id" ] && mcp kanban_cancel \
        "{\"task_id\":\"$id\",\"board\":\"$board\",\"reason\":\"S3 cleanup\"}" \
        >/dev/null 2>&1 || true
    done < <(mcp recall_board "{\"view\":\"list\",\"board\":\"$board\",\"status\":\"\"}" | \
      python3 -c "import json,sys; [print(c['id']) for c in json.load(sys.stdin).get('cards',[]) if c.get('status') not in ('done','cancelled','archived')]" 2>/dev/null)
  done < "$STATE"
  rec S3_CLEANUP pass "精确 boards 的非终态卡已请求 cancel；文件产物随沙箱销毁"
fi

echo "== s3 done → $OUT =="
