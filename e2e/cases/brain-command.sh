#!/usr/bin/env bash
# Surface: brain-command — CLI `/brain` as the natural-language OC question window.

_br_cmd="$REPO_DIR/team/core/commands/brain.md"
_br_res="$REPO_DIR/team/core/resources.yaml"
_next_cmd="$REPO_DIR/team/core/commands/next.md"

CASE BR01 brain-command auto "/brain 用户面只有自然语言入口,不暴露二级命令树"
tc_BR01() {
  local cmd res
  cmd="$(cat "$_br_cmd" 2>/dev/null)"
  res="$(cat "$_br_res" 2>/dev/null)"
  if ! printf '%s' "$cmd" | grep -q 'argument-hint: "\[自然语言问题\]"'; then
    case_fail "brain.md frontmatter 不是自然语言参数提示"; return
  fi
  if ! printf '%s' "$res" | grep -q 'command: {argument-hint: "\[自然语言问题\]"}'; then
    case_fail "resources.yaml 仍未物化自然语言参数提示"; return
  fi
  if printf '%s\n%s' "$cmd" "$res" | grep -q '\[equip|team|profiles'; then
    case_fail "仍暴露旧 section 命令树([equip|team|profiles...])"; return
  fi
  if ! printf '%s' "$cmd" | grep -q '/brain <你想问 OC 的话>'; then
    case_fail "用户心智没有钉成 /brain <自然语言>"; return
  fi
  if ! printf '%s' "$cmd" | grep -q '不要把 `actions` / `guide` / `model` / `flow` 设计成用户必须学习的二级命令'; then
    case_fail "未明确禁止 actions/guide/model/flow 变成用户要学的二级命令"; return
  fi
  case_pass "只保留 /brain <自然语言>;actions/guide 只是兼容意图"
}

CASE BR02 brain-command auto "/brain 默认经 agent_run_* 交给 Hermes,且不保存 chat session"
tc_BR02() {
  local cmd
  cmd="$(cat "$_br_cmd" 2>/dev/null)"
  for must in 'agent_run_start' 'agent_run_observe' 'agent_run_cancel' 'Gateway 不可达' '不得用本地文档' '不保存聊天记录'; do
    printf '%s' "$cmd" | grep -q "$must" || { case_fail "brain.md 缺少关键纪律:$must"; return; }
  done
  if ! printf '%s' "$cmd" | grep -q '不调用 `session_create` / `session_append_turn`'; then
    case_fail "未钉住 ephemeral run:不得写 L2 chat session"; return
  fi
  case_pass "默认问脑走 agent relay;session_create/append_turn 明确禁止"
}

CASE BR03 brain-command auto "/brain 与 /next 分工:hand 有问脑通天窗,但 /next 仍走 pending inbox"
tc_BR03() {
  local out next
  out="$(cd "$REPO_DIR" && PYTHONPATH=brain-mcp python3 - <<'PY'
import _paths, persona as P
agent = set(P.AGENT_INTENTS)
hand = set(P.HAND_SURFACE)
brain_ask = set(P.BRAIN_ASK_INTENTS)
print("agent_in_hand=", agent <= hand)
print("brain_ask=", ",".join(sorted(brain_ask)))
print("hand_extra=", ",".join(sorted(hand - set(P.INTENTS))))
PY
)"
  if ! printf '%s' "$out" | grep -q 'agent_in_hand= True'; then
    case_fail "HAND_SURFACE 没有完整 agent_run_*: $out"; return
  fi
  if ! printf '%s' "$out" | grep -q 'brain_ask= agent_run_cancel,agent_run_observe,agent_run_start'; then
    case_fail "BRAIN_ASK_INTENTS 不是 start/observe/cancel: $out"; return
  fi
  next="$(cat "$_next_cmd" 2>/dev/null)"
  for must in 'work_pending' 'work_respond' '不要自己调' 'agent_run_\*'; do
    printf '%s' "$next" | grep -q "$must" || { case_fail "/next 未钉住 pending inbox 纪律:$must"; return; }
  done
  case_pass "hand surface 支持 /brain; /next 仍禁止绕过 work_pending/work_respond"
}

CASE BR04 brain-command auto "真实 MCP wire:可达端点必须暴露 agent_run_*;thin 不可达则明示 skip"
tc_BR04() {
  local endpoint="${OC_E2E_EP_THIN_REAL:-http://${OC_TS_IP}:8930/mcp}"
  local tools rc
  tools="$(timeout -s KILL 10 python3 "$E2E_DIR/lib/mcp_call.py" --list "$endpoint" 2>&1)"; rc=$?
  if [ "$rc" != 0 ]; then
    local why
    why="$(printf '%s' "$tools" | grep -oE 'Connection refused|timed out|No route to host|Name or service not known|TRANSPORT_ERROR[^"]*|PROTOCOL_ERROR[^"]*' | head -1)"
    [ -n "$why" ] || why="rc=$rc"
    case_skip "thin endpoint 不可达($endpoint):$why"
    return
  fi
  for must in agent_run_start agent_run_observe agent_run_cancel agent_run_approve agent_run_clarify agent_run_message agent_run_status; do
    printf '%s\n' "$tools" | grep -qx "$must" || { case_fail "wire 缺 $must(endpoint=$endpoint)"; return; }
  done
  case_pass "thin wire 暴露完整 agent_run_*($endpoint)"
}
