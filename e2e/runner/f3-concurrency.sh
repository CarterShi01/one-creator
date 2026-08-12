#!/usr/bin/env bash
# runner/f3-concurrency.sh — handoff F3.2: three production Nodes execute three
# Cards from the same project concurrently in distinct worktrees.  One exact
# Codex worker subprocess is terminated after all lanes are active; Claude and
# Hermes must finish independently and every production Node must return idle.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R_ID=f3concurrency
# shellcheck disable=SC1091
source "$HERE/lib/runner-common.sh"

RUNNERS=(core-claude-login-01 core-codex-login-01 hermes-core-01)
HANDS=(hand://cc-core hand://codex-core hand://hermes-core)
ROLES=(dev dev-codex personal-assistant)
LANES=(claude codex hermes)
DELAYS=(60 120 60)
STAMP="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

echo "▶ F3.2 前置:三个正式 Node 必须 online/health=ok/active=0"
NODES="$(mcp_orch work_runner_nodes '{}' 2>/dev/null)"
PREFLIGHT="$(echo "$NODES" | python3 -c "
import json,sys
d=json.load(sys.stdin); wanted=set('${RUNNERS[*]}'.split())
rows={n.get('runner_id'): n for n in d.get('nodes',[]) if n.get('runner_id') in wanted}
print(1 if set(rows)==wanted and all(n.get('online') and n.get('health')=='ok'
      and n.get('active')==0 for n in rows.values()) else 0)
" 2>/dev/null)"
if [ "$PREFLIGHT" != "1" ]; then
  echo "SKIP:正式 Node 非 idle/healthy，不打断真实负载"
  rec F3_CONCURRENCY skip "production nodes not idle/healthy"
  exit 0
fi

declare -a WIDS BOARDS CHILDREN MARKERS BODY_FILES
for i in 0 1 2; do
  lane="${LANES[$i]}"; delay="${DELAYS[$i]}"
  marker="f3-concurrency-$lane-$STAMP-$$"
  body="$OUT/f3_${lane}_task.md"
  MARKERS[$i]="$marker"; BODY_FILES[$i]="$body"
  cat > "$body" <<EOF
这是同项目三 Node 并发隔离探针。只执行下面这一条 shell/terminal 命令，等待完成后就结束：

\`sleep $delay && printf '%s\\n' '$marker' >> e2e/runner/CANARY.md\`

只改隔离 worktree 内的 \`e2e/runner/CANARY.md\`，不要改其他文件、不要 commit、不要 push。
不要省略 sleep，也不要在 sleep 结束前提前报告完成。
EOF
  wid="$(producer_workitem "one-creator" "F3 concurrent $lane $STAMP" \
    "same-project concurrent worker isolation" "mode-a" "" "${HANDS[$i]}" \
    2>"$OUT/f3_${lane}_w.log")"
  stage="$(producer_stage "one-creator" "$wid" "F3 concurrent $lane worker" \
    "${ROLES[$i]}" "$body" 2>"$OUT/f3_${lane}_s.log")"
  WIDS[$i]="$wid"; BOARDS[$i]="$(echo "$stage" | awk '{print $1}')"
  CHILDREN[$i]="$(echo "$stage" | awk '{print $3}')"
done
a "三张同项目 Card 都已 stage 到各自 production hand" bash -c \
  "[ -n '${CHILDREN[0]}' ] && [ -n '${CHILDREN[1]}' ] && [ -n '${CHILDREN[2]}' ]"

echo "▶ 观测三个 Node 同时 active（最多 4 分钟）"
SIMULTANEOUS=0
for _ in $(seq 1 48); do
  NODES="$(mcp_orch work_runner_nodes '{}' 2>/dev/null)"
  ACTIVE_VECTOR="$(echo "$NODES" | python3 -c "
import json,sys
d=json.load(sys.stdin); wanted='${RUNNERS[*]}'.split()
rows={n.get('runner_id'):n for n in d.get('nodes',[])}
print(','.join(str((rows.get(r) or {}).get('active',-1)) for r in wanted))
" 2>/dev/null)"
  echo "  $(date +%H:%M:%S) active=$ACTIVE_VECTOR"
  [ "$ACTIVE_VECTOR" = "1,1,1" ] && { SIMULTANEOUS=1; break; }
  sleep 5
done
a "★ 三个真实 Driver 在同一采样窗口同时 active=1" bash -c "[ '$SIMULTANEOUS' = 1 ]"

declare -a EXEC_IDS EXECUTORS WORKSPACES
for i in 0 1 2; do
  raw="$(observe_execution "one-creator" "${BOARDS[$i]}" "${CHILDREN[$i]}")"
  echo "$raw" >"$OUT/f3_${LANES[$i]}_execution_active.json"
  read -r EXEC_IDS[$i] EXECUTORS[$i] WORKSPACES[$i] <<EOF
$(echo "$raw" | python3 -c "
import json,sys
e=json.load(sys.stdin).get('execution') or {}; h=e.get('external_handle') or {}
print(e.get('execution_id',''), e.get('executor',''), h.get('workspace',''))
" 2>/dev/null)
EOF
done
UNIQUE_WS="$(printf '%s\n' "${WORKSPACES[@]}" | sed '/^$/d' | sort -u | wc -l | tr -d ' ')"
a "★★ 三张 Card 有三个不同 execution_id 和三个不同 worktree" bash -c \
  "[ -n '${EXEC_IDS[0]}' ] && [ -n '${EXEC_IDS[1]}' ] && [ -n '${EXEC_IDS[2]}' ] && [ '$UNIQUE_WS' = 3 ]"

echo "▶ 故障注入:只终止本张 Codex Card 的精确 worker PID，不重启 Supervisor"
CODEX_EXEC="$(observe_execution "one-creator" "${BOARDS[1]}" "${CHILDREN[1]}")"
CODEX_PID="$(echo "$CODEX_EXEC" | python3 -c "
import json,sys
h=(json.load(sys.stdin).get('execution') or {}).get('external_handle') or {}
print(h.get('process_pid',''))
" 2>/dev/null)"
PID_SAFE=0
if [ -n "$CODEX_PID" ] && [ -r "/proc/$CODEX_PID/cmdline" ]; then
  CMDLINE="$(tr '\0' ' ' <"/proc/$CODEX_PID/cmdline" 2>/dev/null)"
  case "$CMDLINE" in *codex*exec*) PID_SAFE=1;; esac
fi
a "精确 PID 属于本轮 codex exec 子进程" bash -c "[ '$PID_SAFE' = 1 ]"
if [ "$PID_SAFE" = 1 ]; then
  kill -TERM "$CODEX_PID"
fi

echo "▶ 等三条 Card 各自收敛；Codex 故障不能拖垮 Claude/Hermes"
STATUSES=()
for i in 0 1 2; do
  STATUSES[$i]="$(observe_wait_status "${BOARDS[$i]}" "${CHILDREN[$i]}" \
    'done|blocked|cancelled' 720 10)"
  raw="$(observe_execution "one-creator" "${BOARDS[$i]}" "${CHILDREN[$i]}")"
  echo "$raw" >"$OUT/f3_${LANES[$i]}_execution_terminal.json"
  WORKSPACES[$i]="$(echo "$raw" | python3 -c "
import json,sys
h=(json.load(sys.stdin).get('execution') or {}).get('external_handle') or {}
print(h.get('workspace',''))
" 2>/dev/null)"
  WORKSPACES[$i]="$(host_workspace_path "${WORKSPACES[$i]}")"
done

CLAUDE_MARKER=0; HERMES_MARKER=0; CODEX_MARKER=0
[ -f "${WORKSPACES[0]}/e2e/runner/CANARY.md" ] \
  && grep -qF "${MARKERS[0]}" "${WORKSPACES[0]}/e2e/runner/CANARY.md" && CLAUDE_MARKER=1
[ -f "${WORKSPACES[2]}/e2e/runner/CANARY.md" ] \
  && grep -qF "${MARKERS[2]}" "${WORKSPACES[2]}/e2e/runner/CANARY.md" && HERMES_MARKER=1
[ -f "${WORKSPACES[1]}/e2e/runner/CANARY.md" ] \
  && grep -qF "${MARKERS[1]}" "${WORKSPACES[1]}/e2e/runner/CANARY.md" && CODEX_MARKER=1
a "★★★ Codex worker 失败后 Claude 与 Hermes 仍独立完成并留下各自 marker" bash -c \
  "[ '${STATUSES[0]}' = done ] && [ '${STATUSES[2]}' = done ] && [ '$CLAUDE_MARKER' = 1 ] && [ '$HERMES_MARKER' = 1 ]"
a "★★★★ 故障 lane 没有越过 sleep 写 marker，Card 诚实落 blocked/cancelled" bash -c \
  "[ '$CODEX_MARKER' = 0 ] && echo '${STATUSES[1]}' | grep -qE 'blocked|cancelled'"

echo "▶ 生产参数不变，并等待三个 Node 恢复 idle/healthy"
IDLE_OK=0
for _ in $(seq 1 24); do
  NODES="$(mcp_orch work_runner_nodes '{}' 2>/dev/null)"
  IDLE_OK="$(echo "$NODES" | python3 -c "
import json,sys
d=json.load(sys.stdin); wanted=set('${RUNNERS[*]}'.split())
rows={n.get('runner_id'):n for n in d.get('nodes',[]) if n.get('runner_id') in wanted}
print(1 if set(rows)==wanted and all(n.get('online') and n.get('health')=='ok'
      and n.get('active')==0 and n.get('capacity')==1 and n.get('renew_errors')==0
      for n in rows.values()) else 0)
" 2>/dev/null)"
  [ "$IDLE_OK" = 1 ] && break
  sleep 5
done
a "★★★★★ 三个正式 Node 回到 capacity=1/active=0/health=ok/renew_errors=0" \
  bash -c "[ '$IDLE_OK' = 1 ]"

rec F3_CONCURRENCY "$([ "$FAILED" -eq 0 ] && echo pass || echo fail)" \
  "simultaneous=$SIMULTANEOUS statuses=${STATUSES[*]} workspaces=$UNIQUE_WS markers=$CLAUDE_MARKER/$CODEX_MARKER/$HERMES_MARKER killed_pid=$CODEX_PID idle=$IDLE_OK"

for i in 0 1 2; do
  case "${STATUSES[$i]}" in done|blocked) :;; *) runner_cleanup_board "${BOARDS[$i]}" "F3 并发探针清场";; esac
done
printf '\n== F3.2 三 Node 真并发/故障隔离: %s ==\n' "$([ "$FAILED" -eq 0 ] && echo 全过 || echo 有失败)"
exit "$FAILED"
