#!/usr/bin/env bash
# runner/r4-hitl-resume.sh — 判据出处:automation-runner.md §19 行7/8 + handoff F2/R4
# "live run 仍在时答复先持久化再 relay/attach;run 已死时同一答复进入冷启动 context,
#  且不重复副作用"。
#
# ## 2026-08-13 这条脚本在建的过程中先撞出一个真 bug,已经修了(见下)
#
# 建卡 → 领取(Zone-0,不经真 Driver)→ `work_signal(blocked, kind=permission, question=...)`
# 模拟一次真实 HITL 请求 → `work_respond` 答复 → 断言:
#   ① 答复先落 Card NOTES(durable-before-live-relay,`relayed.reason` 可读)；
#   ② 冷路径(没有存活 live handle 时)`relayed.attempted=false`，不假装 relay 成功；
#   ③ **`unblocked.ok=true`,卡真的回到可再领的状态**——这条第一次实测时 100% 失败:
#      `respond_pending.py`/`cockpit_api.kanban_unblock` 两条真实调用路径都不传 holder,
#      而 `unblock()` 原实现要求 `_gate` 验证一个租约——可 `block()` 早就把租约释放了,
#      于是 `_gate` 永远看到 `holder=None` 直接拒绝。答完 HITL 问题、点了座舱"放行"都
#      放不出 blocked,是当时**唯二两条真实调用路径 100% 会撞的死结**。已修
#      `kanban_backlog_run.py::unblock()` 改成接管式写(同 `cancel` 的道理:释放
#      在场;安全性来自状态闸,不是不存在的租约),并在
#      `selftest_kanban_run.py` 补了回归([⑨'']);已重启 `brain-mcp-orchestrator`
#      使修复生效。这条 e2e 脚本本身现在验证的正是修完之后的行为。
# ④ 冷启动:一个全新 runner_id 重新领取同一张卡时,`work_context` 里能读到这次问答的
#   历史(NOTES 是卡正文的一部分,冷启动天然带着走,不需要额外搬运)。
#
# ★ 真正的"热路径"(live ACP 会话在场时的即时 relay)只有 Hermes Driver 支持
# (CC/Codex 是每次调用一次性 print/exec,没有可 relay 的常驻会话)。构造一个真实、
# 可控、便宜的 Hermes live-session HITL 场景成本/风险都不小,这条脚本诚实地只覆盖
# **Brain 侧持久化契约**(先存后 relay、cold path 诚实报告未 relay、unblock 真正放行)——
# 这部分对 CC/Codex/Hermes 三条 Driver 都一样,是共同的正确性地基;"活会话真的接上了"
# 留给 R9 那类真跑 Driver 的金丝雀顺带覆盖,不在这里重造。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R_ID=r4
# shellcheck disable=SC1091
source "$HERE/lib/runner-common.sh"

RUNNER_A="e2e-r4-A-$$"
RUNNER_B="e2e-r4-B-$$"

echo "▶ R4 前置:建一张 mode-a ready 卡,用 runner A 直接领取(不经真 Driver)"
WID="$(producer_workitem "$R_PROJECT" "R4 HITL resume probe" "e2e R4" "mode-a" "" "hand://cc-core" 2>"$OUT/r4_w.log")"
STAGE="$(producer_stage "$R_PROJECT" "$WID" "R4 HITL resume subtask" dev 2>"$OUT/r4_s.log")"
BOARD="$(echo "$STAGE" | awk '{print $1}')"; CHILD="$(echo "$STAGE" | awk '{print $3}')"
a "卡 stage 成功" bash -c "[ -n '$CHILD' ]"

observe_heartbeat "$RUNNER_A" "claude-code" "hand://cc-core" "$R_PROJECT" 1 0 ok >"$OUT/r4_hbA.json"
CLAIM="$(observe_claim "$R_PROJECT" "claude-code" "$RUNNER_A" "hand://cc-core" 10)"
echo "$CLAIM" > "$OUT/r4_claim.json"
RUN_ID="$(echo "$CLAIM" | python3 -c "
import json,sys
d=json.load(sys.stdin)
for c in d.get('awaiting',[]):
    if c['id']=='$CHILD' and c['board']=='$BOARD': print(c['run_id']); break
" 2>/dev/null)"
a "runner A 领取成功" bash -c "[ -n '$RUN_ID' ]"

echo "▶ R4a —— 模拟一次真实 permission 请求(kind=permission,带 options)"
REQID="$CHILD:$RUN_ID"
BLOCK_RESULT="$(mcp_orch work_signal "$(python3 -c "
import json,sys
print(json.dumps({
  'task_id':sys.argv[1],'run_id':int(sys.argv[2]),'sig':'blocked','kind':'permission',
  'question':'是否允许执行这次网络请求?','options':[
    {'optionId':'allow_once','name':'仅本次允许','kind':'allow_once'},
    {'optionId':'reject_once','name':'仅本次拒绝','kind':'reject_once'}],
  'reason':'e2e R4 探针','runner_id':sys.argv[3],'board':sys.argv[4],'project':sys.argv[5]}))
" "$CHILD" "$RUN_ID" "$RUNNER_A" "$BOARD" "$R_PROJECT")" 2>&1)"
echo "$BLOCK_RESULT" > "$OUT/r4_block.json"
a "block 请求被接受,拿到 pending_request_id" bash -c "echo '$BLOCK_RESULT' | grep -q pending_request_id"
STATUS_AFTER_BLOCK="$(observe_card_status "$BOARD" "$CHILD")"
a "卡真的转成 blocked 状态(DAG 层面挂起,不是只留个提示)" bash -c "[ '$STATUS_AFTER_BLOCK' = blocked ]"

echo "▶ R4b —— 通过 work_pending 能读到这条待人项"
PENDING="$(mcp_orch work_pending "{\"project\":\"$R_PROJECT\"}" 2>/dev/null)"
a "★ 待人项出现在 work_pending 里(/next 与座舱共用同一队列)" \
  bash -c "echo '$PENDING' | grep -q '\"request_id\": \"$REQID\"'"

echo "▶ R4c —— 答复(work_respond),断言:先持久化、诚实报告未 relay、真的 unblock"
RESPOND="$(mcp_orch work_respond "$(python3 -c "
import json,sys
print(json.dumps({'task_id':sys.argv[1],'request_id':sys.argv[2],'option_id':'allow_once',
  'board':sys.argv[3],'project':sys.argv[4]}))
" "$CHILD" "$REQID" "$BOARD" "$R_PROJECT")" 2>&1)"
echo "$RESPOND" > "$OUT/r4_respond.json"
a "答复成功" bash -c "echo '$RESPOND' | grep -q '\"ok\": *true'"
a "★ 冷路径诚实报告 relay 未尝试(没有存活 live handle 就不假装 relay 成功)" \
  bash -c "echo '$RESPOND' | python3 -c \"import json,sys; d=json.load(sys.stdin); r=d.get('relayed',{}); print(1 if r.get('attempted') is False and r.get('ok') is True else 0)\" | grep -q 1"
a "★★ unblocked.ok=true —— 卡真的放行了(此前 100% no-holder 拒绝的那个 bug)" \
  bash -c "echo '$RESPOND' | python3 -c \"import json,sys; print(1 if json.load(sys.stdin).get('unblocked',{}).get('ok') is True else 0)\" | grep -q 1"
STATUS_AFTER_RESPOND="$(observe_card_status "$BOARD" "$CHILD")"
a "卡状态真的离开了 blocked" bash -c "[ '$STATUS_AFTER_RESPOND' != blocked ]"

echo "▶ R4d —— 冷启动:全新 runner_id(模拟原 Driver 已死、重新起一个)重新领取,验证能读到问答历史"
observe_heartbeat "$RUNNER_B" "claude-code" "hand://cc-core" "$R_PROJECT" 1 0 ok >"$OUT/r4_hbB.json"
CLAIM2="$(observe_claim "$R_PROJECT" "claude-code" "$RUNNER_B" "hand://cc-core" 10)"
echo "$CLAIM2" > "$OUT/r4_claim2.json"
RUN_ID2="$(echo "$CLAIM2" | python3 -c "
import json,sys
d=json.load(sys.stdin)
for c in d.get('awaiting',[]):
    if c['id']=='$CHILD' and c['board']=='$BOARD': print(c['run_id']); break
" 2>/dev/null)"
a "★ 全新 runner_id 真的重新领到了这张卡(不是卡死在原 holder 手里)" bash -c "[ -n '$RUN_ID2' ]"

CONTEXT="$(mcp_orch work_context "$(python3 -c "
import json,sys
print(json.dumps({'task_id':sys.argv[1],'board':sys.argv[2],'project':sys.argv[3]}))
" "$CHILD" "$BOARD" "$R_PROJECT")" 2>/dev/null)"
echo "$CONTEXT" > "$OUT/r4_context2.json"
a "★★★ 冷启动的新 run 能在 work_context 里读到这次问答历史(NOTES 随卡走,不用额外搬运)" \
  bash -c "echo '$CONTEXT' | grep -q '是否允许执行这次网络请求'"

rec R4 "$([ $FAILED -eq 0 ] && echo pass || echo fail)" \
  "block+respond+unblock+cold-reclaim 全链路;详见 r4_*.json"

echo "▶ 收尾"
if [ -n "$RUN_ID2" ]; then
  observe_complete "$CHILD" "$RUN_ID2" "$RUNNER_B" "$BOARD" "$R_PROJECT" done >"$OUT/r4_done.json" 2>&1
fi
observe_heartbeat "$RUNNER_A" "claude-code" "hand://cc-core" "$R_PROJECT" 0 0 blocked >/dev/null 2>&1 || true
observe_heartbeat "$RUNNER_B" "claude-code" "hand://cc-core" "$R_PROJECT" 0 0 blocked >/dev/null 2>&1 || true
[ -n "$BOARD" ] && runner_cleanup_board "$BOARD" "R4 探针清场"

printf '\n== R4 HITL 热冷恢复: %s ==\n' "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"
