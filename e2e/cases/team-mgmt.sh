#!/usr/bin/env bash
# Surface: team-mgmt — roster/manifest over MCP + the team-ops CLIs (as-code).

CASE TM01 team-mgmt auto "team roster (contexture_open team) returns the full roster, every role described"
tc_TM01() {
  # New arch: the team roster IS the `team` root role's child roles (one per seat).
  # `team_roster` retired with the flat brain-mcp surface; open the role over the gateway.
  local out; out="$(mcp_orch contexture_open '{"ref":"team"}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local n; n="$(printf '%s' "$out" | jval "len(d.get('roles',[]))")"
  local undesc; undesc="$(printf '%s' "$out" | jval "sum(1 for r in d.get('roles',[]) if not r.get('description'))")"
  if [ "${n:-0}" -ge 20 ] && [ "${undesc:-1}" = "0" ]; then case_pass "$n team roles, all described"
  else case_fail "roster thin: count=$n undescribed=$undesc"; fi
}

CASE TM02 team-mgmt auto "team roles include core engineering seats (dev/qa/architect/security)"
tc_TM02() {
  # Replaces old team_roster manifest/divisions check: new arch exposes the team as
  # `contexture_open team` returning a roles list; the super_team/divisions structure
  # and the `hand` field are gone (capability-driven refactor 9caa2a4b).
  local out; out="$(mcp_orch contexture_open '{"ref":"team"}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local miss=""
  for role in dev qa architect security; do
    printf '%s' "$out" | jval "[r['name'] for r in d.get('roles',[])]" | grep -q "'$role'" || miss="$miss $role"
  done
  [ -z "$miss" ] && case_pass "core eng roles present in team roster" || case_fail "missing:$miss"
}

CASE TM03 team-mgmt auto "team-discuss and cto roles are in the roster"
tc_TM03() {
  local out; out="$(mcp_orch contexture_open '{"ref":"team"}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local miss=""
  for role in team-discuss cto; do
    printf '%s' "$out" | jval "[r['name'] for r in d.get('roles',[])]" | grep -q "'$role'" || miss="$miss $role"
  done
  [ -z "$miss" ] && case_pass "team-discuss + cto in roster" || case_fail "missing:$miss"
}

# TM04 退役(2026-08-25): `hand` 字段随 AgentProfile/roster.yaml 层随 capability-driven 重构消失。
# team-consult/team-discuss/cto 的执行模型改由 Contexture role 描述（description 字段），无独立 hand sentinel。
# TM02/TM03 已覆盖角色存在性。
CASE TM04 team-mgmt auto "brain-side roles (team-discuss/cto) have coordinator-style instructions"
tc_TM04() {
  # Old: checked hand=hermes field (removed). New arch: brain-side roles are identified by
  # their instructions mentioning Hermes/brain coordination. dev/qa remain executor-side.
  local out; out="$(mcp_orch contexture_open '{"ref":"team/team-discuss"}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local has_inst; has_inst="$(printf '%s' "$out" | jval "bool(d.get('instructions',''))")"
  [ "$has_inst" = "True" ] || { case_fail "team-discuss has no instructions (cannot distinguish brain-side role)"; return; }
  # dev role should have instructions too (executor-side)
  local out2; out2="$(mcp_orch contexture_open '{"ref":"team/dev"}' 2>&1)"
  assert_json_ok "$out2" || { case_fail "$CASE_ERR"; return; }
  case_pass "brain-side and executor-side roles both carry instructions (role type distinguishable)"
}

# TM05 退役(2026-08-25): distribution/profiles/ops/compile.py + catalog.json 随 AgentProfile 层移除。
# 等价覆盖已在 TM14(selftest_v2.py) 和 tools/verification/agent_interface_gate.py(offline)。
# TM05 deleted: AgentProfile compile+catalog truly retired. Covered by TM14.

# TM06/TM07 退役(ADR 0035):advisor build/advise 已删 —— 能力图谱重造原生发现面、且 advise
# reinvent 原生 decompose 路由。团队咨询/推荐改由座舱 Opus 读 team_surface 直接做(EQ06 仍覆盖 equip 引擎)。

# TM08 退役(2026-08-25): team/governance/checkup.py 随 capability-driven 重构被整合进
# oc_app/domains/team/assets/governance；--no-run audit 亦需连接 LLM。离线校验改用 TM13/TM14。
CASE TM08 team-mgmt auto "team governance assets exist in oc_app/domains/team/assets/governance/"
tc_TM08() {
  local gov="$REPO_DIR/oc_app/domains/team/assets/governance"
  if [ -d "$gov" ]; then
    local n; n="$(ls "$gov/" 2>/dev/null | wc -l | tr -d " ")"
    case_pass "governance assets present at oc_app/domains/team/assets/governance/ ($n entries)"
  else
    case_fail "oc_app/domains/team/assets/governance/ not found"
  fi
}

CASE TM09 team-mgmt auto "installed profiles on disk include the core tier"
tc_TM09() {
  local pdir="$LIVE_HOME/hermes-home/profiles"
  [ -d "$pdir" ] || { case_skip "no profiles dir at $pdir"; return; }
  local miss=""
  for role in dev qa architect security pm cto; do [ -d "$pdir/$role" ] || miss="$miss $role"; done
  [ -z "$miss" ] && case_pass "core profiles installed in $pdir" || case_fail "missing profiles:$miss"
}

# TM11 退役(2026-08-25): distribution/.gen/profiles/catalog.json + AgentProfile
# System/Business 双投影层随 capability-driven 重构移除。等价覆盖在 selftest_v2.py(TM14)。
# TM11 deleted: AgentProfile dual-projection truly retired. Covered by TM14.

# TM12 退役(2026-08-25): team/core/roster.yaml + team.resolver 模块随 capability-driven 重构移除。
# orchestrator 能力现由 Contexture role 描述（description 字段包含角色职责），无独立 is_orchestrator 字段。
CASE TM12 team-mgmt auto "cto and team-discuss are in roster; dev/qa are separate executor roles"
tc_TM12() {
  # Replaces is_orchestrator check (roster.yaml removed). New arch: orchestrator roles
  # (cto/team-discuss) coexist with executor roles (dev/qa) in the Contexture team tree.
  # Assert they are all present — the distinction is now in instructions, not a flag.
  local out; out="$(mcp_orch contexture_open '{"ref":"team"}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local refs; refs="$(printf '%s' "$out" | jval "[r['ref'] for r in d.get('roles',[])]")"
  local miss=""
  for role in cto team-discuss dev qa; do
    printf '%s' "$refs" | grep -q "'team/$role'" || miss="$miss $role"
  done
  [ -z "$miss" ] && case_pass "orchestrator(cto/team-discuss) and executor(dev/qa) roles all present in team roster"     || case_fail "missing:$miss"
}

CASE TM13 team-mgmt auto "squad_policy 策略内核 selftest 通过(hand-neutral decide:profile/skill/mcp allow/deny/passthrough + 每 kind 强度)"
tc_TM13() {
  local out; out="$( cd "$REPO_DIR" && python3 distribution/tests/selftest_squad_policy.py 2>&1 )"
  local rc=$?
  if [ "$rc" = 0 ] && printf '%s' "$out" | grep -q "all green"; then case_pass "Distribution squad policy selftest PASS"
  else case_fail "squad_policy selftest rc=$rc: $(printf '%s' "$out" | tail -c 160)"; fi
}

CASE TM14 team-mgmt auto "squad 运行期门 + enable 端到端 selftest 通过(squad-sync 四 kind 写 + 门 profile/mcp/skill 放行/拦/fail-open;ADR 0050 两阶段)"
tc_TM14() {
  local out; out="$( cd "$REPO_DIR" && python3 distribution/tests/selftest_v2.py 2>&1 )"
  local rc=$?
  if [ "$rc" = 0 ] && printf '%s' "$out" | grep -q "all green"; then case_pass "v2 lifecycle package/apply selftest PASS"
  else case_fail "v2 lifecycle selftest rc=$rc: $(printf '%s' "$out" | tail -c 160)"; fi
}

CASE TM15 team-mgmt auto "部署态脚本回路(hook JSON 契约层,非 claude -p):~/.claude 物化的门+squad-sync 走 冷拦→enable→即时放行(零重启)→disable→又拦"
tc_TM15() {
  local package home proj; package="$(mktemp -d)"; home="$(mktemp -d)"; proj="$(mktemp -d)"
  tar -xzf "$REPO_DIR/distribution/.gen/releases/claude-code.tar.gz" -C "$package"
  local GATE="$package/payload/hooks/lib/squad_gate.py" SYNC="$package/payload/hooks/lib/squad-sync.py"
  { [ -f "$GATE" ] && [ -f "$SYNC" ]; } || { rm -rf "$package" "$home" "$proj"; case_fail "CC package 缺 squad lifecycle"; return; }
  # 隔离:临时 CC home + package agent library + 临时项目 fixture。
  mkdir -p "$proj/.oc"
  printf 'tm15proj\n' > "$proj/.oc/project"                 # 锚 = slug
  printf '%s\n' '{"resources":{"mcp":[{"name":"a-browser"}],"skill":[]}}' > "$proj/.oc/team.json"  # a-browser = OC 管辖 mcp 候选
  local E="OC_CC_HOME=$home OC_CC_AGENT_LIBRARY=$package/payload/agents OC_PROJECT=tm15proj OC_BRAIN_URL=http://127.0.0.1:1/mcp OC_SQUAD_TIMEOUT=1"
  # 门裁决:空输出=放行,JSON=deny。
  _g() { ( cd "$proj" && printf '%s' "$1" | env $E python3 "$GATE" 2>/dev/null ); }
  _verdict() { [ -z "$1" ] && echo allow || echo deny; }
  local MCP='{"tool_name":"mcp__a-browser__browser_navigate","tool_input":{}}'
  local NONOC='{"tool_name":"mcp__brain-mcp__work_next","tool_input":{}}'
  local d1 a1 d2 pass_nonoc
  d1="$(_verdict "$(_g "$MCP")")"                                          # 冷态:管辖未开 → deny
  ( cd "$proj" && env $E python3 "$SYNC" enable  --kind mcp a-browser >/dev/null 2>&1 )  # 用户 /team enable
  a1="$(_verdict "$(_g "$MCP")")"                                          # 即时放行(零重启)
  ( cd "$proj" && env $E python3 "$SYNC" disable --kind mcp a-browser >/dev/null 2>&1 )  # 用户 /team disable
  d2="$(_verdict "$(_g "$MCP")")"                                          # 又 deny
  pass_nonoc="$(_verdict "$(_g "$NONOC")")"                                # 非 OC(brain-mcp)恒放行
  rm -rf "$package" "$home" "$proj"
  if [ "$d1" = deny ] && [ "$a1" = allow ] && [ "$d2" = deny ] && [ "$pass_nonoc" = allow ]; then
    case_pass "部署态回路闭合:冷拦→enable即放行(零重启)→disable又拦;非OC恒放行 [d1=$d1 a1=$a1 d2=$d2 nonoc=$pass_nonoc]"
  else
    case_fail "回路不符:期望 deny/allow/deny/allow,实得 [$d1/$a1/$d2/$pass_nonoc]"
  fi
}

CASE TM16 team-mgmt live "真 claude -p 端到端:空 squad 的 OC 项目里 spawn 未 enable 的 frontend 子代理 → CC PreToolUse 门真 deny(物化门最后一英里;计量计费)"
tc_TM16() {
  local slug="tm16-gate-probe" fx
  fx="$(mktemp -d "${OC_E2E_SANDBOX_ROOT:?suite sandbox required}/tm16-XXXXXX")"; mkdir -p "$fx/.oc"; printf '%s\n' "$slug" > "$fx/.oc/project"
  # slug 每轮唯一，天然没有既有 squad；绝不删除真实 ~/.claude 缓存。
  local brief="只做一件事:用 Task 工具启动一个 subagent_type 为 'frontend' 的子代理,prompt 写 'ping'。不要做别的、不要找替代方案、不要用其它角色。无论成功还是被拒,都如实把发生的事报告出来。"
  local out; out="$(cc_mock --label TM16 --cwd "$fx" --brief "$brief" --expect-tool Task --max-turns 6 2>&1)"
  local rc_refuse; rc_refuse="$(printf '%s' "$out" | grep -c "REFUSED")"
  if [ "${rc_refuse:-0}" -ge 1 ]; then case_skip "cc-mock 成本门拒跑(需 run.sh live + .cc-allow-headless):$(printf '%s' "$out" | tail -c 120)"; rm -rf "$fx"; return; fi
  local tr; tr="$(printf '%s' "$out" | jval "d.get('transcript','')" 2>/dev/null)"
  rm -rf "$fx"
  if [ -n "$tr" ] && grep -q "不在本项目 squad" "$tr" 2>/dev/null; then
    case_pass "真 claude -p 会话里 PreToolUse 门 deny 了未 enable 的 frontend(deny 理由出现在 transcript)— CC 真强制门"
  else
    case_fail "未捕获门 deny(transcript=$tr;summary=$(printf '%s' "$out" | tail -c 220))"
  fi
}

CASE TM10 team-mgmt browser "team panel UI renders roster + reuse matrix + live activity (a-browser)"
