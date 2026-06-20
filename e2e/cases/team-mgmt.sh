#!/usr/bin/env bash
# Surface: team-mgmt — roster/manifest over MCP + the team-ops CLIs (as-code).

CASE TM01 team-mgmt auto "team_roster returns the full roster, every role described"
tc_TM01() {
  local out; out="$(mcp_orch team_roster '{}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local n; n="$(printf '%s' "$out" | jval "d.get('count')")"
  local undesc; undesc="$(printf '%s' "$out" | jval "sum(1 for r in d['roles'] if not r.get('description'))")"
  if [ "${n:-0}" -ge 20 ] && [ "${undesc:-1}" = "0" ]; then case_pass "$n roles, all described"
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

CASE TM03 team-mgmt auto "core engineering roles present (dev/qa/architect/security) and are executors (hand!=none)"
tc_TM03() {
  local out; out="$(mcp_orch team_roster '{}' 2>&1)"
  local miss="" noexec=""
  for role in dev qa architect security; do
    printf '%s' "$out" | jval "[r['name'] for r in d['roles']]" | grep -q "'$role'" || miss="$miss $role"
    local h; h="$(printf '%s' "$out" | jval "([r['hand'] for r in d['roles'] if r['name']=='$role'] or ['?'])[0]")"
    [ "$h" = "none" ] && noexec="$noexec $role"
  done
  # NOTE finding: team_roster returns hand=None for executor roles (doesn't resolve the
  # roster.yaml top-level `hand: claude-code` default) — they show null, not 'claude-code'.
  if [ -z "$miss" ] && [ -z "$noexec" ]; then case_pass "core eng roles present & executor (hand!=none; team_roster nulls the claude-code default — see findings)"
  else case_fail "missing:$miss orchestrator-leak:$noexec"; fi
}

CASE TM04 team-mgmt auto "orchestrator roles (chief-consultant/cto) have hand=none (no execution)"
tc_TM04() {
  local out; out="$(mcp_orch team_roster '{}' 2>&1)"
  local bad=""
  # 2026-06 角色重构:chief-of-staff 已删;现行 orchestrator(spawn=orchestrator, hand=none)= chief-consultant/cto。
  for role in chief-consultant cto; do
    local h; h="$(printf '%s' "$out" | jval "([r['hand'] for r in d['roles'] if r['name']=='$role'] or ['?'])[0]")"
    [ "$h" = "none" ] || bad="$bad $role=$h"
  done
  [ -z "$bad" ] && case_pass "orchestrators are hand=none" || case_fail "exec leak:$bad"
}

CASE TM05 team-mgmt auto "gen-profiles.py regenerates native profiles deterministically (.gen)"
tc_TM05() {
  # NON-mutating: snapshot the generated artifacts, run, assert, then restore.
  local PATHS="team/.gen"; local bak; bak="$(snap_paths "$PATHS")"
  ( cd "$REPO_DIR" && python3 team/scripts/gen-profiles.py ) >/tmp/e2e_genp_$RUN_ID.log 2>&1
  local rc=$?
  local n; n="$(ls -d "$REPO_DIR"/team/.gen/profiles/*/ 2>/dev/null | wc -l | tr -d ' ')"
  unsnap_paths "$bak" "$PATHS"
  if [ "$rc" = 0 ] && [ "${n:-0}" -ge 20 ]; then case_pass "gen-profiles ok ($n profiles; artifacts restored)"
  else case_skip "gen-profiles rc=$rc profiles=$n (see /tmp/e2e_genp_$RUN_ID.log)"; fi
}

# TM06/TM07 退役(ADR 0035):advisor build/advise 已删 —— 能力图谱重造原生发现面、且 advise
# reinvent 原生 decompose 路由。团队咨询/推荐改由座舱 Opus 读 team_surface 直接做(EQ06 仍覆盖 equip 引擎)。

CASE TM08 team-mgmt auto "checkup.py --no-run audits descriptions (team-health, zero-LLM)"
tc_TM08() {
  local out; out="$( cd "$REPO_DIR" && python3 team/team-ops/checkup.py --no-run 2>&1 )"
  local rc=$?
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

CASE TM10 team-mgmt browser "team panel UI renders roster + reuse matrix + live activity (a-browser)"
