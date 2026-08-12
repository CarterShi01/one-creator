#!/usr/bin/env bash
# runner/r8-driver-degrade.sh — 判据出处:automation-runner.md §19 行12/13
# "Hermes Driver离线 → 不领取新卡;其他健康Driver lane不受影响" +
# "CC/Codex Driver未配置 → 领卡前明确unavailable,不回落模拟TUI"。
#
# Zone-0(纯心跳 + work_next,不占真实 LLM token):同一个 hand_ref 下注册两个伪 Node——
# 一个显式 health=blocked/capacity=0(模拟 Driver 不可达/未配置),一个 health=ok/capacity=1。
# 断言:不健康的那个 claim 前就被过滤(routing_filtered.no_schedulable_node),不静默
# 领走也不假装成功;健康的那个完全不受影响,照常领到卡。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R_ID=r8
# shellcheck disable=SC1091
source "$HERE/lib/runner-common.sh"

UNHEALTHY_ID="e2e-r8-unhealthy-$$"
HEALTHY_ID="e2e-r8-healthy-$$"

echo "▶ R8 前置:建一张 mode-a ready 卡"
WID="$(producer_workitem "$R_PROJECT" "R8 driver degrade probe" "e2e R8" "mode-a" "" "hand://cc-core" 2>"$OUT/r8_w.log")"
STAGE="$(producer_stage "$R_PROJECT" "$WID" "R8 driver degrade subtask" dev 2>"$OUT/r8_s.log")"
BOARD="$(echo "$STAGE" | awk '{print $1}')"; CHILD="$(echo "$STAGE" | awk '{print $3}')"
a "卡 stage 成功" bash -c "[ -n '$CHILD' ]"

echo "▶ R8a —— 注册一个不健康的伪 Node(health=blocked, capacity=0),模拟 Driver 未配置/不可达"
observe_heartbeat "$UNHEALTHY_ID" "claude-code" "hand://cc-core" "$R_PROJECT" 0 0 blocked >"$OUT/r8_hb_unhealthy.json"
CLAIM_UNHEALTHY="$(observe_claim "$R_PROJECT" "claude-code" "$UNHEALTHY_ID" "hand://cc-core" 10)"
echo "$CLAIM_UNHEALTHY" > "$OUT/r8_claim_unhealthy.json"
COUNT_UNHEALTHY="$(echo "$CLAIM_UNHEALTHY" | python3 -c "import json,sys; print(json.load(sys.stdin).get('count',-1))" 2>/dev/null)"
a "★ 不健康的 Node claim 前就被拦下(count=0,不是领到了又装作没做)" bash -c "[ '$COUNT_UNHEALTHY' = '0' ]"
# routing_filtered 两个计数器都算数:`no_schedulable_node`(压根没有任何节点可调度)
# 或 `runner_not_schedulable`(这个具体 runner_id 不可调度,但可能有更高层级的节点存在——
# 比如真实生产 cc-core 恰好在线——于是走 higher_tier_selected)。两者都是"明确报出、
# 不是静默空集合"的证据,不该只认一个而误判另一个是失败。
a "★★ 明确报出 no_schedulable_node 或 runner_not_schedulable,不是静默空集合" \
  bash -c "echo '$CLAIM_UNHEALTHY' | python3 -c \"
import json,sys
d = json.load(sys.stdin).get('routing_filtered', {})
print(1 if (d.get('no_schedulable_node', 0) >= 1 or d.get('runner_not_schedulable', 0) >= 1) else 0)
\" | grep -q 1"

echo "▶ R8b —— 同一张卡,另一个健康的伪 Node(health=ok, capacity=1)——其他健康 lane 不受影响"
observe_heartbeat "$HEALTHY_ID" "claude-code" "hand://cc-core" "$R_PROJECT" 1 0 ok >"$OUT/r8_hb_healthy.json"
CLAIM_HEALTHY="$(observe_claim "$R_PROJECT" "claude-code" "$HEALTHY_ID" "hand://cc-core" 10)"
echo "$CLAIM_HEALTHY" > "$OUT/r8_claim_healthy.json"
COUNT_HEALTHY="$(echo "$CLAIM_HEALTHY" | python3 -c "import json,sys; print(json.load(sys.stdin).get('count',-1))" 2>/dev/null)"
RUN_ID="$(echo "$CLAIM_HEALTHY" | python3 -c "
import json,sys
d=json.load(sys.stdin)
for c in d.get('awaiting',[]):
    if c['id']=='$CHILD' and c['board']=='$BOARD': print(c['run_id']); break
" 2>/dev/null)"
a "★★★ 健康 Node 完全不受另一个不健康 Node 影响,照常领到卡" bash -c "[ '$COUNT_HEALTHY' = '1' ] && [ -n '$RUN_ID' ]"

rec R8 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" \
  "unhealthy count=$COUNT_UNHEALTHY healthy count=$COUNT_HEALTHY"

echo "▶ 收尾"
if [ -n "$RUN_ID" ]; then
  observe_complete "$CHILD" "$RUN_ID" "$HEALTHY_ID" "$BOARD" "$R_PROJECT" done >"$OUT/r8_done.json" 2>&1
fi
observe_heartbeat "$UNHEALTHY_ID" "claude-code" "hand://cc-core" "$R_PROJECT" 0 0 blocked >/dev/null 2>&1 || true
observe_heartbeat "$HEALTHY_ID" "claude-code" "hand://cc-core" "$R_PROJECT" 0 0 blocked >/dev/null 2>&1 || true
[ -n "$BOARD" ] && runner_cleanup_board "$BOARD" "R8 探针清场"

printf '\n== R8 Driver 降级 fail-closed: %s ==\n' "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"
