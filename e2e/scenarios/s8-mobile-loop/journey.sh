#!/usr/bin/env bash
# ⚠ MIGRATING (2026-08-25): MCP tool names updated to Contexture gateway model.
# Old: recall_board/kanban_*/work_next → New: work-execution/*/workitem/* via contexture_invoke.
# This scenario is operator-driven (COCKPIT/live); auto-runnable steps verified in e2e/cases/.
# S8 journey — 当前 HITL 闭环:direct lease → blocked request → pending/respond
# → cold reacquire → terminal signal。移动端只是同一 pending 真相的另一个 UI，不再依赖
# resident bridge、dispatcher tick 或通知日志来完成状态机。
set -uo pipefail
SCEN=s8
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"

SLUG="oc-e2e-demo"
STATE="$OUT/steps/S8-state.json"

read_state() { python3 -c "import json; print(json.load(open('$STATE')).get('$1',''))" 2>/dev/null; }
write_state() { python3 - "$STATE" "$1" "$2" "$3" <<'PY'
import json, sys
path, board, card, run = sys.argv[1:]
json.dump({"board": board, "card": card, "run_id": run}, open(path, "w"))
PY
}

# ── S8_ENV:现役 HITL 工具面可达 ────────────────────────────────────────────
if want S8_ENV; then
  pending="$(mcp work_pending "{\"project\":\"$SLUG\"}")"
  if python3 -c 'import json,sys; d=json.load(sys.stdin); assert "pending" in d' <<<"$pending" 2>/dev/null; then
    rec S8_ENV pass "work_pending 现役 HITL 读面可达"
  else rec S8_ENV fail "work_pending 不可达:$(head -c 180 <<<"$pending")"; fi
fi

# ── S8_NOTIFY(兼容旧 step 名):直接领取并提出结构化待人项 ──────────────────
if want S8_NOTIFY; then
  cm="$(mcp team_commit "{\"project\":\"$SLUG\",\"goal\":\"S8 HITL probe\",\"subtasks\":[{\"title\":\"S8 direct HITL probe\",\"description\":\"提出一次 permission 待人项后等待回答。\",\"assignee\":\"dev\"}]}")"
  board="$(python3 -c "import json,sys; d=json.load(sys.stdin); print(d.get('board') or (d.get('staged') or [{}])[0].get('board',''))" <<<"$cm" 2>/dev/null)"
  card="$(python3 -c "import json,sys; print((json.load(sys.stdin).get('staged') or [{}])[0].get('id',''))" <<<"$cm" 2>/dev/null)"
  lease="$(mcp work_next "{\"project\":\"$SLUG\",\"board\":\"$board\"}")"
  run="$(python3 -c "import json,sys; d=json.load(sys.stdin); cs=(d.get('cards',d.get('awaiting',d.get('tasks',[]))) or [])+(d.get('leased') or []); print(next((c.get('run_id','') for c in cs if c.get('id')=='$card' and c.get('board','$board')=='$board'),''))" <<<"$lease" 2>/dev/null)"
  if [ -n "$card" ] && [ -n "$board" ] && [ -n "$run" ]; then
    blocked="$(mcp work_signal "$(python3 -c 'import json,sys; print(json.dumps({"task_id":sys.argv[1],"run_id":sys.argv[2],"board":sys.argv[3],"sig":"blocked","kind":"permission","source":"hand","question":"允许 S8 继续完成吗?","options":[{"optionId":"allow_once","name":"允许本次","kind":"allow_once"},{"optionId":"reject_once","name":"拒绝本次","kind":"reject_once"}],"reason":"e2e HITL"},ensure_ascii=False))' "$card" "$run" "$board")")"
    write_state "$board" "$card" "$run"
    if grep -q 'pending_request_id' <<<"$blocked"; then
      rec S8_NOTIFY pass "work_next(run_id=$run)→blocked→结构化 pending；无 bridge/tick"
    else rec S8_NOTIFY fail "blocked 未产生 pending:$(head -c 180 <<<"$blocked")"; fi
  else rec S8_NOTIFY fail "直接领取失败:board=$board card=$card run=$run"; fi
fi

# ── S8_HAPPY(兼容旧 step 名):以共用 work_respond 自动化回答 ───────────────
if want S8_HAPPY; then
  board="$(read_state board)"; card="$(read_state card)"
  pending="$(mcp work_pending "{\"project\":\"$SLUG\"}")"
  rid="$(python3 -c "import json,sys; xs=json.load(sys.stdin).get('pending',[]); print(next((x.get('request_id','') for x in xs if x.get('card')=='$card'),''))" <<<"$pending" 2>/dev/null)"
  option="$(python3 -c "import json,sys; xs=json.load(sys.stdin).get('pending',[]); x=next((x for x in xs if x.get('card')=='$card'),{}); print((x.get('options') or [{}])[0].get('optionId',''))" <<<"$pending" 2>/dev/null)"
  response="$(mcp work_respond "{\"task_id\":\"$card\",\"board\":\"$board\",\"project\":\"$SLUG\",\"request_id\":\"$rid\",\"option_id\":\"$option\"}")"
  lease2="$(mcp work_next "{\"project\":\"$SLUG\",\"board\":\"$board\"}")"
  run2="$(python3 -c "import json,sys; d=json.load(sys.stdin); cs=(d.get('cards',d.get('awaiting',d.get('tasks',[]))) or [])+(d.get('leased') or []); print(next((c.get('run_id','') for c in cs if c.get('id')=='$card' and c.get('board','$board')=='$board'),''))" <<<"$lease2" 2>/dev/null)"
  done_out=""
  [ -n "$run2" ] && done_out="$(mcp work_signal "$(python3 -c 'import json,sys; print(json.dumps({"task_id":sys.argv[1],"run_id":sys.argv[2],"board":sys.argv[3],"sig":"done","result":"S8 resumed","summary":"HITL response persisted and cold run resumed"}))' "$card" "$run2" "$board")")"
  after="$(mcp work_pending "{\"project\":\"$SLUG\"}")"
  left="$(python3 -c "import json,sys; print(sum(1 for x in json.load(sys.stdin).get('pending',[]) if x.get('card')=='$card'))" <<<"$after" 2>/dev/null)"
  if grep -q '"ok": *true' <<<"$response" && grep -q 'terminal' <<<"$done_out" && [ "${left:-1}" = 0 ]; then
    rec S8_HAPPY pass "pending→respond→unblock→new lease($run2)→done；移动 UI 可复用同一接口"
  else rec S8_HAPPY fail "respond/reacquire/done 异常:rid=$rid run2=$run2 left=$left"; fi
fi

# ── S8_CLEANUP:取消任何未终态探针 ─────────────────────────────────────────
if want S8_CLEANUP; then
  board="$(read_state board)"; card="$(read_state card)"
  [ -n "$card" ] && mcp kanban_cancel "{\"task_id\":\"$card\",\"board\":\"$board\",\"reason\":\"S8 cleanup\"}" >/dev/null 2>&1 || true
  clean_ok=1; [ -z "$board" ] || reset_project "$board" "S8 cleanup" || clean_ok=0
  left="$([ -z "$board" ] && echo 0 || reset_project_verify "$board")"
  if [ "$clean_ok" = 1 ] && [ "${left:-1}" = 0 ]; then
    rec S8_CLEANUP pass "S8 WorkItem 子卡与根卡均无非终态残留"
  else rec S8_CLEANUP fail "S8 cleanup failed:left=$left"; fi
fi

echo "== s8 done → $OUT =="
