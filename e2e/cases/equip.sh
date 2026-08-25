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
  local out; out="$( cd "$REPO_DIR" && python3 team/resolver.py --selftest 2>&1 )"
  local rc=$?
  if [ "$rc" = 0 ] && printf '%s' "$out" | grep -q "PASS"; then case_pass "roster_resolver selftest PASS"
  else case_fail "roster_resolver selftest rc=$rc: $(printf '%s' "$out" | tail -c 160)"; fi
}

CASE EQ02 equip auto "Notebook Authority 能力为全局 scope:one-creator 与 idea-factory 均含 notebook-gardening"
tc_EQ02() {
  local out
  out="$( cd "$REPO_DIR" && python3 - <<'PY' 2>&1
from team import resolver as rres
r = rres.load_roster('team/core/roster.yaml')
nm = rres.project_resources(r, 'one-creator')
idf = rres.project_resources(r, 'idea-factory')
a = 1 if 'notebook-gardening' in nm['skills'] else 0
b = 1 if 'notebook-gardening' in idf['skills'] else 0
print(f"one-creator={a} idea-factory={b}")
PY
  )"
  local a b
  a="$( printf '%s' "$out" | sed -n 's/.*one-creator=\([01]\).*/\1/p' )"
  b="$( printf '%s' "$out" | sed -n 's/.*idea-factory=\([01]\).*/\1/p' )"
  if [ "${a:-0}" = 1 ] && [ "${b:-0}" = 1 ]; then case_pass "全局 scope 正确(one-creator=$a idea-factory=$b)"
  else case_fail "全局 scope 错:one-creator=$a(应 1) idea-factory=$b(应 1) · $out"; fi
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
    && printf '%s' "$out" | grep -q 'payload/skills/' \
    && printf '%s' "$out" | grep -q 'payload/.agents/plugins/marketplace.json' \
    && printf '%s' "$out" | grep -q 'payload/plugins/one-creator/.codex-plugin/plugin.json' \
    && printf '%s' "$out" | grep -q 'payload/plugins/one-creator/skills/'; then
    case_pass "v2 packages 含 CC/Codex plugin manifest 与原生 skills"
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
  local do_cmd="$REPO_DIR/oc_app/hosts/mcp/commands/bodies/do.md"
  local brain_cmd="$REPO_DIR/oc_app/hosts/mcp/commands/bodies/brain.md"
  local team_cmd="$REPO_DIR/oc_app/hosts/mcp/commands/bodies/team.md"
  local work_cmd="$REPO_DIR/oc_app/hosts/mcp/commands/bodies/work.md"
  [ -f "$do_cmd" ] || miss="$miss core/commands/do.md"
  [ -f "$brain_cmd" ] || miss="$miss core/commands/brain.md"
  [ -f "$team_cmd" ] || miss="$miss core/commands/team.md"
  [ -f "$work_cmd" ] || miss="$miss core/commands/work.md"
  grep -qiE '装备|能力' "$do_cmd" 2>/dev/null || miss="$miss do.md:equip-folded"
  grep -qiE '不要.*子命令|同一条流程|不再要求用户背子命令' "$brain_cmd" 2>/dev/null \
    || miss="$miss brain.md:equip-guidance"
  # 顶层 /equip 不应作为用户命令面继续存在;恢复的 /team 不能重新教学旧装备子命令。
  [ ! -f "$REPO_DIR/oc_app/hosts/mcp/commands/bodies/equip.md" ] || miss="$miss commands/bodies/equip.md-未删"
  grep -q "/team equip" "$team_cmd" 2>/dev/null && miss="$miss team.md:恢复了/team-equip"
  [ -z "$miss" ] && case_pass "装备推荐折进 /do;/team /work 注册;/team 不恢复 equip 子命令树" || case_fail "缺/错:$miss"
}

CASE EQ10 equip auto "组织树子树作用域:scope_resources(division ~ <node>) 选节点+子孙、跨树隔离、多层继承(ADR 0034 多层)"
tc_EQ10() {
  local out; out="$( cd "$REPO_DIR" && python3 - <<'PY'
import copy
from team import resolver as rres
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

CASE EQ11 equip auto "Hermes Role 全量投影且统一禁用原生 kanban，无第二 Card/DAG 配置"
tc_EQ11() {
  local out; out="$( cd "$REPO_DIR" && python3 - <<'PY'
import json, tarfile
catalog=json.load(open("distribution/.gen/profiles/catalog.json",encoding="utf-8"))
profiles=[p for p in catalog["profiles"] if "hand://hermes" in p["applicability"]["hands"]]
expected={"payload/profiles/%s/SOUL.md" % p["ref"].rsplit("/",1)[-1] for p in profiles}
with tarfile.open("distribution/.gen/releases/hermes.tar.gz") as tar:
    names=set(tar.getnames())
    package=json.load(tar.extractfile("package.json"))
missing=sorted(expected-names)
second_authority=[name for name in names if "kanban" in name.lower()]
ok=not missing and not second_authority and "mcp-server://brain" in package["mcp_servers"]
print("OK n=%d" % len(profiles) if ok else "FAIL missing=%r authority=%r" % (missing,second_authority))
PY
)"
  if printf '%s' "$out" | grep -q "^OK"; then case_pass "Hermes profiles 全部禁用 native kanban，无第二 authority($(printf '%s' "$out" | grep -oE 'n=[0-9]+'))"
  else case_fail "$out"; fi
}

# ════════ ADR 0036 team substrate 重构(resources registry / manifest IR / projector / ruler)════════

CASE EQ12 equip auto "统一能力目录:catalog.yaml 单一真相源 + 派生访问器保真 + 3 legacy 文件已删"
tc_EQ12() {
  local out; out="$( cd "$REPO_DIR" && python3 - <<'PY' 2>&1
import os
from team import resolver as rres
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
  if printf '%s' "$out" | grep -q "^OK"; then case_pass "catalog.yaml 真相源 + 访问器保真 + legacy 3 文件已删"
  else case_fail "$out"; fi
}

CASE EQ13 equip auto "资源侧对称 selector:select_resources + give:{select} 对称绑定 gen 期展开"
tc_EQ13() {
  local out; out="$( cd "$REPO_DIR" && python3 - <<'PY' 2>&1
from team import resolver as rres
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

CASE EQ16 equip auto "Distribution 三目标原生投影 conformance:profile/MCP/skill 按 target 到达"
tc_EQ16() {
  local out; out="$( cd "$REPO_DIR" && python3 - <<'PY' 2>&1
import tarfile
checks={
 "claude-code": {"payload/.mcp.json","payload/.claude-plugin/plugin.json"},
 "codex": {"payload/.agents/plugins/marketplace.json","payload/plugins/one-creator/.mcp.json","payload/plugins/one-creator/.codex-plugin/plugin.json"},
 "hermes": {"payload/profiles/dev/SOUL.md","payload/profiles/dev/config.overrides.yaml"},
}
bad=[]
for target, required in checks.items():
    with tarfile.open(f"distribution/.gen/releases/{target}.tar.gz") as tar:
        names=set(tar.getnames())
        if target == "hermes":
            config=tar.extractfile("payload/profiles/dev/config.overrides.yaml").read().decode()
            if "mcp_servers:" not in config or "${OC_BRAIN}/mcp" not in config:
                bad.append((target,"profile config has no Brain MCP"))
    if not required <= names: bad.append((target,sorted(required-names)))
    if not any("/skills/" in name for name in names): bad.append((target,"no skills"))
print("OK" if not bad else "FAIL "+repr(bad))
PY
)"
  if printf '%s' "$out" | grep -q "^OK"; then case_pass "三 target profile/MCP/skill 原生形态到达"
  else case_fail "$out"; fi
}

CASE EQ17 equip auto "equip --any 逃生舱:从全资源注册表 selector 选候选(绕 roster)+ 强制写理由"
tc_EQ17() {
  local out; out="$( cd "$REPO_DIR" && OC_BRAIN_LLM_BASE_URL=http://127.0.0.1:1 python3 team/governance/recommend/equip.py --any "kind == skill and division ~ engineering" "实现后端" 2>&1 )"
  # LLM 不可达会降级列候选;关键断言:逃生舱标识 + 候选含工程 skill
  if printf '%s' "$out" | grep -q "逃生舱" && printf '%s' "$out" | grep -qE "software-development|autonomous-ai-agents|候选"; then
    case_pass "equip --any 从全注册表选(逃生舱 + 工程 skill 候选)"
  else case_fail "equip --any 异常: $(printf '%s' "$out" | head -c 160)"; fi
}

CASE EQ18 equip auto "资源治理:checkup resource_health(孤儿/缺描述/重复/膨胀)随审计零-LLM 跑"
tc_EQ18() {
  local G; G="$(mktemp -d)"
  local out; out="$( cd "$REPO_DIR" && OC_TEAM_GEN_DIR="$G" python3 team/governance/checkup.py --no-run 2>&1 )"
  rm -rf "$G"
  if printf '%s' "$out" | grep -q "资源治理" && printf '%s' "$out" | grep -qE "资源注册表健康|孤儿|缺 does"; then
    case_pass "checkup 资源治理跑出(底座对称:resource 与 role 同族治理)"
  else case_fail "checkup 资源治理缺失: $(printf '%s' "$out" | tail -c 160)"; fi
}
