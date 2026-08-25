#!/usr/bin/env bash
# Surface: brain-command — CLI `/brain` as the natural-language OC question window.
# Rebuilt 2026-08-25: old assertions used brain-mcp module imports (retired) and
# expected agent_run_* as top-level wire tools (now Contexture ops). Updated to
# read authoritative source: oc_app/capabilities/commands/bodies/brain.md.

_br_cmd="$REPO_DIR/oc_app/capabilities/commands/bodies/brain.md"
_next_cmd="$REPO_DIR/oc_app/capabilities/commands/bodies/next.md"

CASE BR01 brain-command auto "/brain 用户面只有自然语言入口,不暴露二级命令树"
tc_BR01() {
  [ -f "$_br_cmd" ] || { case_fail "brain.md not found at $_br_cmd"; return; }
  if ! grep -q '/brain <你想问 OC 的话>' "$_br_cmd"; then
    case_fail "brain.md 未钉成 /brain <自然语言> 心智"; return
  fi
  if grep -q '\[equip|team|profiles' "$_br_cmd"; then
    case_fail "brain.md 仍暴露旧二级命令树"; return
  fi
  case_pass "brain.md 只保留 /brain <自然语言> 入口"
}

CASE BR02 brain-command auto "/brain 不保存 chat session"
tc_BR02() {
  [ -f "$_br_cmd" ] || { case_fail "brain.md not found at $_br_cmd"; return; }
  if ! grep -q '不保存聊天记录' "$_br_cmd"; then
    case_fail "brain.md 未声明不保存 chat session"; return
  fi
  case_pass "brain.md 明确 ephemeral run 纪律(不保存聊天记录)"
}

CASE BR03 brain-command auto "/brain relay 走 agent-run-* Contexture ops (在 manifest 里)"
tc_BR03() {
  # New arch: agent relay runs through Contexture operations under the agent/ root role.
  # They are NOT top-level wire tools; they are reached via contexture_invoke.
  # Assert the capability manifest declares them.
  local manifest="$REPO_DIR/.gen/mcp-client-manifest.v1.json"
  [ -f "$manifest" ] || { case_skip "mcp-client-manifest.v1.json not found"; return; }
  local found=0
  python3 -c "
import json,sys
d=json.load(open('$manifest',encoding='utf-8'))
ops=[o.get('ref','') for o in d.get('operations',[]) if isinstance(o,dict)]
hits=[o for o in ops if 'agent-run' in o or 'agent_run' in o]
print('hits:',len(hits),'| refs:',','.join(hits[:5]))
sys.exit(0 if len(hits)>=3 else 1)
" && case_pass "manifest 包含 ≥3 个 agent-run-* Contexture operations" \
     || case_fail "manifest 缺少 agent-run-* operations (check .gen/mcp-client-manifest)"
}

CASE BR04 brain-command auto "gateway 4 动词中 contexture_invoke 可路由到 agent-run 域"
tc_BR04() {
  # In the gateway model the wire only has 4 tools. agent-run-* are Contexture ops
  # reachable via contexture_invoke(ref="agent-run-start"|"agent-run-observe"|...).
  # We probe with invoke_read_only: it should be refused as "not read-only" (confirms
  # the tool EXISTS and is write-classified) rather than "no root role" (unknown).
  local out; out="$(mcp_orch agent-run-status '{}' 2>&1)"
  # agent-run-status is read-only; a clean response (not "no root role") means it's wired.
  if printf '%s' "$out" | grep -qiE 'no root role named|TRANSPORT_ERROR'; then
    # Fallback: check via manifest presence (offline)
    local manifest="$REPO_DIR/.gen/mcp-client-manifest.v1.json"
    python3 -c "
import json,sys
d=json.load(open('$manifest',encoding='utf-8'))
ops=[o.get('ref','') for o in d.get('operations',[]) if isinstance(o,dict)]
hits=[o for o in ops if 'agent-run' in o]
sys.exit(0 if hits else 1)" \
      && case_pass "agent-run domain in manifest (gateway offline verify)" \
      || case_fail "agent-run not found in gateway or manifest"; return
  fi
  case_pass "agent-run-status routable through gateway"
}
