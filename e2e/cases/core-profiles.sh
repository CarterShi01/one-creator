#!/usr/bin/env bash
# Surface: core-profiles — native routing accuracy + per-core-role routing + real execution.
# Routing rides native kanban_decompose; we probe it via team_roster(question) + the team-ops gate.
PROBE="${OC_E2E_PROBE:-probe-20.csv}"

CASE CP01 core-profiles brain1 "routing regression gate: native routing >= floor on $PROBE"
tc_CP01() {
  local out; out="$( cd "$REPO_DIR/team/team-ops/routing" && python3 gate.py "$PROBE" 2>&1 )"
  local rc=$?
  if [ "$rc" = 0 ]; then case_pass "routing gate PASS ($(printf '%s' "$out" | tail -c 80 | tr '\n' ' '))"
  elif printf '%s' "$out" | grep -qi "proxy\|connect\|unreachable"; then case_skip "router proxy unreachable: $(printf '%s' "$out" | tail -c 100)"
  else case_fail "routing gate FAIL (rc=$rc): $(printf '%s' "$out" | tail -c 120)"; fi
}

CASE CP02 core-profiles brain1 "score_native classify yields accuracy + confusion on $PROBE"
tc_CP02() {
  local out; out="$( cd "$REPO_DIR/team/team-ops/routing" && python3 score_native.py "$PROBE" 2>&1 )"
  if printf '%s' "$out" | grep -qiE "准确率|accuracy|[0-9]+\.[0-9]+%|[0-9]+%"; then case_pass "score produced accuracy: $(printf '%s' "$out" | grep -oiE '[0-9.]+%' | head -1)"
  else case_skip "score_native unavailable: $(printf '%s' "$out" | tail -c 120)"; fi
}

# Per-core-role routing: team_roster (was consult) must point the task at the right core role.
_route_to() { # _route_to <expected-role> <task>
  local want="$1" task="$2"
  local out; out="$(mcp_orch team_roster "{\"question\":\"这个任务该派给团队里哪个角色(只回角色名+一句话):$task\"}" 2>&1)"
  assert_json_ok "$out" || { CASE_ERR="$CASE_ERR"; return 2; }
  if printf '%s' "$out" | grep -qi "$want"; then return 0; else CASE_ERR="expected '$want', got: $(printf '%s' "$out" | head -c 120)"; return 1; fi
}
CASE CP03 core-profiles brain1 "routing: backend impl + bugfix -> dev"
tc_CP03() { _route_to dev "把 oc-e2e-demo 里 mul() 的乘法 bug 修好并补实现"; case $? in 0) case_pass "routed to dev";; 2) case_skip "team_roster unavailable";; *) case_fail "$CASE_ERR";; esac; }

CASE CP05 core-profiles brain1 "routing: tech selection / interface contract / arch review -> architect"
tc_CP05() { _route_to architect "给这个项目定技术选型和接口契约,做一次架构评审"; case $? in 0) case_pass "routed to architect";; 2) case_skip "team_roster unavailable";; *) case_fail "$CASE_ERR";; esac; }

CASE CP06 core-profiles brain1 "routing: secret/CVE/OWASP review -> security"
tc_CP06() { _route_to security "审一下这次改动有没有泄密、依赖 CVE、OWASP 问题"; case $? in 0) case_pass "routed to security";; 2) case_skip "team_roster unavailable";; *) case_fail "$CASE_ERR";; esac; }

CASE CP08 core-profiles brain1 "routing: 微信小程序前端渲染问题 -> frontend"
# 原蒙文→mongolist:mongolist 已随 monge-ai 解耦从全局 team 删除;改测仍存在的域专家路由(小程序前端→frontend)。
tc_CP08() { _route_to frontend "微信小程序的竖排页面渲染和分享卡片出问题了,排查一下前端"; case $? in 0) case_pass "routed to frontend";; 2) case_skip "team_roster unavailable";; *) case_fail "$CASE_ERR";; esac; }

CASE CP09 core-profiles auto "core leaf roles carry a rich routing surface (description) — no thin descriptions"
tc_CP09() {
  local out; out="$(mcp_orch team_roster '{}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local thin; thin="$(printf '%s' "$out" | jval "[r['name'] for r in d['roles'] if r['name'] in ('dev','qa','architect','security','pm','frontend','devops') and len(r.get('description',''))<28]")"
  if [ "$thin" = "[]" ] || [ -z "$thin" ]; then case_pass "core roles have rich descriptions"
  else case_fail "thin core descriptions: $thin"; fi
}

CASE CP10 core-profiles live "dev core profile EXECUTES: mock fixes the demo bug -> pytest goes green"
tc_CP10() {
  # reset the fixture so the bug is present each run (repeatable/regression)
  ( cd "$DEMO_DIR" && git checkout -- src/calc.py 2>/dev/null )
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
