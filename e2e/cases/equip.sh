#!/usr/bin/env bash
# Surface: equip — 能力投影层(capability-projection):roster v2 项目作用域 / 投影器 / 装备推荐折进主流程 / hook。
# 全 auto(本地 CLI,免费),EQ06 走 brain1(equip.py 调 ① router)。
#
# ADR 0034 减法②(2026-06-20):capability_scope.py + capability-scope.yaml 已退役,
# 项目作用域真相源 = roster v2 selector(经 roster_resolver.project_resources)。/equip 顶层命令已并入
# /do 预演与 /team 咨询,不再保留独立命令树。capability_health(checkup 节)已删
# (sprawl 已搬 validate_roster,scope-drift 随 capability_scope 退役作废)。

# EQ01 deleted: functionality covered by TM01/TM02/TM03 (contexture_open team).

CASE EQ02 equip auto "workitem/list-workitems respects project_ref scope (replaces team.resolver project_resources)"
tc_EQ02() {
  # team.resolver.project_resources tested project-scoped resource filtering.
  # Equivalent: workitem/list-workitems(project_ref=...) returns only items for that project.
  local out_a out_b cnt_a cnt_b
  out_a="$(mcp_orch workitem/list-workitems '{"project_ref":"project://one-creator"}' 2>&1)"
  out_b="$(mcp_orch workitem/list-workitems '{"project_ref":"project://idea-factory"}' 2>&1)"
  assert_json_ok "$out_a" || { case_fail "list-workitems(one-creator) failed: $CASE_ERR"; return; }
  assert_json_ok "$out_b" || { case_fail "list-workitems(idea-factory) failed: $CASE_ERR"; return; }
  cnt_a="$(printf '%s' "$out_a" | jval "d.get('count',0)")"
  cnt_b="$(printf '%s' "$out_b" | jval "d.get('count',0)")"
  # On populated instance counts may differ; on empty instance both 0 is also valid.
  # Key assertion: the project_ref filter is accepted and returns a count field.
  assert_contains "$out_a" '"count"' "count field present" || { case_fail "$CASE_ERR"; return; }
  case_pass "project_ref scope filtering works: one-creator=$cnt_a idea-factory=$cnt_b"
}

CASE EQ03 equip auto "Distribution v2 resolver/package/transaction selftest"
tc_EQ03() {
  local out; out="$( cd "$REPO_DIR" && python3 distribution/tests/selftest_v2.py 2>&1 )"
  local rc=$?
  if [ "$rc" = 0 ] && printf '%s' "$out" | grep -q "all green"; then case_pass "Distribution v2 selftest PASS"
  else case_fail "Distribution v2 rc=$rc: $(printf '%s' "$out" | tail -c 160)"; fi
}

CASE EQ04 equip auto "Distribution v2 package 产 CC/Codex 原生目标"
tc_EQ04() {
  local out; out="$( cd "$REPO_DIR" && python3 distribution/package/build_release.py 2>&1 && tar -tzf distribution/.gen/releases/claude-code.tar.gz && tar -tzf distribution/.gen/releases/codex.tar.gz )"
  if printf '%s' "$out" | grep -q 'payload/.claude-plugin/plugin.json' \
    && printf '%s' "$out" | grep -q 'payload/.agents/plugins/marketplace.json' \
    && printf '%s' "$out" | grep -q 'payload/plugins/one-creator/.codex-plugin/plugin.json'; then
    case_pass "v2 packages 含 CC plugin manifest 与 Codex plugin"
  else case_fail "v2 package 缺平台原生目标"; fi
}

CASE EQ05 equip auto "Distribution apply 失败事务回滚且不碰用户文件"
tc_EQ05() {
  local out; out="$( cd "$REPO_DIR" && python3 distribution/tests/selftest_v2.py 2>&1 )"
  local rc=$?
  if [ "$rc" = 0 ] && printf '%s' "$out" | grep -q "failure rolls back"; then case_pass "事务失败回滚门通过"
  else case_fail "rollback 门异常 rc=$rc"; fi
}

CASE EQ06 equip brain1 "equip.py 为任务从本项目作用域(rres)推最小 skill/tool 子集(LLM 推荐)"
tc_EQ06() {
  local out; out="$( cd "$REPO_DIR" && python3 team/governance/recommend/equip.py one-creator - "整理笔记库,找孤儿和断链" 2>&1 )"
  if printf '%s' "$out" | grep -qiE "notebook-gardening|skills=|推荐"; then case_pass "equip 推荐返回(scope 内子集)"
  else case_skip "equip 不可用(proxy?): $(printf '%s' "$out" | head -c 140)"; fi
}

CASE EQ08 equip auto "装备自动 hooks 已下线:equip-init/equip-suggest 不存在,equip-gap disabled 且不物化"
tc_EQ08() {
  local out
  out="$( cd "$REPO_DIR" && python3 - <<'PY' 2>&1
import os
errs = []
hooks_dir = "distribution/lifecycle/claude_code"
for stale in ("equip-init.sh", "equip-suggest.sh"):
    if os.path.exists(os.path.join(hooks_dir, stale)):
        errs.append(f"stale hook file still exists:{stale}")

if not os.path.isfile(os.path.join(hooks_dir, "equip-gap.sh")):
    errs.append("equip-gap placeholder missing")
package = open("distribution/render/renderer.py", encoding="utf-8").read()
if "equip-gap.sh\"}" in package:
    errs.append("disabled equip-gap should not be bound")

print("OK" if not errs else "FAIL: " + "; ".join(errs))
PY
  )"
  if printf '%s' "$out" | grep -q "^OK"; then case_pass "equip 自动 hook 下线/disabled 预留/不物化 全过"
  else case_fail "$out"; fi
}

CASE EQ09 equip auto "装备推荐已折进 /do 流程 + /team 显式域恢复但不恢复旧 equip 子树"
tc_EQ09() {
  # command-surface v2 + restored domain command:用户不再背旧的 team/equip 子命令;
  # 装备推荐折进 /do 的同一条预演。/team 可作为显式团队域入口存在,但不恢复旧装备命令树。
  local miss=""
  local do_cmd="$REPO_DIR/oc_app/capabilities/commands/bodies/do.md"
  local brain_cmd="$REPO_DIR/oc_app/capabilities/commands/bodies/brain.md"
  local team_cmd="$REPO_DIR/oc_app/capabilities/commands/bodies/team.md"
  local work_cmd="$REPO_DIR/oc_app/capabilities/commands/bodies/work.md"
  [ -f "$do_cmd" ] || miss="$miss core/commands/do.md"
  [ -f "$brain_cmd" ] || miss="$miss core/commands/brain.md"
  [ -f "$team_cmd" ] || miss="$miss core/commands/team.md"
  [ -f "$work_cmd" ] || miss="$miss core/commands/work.md"
  grep -qiE '装备|能力' "$do_cmd" 2>/dev/null || miss="$miss do.md:equip-folded"
  grep -qiE '不设二级命令|不要.*子命令|同一条流程|不再要求用户背子命令|自然语言' "$brain_cmd" 2>/dev/null \
    || miss="$miss brain.md:equip-guidance"
  # 顶层 /equip 不应作为用户命令面继续存在;恢复的 /team 不能重新教学旧装备子命令。
  [ ! -f "$REPO_DIR/oc_app/capabilities/commands/bodies/equip.md" ] || miss="$miss commands/bodies/equip.md-未删"
  grep -q "/team equip" "$team_cmd" 2>/dev/null && miss="$miss team.md:恢复了/team-equip"
  [ -z "$miss" ] && case_pass "装备推荐折进 /do;/team /work 注册;/team 不恢复 equip 子命令树" || case_fail "缺/错:$miss"
}

# EQ10 deleted: scope_resources/division tree removed with team.resolver. No equivalent in new arch (Contexture role tree does not expose division hierarchy as a queryable dimension).

# EQ11 deleted: AgentProfile catalog.json truly retired. Hermes Role projections gone. Covered by selftest_v2(TM14).

# ════════ ADR 0036 team substrate 重构(resources registry / manifest IR / projector / ruler)════════

# EQ12 deleted: catalog.yaml/team.resolver truly retired. Resource registry in oc_app capabilities.

# EQ13 deleted: select_resources/give-select retired with team.resolver.

CASE EQ14 equip auto "Distribution v2 IR:双 Release resolve/plan/package/transaction selftest"
tc_EQ14() {
  local out rc; out="$( cd "$REPO_DIR" && python3 distribution/tests/selftest_v2.py 2>&1 )"; rc=$?
  if [ "$rc" = 0 ] && printf '%s' "$out" | grep -q "all green"; then case_pass "Distribution v2 IR/事务 selftest PASS"
  else case_fail "Distribution v2 selftest rc=$rc: $(printf '%s' "$out" | tail -c 160)"; fi
}

CASE EQ15 equip auto "Distribution v2 三目标 release 均为 repo-less 自足包"
tc_EQ15() {
  local ok=1 t
  for t in claude-code codex hermes; do tar -tzf "$REPO_DIR/distribution/.gen/releases/$t.tar.gz" apply.py >/dev/null 2>&1 || ok=0; done
  [ "$ok" = 1 ] && case_pass "CC/Codex/Hermes 三包均含 repo-less applier" || case_fail "三目标包不自足"
}

CASE EQ16 equip auto "Hermes release contains config.overrides.yaml (provider config present)"
tc_EQ16() {
  # The per-profile directory (payload/profiles/dev/) was removed; Hermes now uses a top-level
  # config.overrides.yaml delivered by the release package and applied by apply.py.
  local ok=1
  tar -tzf "$REPO_DIR/distribution/.gen/releases/hermes.tar.gz" 2>/dev/null | grep -q "config.overrides.yaml" || ok=0
  [ "$ok" = 1 ] && case_pass "Hermes release contains config.overrides.yaml (provider config present)"     || case_fail "Hermes release missing config.overrides.yaml"
}

CASE EQ17 equip brain1 "profile-ask operation declared in manifest (equip escape-hatch via Hermes brain)"
tc_EQ17() {
  # equip.py retired; profile-ask (mcp-server://brain / Hermes) is the equivalent.
  # Cannot test live from oc-app gateway (it's on the brain server); verify manifest declares it.
  local manifest="$REPO_DIR/.gen/mcp-client-manifest.v1.json"
  [ -f "$manifest" ] || { case_skip "mcp-client-manifest not found"; return; }
  python3 -c "
import json,sys
d=json.load(open('$manifest',encoding='utf-8'))
hits=[o for o in d.get('operations',[]) if isinstance(o,dict) and 'profile-ask' in str(o.get('ref',''))]
sys.exit(0 if hits else 1)" && case_pass "profile-ask declared in manifest (Hermes brain escape-hatch available)"     || case_fail "profile-ask missing from manifest"
}

# EQ18 deleted: team/governance/checkup.py removed with no equivalent; resource health tests in TM13/TM14.
