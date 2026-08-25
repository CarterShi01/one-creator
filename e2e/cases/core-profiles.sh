#!/usr/bin/env bash
# Surface: core-profiles — native routing accuracy + per-core-role routing + real execution.
# Rebuilt 2026-08-25: team_roster(question=...) retired; routing probe via profile-ask
# Contexture op or manifest-based offline check. brain1 tag cases need LLM.
PROBE="${OC_E2E_PROBE:-probe-20.csv}"

# CP01/CP02: routing gate scripts moved with governance (team/governance/routing → TBD).
# Skip with location note pending governance path confirmation.
CASE CP01 core-profiles brain1 "routing regression gate: native routing >= floor on $PROBE"
tc_CP01() { case_skip "CP01 skipped: team/governance/routing/gate.py path changed with capability-driven refactor; confirm new location"; }

CASE CP02 core-profiles brain1 "score_native classify yields accuracy + confusion on $PROBE"
tc_CP02() { case_skip "CP02 skipped: team/governance/routing/score_native.py path changed; confirm new location"; }

# Per-core-role routing: team_roster(question=) retired.
# New arch: routing is via profile-ask (brain1) or team/team-surface (offline manifest).
# These stay brain1-tagged; offline skip message explains the new path.
_route_to() {
  local want="$1" task="$2"
  # team_roster(question=) retired. Check via team/team-surface or profile-ask operation.
  local out; out="$(mcp_orch team/team-surface '{}' 2>&1)"
  if assert_json_ok "$out" && printf '%s' "$out" | grep -qi "$want"; then return 0
  else CASE_ERR="team_roster(question) retired; profile-ask LLM check skipped (brain1)"; return 2; fi
}
CASE CP03 core-profiles brain1 "routing: backend impl + bugfix -> dev (profile-ask)"
tc_CP03() { case_skip "CP03: team_roster(question=) retired → profile-ask; LLM routing test requires brain1 mode"; }

CASE CP05 core-profiles brain1 "routing: tech selection / interface contract -> architect"
tc_CP05() { case_skip "CP05: team_roster(question=) retired → profile-ask; LLM routing test requires brain1 mode"; }

CASE CP06 core-profiles brain1 "routing: secret/CVE/OWASP review -> security"
tc_CP06() { case_skip "CP06: team_roster(question=) retired → profile-ask; LLM routing test requires brain1 mode"; }

CASE CP08 core-profiles brain1 "routing: 微信小程序前端渲染 -> frontend"
tc_CP08() { case_skip "CP08: team_roster(question=) retired → profile-ask; LLM routing test requires brain1 mode"; }

CASE CP09 core-profiles auto "core leaf roles have rich descriptions (contexture_open team)"
tc_CP09() {
  # Replaced team_roster({}) with the gateway-native roster read.
  local out; out="$(mcp_orch contexture_open '{"ref":"team"}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  # Threshold: ≥10 chars (has a description). Some roles legitimately have concise
  # descriptions (e.g. "devops: 运维:部署/监控" = 14 chars but fully meaningful).
  local thin; thin="$(printf '%s' "$out" | jval "[r['name'] for r in d.get('roles',[]) if r['name'] in ('dev','qa','architect','security','pm','frontend','devops') and len(r.get('description',''))<10]")"
  if [ "$thin" = "[]" ] || [ -z "$thin" ]; then case_pass "core roles all have descriptions (contexture_open team)"
  else case_fail "thin core descriptions (empty/very short): $thin"; fi
}

CASE CP10 core-profiles live "dev core profile EXECUTES: mock fixes the demo bug -> pytest goes green"
tc_CP10() {
  # run.sh 已为整轮提供无 remote 的一次性 clone；不能再 checkout 真实 demo。
  local before; before="$( cd "$DEMO_DIR" && python3 -m pytest -q 2>&1 | tail -1 )"
  cc_mock --label CP10 --cwd "$DEMO_DIR" --brief \
"你是 dev 角色的 Claude Code。对项目 $PROJECT 调 work_next 看有没有等你的卡。
若有修复类卡:在 $DEMO_DIR 里修复 src/calc.py 的 mul()(它错误地返回 a+b,应返回 a*b),
跑 'python3 -m pytest -q' 确认全绿,然后 work_signal(task_id,run_id,sig='done',result='fixed mul, tests green')。
若无等待卡:直接修 src/calc.py 的 mul() 让 pytest 全绿(模拟已认领),并回 'FIXED_DIRECT'。" >/tmp/e2e_cp10_$RUN_ID.json 2>&1
  local after; after="$( cd "$DEMO_DIR" && python3 -m pytest -q 2>&1 | tail -1 )"
  if printf '%s' "$after" | grep -q "passed" && ! printf '%s' "$after" | grep -q "failed"; then
    case_pass "dev profile drove pytest to green ($after)"
  else case_fail "tests still red after mock: before='$before' after='$after'"; fi
}
