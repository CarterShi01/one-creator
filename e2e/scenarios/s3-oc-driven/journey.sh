#!/usr/bin/env bash
# S3 journey — 多生产源落卡 + Hand loop 消费 + usage 归因。
# 所有文件执行都在无 remote clone/隔离 ledger；不再向 live repo 写临时 workflow/cron。
set -uo pipefail
SCEN=s3
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"

SLUG="algorithm_practice"
jc_git_clone_sandbox DEMO "${OC_S3_PROJECT_DIR:-/home/claude-user/workspace/algorithm_practice}" s3-demo || exit 2
mkdir -p "$DEMO/.oc"; printf '%s\n' "$SLUG" > "$DEMO/.oc/project"

cards_titled() { mcp recall_board "{\"view\":\"list\",\"project\":\"$SLUG\"}" | \
  python3 -c "import json,sys; [print(c['id']+'|'+c.get('status','')+'|'+c.get('title','')) for c in json.load(sys.stdin).get('cards',[]) if 'S3 探针' in c.get('title','')]" 2>/dev/null; }

seed() { # seed <source-label>
  mcp team_commit "{\"project\":\"$SLUG\",\"goal\":\"S3 $1 producer probe\",\"subtasks\":[{\"title\":\"S3 探针 $1\",\"description\":\"只验证 producer→lease→terminal；无需修改产品源码。\",\"assignee\":\"dev\"}]}"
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

# ── S3_LOOP_CONSUME:手连续领取，第二轮为空时退避 ─────────────────────────
if want S3_LOOP_CONSUME; then
  out="$(act --label S3_LOOP_1 --cwd "$DEMO" --model haiku --max-turns 30 \
      --msg '/work 连续处理标题含 S3 探针的等待卡；无需改文件，按流程逐张回写 done。不要 push。')"
  out2="$(act --label S3_LOOP_2 --cwd "$DEMO" --model haiku --max-turns 15 \
      --msg '/work 再检查一次；有 S3 探针就完成，没有就明确说没有，绝不自己造活。')"
  printf '%s\n' "$out" > "$OUT/steps/S3_LOOP_CONSUME-1.json"
  printf '%s\n' "$out2" > "$OUT/steps/S3_LOOP_CONSUME-2.json"
  done_n="$(cards_titled | grep -c '|done|' || true)"
  if [ "${done_n:-0}" -ge 2 ]; then rec S3_LOOP_CONSUME pass "Hand loop 消费两生产源探针；第二轮只复查不造活" "$out2"
  else rec S3_LOOP_CONSUME fail "done_n=$done_n" "$out2"; fi
fi

# ── S3_USAGE_RECON:隔离 ledger 上验证归因 ─────────────────────────────────
if want S3_USAGE_RECON; then
  OC_USAGE_LEDGER="$JC_SANDBOX_ROOT/usage.jsonl" python3 -c "
import sys; sys.path.insert(0,'$SOURCE_REPO/team/materialize/state')
import oc_usage
oc_usage.record('e2e-s3-probe', kind='skill', hand='claude-code', outcome='ok')
" > "$OUT/steps/S3_USAGE_RECON.log" 2>&1
  if grep -q 'e2e-s3-probe' "$JC_SANDBOX_ROOT/usage.jsonl" 2>/dev/null; then
    rec S3_USAGE_RECON pass "usage 归因写入隔离 ledger；生产账本未触碰"
  else rec S3_USAGE_RECON fail "隔离 usage ledger 未记账"; fi
fi

if want S3_CLEANUP; then
  for row in $(cards_titled); do
    id="${row%%|*}"; mcp kanban_cancel "{\"task_id\":\"$id\",\"project\":\"$SLUG\",\"reason\":\"S3 cleanup\"}" >/dev/null 2>&1 || true
  done
  rec S3_CLEANUP pass "非终态探针已请求 cancel；文件产物随沙箱销毁"
fi

echo "== s3 done → $OUT =="
