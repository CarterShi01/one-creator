#!/usr/bin/env bash
# Surface: brain-command — `/brain` opens the live Architecture orientation Skill.

_br_role="$REPO_DIR/oc_app/capabilities/architecture/role.py"
_br_prompt="$REPO_DIR/oc_app/capabilities/commands/declarations.py"

CASE BR01 brain-command auto "/brain 直接打开 Architecture Brain Skill"
tc_BR01() {
  grep -q 'opens="architecture/brain"' "$_br_prompt" \
    && case_pass "/brain 直接打开 architecture/brain" \
    || case_fail "/brain 未打开 architecture/brain"
}

CASE BR02 brain-command auto "/brain 是只读平级定向方法"
tc_BR02() {
  if grep -q 'read-only orientation method, never a master Agent' "$_br_role"; then
    case_pass "Brain 明确只读且不是 master Agent"
  else
    case_fail "Brain 缺少只读平级边界"
  fi
}

CASE BR03 brain-command auto "/brain 的 search/inspect 都存在于发布 manifest"
tc_BR03() {
  local manifest="$REPO_DIR/.gen/oc-app-capability-manifest.v2.json"
  [ -f "$manifest" ] || { case_fail "oc-app-capability-manifest.v2.json not found"; return; }
  local found=0
  python3 -c "
import json,sys
manifest=json.load(open('$manifest',encoding='utf-8'))
required={'architecture/search','architecture/inspect'}
compiled={o.get('contexture_ref','') for o in manifest.get('operations',[]) if isinstance(o,dict)}
missing=sorted(required-compiled)
print('required:',len(required),'| missing:',','.join(missing))
sys.exit(1 if missing else 0)
" && case_pass "/brain 的声明能力闭包存在于当前 OC App manifest" \
     || case_fail "/brain 引用了当前 manifest 不存在的能力"
}

CASE BR04 brain-command auto "/brain 搜索能力可经当前 OC App MCP 路由"
tc_BR04() {
  local out; out="$(mcp_orch architecture/search '{"query":"architecture"}' 2>&1)"
  if printf '%s' "$out" | grep -qiE 'no root role named|TRANSPORT_ERROR'; then
    case_fail "architecture/search 不可经 OC App MCP 路由"; return
  fi
  case_pass "architecture/search 可经当前 OC App MCP 路由"
}
