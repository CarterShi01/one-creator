#!/usr/bin/env bash
# runner/r3-lease-fencing.sh — 判据出处:automation-runner.md §19 行4/6 + §9(lease/fencing)
# "两个Runner竞争同一卡 → 只有一个有效run_id"、"lease被取代/迟到终态被fencing拒绝"。
#
# 三段:
#   R3a 两个不同 runner_id 同时抢同一张卡 → 只有一个真正拿到(exclusivity)
#   R3b 用一个编造的错误 run_id 提交终态 → 必须被拒(run_id 校验不是摆设)
#   R3c 正确完成一次之后,用同一个(已用过的)run_id 再提交一次 → 必须被拒(防重复终态/双跑)
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R_ID=r3
# shellcheck disable=SC1091
source "$HERE/lib/runner-common.sh"

echo "▶ R3 前置:建一张 mode-a ready 卡"
WID="$(producer_workitem "$R_PROJECT" "R3 fencing probe" "e2e R3" "mode-a" "" 2>"$OUT/r3_w.log")"
STAGE="$(producer_stage "$R_PROJECT" "$WID" "R3 fencing subtask" dev 2>"$OUT/r3_s.log")"
BOARD="$(echo "$STAGE" | awk '{print $1}')"; CHILD="$(echo "$STAGE" | awk '{print $3}')"
a "卡 stage 成功且 ready" bash -c "[ -n '$CHILD' ]"

echo "▶ R3a —— 两个不同 runner_id 各领一次,断言只有一个真正拿到这张卡"
observe_heartbeat "e2e-r3-A-$$" "claude-code" "hand://cc-core" "$R_PROJECT" 1 0 ok \
  >"$OUT/r3_heartbeatA.json"
observe_heartbeat "e2e-r3-B-$$" "claude-code" "hand://cc-core" "$R_PROJECT" 1 0 ok \
  >"$OUT/r3_heartbeatB.json"
CLAIM_A="$(observe_claim "$R_PROJECT" "claude-code" "e2e-r3-A-$$" "hand://cc-core" 10)"
CLAIM_B="$(observe_claim "$R_PROJECT" "claude-code" "e2e-r3-B-$$" "hand://cc-core" 10)"
echo "$CLAIM_A" > "$OUT/r3_claimA.json"; echo "$CLAIM_B" > "$OUT/r3_claimB.json"
GOT_A="$(echo "$CLAIM_A" | python3 -c "import json,sys; d=json.load(sys.stdin); print(1 if any(c['id']=='$CHILD' and c['board']=='$BOARD' for c in d.get('awaiting',[])) else 0)" 2>/dev/null)"
GOT_B="$(echo "$CLAIM_B" | python3 -c "import json,sys; d=json.load(sys.stdin); print(1 if any(c['id']=='$CHILD' and c['board']=='$BOARD' for c in d.get('awaiting',[])) else 0)" 2>/dev/null)"
a "★ 两次领取里恰好一次拿到(排他性:1 xor 1,不是 0 或 2)" bash -c "[ $((GOT_A + GOT_B)) -eq 1 ]"

WINNER_RUNNER="e2e-r3-A-$$"; WINNER_CLAIM="$CLAIM_A"
if [ "$GOT_B" = 1 ]; then WINNER_RUNNER="e2e-r3-B-$$"; WINNER_CLAIM="$CLAIM_B"; fi
RUN_ID="$(echo "$WINNER_CLAIM" | python3 -c "
import json,sys
d=json.load(sys.stdin)
for c in d.get('awaiting',[]):
    if c['id']=='$CHILD' and c['board']=='$BOARD': print(c['run_id']); break
" 2>/dev/null)"
a "拿到了合法 run_id" bash -c "[ -n '$RUN_ID' ]"

echo "▶ R3b —— 用编造的错误 run_id(真 run_id + 1)提交终态,断言被拒"
BAD_RUN_ID=$((RUN_ID + 1))
BAD_RESULT="$(observe_complete "$CHILD" "$BAD_RUN_ID" "$WINNER_RUNNER" "$BOARD" "$R_PROJECT" done)"
echo "$BAD_RESULT" > "$OUT/r3_bad_signal.json"
a "★ 错误 run_id 被拒(ok!=true 或 stale=true)" \
  bash -c "echo '$BAD_RESULT' | python3 -c \"import json,sys; d=json.load(sys.stdin); print(1 if (d.get('ok') is not True or d.get('stale')) else 0)\" | grep -q 1"

echo "▶ R3c —— 用真 run_id 正常完成一次,再用同一个 run_id 重复提交一次,断言第二次被拒"
GOOD_RESULT="$(observe_complete "$CHILD" "$RUN_ID" "$WINNER_RUNNER" "$BOARD" "$R_PROJECT" done)"
echo "$GOOD_RESULT" > "$OUT/r3_good_signal.json"
a "第一次(真 run_id)正常完成" bash -c "echo '$GOOD_RESULT' | grep -q '\"ok\": *true'"

DUP_RESULT="$(observe_complete "$CHILD" "$RUN_ID" "$WINNER_RUNNER" "$BOARD" "$R_PROJECT" done)"
echo "$DUP_RESULT" > "$OUT/r3_dup_signal.json"
a "★★ 同一个 run_id 重复提交终态被拒(防双跑/迟到重复写)" \
  bash -c "echo '$DUP_RESULT' | python3 -c \"import json,sys; d=json.load(sys.stdin); print(1 if (d.get('ok') is not True or d.get('stale')) else 0)\" | grep -q 1"

rec R3 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" \
  "exclusive=$((GOT_A + GOT_B)) bad_rejected=$(echo "$BAD_RESULT"|grep -c '"ok": *true') dup_rejected=$(echo "$DUP_RESULT"|grep -c '"ok": *true')"

echo "▶ 清场"
[ -n "$BOARD" ] && runner_cleanup_board "$BOARD" "R3 探针清场"
observe_heartbeat "e2e-r3-A-$$" "claude-code" "hand://cc-core" "$R_PROJECT" 0 0 blocked >/dev/null 2>&1 || true
observe_heartbeat "e2e-r3-B-$$" "claude-code" "hand://cc-core" "$R_PROJECT" 0 0 blocked >/dev/null 2>&1 || true

printf '\n== R3 租约 fencing: %s ==\n' "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"
