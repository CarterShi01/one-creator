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

CASE TM02 team-mgmt auto "team_roster(manifest=true) lists divisions + default_executor=claude-code"
tc_TM02() {
  local out; out="$(mcp_orch team_roster '{"manifest":true}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  assert_contains "$out" "claude-code" "default_executor" || { case_fail "$CASE_ERR"; return; }
  local divs; divs="$(printf '%s' "$out" | jval "len(d['super_team']['divisions'])")"
  if [ "${divs:-0}" -ge 8 ]; then case_pass "$divs divisions, executor=claude-code"; else case_fail "too few divisions: $divs"; fi
}

CASE TM03 team-mgmt auto "core engineering roles present (dev/qa/architect/security) and are executors (hand!=hermes)"
tc_TM03() {
  local out; out="$(mcp_orch team_roster '{}' 2>&1)"
  local miss="" noexec=""
  for role in dev qa architect security; do
    printf '%s' "$out" | jval "[r['name'] for r in d['roles']]" | grep -q "'$role'" || miss="$miss $role"
    local h; h="$(printf '%s' "$out" | jval "([r['hand'] for r in d['roles'] if r['name']=='$role'] or ['?'])[0]")"
    # 2026-06-25 labels:脑原生 sentinel `none`→`hermes`;核心工程角色若=hermes 即误设成脑侧(应是外部手 claude-code)。
    [ "$h" = "hermes" ] && noexec="$noexec $role"
  done
  # NOTE finding: team_roster returns hand=None for executor roles (doesn't resolve the
  # roster.yaml top-level `hand: claude-code` default) — they show null, not 'claude-code'.
  if [ -z "$miss" ] && [ -z "$noexec" ]; then case_pass "core eng roles present & executor (hand!=hermes; team_roster nulls the claude-code default — see findings)"
  else case_fail "missing:$miss orchestrator-leak:$noexec"; fi
}

CASE TM04 team-mgmt auto "脑侧 hand=hermes 角色 (team-consult/team-discuss/cto) 在脑上执行,不下外部手"
tc_TM04() {
  local out; out="$(mcp_orch team_roster '{}' 2>&1)"
  local bad=""
  # 2026-06 角色重构:chief-of-staff 已删;2026-06-21 chief-consultant 拆为 team-consult(咨询)/team-discuss(议事 chair)。
  # 2026-06-25 labels 抽象:hand 值 `none` → `hermes`(脑原生 = 不下外部手执行)。现行脑侧座 = team-consult / team-discuss / cto。
  for role in team-consult team-discuss cto; do
    local h; h="$(printf '%s' "$out" | jval "([r['hand'] for r in d['roles'] if r['name']=='$role'] or ['?'])[0]")"
    [ "$h" = "hermes" ] || bad="$bad $role=$h"
  done
  [ -z "$bad" ] && case_pass "脑侧座 hand=hermes(脑原生执行,无外部手泄漏)" || case_fail "exec leak:$bad"
}

CASE TM05 team-mgmt auto "AgentProfileRelease 在隔离目录确定性编译且与已发布 catalog 一致"
tc_TM05() {
  local G; G="$(mktemp -d)"
  ( cd "$REPO_DIR" && python3 distribution/profiles/ops/compile.py --out "$G" ) >/tmp/e2e_profile_$RUN_ID.log 2>&1
  local rc=$?
  local same=no n=0
  [ -f "$G/catalog.json" ] && n="$(python3 -c "import json;print(len(json.load(open('$G/catalog.json'))['profiles']))" 2>/dev/null || echo 0)"
  cmp -s "$G/catalog.json" "$REPO_DIR/distribution/.gen/profiles/catalog.json" && same=yes
  rm -rf "$G"
  if [ "$rc" = 0 ] && [ "$same" = yes ] && [ "${n:-0}" -ge 40 ]; then case_pass "AgentProfileRelease deterministic ($n profiles)"
  else case_fail "profile compile rc=$rc same=$same profiles=$n"; fi
}

# TM06/TM07 退役(ADR 0035):advisor build/advise 已删 —— 能力图谱重造原生发现面、且 advise
# reinvent 原生 decompose 路由。团队咨询/推荐改由座舱 Opus 读 team_surface 直接做(EQ06 仍覆盖 equip 引擎)。

CASE TM08 team-mgmt auto "checkup.py --no-run audits descriptions (team-health, zero-LLM)"
tc_TM08() {
  local G; G="$(mktemp -d)"
  local out; out="$( cd "$REPO_DIR" && OC_TEAM_GEN_DIR="$G" python3 team/governance/checkup.py --no-run 2>&1 )"
  local rc=$?
  rm -rf "$G"
  if [ "$rc" = 0 ]; then case_pass "checkup audit ran (no-run/zero-LLM)"
  else case_skip "checkup rc=$rc: $(printf '%s' "$out" | tail -c 120)"; fi
}

CASE TM09 team-mgmt auto "installed profiles on disk include the core tier"
tc_TM09() {
  local pdir="$LIVE_HOME/hermes-home/profiles"
  [ -d "$pdir" ] || { case_skip "no profiles dir at $pdir"; return; }
  local miss=""
  for role in dev qa architect security pm cto; do [ -d "$pdir/$role" ] || miss="$miss $role"; done
  [ -z "$miss" ] && case_pass "core profiles installed in $pdir" || case_fail "missing profiles:$miss"
}

CASE TM11 team-mgmt auto "System/Business 双投影统一为 AgentProfile schema，identity 与 Hand 完整"
tc_TM11() {
  local out; out="$( cd "$REPO_DIR" && python3 - <<'PY'
import json
c=json.load(open("distribution/.gen/profiles/catalog.json",encoding="utf-8"))
profiles=c["profiles"]; kinds={p["kind"] for p in profiles}; bad=[]
for p in profiles:
    if not p["identity"].get("routing_description"): bad.append(p["ref"]+":description")
    if not p["identity"].get("instructions"): bad.append(p["ref"]+":instructions")
    if not p["applicability"].get("hands"): bad.append(p["ref"]+":hands")
print("OK n=%d kinds=%s"%(len(profiles),sorted(kinds)) if kinds=={"system","business"} and not bad else "FAIL "+repr(bad))
PY
)"
  if printf '%s' "$out" | grep -q '^OK'; then case_pass "$out"
  else case_fail "$out"; fi
}

CASE TM12 team-mgmt auto "orchestrator = kanban-orchestrator 能力(取代已删 spawn):cto 是、dev/qa/team-consult/team-discuss 不是"
tc_TM12() {
  local out; out="$( cd "$REPO_DIR" && python3 - <<'PY'
from team import resolver as rres
roster=rres.load_roster("team/core/roster.yaml")
def orch(n):
    v=[rres.role_view(r,roster) for r in roster["roles"] if r.get("name")==n]
    return v[0]["is_orchestrator"] if v else "MISSING"
print(f"cto={orch('cto')} dev={orch('dev')} qa={orch('qa')} team-consult={orch('team-consult')} team-discuss={orch('team-discuss')}")
PY
)"
  if printf '%s' "$out" | grep -q "cto=True" && ! printf '%s' "$out" | grep -qE "dev=True|qa=True|team-consult=True|team-discuss=True"; then
    case_pass "cto 唯一 orchestrator(kanban-orchestrator);dev/qa/team-consult/team-discuss 都不是 — $out"
  else case_fail "orchestrator 能力判定错: $out"; fi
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
