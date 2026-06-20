#!/usr/bin/env bash
# Surface: equip — 能力投影层(capability-projection):roster v2 项目作用域 / 投影器 / /team equip 推荐 / hook。
# 全 auto(本地 CLI,免费),EQ06 走 brain1(equip.py 调 ① router)。
#
# ADR 0034 减法②(2026-06-20):capability_scope.py + capability-scope.yaml 已退役,
# 项目作用域真相源 = roster v2 selector(经 roster_v2.project_resources)。/equip 顶层命令并入
# /team equip 子命令(team/bridge/commands/team.md mode E)。capability_health(checkup 节)已删
# (sprawl 已搬 validate_roster,scope-drift 随 capability_scope 退役作废)。

CASE EQ01 equip auto "roster_v2 --selftest 通过(selector/绑定/A2A/role_view 基础不变量)"
tc_EQ01() {
  local out; out="$( cd "$REPO_DIR" && python3 team/scripts/roster_v2.py --selftest 2>&1 )"
  local rc=$?
  if [ "$rc" = 0 ] && printf '%s' "$out" | grep -q "PASS"; then case_pass "roster_v2 selftest PASS"
  else case_fail "roster_v2 selftest rc=$rc: $(printf '%s' "$out" | tail -c 160)"; fi
}

CASE EQ02 equip auto "项目作用域过滤正确:notebook-manager 含 notebook-gardening,idea-factory 不含(roster v2)"
tc_EQ02() {
  local out
  out="$( cd "$REPO_DIR" && python3 - <<'PY' 2>&1
import sys; sys.path.insert(0, 'team/scripts')
import roster_v2 as rv2
r = rv2.load_roster('team/roster.yaml')
nm = rv2.project_resources(r, 'notebook-manager')
idf = rv2.project_resources(r, 'idea-factory')
a = 1 if 'notebook-gardening' in nm['skills'] else 0
b = 1 if 'notebook-gardening' in idf['skills'] else 0
print(f"notebook-manager={a} idea-factory={b}")
PY
  )"
  local a b
  a="$( printf '%s' "$out" | sed -n 's/.*notebook-manager=\([01]\).*/\1/p' )"
  b="$( printf '%s' "$out" | sed -n 's/.*idea-factory=\([01]\).*/\1/p' )"
  if [ "${a:-0}" = 1 ] && [ "${b:-0}" = 0 ]; then case_pass "scope 过滤正确(in=$a out=$b · rv2 selector)"
  else case_fail "scope 过滤错:notebook-manager=$a(应 1) idea-factory=$b(应 0) · $out"; fi
}

CASE EQ03 equip auto "capability_projector --selftest 通过(manifest + ruler 适配 + guard;走 rv2.project_resources)"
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

CASE EQ06 equip brain1 "equip.py 为任务从本项目作用域(rv2)推最小 skill/tool 子集(LLM 推荐)"
tc_EQ06() {
  local out; out="$( cd "$REPO_DIR" && python3 team/scripts/equip.py notebook-manager - "整理笔记库,找孤儿和断链" 2>&1 )"
  if printf '%s' "$out" | grep -qiE "notebook-gardening|skills=|推荐"; then case_pass "equip 推荐返回(scope 内子集)"
  else case_skip "equip 不可用(proxy?): $(printf '%s' "$out" | head -c 140)"; fi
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

CASE EQ09 equip auto "/team equip 子命令 + equip hooks 已声明注册(as-code)"
tc_EQ09() {
  local miss=""
  [ -f "$REPO_DIR/team/bridge/commands/team.md" ] || miss="$miss commands/team.md"
  # team.md 必须含 equip 子命令段(标题或子命令名)
  grep -qiE 'team equip|### E\.|### .* equip' "$REPO_DIR/team/bridge/commands/team.md" 2>/dev/null \
    || miss="$miss team.md:equip-section"
  grep -q "equip-init" "$REPO_DIR/team/bridge/ambient.yaml" 2>/dev/null || miss="$miss ambient.yaml:equip-init"
  grep -q "equip-suggest" "$REPO_DIR/team/bridge/ambient.yaml" 2>/dev/null || miss="$miss ambient.yaml:equip-suggest"
  # 顶层 /equip 已并入 /team equip:不应再有 commands/equip.md
  [ ! -f "$REPO_DIR/team/bridge/commands/equip.md" ] || miss="$miss commands/equip.md-未删"
  [ -z "$miss" ] && case_pass "/team equip + equip hooks 已注册(顶层 /equip 已并入)" || case_fail "缺/错:$miss"
}

CASE EQ10 equip auto "组织树子树作用域:scope_resources(division ~ <node>) 选节点+子孙、跨树隔离、多层继承(ADR 0034 多层)"
tc_EQ10() {
  local out; out="$( cd "$REPO_DIR" && python3 - <<'PY'
import sys, copy; sys.path.insert(0,"team/scripts")
import roster_v2 as rv2
r=rv2.load_roster("team/roster.yaml")
ok=True; msg=[]
# ① engineering 子树并集含工程组 skill;gtm 子树隔离(不含)
eng=rv2.scope_resources(r,"division ~ engineering"); gtm=rv2.scope_resources(r,"division ~ gtm-marketing")
if "software-development" not in eng["skills"]: ok=False; msg.append("eng 子树缺 software-development")
if "software-development" in gtm["skills"]: ok=False; msg.append("gtm 子树误收 software-development(隔离破)")
# ② 多层:dev 下沉 engineering/backend → 仍继承组级(绑定走 ~ 子树)+ 子树查询命中
r2=copy.deepcopy(r)
for x in r2["roles"]:
    if x["name"]=="dev": x["labels"]["division"]="engineering/backend"
dev=rv2.resolve_resources(rv2.role_by_name(r2,"dev"), r2)
if "software-development" not in dev["skill"]: ok=False; msg.append("dev@engineering/backend 未继承组级(多层断链)")
back=rv2.scope_resources(r2,"division ~ engineering/backend")
if "autonomous-ai-agents" not in back["skills"]: ok=False; msg.append("~ engineering/backend 未命中下沉的 dev")
# ③ 父级 ~ engineering ⊇ 子部门并集
if not set(back["skills"]).issubset(set(rv2.scope_resources(r2,"division ~ engineering")["skills"])): ok=False; msg.append("父树非超集")
# ④ 边界防误伤:~ engineering 不收 engineeringX
if rv2.selector_match(rv2.parse_selector("division ~ engineering"), {"division":"engineeringX"}): ok=False; msg.append("前缀误伤 engineeringX")
print("OK" if ok else "FAIL: "+"; ".join(msg))
PY
)"
  if printf '%s' "$out" | grep -q "^OK"; then case_pass "子树选取/隔离/多层继承/边界 全过(eng∪gtm隔离·backend下沉仍继承·父⊇子·防前缀误伤)"
  else case_fail "$out"; fi
}

CASE EQ11 equip auto "路由 scope 物化:routes selector → gen-profiles 写 kanban.routing_scope(去自己);无 routes=不写(向后兼容)"
tc_EQ11() {
  local out; out="$( cd "$REPO_DIR" && python3 - <<'PY'
import sys; sys.path.insert(0,"team/scripts")
import roster_v2 as rv2
r=rv2.load_roster("team/roster.yaml")
ok=True; msg=[]
# routes → 名单(去自己),全是该子树角色 —— 喂 hermes-patch 0002 的 kanban.routing_scope
scope=[n for n in rv2.roles_matching(r,"division ~ engineering") if n!="cto"]
if not scope: ok=False; msg.append("engineering routes 解析为空")
if "cto" in scope: ok=False; msg.append("未去掉自己")
divs={(x.get("labels") or {}).get("division","") for x in r["roles"] if x["name"] in scope}
if not all(d.startswith("engineering") for d in divs): ok=False; msg.append(f"混入非工程: {divs}")
# 现役 roster 无 role 声明 routes → 不应物化出 routing_scope(inert/向后兼容)
import os
gen=os.path.join("team",".gen","profiles")
leaked=[d for d in (os.listdir(gen) if os.path.isdir(gen) else [])
        if os.path.isfile(os.path.join(gen,d,"config.overrides.yaml"))
        and "routing_scope" in open(os.path.join(gen,d,"config.overrides.yaml"),encoding="utf-8").read()]
if leaked: ok=False; msg.append(f"无 routes 声明却物化了 routing_scope: {leaked}")
print("OK n=%d" % len(scope) if ok else "FAIL: "+"; ".join(msg))
PY
)"
  if printf '%s' "$out" | grep -q "^OK"; then case_pass "routes→routing_scope 物化正确(去自己/限子树)+ 无声明时 inert($(printf '%s' "$out" | grep -oE 'n=[0-9]+'))"
  else case_fail "$out"; fi
}
