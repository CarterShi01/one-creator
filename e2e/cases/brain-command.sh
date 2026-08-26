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

CASE BR03 brain-command auto "/brain 声明的只读能力全部存在于当前 capability manifest"
tc_BR03() {
  local manifest="$REPO_DIR/.gen/oc-app-capability-manifest.v2.json"
  [ -f "$manifest" ] || { case_fail "oc-app-capability-manifest.v2.json not found"; return; }
  local found=0
  python3 -c "
import json,sys,yaml
manifest=json.load(open('$manifest',encoding='utf-8'))
body=open('$_br_cmd',encoding='utf-8').read()
front=yaml.safe_load(body.split('---',2)[1])
required=set(front['oc']['requirements']['operations'])
compiled={o.get('ref','') for o in manifest.get('operations',[]) if isinstance(o,dict)}
missing=sorted(required-compiled)
print('required:',len(required),'| missing:',','.join(missing))
sys.exit(1 if missing else 0)
" && case_pass "/brain 的声明能力闭包存在于当前 OC App manifest" \
     || case_fail "/brain 引用了当前 manifest 不存在的能力"
}

CASE BR04 brain-command auto "/brain 核心定位能力可经当前 OC App MCP 路由"
tc_BR04() {
  local out; out="$(mcp_orch architecture/map '{}' 2>&1)"
  if printf '%s' "$out" | grep -qiE 'no root role named|TRANSPORT_ERROR'; then
    case_fail "architecture/map 不可经 OC App MCP 路由"; return
  fi
  case_pass "architecture/map 可经当前 OC App MCP 路由"
}
