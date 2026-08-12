#!/usr/bin/env bash
# runner/r5a-lease-renewal-ttl.sh — 判据出处:handoff 2026-08-13-runner-automation-followup
# F1.1 + automation-runner.md §19 行5 "执行超过45分钟 → 显式renew后可正常提交"。
#
# Zone-0(纯 MCP,不占真实 LLM token):领一张探针卡后,在真实 2700s(45min)TTL 窗口内周期性
# work_renew,观察 expires_at 真的被推过原始到期时刻;跨过之后仍能用同一 holder/run_id
# 提交终态。★ 不缩短 OC_WORK_LEASE_SECS 冒充——生产就是 2700s,这条测的就是这个真实值。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R_ID=r5a
# shellcheck disable=SC1091
source "$HERE/lib/runner-common.sh"

RUNNER_ID="e2e-r5a-ttl-$$"
TTL=2700
RENEW_EVERY=280   # < lease_renew_seconds(300)约定,留安全边际

echo "▶ R5a 前置:建一张 mode-a ready 卡,直接领取(不经真 Driver)"
WID="$(producer_workitem "$R_PROJECT" "R5a lease renewal probe" "e2e F1.1" "mode-a" "" 2>"$OUT/r5a_w.log")"
STAGE="$(producer_stage "$R_PROJECT" "$WID" "R5a lease renewal subtask" dev 2>"$OUT/r5a_s.log")"
BOARD="$(echo "$STAGE" | awk '{print $1}')"; CHILD="$(echo "$STAGE" | awk '{print $3}')"
a "卡 stage 成功" bash -c "[ -n '$CHILD' ]"

observe_heartbeat "$RUNNER_ID" "claude-code" "hand://cc-core" "$R_PROJECT" 1 0 ok >"$OUT/r5a_heartbeat.json"
CLAIM="$(observe_claim "$R_PROJECT" "claude-code" "$RUNNER_ID" "hand://cc-core" 10)"
echo "$CLAIM" > "$OUT/r5a_claim.json"
RUN_ID="$(echo "$CLAIM" | python3 -c "
import json,sys
d=json.load(sys.stdin)
for c in d.get('awaiting',[]):
    if c['id']=='$CHILD' and c['board']=='$BOARD': print(c['run_id']); break
" 2>/dev/null)"
a "领取成功,拿到 run_id" bash -c "[ -n '$RUN_ID' ]"

CLAIMED_AT=$(date +%s)
ORIGINAL_EXPIRY=$((CLAIMED_AT + TTL))
echo "▶ R5a —— claimed_at=$(date -d @$CLAIMED_AT +%H:%M:%S) 原始到期≈$(date -d @$ORIGINAL_EXPIRY +%H:%M:%S)(TTL=${TTL}s)"
echo "  每 ${RENEW_EVERY}s work_renew 一次,直到真实墙钟时间跨过原始到期时刻之后再继续一轮"

RENEWALS=0
LAST_EXPIRES=0
while :; do
  sleep "$RENEW_EVERY"
  NOW=$(date +%s)
  R="$(mcp_orch work_renew "$(python3 -c "
import json,sys
print(json.dumps({'task_id':sys.argv[1],'run_id':int(sys.argv[2]),'runner_id':sys.argv[3],'board':sys.argv[4],'project':sys.argv[5]}))
" "$CHILD" "$RUN_ID" "$RUNNER_ID" "$BOARD" "$R_PROJECT")" 2>/dev/null)"
  RENEWALS=$((RENEWALS + 1))
  OK="$(echo "$R" | python3 -c "import json,sys; print(json.load(sys.stdin).get('ok'))" 2>/dev/null)"
  LAST_EXPIRES="$(echo "$R" | python3 -c "import json,sys; print(json.load(sys.stdin).get('expires_at',0))" 2>/dev/null)"
  echo "  [$RENEWALS] $(date +%H:%M:%S) renew ok=$OK new_expires_at=$LAST_EXPIRES"
  if [ "$OK" != "True" ]; then
    echo "  ❌ renew 失败,提前终止(见 evidence)"
    echo "$R" > "$OUT/r5a_renew_failure.json"
    break
  fi
  if [ "$NOW" -gt "$ORIGINAL_EXPIRY" ]; then
    echo "  ★ 墙钟已跨过原始到期时刻,再续一轮确认稳定,然后收尾"
    sleep "$RENEW_EVERY"
    break
  fi
done

a "★ 至少完成一次 renew 且全部 ok=true(无 renew 失败)" bash -c "[ ! -f '$OUT/r5a_renew_failure.json' ]"
a "★★ 墙钟真实跨过了原始 2700s 到期时刻,续租没有中断" bash -c "[ $(date +%s) -gt $ORIGINAL_EXPIRY ]"

echo "▶ 跨过原始 TTL 之后,用同一个 holder/run_id 正常提交终态"
DONE_RESULT="$(observe_complete "$CHILD" "$RUN_ID" "$RUNNER_ID" "$BOARD" "$R_PROJECT" done)"
echo "$DONE_RESULT" > "$OUT/r5a_done.json"
a "★★★ 跨 TTL 后用同一 run_id 仍能正常提交终态(不被误判过期)" \
  bash -c "echo '$DONE_RESULT' | grep -q '\"ok\": *true'"

rec R5A "$([ $FAILED -eq 0 ] && echo pass || echo fail)" \
  "renewals=$RENEWALS elapsed=$(($(date +%s) - CLAIMED_AT))s original_ttl=${TTL}s last_expires_at=$LAST_EXPIRES"

echo "▶ 清场"
observe_heartbeat "$RUNNER_ID" "claude-code" "hand://cc-core" "$R_PROJECT" 0 0 blocked >/dev/null 2>&1 || true
[ -n "$BOARD" ] && runner_cleanup_board "$BOARD" "R5a 探针清场"

printf '\n== R5a 长租约续期跨 TTL: %s ==\n' "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"
