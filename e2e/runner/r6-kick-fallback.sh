#!/usr/bin/env bash
# runner/r6-kick-fallback.sh — 判据出处:automation-runner.md §19 行10 "kick丢失 → poll兜底最终仍会执行"。
#
# `work_runner_kick` 是**独立、可选**的 MCP 工具(实测确认:`team_commit`/`workitem_create`
# 内部代码里都没有调用它 —— grep 遍 domains/ 找不到第二处调用点,只有 work_api.py 自己的
# 工具定义),不是落图路径自动触发的一部分。这意味着 R0-R4 这些脚本从建立以来**从未调用过
# 一次 kick**,而它们的 `observe_claim`(直接调 `work_next`,等价于一次 Runner 的 poll)
# 全部成功找到了刚 stage 的卡 —— 这本身就是 R6 判据在实测里持续成立的证据。R9 更进一步:
# 真实生产 Runner Supervisor 在完全没有收到任何 kick 的情况下,靠自己的 poll 循环自主发现
# 并领取了金丝雀卡。
#
# 本脚本把这条判据钉成一条独立、显式、可重复的 Zone-0 回归(不需要再花一次真 Driver 的钱
# 去重复证明 R9 已经证明过的事):
#   ① 静态断言:producer.sh 里确实没有调用 work_runner_kick(不是"恰好没测到")；
#   ② 动态断言:stage 一张新卡,**明确不调用任何 kick**,短暂延迟后一次 `work_next`
#      (等价一次 Runner 的 poll 循环)照样能发现并领取它。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R_ID=r6
# shellcheck disable=SC1091
source "$HERE/lib/runner-common.sh"

RUNNER_ID="e2e-r6-poll-$$"

echo "▶ R6a —— 静态断言:producer.sh 真的没有调用 work_runner_kick"
a "producer.sh 全文不含 work_runner_kick 调用" \
  bash -c "! grep -q 'work_runner_kick' '$RUNNER_DIR/lib/producer.sh'"

echo "▶ R6b 前置:建一张 mode-a ready 卡(全程不调用任何 kick)"
WID="$(producer_workitem "$R_PROJECT" "R6 kick fallback probe" "e2e R6" "mode-a" "" "hand://cc-core" 2>"$OUT/r6_w.log")"
STAGE="$(producer_stage "$R_PROJECT" "$WID" "R6 kick fallback subtask" dev 2>"$OUT/r6_s.log")"
BOARD="$(echo "$STAGE" | awk '{print $1}')"; CHILD="$(echo "$STAGE" | awk '{print $3}')"
a "卡 stage 成功(stage 全过程未调 kick)" bash -c "[ -n '$CHILD' ]"

echo "▶ R6c —— 短暂延迟(模拟'错过了本该有的 kick 这个降延迟窗口'),然后一次 poll 等价调用"
sleep 5
observe_heartbeat "$RUNNER_ID" "claude-code" "hand://cc-core" "$R_PROJECT" 1 0 ok >"$OUT/r6_hb.json"
CLAIM="$(observe_claim "$R_PROJECT" "claude-code" "$RUNNER_ID" "hand://cc-core" 10)"
echo "$CLAIM" > "$OUT/r6_claim.json"
RUN_ID="$(echo "$CLAIM" | python3 -c "
import json,sys
d=json.load(sys.stdin)
for c in d.get('awaiting',[]):
    if c['id']=='$CHILD' and c['board']=='$BOARD': print(c['run_id']); break
" 2>/dev/null)"
a "★★ 没有任何 kick 的情况下,poll 等价调用照样发现并领到了这张卡" bash -c "[ -n '$RUN_ID' ]"

rec R6 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" \
  "静态:producer.sh 无 kick 调用;动态:零 kick 下 poll 等价调用仍发现卡(run_id=$RUN_ID)。" \
  "真实生产 Runner 的等价证据见 R9(2026-08-12 Codex 金丝雀,全程未调 kick,Supervisor 自主 poll 发现)。"

echo "▶ 收尾"
if [ -n "$RUN_ID" ]; then
  observe_complete "$CHILD" "$RUN_ID" "$RUNNER_ID" "$BOARD" "$R_PROJECT" done >"$OUT/r6_done.json" 2>&1
fi
observe_heartbeat "$RUNNER_ID" "claude-code" "hand://cc-core" "$R_PROJECT" 0 0 blocked >/dev/null 2>&1 || true
[ -n "$BOARD" ] && runner_cleanup_board "$BOARD" "R6 探针清场"

printf '\n== R6 kick 丢失 poll 兜底: %s ==\n' "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"
