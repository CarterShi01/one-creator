#!/usr/bin/env bash
# runner/r9-e2e-canary.sh — 判据出处:automation-runner.md §19 全篇 +
# "2026-08-12 核心机首轮在线回执"。R 轴的金丝雀:把那次一次性人工记录的真实验收,
# 变成一条可重复回归。
#
# 流程:直接经 producer 建一个 mode-a WorkItem(极小、隔离、可验收:在一个专用探针文件
# 追加一行时间戳,不碰任何真实功能代码)——**不发送任何消息、不调用 persona/actor**,
# 纯等生产 Runner Supervisor 自己的 poll 循环发现、领取、执行、完成。
#
# ★ 目标 project 必须是 "one-creator" 本身——生产 3-node 栈(见 work_runner_nodes)只配置了
# 消费这一个项目;这是本条判据唯一必须真花钱、真跑一次 Driver 的原因。风险面已收到最小:
# 探针文件是本条脚本专用、不影响任何真实功能;任务描述里显式禁止 push。
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R_ID=r9
# shellcheck disable=SC1091
source "$HERE/lib/runner-common.sh"

CANARY_FILE="e2e/runner/CANARY.md"
R9_ROLE="${OC_R9_ROLE:-dev-codex}"
R9_HAND_REF="${OC_R9_HAND_REF:-hand://codex-core}"
STAMP="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
MARKER="canary-probe-$STAMP-$$"

BODY_FILE="$OUT/r9_task_body.md"
cat > "$BODY_FILE" <<EOF
这是一条 e2e Runner 轴的自动化金丝雀探针,不是真实业务需求。只做一件事:

在仓库根目录的 \`$CANARY_FILE\` 文件末尾追加一行:

\`\`\`
$MARKER
\`\`\`

如果文件不存在就新建(标题写"# Runner 轴金丝雀探针记录"即可)。**只改这一个文件**,
不要动任何其他文件。保留为隔离 worktree 内的单文件 diff，**不要 commit、不要 push、不要开 PR**——
Codex 的 workspace-write 沙箱刻意保护 Git 元数据，这条卡的验收只看文件内容和本地改动是否存在。
EOF

echo "▶ R9 前置:直接经 MCP 建一个 mode-a WorkItem(project=one-creator,不发任何消息)"
WID="$(producer_workitem "one-creator" "R9 e2e canary $STAMP" "e2e Runner 轴端到端金丝雀" "mode-a" "" "$R9_HAND_REF" 2>"$OUT/r9_w.log")"
a "WorkItem 建成" bash -c "[ -n '$WID' ]"

STAGE="$(producer_stage "one-creator" "$WID" "R9 canary:追加探针行到 $CANARY_FILE" "$R9_ROLE" "$BODY_FILE" 2>"$OUT/r9_s.log")"
BOARD="$(echo "$STAGE" | awk '{print $1}')"; CHILD="$(echo "$STAGE" | awk '{print $3}')"
a "子卡 stage 成功且 ready(交给生产 Runner 自主发现,这里之后完全不再手动 claim)" bash -c "[ -n '$CHILD' ]"
rec R9_STAGED "$([ -n "$CHILD" ] && echo pass || echo fail)" "board=$BOARD child=$CHILD marker=$MARKER"

echo "▶ R9 —— 不发任何消息,纯轮询生产 Runner 自己发现并形成 durable execution(最多等 5 分钟)"
CLAIMED_EXECUTION="$(observe_wait_execution "one-creator" "$BOARD" "$CHILD" \
  'starting|running|recovering|waiting_human|terminal|lost|cancelled' 300 5)"
CLAIMED_STATE="$(echo "$CLAIMED_EXECUTION" | python3 -c \
  "import json,sys;print(((json.load(sys.stdin).get('execution') or {}).get('state') or ''))" 2>/dev/null)"
CLAIMED_RUNNER="$(echo "$CLAIMED_EXECUTION" | python3 -c \
  "import json,sys;print(((json.load(sys.stdin).get('execution') or {}).get('runner_id') or ''))" 2>/dev/null)"
CLAIMED_EXECUTOR="$(echo "$CLAIMED_EXECUTION" | python3 -c \
  "import json,sys;print(((json.load(sys.stdin).get('execution') or {}).get('executor') or ''))" 2>/dev/null)"
a "★ 生产 Runner 自主领取并建立了精确 execution(不是脚本手动 claim)" \
  bash -c "[ -n '$CLAIMED_STATE' ] && [ -n '$CLAIMED_RUNNER' ] && [ '$CLAIMED_EXECUTOR' = codex ]"
rec R9_CLAIMED "$([ -n "$CLAIMED_STATE" ] && [ -n "$CLAIMED_RUNNER" ] && \
  [ "$CLAIMED_EXECUTOR" = codex ] && echo pass || echo fail)" \
  "state=$CLAIMED_STATE runner=$CLAIMED_RUNNER executor=$CLAIMED_EXECUTOR"

echo "▶ 继续轮询到终态(最多再等 10 分钟——真程序化 Driver 一次真实小改动的合理上限)"
TERMINAL_STATUS="$(observe_wait_status "$BOARD" "$CHILD" 'done|blocked|cancelled' 600 15)"
a "★★ 到达终态(done 最好;blocked 说明真跑了但需要人;cancelled 记为异常)" \
  bash -c "echo '$TERMINAL_STATUS' | grep -qE 'done|blocked|cancelled'"
a "★★★ 终态是 done(全自动跑通,不是卡在半路)" bash -c "[ '$TERMINAL_STATUS' = 'done' ]"

echo "▶ 从 Brain execution checkpoint 取隔离 worktree，并核对真实文件证据"
EXECUTION="$(mcp_orch work_execution_get "$(python3 -c "import json,sys;print(json.dumps({'task_id':sys.argv[1],'project':'one-creator','board':sys.argv[2]}))" "$CHILD" "$BOARD")" 2>/dev/null)"
echo "$EXECUTION" >"$OUT/r9_execution.json"
EXEC_STATE="$(echo "$EXECUTION" | python3 -c "import json,sys;print(((json.load(sys.stdin).get('execution') or {}).get('state') or ''))" 2>/dev/null)"
EXECUTOR="$(echo "$EXECUTION" | python3 -c "import json,sys;print(((json.load(sys.stdin).get('execution') or {}).get('executor') or ''))" 2>/dev/null)"
WORKSPACE="$(echo "$EXECUTION" | python3 -c "import json,sys;print(((((json.load(sys.stdin).get('execution') or {}).get('external_handle') or {}).get('workspace')) or ''))" 2>/dev/null)"
FILE_HAS_MARKER=0
if [ -n "$WORKSPACE" ] && [ -f "$WORKSPACE/$CANARY_FILE" ] && grep -qF "$MARKER" "$WORKSPACE/$CANARY_FILE" 2>/dev/null; then
  FILE_HAS_MARKER=1
fi
a "★★★★ execution checkpoint 已到 terminal 且记录了实际 executor/workspace" \
  bash -c "[ '$EXEC_STATE' = terminal ] && [ -n '$EXECUTOR' ] && [ -n '$WORKSPACE' ]"
a "★★★★★ 隔离 worktree 中确有本轮唯一 marker(不是 Driver 空手报 done)" \
  bash -c "[ '$FILE_HAS_MARKER' = 1 ]"

echo "▶ WorkItem 自身是否被 accept"
WI_STATUS="$(mcp_orch workitem_get "$(python3 -c "import json,sys;print(json.dumps({'workitem_ref':'workitem://one-creator/'+sys.argv[1]}))" "$WID")" 2>/dev/null \
  | python3 -c "import json,sys; d=json.load(sys.stdin); print((d.get('workitem') or {}).get('status',''))" 2>/dev/null)"
echo "  WorkItem status = $WI_STATUS"

echo "▶ 证据落盘后终结测试 WorkItem，不能把解锁的 root Card 留给生产 Runner"
[ -n "$BOARD" ] && runner_cleanup_board "$BOARD" "R9 金丝雀证据已落盘,清理测试 WorkItem"
WI_STATUS_AFTER="$(mcp_orch workitem_get "$(python3 -c "import json,sys;print(json.dumps({'workitem_ref':'workitem://one-creator/'+sys.argv[1]}))" "$WID")" 2>/dev/null \
  | python3 -c "import json,sys; d=json.load(sys.stdin); print((d.get('workitem') or {}).get('status',''))" 2>/dev/null)"
a "★★★★★★ 测试 WorkItem 已终结，不残留 active root" \
  bash -c "echo '$WI_STATUS_AFTER' | grep -qE 'accepted|canceled'"

rec R9_TERMINAL "$([ "$FAILED" -eq 0 ] && echo pass || echo fail)" \
  "terminal=$TERMINAL_STATUS execution=$EXEC_STATE executor=$EXECUTOR file_marker_seen=$FILE_HAS_MARKER workitem_before=$WI_STATUS workitem_after=$WI_STATUS_AFTER"

printf '\n== R9 端到端金丝雀: %s (terminal=%s) ==\n' "$([ $FAILED -eq 0 ] && echo 全过 || echo 有失败)" "$TERMINAL_STATUS"
exit "$FAILED"
