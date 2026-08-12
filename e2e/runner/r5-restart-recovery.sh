#!/usr/bin/env bash
# runner/r5-restart-recovery.sh — 判据出处:automation-runner.md §19 行7"Runner执行中重启"
# + handoff F1.2"Worker运行中lease被取消或run_id被取代"。两段:
#
#   R5b(Zone-0,租约取代)—— 在飞执行被显式取代,旧 run_id 的迟到写必须被 fencing 拒绝,
#     execution 最终收敛,不会继续被当成权威。
#   R5c(真花钱,真重启)—— 把 2026-08-12 "核心机首轮在线回执"里那次人工验证过的
#     "Codex 执行中重启 Runner 进程,靠 checkpoint 接回同一 execution/session"编译成
#     可重复脚本,不重造恢复机制,只验证它。
#
# R5c 只在 core-codex-login-01 当前 idle 时才跑(不打断真实业务负载);负载是极小、
# 隔离、可验收的探针(同 R9 的克制原则),task 描述里显式要求先 sleep 一小段再动手,
# 留出窗口让脚本能在"真的开始执行"和"提交结果"之间完成一次 systemd 重启。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R_ID=r5
# shellcheck disable=SC1091
source "$HERE/lib/runner-common.sh"

echo "▶ R5b —— 租约取代:在飞执行的旧 run_id 迟到写必须被拒(Zone-0)"
WID="$(producer_workitem "$R_PROJECT" "R5b lease supersede probe" "e2e R5b" "mode-a" "" "hand://cc-core" 2>"$OUT/r5b_w.log")"
STAGE="$(producer_stage "$R_PROJECT" "$WID" "R5b lease supersede subtask" dev 2>"$OUT/r5b_s.log")"
BOARD="$(echo "$STAGE" | awk '{print $1}')"; CHILD="$(echo "$STAGE" | awk '{print $3}')"
a "卡 stage 成功" bash -c "[ -n '$CHILD' ]"

RUNNER_OLD="e2e-r5b-old-$$"
observe_heartbeat "$RUNNER_OLD" "claude-code" "hand://cc-core" "$R_PROJECT" 1 0 ok >"$OUT/r5b_hb_old.json"
CLAIM_OLD="$(observe_claim "$R_PROJECT" "claude-code" "$RUNNER_OLD" "hand://cc-core" 10)"
RUN_ID_OLD="$(echo "$CLAIM_OLD" | python3 -c "
import json,sys
d=json.load(sys.stdin)
for c in d.get('awaiting',[]):
    if c['id']=='$CHILD' and c['board']=='$BOARD': print(c['run_id']); break
" 2>/dev/null)"
a "runner-old 领取成功,拿到 run_id" bash -c "[ -n '$RUN_ID_OLD' ]"

echo "  写一个 checkpoint(state=running),模拟这是一次真实在飞执行"
EXEC_ID="exec-e2e-r5b-$$"
mcp_orch work_execution_checkpoint "$(python3 -c "
import json,sys
print(json.dumps({'execution_id':sys.argv[1],'task_id':sys.argv[2],'run_id':int(sys.argv[3]),
  'runner_id':sys.argv[4],'driver':'e2e-probe','executor':'claude-code','state':'running',
  'board':sys.argv[5],'project':sys.argv[6]}))
" "$EXEC_ID" "$CHILD" "$RUN_ID_OLD" "$RUNNER_OLD" "$BOARD" "$R_PROJECT")" >"$OUT/r5b_checkpoint.json" 2>&1

echo "  外部管理员取代:直接 cancel 这张卡(接管动作,模拟'外部取代在飞执行'那一刻)"
observe_cancel "$CHILD" "$BOARD" "e2e R5b:外部取代在飞执行" >"$OUT/r5b_cancel.json" 2>&1
a "取代动作成功" bash -c "grep -q '\"ok\": *true' '$OUT/r5b_cancel.json'"

echo "  ★ 旧 run_id 的迟到 work_alive 必须说不再 alive"
ALIVE="$(mcp_orch work_alive "$(python3 -c "
import json,sys
print(json.dumps({'task_id':sys.argv[1],'run_id':int(sys.argv[2]),'board':sys.argv[3],'project':sys.argv[4]}))
" "$CHILD" "$RUN_ID_OLD" "$BOARD" "$R_PROJECT")" 2>/dev/null)"
echo "$ALIVE" > "$OUT/r5b_alive.json"
a "★ 取代之后旧 run_id 的 work_alive=false(Supervisor 据此该 cancel Driver)" \
  bash -c "echo '$ALIVE' | grep -q '\"alive\": *false'"

echo "  ★★ 旧 run_id 的迟到终态写必须被拒(不会被当成权威完成)"
LATE_DONE="$(observe_complete "$CHILD" "$RUN_ID_OLD" "$RUNNER_OLD" "$BOARD" "$R_PROJECT" done)"
echo "$LATE_DONE" > "$OUT/r5b_late_done.json"
a "★★ 旧 run_id 迟到 done 被拒(execution 不会静默收敛成这条假终态)" \
  bash -c "echo '$LATE_DONE' | python3 -c \"import json,sys; d=json.load(sys.stdin); print(1 if (d.get('ok') is not True or d.get('stale')) else 0)\" | grep -q 1"

rec R5B "$([ $FAILED -eq 0 ] && echo pass || echo fail)" "lease supersede fencing 全链路"
runner_cleanup_board "$BOARD" "R5b 探针清场"

# ── R5c:真重启(视当前 codex node 是否 idle 决定跑不跑)────────────────────────
echo
echo "▶ R5c —— 真实 Runner 进程重启中恢复(需要 core-codex-login-01 当前 idle)"
CODEX_ACTIVE="$(mcp_orch work_runner_nodes '{}' 2>/dev/null | python3 -c "
import json,sys
d=json.load(sys.stdin)
for n in d.get('nodes',[]):
    if n.get('runner_id')=='core-codex-login-01':
        print(n.get('active',-1)); break
" 2>/dev/null)"
if [ "$CODEX_ACTIVE" != "0" ]; then
  echo "SKIP R5c:core-codex-login-01 当前 active=$CODEX_ACTIVE(不是 0),不打断真实负载"
  rec R5C skip "codex node 不 idle(active=$CODEX_ACTIVE),本轮不跑真重启"
  printf '\n== R5 lease 取代/重启: R5b=%s R5c=skip ==\n' "$([ $FAILED -eq 0 ] && echo pass || echo fail)"
  exit "$FAILED"
fi

R5C_STAMP="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
R5C_MARKER="r5c-restart-probe-$R5C_STAMP-$$"
BODY_FILE="$OUT/r5c_task_body.md"
cat > "$BODY_FILE" <<EOF
这是一条 e2e Runner 轴的重启恢复探针,不是真实业务需求。

第一步:先 sleep 20 秒(用 bash \`sleep 20\`),不做任何文件改动。
第二步:sleep 结束后,在仓库根目录的 \`e2e/runner/CANARY.md\` 文件末尾追加一行:

\`\`\`
$R5C_MARKER
\`\`\`

如果文件不存在就新建。**只改这一个文件**,不要动任何其他文件。改完在本地 commit 一下,
**不要 push、不要开 PR**。第一步的 sleep 是故意的,给外部系统一个观察在飞执行的窗口。
EOF

WID2="$(producer_workitem "one-creator" "R5c restart recovery probe" "e2e R5c" "mode-a" "" "hand://codex-core" 2>"$OUT/r5c_w.log")"
STAGE2="$(producer_stage "one-creator" "$WID2" "R5c restart probe:sleep 后追加探针行" dev-codex "$BODY_FILE" 2>"$OUT/r5c_s.log")"
BOARD2="$(echo "$STAGE2" | awk '{print $1}')"; CHILD2="$(echo "$STAGE2" | awk '{print $3}')"
a "R5c 卡 stage 成功" bash -c "[ -n '$CHILD2' ]"

echo "  不发任何消息,等生产 Codex Node 自主发现并领取(最多等 3 分钟)"
CLAIMED="$(observe_wait_execution "one-creator" "$BOARD2" "$CHILD2" 'starting|running|recovering' 180 10)"
FIRST_EXEC_ID="$(echo "$CLAIMED" | python3 -c "import json,sys; print((json.load(sys.stdin).get('execution') or {}).get('execution_id',''))" 2>/dev/null)"
a "★ Codex Node 自主领取,形成 durable execution" bash -c "[ -n '$FIRST_EXEC_ID' ]"

if [ -n "$FIRST_EXEC_ID" ]; then
  echo "  ★★ 执行中重启 oc-run@codex(真实 Runner 进程重启,不是模拟)"
  systemctl --user restart oc-run@codex 2>"$OUT/r5c_restart.log"
  sleep 5
  a "重启后 systemd 服务重新 active" bash -c "systemctl --user is-active oc-run@codex | grep -q active"

  echo "  继续轮询到终态(最多再等 5 分钟)"
  TERMINAL="$(observe_wait_execution "one-creator" "$BOARD2" "$CHILD2" 'terminal' 300 10)"
  TERM_STATE="$(echo "$TERMINAL" | python3 -c "import json,sys; print((json.load(sys.stdin).get('execution') or {}).get('state',''))" 2>/dev/null)"
  a "★★★ 重启后仍收敛到 terminal(依据 checkpoint attach/冷恢复,不静默丢失)" bash -c "[ '$TERM_STATE' = terminal ]"

  FINAL_EXEC_ID="$(echo "$TERMINAL" | python3 -c "import json,sys; print((json.load(sys.stdin).get('execution') or {}).get('execution_id',''))" 2>/dev/null)"
  a "★★★★ 同一个 execution_id(不是重启后凭空开了第二条无关记录)" \
    bash -c "[ '$FINAL_EXEC_ID' = '$FIRST_EXEC_ID' ]"

  CARD_STATUS="$(observe_card_status "$BOARD2" "$CHILD2")"
  echo "  card 终态 = $CARD_STATUS"
  rec R5C "$([ "$TERM_STATE" = terminal ] && echo pass || echo fail)" \
    "execution_id 稳定=$FIRST_EXEC_ID card_status=$CARD_STATUS(重启:oc-run@codex 于领取后立即重启)"
else
  rec R5C fail "Codex Node 未在窗口内领取,跳过重启环节"
fi

if [ "$CARD_STATUS" != "done" ] && [ "$CARD_STATUS" != "blocked" ]; then
  runner_cleanup_board "$BOARD2" "R5c 未正常收尾,回退清理"
fi

printf '\n== R5 lease 取代/重启: %s ==\n' "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"
