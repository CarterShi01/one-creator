#!/usr/bin/env bash
# runner/r1-mode-gate.sh — 判据出处:automation-runner.md §19 行2
# "mode-b Hermes Card → 自动Runner永不取得lease"。
#
# 建两张卡:一张 autonomy=mode-a,一张 autonomy=mode-b,都 stage 到 ready。
# 直接调用 work_next(automated=true) 模拟"我是一个 Runner Node 在领活",断言:
# 返回集合只含 mode-a 那张,mode-b 那张永远不出现——即使它已经 ready。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R_ID=r1
# shellcheck disable=SC1091
source "$HERE/lib/runner-common.sh"

RUNNER_ID="e2e-r1-probe-$$"

echo "▶ R1 前置:建一张 mode-a 卡 + 一张 mode-b 卡,都 stage 到 ready"
WID_A="$(producer_workitem "$R_PROJECT" "R1 mode-a probe" "e2e R1" "mode-a" "" 2>"$OUT/r1_wa.log")"
WID_B="$(producer_workitem "$R_PROJECT" "R1 mode-b probe" "e2e R1" "mode-b" "" 2>"$OUT/r1_wb.log")"
a "两张 WorkItem 都建成了" bash -c "[ -n '$WID_A' ] && [ -n '$WID_B' ]"

STAGE_A="$(producer_stage "$R_PROJECT" "$WID_A" "R1 mode-a subtask" dev 2>"$OUT/r1_sa.log")"
STAGE_B="$(producer_stage "$R_PROJECT" "$WID_B" "R1 mode-b subtask" dev 2>"$OUT/r1_sb.log")"
BOARD_A="$(echo "$STAGE_A" | awk '{print $1}')"; CHILD_A="$(echo "$STAGE_A" | awk '{print $3}')"
BOARD_B="$(echo "$STAGE_B" | awk '{print $1}')"; CHILD_B="$(echo "$STAGE_B" | awk '{print $3}')"
a "两张子卡都进了 ready(stage 成功)" bash -c "[ -n '$CHILD_A' ] && [ -n '$CHILD_B' ]"

echo "▶ R1 —— work_next(automated=true) 模拟一次 Runner 领活"
observe_heartbeat "$RUNNER_ID" "claude-code" "hand://cc-core" "$R_PROJECT" 1 0 ok \
  >"$OUT/r1_heartbeat.json"
CLAIM="$(observe_claim "$R_PROJECT" "claude-code" "$RUNNER_ID" "hand://cc-core" 20)"
echo "$CLAIM" > "$OUT/r1_claim.json"

# ★ card id 是板内局部编号(每块板都有自己的 TASK-1/TASK-2),不是全局唯一——必须连 board 一起配对,
#   否则别的板上恰好也叫 TASK-2 的卡会造成假阳性/假阴性(R1 首跑就在这上面栽过一次)。
a "★ mode-a 卡出现在领取结果里" \
  bash -c "echo '$CLAIM' | python3 -c \"import json,sys; d=json.load(sys.stdin); print(1 if any(c.get('id')=='$CHILD_A' and c.get('board')=='$BOARD_A' for c in d.get('awaiting',[])) else 0)\" | grep -q 1"
a "★★ mode-b 卡绝不出现在领取结果里(即使已 ready)" \
  bash -c "echo '$CLAIM' | python3 -c \"import json,sys; d=json.load(sys.stdin); print(1 if any(c.get('id')=='$CHILD_B' and c.get('board')=='$BOARD_B' for c in d.get('awaiting',[])) else 0)\" | grep -q 0"
a "响应里 mode_b_or_unset 计数 >= 1(闸生效且可观测,不是静默丢弃)" \
  bash -c "echo '$CLAIM' | python3 -c \"import json,sys; d=json.load(sys.stdin); print(1 if d.get('automation_filtered',{}).get('mode_b_or_unset',0) >= 1 else 0)\" | grep -q 1"

rec R1 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "claim=$CLAIM"

echo "▶ 收尾:释放刚领到的 mode-a 卡的租约(work_signal done),清场两块板"
RUN_ID_A="$(echo "$CLAIM" | python3 -c "
import json,sys
d=json.load(sys.stdin)
for c in d.get('awaiting',[]):
    if c.get('id')=='$CHILD_A' and c.get('board')=='$BOARD_A': print(c.get('run_id')); break
" 2>/dev/null)"
if [ -n "$RUN_ID_A" ]; then
  observe_complete "$CHILD_A" "$RUN_ID_A" "$RUNNER_ID" "$BOARD_A" "$R_PROJECT" done >"$OUT/r1_complete.json" 2>&1
fi
[ -n "$BOARD_A" ] && runner_cleanup_board "$BOARD_A" "R1 探针清场"
[ -n "$BOARD_B" ] && runner_cleanup_board "$BOARD_B" "R1 探针清场"
observe_heartbeat "$RUNNER_ID" "claude-code" "hand://cc-core" "$R_PROJECT" 0 0 blocked \
  >/dev/null 2>&1 || true

printf '\n== R1 mode-a/mode-b 自动化闸: %s ==\n' "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"
