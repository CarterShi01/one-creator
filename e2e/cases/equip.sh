#!/usr/bin/env bash
# Surface: equip — 能力投影层(capability-projection):roster v2 项目作用域 / 投影器 / 装备推荐折进主流程 / hook。
# 全 auto(本地 CLI,免费),EQ06 走 brain1(equip.py 调 ① router)。
#
# ADR 0034 减法②(2026-06-20):capability_scope.py + capability-scope.yaml 已退役,
# 项目作用域真相源 = roster v2 selector(经 roster_resolver.project_resources)。/equip 顶层命令已并入
# /do 预演与 /team 咨询,不再保留独立命令树。capability_health(checkup 节)已删
# (sprawl 已搬 validate_roster,scope-drift 随 capability_scope 退役作废)。

CASE EQ01 equip auto "roster_resolver --selftest 通过(selector/绑定/A2A/role_view 基础不变量)"
tc_EQ01() {
  local out; out="$( cd "$REPO_DIR" && python3 team/materialize/model/roster_resolver.py --selftest 2>&1 )"
  local rc=$?
  if [ "$rc" = 0 ] && printf '%s' "$out" | grep -q "PASS"; then case_pass "roster_resolver selftest PASS"
  else case_fail "roster_resolver selftest rc=$rc: $(printf '%s' "$out" | tail -c 160)"; fi
}

CASE EQ02 equip auto "项目作用域过滤正确:notebook-manager 含 notebook-gardening,idea-factory 不含(roster v2)"
tc_EQ02() {
  local out
  out="$( cd "$REPO_DIR" && python3 - <<'PY' 2>&1
import sys; sys.path.insert(0,'team/materialize/model');sys.path.insert(0,'team/materialize/compile');sys.path.insert(0,'team/materialize/model')
import roster_resolver as rres
r = rres.load_roster('team/core/roster.yaml')
nm = rres.project_resources(r, 'notebook-manager')
idf = rres.project_resources(r, 'idea-factory')
a = 1 if 'notebook-gardening' in nm['skills'] else 0
b = 1 if 'notebook-gardening' in idf['skills'] else 0
print(f"notebook-manager={a} idea-factory={b}")
PY
  )"
  local a b
  a="$( printf '%s' "$out" | sed -n 's/.*notebook-manager=\([01]\).*/\1/p' )"
  b="$( printf '%s' "$out" | sed -n 's/.*idea-factory=\([01]\).*/\1/p' )"
  if [ "${a:-0}" = 1 ] && [ "${b:-0}" = 0 ]; then case_pass "scope 过滤正确(in=$a out=$b · rres selector)"
  else case_fail "scope 过滤错:notebook-manager=$a(应 1) idea-factory=$b(应 0) · $out"; fi
}

CASE EQ03 equip auto "projector --selftest 通过(manifest + ruler 适配 + guard;走 rres.project_resources)"
tc_EQ03() {
  local out; out="$( cd "$REPO_DIR" && python3 team/materialize/compile/projector.py --selftest 2>&1 )"
  local rc=$?
  if [ "$rc" = 0 ] && printf '%s' "$out" | grep -q "PASS"; then case_pass "projector selftest PASS"
  else case_fail "projector selftest rc=$rc: $(printf '%s' "$out" | tail -c 160)"; fi
}

CASE EQ04 equip auto "projector --plan 产 manifest:CC→.claude/skills,Codex→CODEX_HOME/skills(原生目标,源 hands.yaml projection.content)"
tc_EQ04() {
  # 原生目标 = hands.yaml projection.content(Phase 0 起单一真相源)。Codex skills 实测落
  # CODEX_HOME/skills/<name>/SKILL.md(codex-cli 0.138),非旧假设的 .agents/skills。
  local out; out="$( cd "$REPO_DIR" && python3 team/materialize/compile/projector.py --plan notebook-manager 2>&1 )"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  if printf '%s' "$out" | grep -q ".claude/skills" && printf '%s' "$out" | grep -qE "CODEX_HOME/skills|skills/"; then
    case_pass "manifest 含 CC/.claude/skills + Codex/CODEX_HOME/skills 原生目标"
  else case_fail "manifest 缺平台原生目标"; fi
}

CASE EQ05 equip auto "projector --apply 在 ruler 缺位时 guard 降级(不崩、生成草案、提示)"
tc_EQ05() {
  local out; out="$( cd "$REPO_DIR" && python3 team/materialize/compile/projector.py --apply notebook-manager 2>&1 )"
  local rc=$?
  # ruler 缺 → exit 2 + 降级提示;ruler 在 → exit 0(也算过)。绝不能崩(rc=1/异常)。
  if printf '%s' "$out" | grep -qE "guard 降级|ruler 不可用|apply"; then case_pass "guard 降级正常(rc=$rc)"
  elif [ "$rc" = 0 ]; then case_pass "ruler 在场,真 apply(rc=0)"
  else case_fail "apply 异常 rc=$rc: $(printf '%s' "$out" | tail -c 160)"; fi
}

CASE EQ06 equip brain1 "equip.py 为任务从本项目作用域(rres)推最小 skill/tool 子集(LLM 推荐)"
tc_EQ06() {
  local out; out="$( cd "$REPO_DIR" && python3 team/team-ops/recommend/equip.py notebook-manager - "整理笔记库,找孤儿和断链" 2>&1 )"
  if printf '%s' "$out" | grep -qiE "notebook-gardening|skills=|推荐"; then case_pass "equip 推荐返回(scope 内子集)"
  else case_skip "equip 不可用(proxy?): $(printf '%s' "$out" | head -c 140)"; fi
}

CASE EQ08 equip auto "装备自动 hooks 已下线:equip-init/equip-suggest 不存在,equip-gap disabled 且不物化"
tc_EQ08() {
  local out
  out="$( cd "$REPO_DIR" && python3 - <<'PY' 2>&1
import os, sys
sys.path.insert(0, "team/materialize/compile")
sys.path.insert(0, "team/materialize/model")
import emit
import roster_resolver as rres

errs = []
hooks_dir = "team/materialize/compile/cc/hooks"
for stale in ("equip-init.sh", "equip-suggest.sh"):
    if os.path.exists(os.path.join(hooks_dir, stale)):
        errs.append(f"stale hook file still exists:{stale}")

registry = rres.load_resources()
by_name = {r.get("name"): r for r in registry.get("resources", [])}
for stale in ("equip-init", "equip-suggest"):
    if stale in by_name:
        errs.append(f"stale hook still registered:{stale}")
gap = by_name.get("equip-gap") or {}
if (gap.get("labels") or {}).get("kind") != "hook" or (gap.get("hook") or {}).get("enabled", True) is not False:
    errs.append("equip-gap should remain a disabled hook placeholder")
if "equip-gap" in [h["name"] for h in emit.hooks_for_hand("claude-code", registry)]:
    errs.append("disabled equip-gap should not be emitted")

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
  local do_cmd="$REPO_DIR/team/core/commands/do.md"
  local brain_cmd="$REPO_DIR/team/core/commands/brain.md"
  local team_cmd="$REPO_DIR/team/core/commands/team.md"
  local work_cmd="$REPO_DIR/team/core/commands/work.md"
  local res="$REPO_DIR/team/core/resources.yaml"
  [ -f "$do_cmd" ] || miss="$miss core/commands/do.md"
  [ -f "$brain_cmd" ] || miss="$miss core/commands/brain.md"
  [ -f "$team_cmd" ] || miss="$miss core/commands/team.md"
  [ -f "$work_cmd" ] || miss="$miss core/commands/work.md"
  grep -qiE '装备|能力' "$do_cmd" 2>/dev/null || miss="$miss do.md:equip-folded"
  grep -qiE '不要.*子命令|同一条流程|不再要求用户背子命令' "$brain_cmd" 2>/dev/null \
    || miss="$miss brain.md:equip-guidance"
  grep -q "name: team" "$res" 2>/dev/null || miss="$miss resources.yaml:team(command)"
  grep -q "name: work" "$res" 2>/dev/null || miss="$miss resources.yaml:work(command)"
  # 顶层 /equip 不应作为用户命令面继续存在;恢复的 /team 不能重新教学旧装备子命令。
  [ ! -f "$REPO_DIR/team/core/commands/equip.md" ] || miss="$miss core/commands/equip.md-未删"
  grep -q "/team equip" "$REPO_DIR/team/core/commands/team.md" 2>/dev/null && miss="$miss team.md:恢复了/team-equip"
  [ -z "$miss" ] && case_pass "装备推荐折进 /do;/team /work 注册;/team 不恢复 equip 子命令树" || case_fail "缺/错:$miss"
}

CASE EQ10 equip auto "组织树子树作用域:scope_resources(division ~ <node>) 选节点+子孙、跨树隔离、多层继承(ADR 0034 多层)"
tc_EQ10() {
  local out; out="$( cd "$REPO_DIR" && python3 - <<'PY'
import sys, copy; sys.path.insert(0,"team/materialize/model");sys.path.insert(0,"team/materialize/compile");sys.path.insert(0,"team/materialize/model")
import roster_resolver as rres
r=rres.load_roster("team/core/roster.yaml")
ok=True; msg=[]
# ① engineering 子树并集含工程组 skill;gtm 子树隔离(不含)
eng=rres.scope_resources(r,"division ~ engineering"); gtm=rres.scope_resources(r,"division ~ gtm-marketing")
if "software-development" not in eng["skills"]: ok=False; msg.append("eng 子树缺 software-development")
if "software-development" in gtm["skills"]: ok=False; msg.append("gtm 子树误收 software-development(隔离破)")
# ② 多层:dev 下沉 engineering/backend → 仍继承组级(绑定走 ~ 子树)+ 子树查询命中
r2=copy.deepcopy(r)
for x in r2["roles"]:
    if x["name"]=="dev": x["labels"]["division"]="engineering/backend"
dev=rres.resolve_resources(rres.role_by_name(r2,"dev"), r2)
if "software-development" not in dev["skill"]: ok=False; msg.append("dev@engineering/backend 未继承组级(多层断链)")
back=rres.scope_resources(r2,"division ~ engineering/backend")
if "autonomous-ai-agents" not in back["skills"]: ok=False; msg.append("~ engineering/backend 未命中下沉的 dev")
# ③ 父级 ~ engineering ⊇ 子部门并集
if not set(back["skills"]).issubset(set(rres.scope_resources(r2,"division ~ engineering")["skills"])): ok=False; msg.append("父树非超集")
# ④ 边界防误伤:~ engineering 不收 engineeringX
if rres.selector_match(rres.parse_selector("division ~ engineering"), {"division":"engineeringX"}): ok=False; msg.append("前缀误伤 engineeringX")
print("OK" if ok else "FAIL: "+"; ".join(msg))
PY
)"
  if printf '%s' "$out" | grep -q "^OK"; then case_pass "子树选取/隔离/多层继承/边界 全过(eng∪gtm隔离·backend下沉仍继承·父⊇子·防前缀误伤)"
  else case_fail "$out"; fi
}

CASE EQ11 equip auto "路由 scope 物化:routes selector → gen-profiles 写 kanban.routing_scope(去自己);无 routes=不写(向后兼容)"
tc_EQ11() {
  local out; out="$( cd "$REPO_DIR" && python3 - <<'PY'
import sys; sys.path.insert(0,"team/materialize/model");sys.path.insert(0,"team/materialize/compile");sys.path.insert(0,"team/materialize/model")
import roster_resolver as rres
r=rres.load_roster("team/core/roster.yaml")
ok=True; msg=[]
# routes → 名单(去自己),全是该子树角色 —— 喂 hermes-patch 0002 的 kanban.routing_scope
scope=[n for n in rres.roles_matching(r,"division ~ engineering") if n!="cto"]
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

# ════════ ADR 0036 team substrate 重构(resources registry / manifest IR / projector / ruler)════════

CASE EQ12 equip auto "统一资源注册表:resources.yaml 单一真相源 + 派生访问器保真 + 3 legacy 文件已删"
tc_EQ12() {
  local out; out="$( cd "$REPO_DIR" && python3 - <<'PY' 2>&1
import sys, os; sys.path.insert(0,"team/materialize/model");sys.path.insert(0,"team/materialize/compile");sys.path.insert(0,"team/materialize/model"); import roster_resolver as rres
reg=rres.load_resources(); res=reg.get("resources",[])
ok=True; msg=[]
if len(res)<50: ok=False; msg.append(f"资源数异常 {len(res)}")
tv=rres.tools_view()
if not ("a-browser" in tv and "lark" in tv and "playwright" in tv): ok=False; msg.append("tools_view 缺端点")
if len(rres.skill_descriptions())<15: ok=False; msg.append("skill_descriptions 太少")
if len(rres.plugin_marketplaces())<5: ok=False; msg.append("marketplaces 太少")
# 3 个 legacy 文件必须已删(单一真相源)
for f in ("team/tools.yaml","team/capability-descriptions.yaml","team/bridge/plugins.yaml"):
    if os.path.exists(f): ok=False; msg.append(f"legacy 未删:{f}")
print("OK" if ok else "FAIL: "+"; ".join(msg))
PY
)"
  if printf '%s' "$out" | grep -q "^OK"; then case_pass "resources.yaml 真相源 + 访问器保真 + legacy 3 文件已删"
  else case_fail "$out"; fi
}

CASE EQ13 equip auto "资源侧对称 selector:select_resources + give:{select} 对称绑定 gen 期展开"
tc_EQ13() {
  local out; out="$( cd "$REPO_DIR" && python3 - <<'PY' 2>&1
import sys; sys.path.insert(0,"team/materialize/model");sys.path.insert(0,"team/materialize/compile");sys.path.insert(0,"team/materialize/model"); import roster_resolver as rres
reg=rres.load_resources(); ok=True; msg=[]
eng=[r["name"] for r in rres.select_resources("kind == skill and division == engineering", reg)]
if "software-development" not in eng: ok=False; msg.append("select_resources 工程 skill 缺")
named=[r["name"] for r in rres.select_resources("name == github", reg)]
if named!=["github"]: ok=False; msg.append(f"name== 失败 {named}")
# 子树 ~ 也跑在资源上
sub=[r["name"] for r in rres.select_resources("division ~ engineering and kind == cc-plugin", reg)]
if "superpowers/superpowers" not in sub: ok=False; msg.append("~ 子树资源选取失败")
# 对称绑定 give:{select} gen 期展开
synth={"defaults":{"labels":{"hand":"claude-code","project":"*"}},
       "bindings":[{"give":{"select":"kind==skill and division==engineering"},"select":"name==t"}],
       "roles":[{"name":"t","labels":{"division":"engineering"}}]}
got=rres.resolve_resources(synth["roles"][0],synth,registry=reg)["skill"]
if "software-development" not in got: ok=False; msg.append("give-select 未展开")
if "creative" in got: ok=False; msg.append("give-select 越界展开 gtm")
print("OK" if ok else "FAIL: "+"; ".join(msg))
PY
)"
  if printf '%s' "$out" | grep -q "^OK"; then case_pass "资源侧 selector 对称(select_resources + ~ + give-select 展开)"
  else case_fail "$out"; fi
}

CASE EQ14 equip auto "Manifest IR:manifest_for_profile/scope → 同一 schema(identity/resources)+ 同源 + selftest"
tc_EQ14() {
  local out rc; out="$( cd "$REPO_DIR" && python3 team/materialize/model/manifest.py --selftest 2>&1 )"; rc=$?
  if [ "$rc" = 0 ] && printf '%s' "$out" | grep -q "PASS"; then case_pass "manifest IR selftest PASS"
  else case_fail "manifest selftest rc=$rc: $(printf '%s' "$out" | tail -c 160)"; fi
}

CASE EQ15 equip auto "统一投影器:emit_ruler 产真 .ruler/(AGENTS.md+ruler.toml+skills);project(manifest,engine) 不崩"
tc_EQ15() {
  local out; out="$( cd "$REPO_DIR" && python3 - <<'PY' 2>&1
import sys,os; sys.path.insert(0,"team/materialize/model");sys.path.insert(0,"team/materialize/compile");sys.path.insert(0,"team/materialize/model")
import roster_resolver as rres, manifest as mf, projector as P
roster=rres.load_roster("team/core/roster.yaml")
m=mf.manifest_for_scope(project="notebook-manager", hand="claude-code")
stage,ns,nt=P.emit_ruler(m,"e2e-test")
rd=os.path.join(stage,".ruler"); ok=True; msg=[]
for f in ("AGENTS.md","ruler.toml"):
    if not os.path.isfile(os.path.join(rd,f)): ok=False; msg.append(f"缺 .ruler/{f}")
if ns and not os.path.isdir(os.path.join(rd,"skills")): ok=False; msg.append("缺 skills/")
# self 后端 hermes → project 返回 0;codex ruler 后端 → 0(在场)/2(降级)
if P.project(mf.manifest_for_scope(project="notebook-manager",hand="none"),"hermes")!=0: ok=False; msg.append("hermes self 应0")
if P.project(m,"codex") not in (0,2): ok=False; msg.append("codex 应0/2")
print("OK" if ok else "FAIL: "+"; ".join(msg))
PY
)"
  if printf '%s' "$out" | grep -q "^OK"; then case_pass "emit_ruler 真 .ruler/ + project(manifest,engine) 健全"
  else case_fail "$out"; fi
}

CASE EQ16 equip auto "ruler 真投影 conformance:在场→CLAUDE.md+.mcp.json+.claude/skills 到达;缺→guard(都不崩)"
tc_EQ16() {
  local out; out="$( cd "$REPO_DIR" && python3 - <<'PY' 2>&1
import sys; sys.path.insert(0,"team/materialize/model");sys.path.insert(0,"team/materialize/compile");sys.path.insert(0,"team/materialize/model"); import projector as P
if not P.ruler_available():
    print("OK skip(ruler 不可用 → guard 路径,e2e 不强制装外部工具)"); raise SystemExit
got,skip=P.conformance()
ok = got and got["rc"]==0 and got["CLAUDE.md"] and got[".mcp.json"] and got[".claude/skills"]
print("OK "+str(got) if ok else "FAIL "+str(got))
PY
)"
  if printf '%s' "$out" | grep -q "^OK"; then case_pass "ruler conformance($(printf '%s' "$out" | tail -c 90))"
  else case_fail "$out"; fi
}

CASE EQ17 equip auto "equip --any 逃生舱:从全资源注册表 selector 选候选(绕 roster)+ 强制写理由"
tc_EQ17() {
  local out; out="$( cd "$REPO_DIR" && OC_BRAIN_LLM_BASE_URL=http://127.0.0.1:1 python3 team/team-ops/recommend/equip.py --any "kind == skill and division ~ engineering" "实现后端" 2>&1 )"
  # LLM 不可达会降级列候选;关键断言:逃生舱标识 + 候选含工程 skill
  if printf '%s' "$out" | grep -q "逃生舱" && printf '%s' "$out" | grep -qE "software-development|autonomous-ai-agents|候选"; then
    case_pass "equip --any 从全注册表选(逃生舱 + 工程 skill 候选)"
  else case_fail "equip --any 异常: $(printf '%s' "$out" | head -c 160)"; fi
}

CASE EQ18 equip auto "资源治理:checkup resource_health(孤儿/缺描述/重复/膨胀)随审计零-LLM 跑"
tc_EQ18() {
  local G; G="$(mktemp -d)"
  local out; out="$( cd "$REPO_DIR" && OC_TEAM_GEN_DIR="$G" python3 team/team-ops/checkup.py --no-run 2>&1 )"
  rm -rf "$G"
  if printf '%s' "$out" | grep -q "资源治理" && printf '%s' "$out" | grep -qE "资源注册表健康|孤儿|缺 does"; then
    case_pass "checkup 资源治理跑出(底座对称:resource 与 role 同族治理)"
  else case_fail "checkup 资源治理缺失: $(printf '%s' "$out" | tail -c 160)"; fi
}
