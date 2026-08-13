#!/usr/bin/env bash
# runner/r2-capacity-cap.sh — 判据出处:automation-runner.md §19 行3
# "1个slot、10张ready Card → 只领取1张,不预占其余9张"。
#
# 建 4 张各自独立 WorkItem 的 mode-a ready 卡,work_next(limit=1) 只应领到 1 张,
# 其余 3 张必须仍是未被领取状态(还能被后续调用领到,不是"预占但未执行"的假占用)。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R_ID=r2
# shellcheck disable=SC1091
source "$HERE/lib/runner-common.sh"

RUNNER_ID="e2e-r2-probe-$$"
N=4

echo "▶ R2 前置:建 $N 张独立 mode-a ready 卡"
BOARDS=(); CHILDREN=()
for i in $(seq 1 "$N"); do
  wid="$(producer_workitem "$R_PROJECT" "R2 capacity probe $i" "e2e R2" "mode-a" "" 2>"$OUT/r2_w$i.log")"
  stage="$(producer_stage "$R_PROJECT" "$wid" "R2 capacity subtask $i" dev 2>"$OUT/r2_s$i.log")"
  BOARDS+=("$(echo "$stage" | awk '{print $1}')")
  CHILDREN+=("$(echo "$stage" | awk '{print $3}')")
done
a "$N 张卡全部 stage 成功" bash -c "[ $(printf '%s\n' "${CHILDREN[@]}" | grep -c .) -eq $N ]"

echo "▶ R2 —— work_next(limit=1),断言只领 1 张"
observe_heartbeat "$RUNNER_ID" "claude-code" "hand://cc-core" "$R_PROJECT" 1 0 ok \
  >"$OUT/r2_heartbeat1.json"
observe_heartbeat "${RUNNER_ID}-b" "claude-code" "hand://cc-core" "$R_PROJECT" 4 0 ok \
  >"$OUT/r2_heartbeat2.json"
CLAIM1="$(observe_claim "$R_PROJECT" "claude-code" "$RUNNER_ID" "hand://cc-core" 1)"
echo "$CLAIM1" > "$OUT/r2_claim1.json"
COUNT1="$(echo "$CLAIM1" | python3 -c "import json,sys; print(json.load(sys.stdin).get('count',-1))" 2>/dev/null)"
a "★ limit=1 时只领到 1 张(不是预占全部 ready)" bash -c "[ '$COUNT1' = '1' ]"

echo "▶ 用同一个 runner_id 再领一次(limit=10),断言:除掉第一次领到的那张,其余卡此刻仍可被正常领取"
CLAIM2="$(observe_claim "$R_PROJECT" "claude-code" "${RUNNER_ID}-b" "hand://cc-core" 10)"
echo "$CLAIM2" > "$OUT/r2_claim2.json"
COUNT2="$(echo "$CLAIM2" | python3 -c "import json,sys; print(json.load(sys.stdin).get('count',-1))" 2>/dev/null)"
a "★ 第一次没领到的 $((N - 1)) 张,第二次(不同 runner_id)确实能被领到——证明没有被'预占但未执行'" \
  bash -c "[ '$COUNT2' = '$((N - 1))' ]"

rec R2 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "count1=$COUNT1 count2=$COUNT2(N=$N)"

echo "▶ 收尾:释放本轮所有领到的租约,清场"
for claim_file in "$OUT/r2_claim1.json" "$OUT/r2_claim2.json"; do
  python3 -c "
import json
d = json.load(open('$claim_file'))
for c in d.get('awaiting', []):
    print(c['id'], c['run_id'], c['board'])
" 2>/dev/null | while read -r cid rid board; do
    [ -z "$cid" ] && continue
    observe_complete "$cid" "$rid" "$RUNNER_ID" "$board" "$R_PROJECT" done >/dev/null 2>&1 || \
      observe_complete "$cid" "$rid" "${RUNNER_ID}-b" "$board" "$R_PROJECT" done >/dev/null 2>&1
  done
done
for b in "${BOARDS[@]}"; do runner_cleanup_board "$b" "R2 探针清场"; done
observe_heartbeat "$RUNNER_ID" "claude-code" "hand://cc-core" "$R_PROJECT" 0 0 blocked >/dev/null 2>&1 || true
observe_heartbeat "${RUNNER_ID}-b" "claude-code" "hand://cc-core" "$R_PROJECT" 0 0 blocked >/dev/null 2>&1 || true

printf '\n== R2 容量截断: %s ==\n' "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"
