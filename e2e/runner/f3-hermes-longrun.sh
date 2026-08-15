#!/usr/bin/env bash
# runner/f3-hermes-longrun.sh — handoff F3.1:用 hermes-core-01 做一次真实 Gateway run,
# 观察 checkpoint cursor/work_alive/work_renew/Node active/health 与终态回写。
#
# Hermes 是三条 Driver 里唯一走 ACP live session 的(CC/Codex 是一次性 print/exec 批处理)——
# 这条脚本刻意选它,补上 R9(Codex)/R5c(Codex)都没覆盖到的 Gateway 真跑证据。任务本身
# 给了足够的真实思考步骤(读文件→摘要→追加记录),不是靠 sleep 硬凑时长。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R_ID=f3hermes
# shellcheck disable=SC1091
source "$HERE/lib/runner-common.sh"

HERMES_ACTIVE="$(mcp_orch work_runner_nodes '{}' 2>/dev/null | python3 -c "
import json,sys
d=json.load(sys.stdin)
for n in d.get('nodes',[]):
    if n.get('runner_id')=='hermes-core-01': print(n.get('active',-1)); break
" 2>/dev/null)"
if [ "$HERMES_ACTIVE" != "0" ]; then
  echo "SKIP:hermes-core-01 当前 active=$HERMES_ACTIVE,不是 idle,不打断真实负载"
  rec F3HERMES skip "hermes node 不 idle"
  exit 0
fi

STAMP="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
MARKER="f3-hermes-longrun-$STAMP-$$"
BODY_FILE="$OUT/task_body.md"
cat > "$BODY_FILE" <<EOF
这是一条 e2e Runner 轴的 Hermes Gateway 长跑探针,不是真实业务需求。请按顺序做:

1. 读仓库根目录的 \`e2e/runner/CANARY.md\`(不存在就当作空文件),数一下里面已经有
   多少行探针记录(按换行数一下非空行)。
2. 在文件末尾追加一行:\`$MARKER (第 <你数出来的行数+1> 条记录)\`——把 <> 替换成
   你自己数出来的真实数字,不要编造。
3. 用一两句话总结一下这个文件目前大概是什么用途(从已有内容猜,猜不出就如实说猜不出)。

**只改这一个文件**,不要动任何其他文件、不要 git commit、不要 push。第 3 步的总结
写进你的最终回复里就行,不用另外写文件。
EOF

echo "▶ 建一个 mode-a WorkItem,目标 hand://hermes-core(role=personal-assistant)"
WID="$(producer_workitem "one-creator" "F3 Hermes longrun probe $STAMP" "e2e F3.1" "mode-a" "" "hand://hermes-core" 2>"$OUT/w.log")"
STAGE="$(producer_stage "one-creator" "$WID" "F3 Hermes longrun:读+摘要+追加" personal-assistant "$BODY_FILE" 2>"$OUT/s.log")"
BOARD="$(echo "$STAGE" | awk '{print $1}')"; CHILD="$(echo "$STAGE" | awk '{print $3}')"
a "卡 stage 成功" bash -c "[ -n '$CHILD' ]"

echo "▶ 不发任何消息,等生产 Hermes Node 自主发现并领取(最多等 3 分钟)"
CLAIMED="$(observe_wait_execution "one-creator" "$BOARD" "$CHILD" 'starting|running|recovering' 180 10)"
EXEC_ID="$(echo "$CLAIMED" | python3 -c "import json,sys; print((json.load(sys.stdin).get('execution') or {}).get('execution_id',''))" 2>/dev/null)"
a "★ Hermes Node 自主领取,形成 durable execution" bash -c "[ -n '$EXEC_ID' ]"

if [ -n "$EXEC_ID" ]; then
  echo "▶ 观测:cursor 是否推进 + Node active/health 是否如实反映在跑"
  CURSOR_SEEN=""
  ACTIVE_EVER_SEEN=0
  for i in 1 2 3 4 5 6; do
    EXEC_NOW="$(observe_execution "one-creator" "$BOARD" "$CHILD")"
    ST="$(echo "$EXEC_NOW" | python3 -c "import json,sys; print((json.load(sys.stdin).get('execution') or {}).get('state',''))" 2>/dev/null)"
    CUR="$(echo "$EXEC_NOW" | python3 -c "import json,sys; print((json.load(sys.stdin).get('execution') or {}).get('cursor') or '')" 2>/dev/null)"
    NODE_ACTIVE="$(mcp_orch work_runner_nodes '{}' 2>/dev/null | python3 -c "
import json,sys
d=json.load(sys.stdin)
for n in d.get('nodes',[]):
    if n.get('runner_id')=='hermes-core-01': print(n.get('active',-1)); break
" 2>/dev/null)"
    echo "  [$i] $(date +%H:%M:%S) state=$ST cursor=$CUR node_active=$NODE_ACTIVE"
    [ -n "$CUR" ] && CURSOR_SEEN="$CUR"
    [ "${NODE_ACTIVE:-0}" != "0" ] && ACTIVE_EVER_SEEN=1
    [ "$ST" = "terminal" ] && break
    sleep 20
  done
  # ★ 检查"轮询窗口内任意一次看到 active>=1",不是检查循环结束那一刻的最后一次值——
  # 任务跑得比轮询间隔快时,最后一次采样很可能已经落在 terminal/active=0 之后,
  # 拿它当唯一判据会把"确实在跑过"误判成"从没在跑"(首跑就在这上面栽过一次)。
  a "★★ Node active 在执行期间至少有一次如实反映(>=1)" bash -c "[ '$ACTIVE_EVER_SEEN' = '1' ]"
  a "★★★ checkpoint cursor 有真实推进(不是恒为空)" bash -c "[ -n '$CURSOR_SEEN' ]"

  echo "▶ 继续轮询到终态(最多再等 3 分钟)"
  TERMINAL="$(observe_wait_execution "one-creator" "$BOARD" "$CHILD" 'terminal' 180 10)"
  TERM_STATE="$(echo "$TERMINAL" | python3 -c "import json,sys; print((json.load(sys.stdin).get('execution') or {}).get('state',''))" 2>/dev/null)"
  a "★★★★ 收敛到 terminal(Gateway 短跑也走完整生命周期,不是卡死)" bash -c "[ '$TERM_STATE' = terminal ]"

  CARD_STATUS="$(observe_card_status "$BOARD" "$CHILD")"
  echo "  card 终态 = $CARD_STATUS"
  FINAL_EXECUTION="$(observe_execution "one-creator" "$BOARD" "$CHILD")"
  # 保存 Runner authority 的最终事实；Hermes provider/auth 失败时，不能只留下
  # `card_status=blocked` 这种二手结论。Gateway run id（以及尚未被成功 signal
  # acknowledge 清除的 terminal_outcome）来自 durable execution receipt；随后再用
  # 公开 agent_run_observe 留下当时可见的服务端状态/事件。
  printf '%s\n' "$FINAL_EXECUTION" > "$OUT/final-execution.json"
  read -r GATEWAY_RUN_ID TERMINAL_SIG <<EOF
$(echo "$FINAL_EXECUTION" | python3 -c "
import json,sys
e=json.load(sys.stdin).get('execution') or {}
h=e.get('external_handle') or {}
t=h.get('terminal_outcome') or {}
print(h.get('gateway_run_id') or '', t.get('sig') or '')
" 2>/dev/null)
EOF
  if [ -n "$GATEWAY_RUN_ID" ]; then
    mcp_orch agent_run_observe "$(python3 -c \
      "import json,sys;print(json.dumps({'run_id':sys.argv[1]}))" \
      "$GATEWAY_RUN_ID")" > "$OUT/gateway-observe.json" 2> "$OUT/gateway-observe.log" || true
  fi
  WORKSPACE="$(echo "$FINAL_EXECUTION" | python3 -c "
import json,sys
h=(json.load(sys.stdin).get('execution') or {}).get('external_handle') or {}
print(h.get('workspace') or '')
" 2>/dev/null)"
  WORKSPACE="$(host_workspace_path "$WORKSPACE")"
  FILE_HAS_MARKER=0
  if [ -n "$WORKSPACE" ] && [ -f "$WORKSPACE/e2e/runner/CANARY.md" ] \
     && grep -qF "$MARKER" "$WORKSPACE/e2e/runner/CANARY.md" 2>/dev/null; then
    FILE_HAS_MARKER=1
  fi
  a "★★★★★ Hermes 真实完成 Card，不把 provider/auth blocked 记成通过" \
    bash -c "[ '$CARD_STATUS' = done ]"
  a "★★★★★★ 隔离 worktree 中确有本轮 marker，不接受空手 done" \
    bash -c "[ '$FILE_HAS_MARKER' = 1 ]"
  rec F3HERMES "$([ "$FAILED" -eq 0 ] && [ "$TERM_STATE" = terminal ] \
    && [ "$CARD_STATUS" = done ] && [ "$FILE_HAS_MARKER" = 1 ] && echo pass || echo fail)" \
    "execution_id=$EXEC_ID gateway_run_id=$GATEWAY_RUN_ID terminal_sig=$TERMINAL_SIG card_status=$CARD_STATUS cursor_last=$CURSOR_SEEN marker=$FILE_HAS_MARKER workspace=$WORKSPACE"
else
  rec F3HERMES fail "Hermes Node 未在窗口内领取"
fi

echo "▶ 收尾"
[ -n "$BOARD" ] && runner_cleanup_board "$BOARD" "F3 Hermes longrun 证据已落盘,清理测试 WorkItem"

printf '\n== F3.1 Hermes Gateway 长跑: %s ==\n' "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"
