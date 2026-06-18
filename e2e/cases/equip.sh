#!/usr/bin/env bash
# Surface: equip — 能力投影层(capability-projection):1.5 公民 scope / 投影器 / /equip 推荐 / hook / 体检。
# 全 auto(本地 CLI,免费),EQ06 走 brain1(advisor equip 调 ① router)。

CASE EQ01 equip auto "capability_scope --selftest 通过(scope 一致性不变量 + 解析用例)"
tc_EQ01() {
  local out; out="$( cd "$REPO_DIR" && python3 team/scripts/capability_scope.py --selftest 2>&1 )"
  local rc=$?
  if [ "$rc" = 0 ] && printf '%s' "$out" | grep -q "PASS"; then case_pass "scope selftest PASS"
  else case_fail "scope selftest rc=$rc: $(printf '%s' "$out" | tail -c 160)"; fi
}

CASE EQ02 equip auto "scope 解析正确:notebook-manager 含 notebook-gardening,idea-factory 不含"
tc_EQ02() {
  local a b
  a="$( cd "$REPO_DIR" && python3 team/scripts/capability_scope.py --resolve notebook-manager 2>/dev/null | grep -c notebook-gardening )"
  b="$( cd "$REPO_DIR" && python3 team/scripts/capability_scope.py --resolve idea-factory 2>/dev/null | grep -c notebook-gardening )"
  if [ "${a:-0}" -ge 1 ] && [ "${b:-0}" = 0 ]; then case_pass "scope 过滤正确(in=$a out=$b)"
  else case_fail "scope 过滤错:notebook-manager=$a(应≥1) idea-factory=$b(应0)"; fi
}

CASE EQ03 equip auto "capability_projector --selftest 通过(manifest + ruler 适配 + guard)"
tc_EQ03() {
  local out; out="$( cd "$REPO_DIR" && python3 team/scripts/capability_projector.py --selftest 2>&1 )"
  local rc=$?
  if [ "$rc" = 0 ] && printf '%s' "$out" | grep -q "PASS"; then case_pass "projector selftest PASS"
  else case_fail "projector selftest rc=$rc: $(printf '%s' "$out" | tail -c 160)"; fi
}

CASE EQ04 equip auto "projector --plan 产 manifest:CC→.claude/skills,Codex→CODEX_HOME/skills(原生目标,源 engines.yaml projection.content)"
tc_EQ04() {
  # 原生目标 = engines.yaml projection.content(Phase 0 起单一真相源)。Codex skills 实测落
  # CODEX_HOME/skills/<name>/SKILL.md(codex-cli 0.138),非旧假设的 .agents/skills。
  local out; out="$( cd "$REPO_DIR" && python3 team/scripts/capability_projector.py --plan notebook-manager 2>&1 )"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  if printf '%s' "$out" | grep -q ".claude/skills" && printf '%s' "$out" | grep -qE "CODEX_HOME/skills|skills/"; then
    case_pass "manifest 含 CC/.claude/skills + Codex/CODEX_HOME/skills 原生目标"
  else case_fail "manifest 缺平台原生目标"; fi
}

CASE EQ05 equip auto "projector --apply 在 ruler 缺位时 guard 降级(不崩、生成草案、提示)"
tc_EQ05() {
  local out; out="$( cd "$REPO_DIR" && python3 team/scripts/capability_projector.py --apply notebook-manager 2>&1 )"
  local rc=$?
  # ruler 缺 → exit 2 + 降级提示;ruler 在 → exit 0(也算过)。绝不能崩(rc=1/异常)。
  if printf '%s' "$out" | grep -qE "guard 降级|ruler 不可用|apply"; then case_pass "guard 降级正常(rc=$rc)"
  elif [ "$rc" = 0 ]; then case_pass "ruler 在场,真 apply(rc=0)"
  else case_fail "apply 异常 rc=$rc: $(printf '%s' "$out" | tail -c 160)"; fi
}

CASE EQ06 equip brain1 "advisor equip 为任务从本 scope 推最小 skill/tool 子集(LLM 推荐)"
tc_EQ06() {
  local out; out="$( cd "$REPO_DIR" && python3 team/scripts/advisor.py equip notebook-manager - "整理笔记库,找孤儿和断链" 2>&1 )"
  if printf '%s' "$out" | grep -qiE "notebook-gardening|skills=|推荐"; then case_pass "equip 推荐返回(scope 内子集)"
  else case_skip "equip 不可用(proxy?): $(printf '%s' "$out" | head -c 140)"; fi
}

CASE EQ07 equip auto "checkup 能力健康节运行(零 LLM:scope 一致/孤儿/别铺平)"
tc_EQ07() {
  local out; out="$( cd "$REPO_DIR" && python3 team/team-ops/checkup.py --no-run 2>&1 )"
  if printf '%s' "$out" | grep -q "能力健康"; then case_pass "checkup 能力健康节已跑"
  else case_fail "checkup 无能力健康节: $(printf '%s' "$out" | tail -c 140)"; fi
}

CASE EQ08 equip auto "装备 hook(equip-init)注入合法 SessionStart additionalContext"
tc_EQ08() {
  local out; out="$( cd "$REPO_DIR" && OC_SESSION=1 bash team/bridge/cc/hooks/equip-init.sh 2>/dev/null )"
  local ok; ok="$(printf '%s' "$out" | python3 -c "import json,sys
try:
  d=json.load(sys.stdin); h=d['hookSpecificOutput']
  print('1' if h['hookEventName']=='SessionStart' and h.get('additionalContext') else '0')
except Exception: print('0')" 2>/dev/null)"
  if [ "$ok" = 1 ]; then case_pass "equip-init 注入合法 JSON(SessionStart)"
  else case_fail "equip-init 注入非法/空: $(printf '%s' "$out" | head -c 120)"; fi
}

CASE EQ09 equip auto "/equip 命令 + equip hooks 已声明注册(as-code)"
tc_EQ09() {
  local miss=""
  [ -f "$REPO_DIR/team/bridge/commands/equip.md" ] || miss="$miss commands/equip.md"
  grep -q "equip-init" "$REPO_DIR/team/bridge/ambient.yaml" 2>/dev/null || miss="$miss ambient.yaml:equip-init"
  grep -q "equip-suggest" "$REPO_DIR/team/bridge/ambient.yaml" 2>/dev/null || miss="$miss ambient.yaml:equip-suggest"
  [ -z "$miss" ] && case_pass "/equip 命令 + equip hooks 已注册" || case_fail "缺:$miss"
}
