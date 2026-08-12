#!/usr/bin/env bash
# runner/r0-idempotent-producer.sh — 判据出处:automation-runner.md §19 行1
# "Resident重复投同一event → 只有一个WorkItem/Workflow实例"。
#
# 同一个 idempotency_key(这里用 request_id 代入,§4.1 信封字段)重复调用 producer 两次,
# 断言:第二次 `deduped=true` 且 workitem id 与第一次完全相同——不产生第二个实例。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R_ID=r0
# shellcheck disable=SC1091
source "$HERE/lib/runner-common.sh"

echo "▶ R0 —— 同一 idempotency_key 重复触发,断言只产生一个 WorkItem 实例"
# request_id 必须是 UUID 形状(实测踩坑);用 uuid5 把"人读的幂等 key"确定性映射成合法 UUID——
# 同一个 key 永远得到同一个 request_id,这正是幂等要的性质。
RAW_KEY="e2e-r0-$(producer_idempotency_key)-$$"
KEY="$(python3 -c "import uuid,sys; print(uuid.uuid5(uuid.NAMESPACE_URL, sys.argv[1]))" "$RAW_KEY")"

WID1="$(producer_workitem "$R_PROJECT" "R0 idempotency probe" "e2e R0" "mode-a" "$KEY" 2>"$OUT/r0_call1.log")"
WID2="$(producer_workitem "$R_PROJECT" "R0 idempotency probe" "e2e R0" "mode-a" "$KEY" 2>"$OUT/r0_call2.log")"

a "两次调用都拿到了合法 workitem id" bash -c "[ -n '$WID1' ] && [ -n '$WID2' ]"
a "★ 两次调用得到的是同一个 WorkItem(id 完全相同)" bash -c "[ '$WID1' = '$WID2' ]"
a "第二次调用的响应里 deduped=true" bash -c "grep -q '\"deduped\": *true' '$OUT/r0_call2.log'"

rec R0 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "wid1=$WID1 wid2=$WID2"

echo "▶ 清场"
BOARD1="$(python3 -c "
import json,re,sys
try: d=json.load(open('$OUT/r0_call1.log'))
except Exception: sys.exit(0)
ref = ((d.get('workitem') or d.get('entry') or {}).get('runtime') or {}).get('board_ref') or ''
print(re.sub(r'^kanban://', '', ref))
" 2>/dev/null)"
[ -n "$BOARD1" ] && runner_cleanup_board "$BOARD1" "R0 探针清场"

printf '\n== R0 幂等生产者: %s ==\n' "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"
