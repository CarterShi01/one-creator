# learn-lines.sh — 学习这条线(简化版)e2e。适配 docs/design/learning-lines.md:
#   Line A(/learn → team_resource_draft)· Line B-lite(显式 learn_deposit + platform native memory)· 搬运(候选→资源中心)。
# 全 host 侧 auto:无 LLM、无 docker、用临时目录,不碰真 repo —— 可在 worktree 直接跑。
#
# storage_fixture:oc_paths.oc_ledger(.oc-team-drafts.json/.oc-candidates.json/.oc-suggestions.json
# 等)全经 Storage authority(ADR 0113),而 Storage 是 fail-closed 的 —— 光设 OC_STORAGE_ROOT
# 不够,必须有已验证的 activation 证据(见 storage/activation.py,同 storage-ops/selftest_backlog_seam.py
# 已验证的最小写法)。这里给需要落 team-drafts/候选台账的用例(LN01/LN03/LN07/LN09)一个临时的
# "新装"Storage 根,不碰真 repo、也不绕过 fail-closed 校验本身。
storage_fixture() {  # storage_fixture <root_dir> <scope...>
  local root="$1"; shift
  mkdir -p "$root"
  OC_STORAGE_ROOT="$root" python3 - "$REPO_DIR" "$@" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import storage
for scope in sys.argv[2:]:
    storage.activate_scope(scope, mode="fresh", source_digest="sha256:e2e-learn-lines")
PY
}

CASE LN01 learn auto "Line A:/learn 先产 team_resource_draft;底层 learn-skill 仍需逐条 ack 才写资源中心"
tc_LN01() {
  local T; T="$(mktemp -d)"; local TD="$T/team"; mkdir -p "$TD/core/skills" "$T/hh"
  storage_fixture "$T/storage" oc-core
  printf 'resources:\n- name: existing\n  labels:\n    kind: skill\n    hand: "*"\n    project: "*"\n    division: engineering\n  description: x\n' > "$TD/core/catalog.yaml"
  printf '# body\n\n做 X 前先做 Y\n' > "$T/draft.md"
  local out; out="$(OC_STORAGE_ROOT="$T/storage" OC_USAGE_LEDGER="$T/usage.jsonl" python3 "$REPO_DIR/brain-mcp/offline/sourcing/learn-skill.py" --name ln01-skill \
      --content-file "$T/draft.md" --desc "测试约定" --division engineering --from session --team-dir "$TD" \
      --ack ln01-skill --ack-quote "确认升级 ln01-skill" 2>&1)"
  local draft; draft="$(OC_STORAGE_ROOT="$T/storage" OC_HERMES_HOME="$T/hh" python3 - "$REPO_DIR" <<'PY' 2>&1
import json, sys
sys.path.insert(0, sys.argv[1] + "/brain-mcp")
import _paths  # noqa: F401
import team_drafts
created = team_drafts.create_draft(
    "skill_candidate",
    "LN01 draft",
    "e2e validates /learn draft-first path",
    effect="approval applies a curated skill",
    name="ln01-draft-skill",
    skill_content="# body\n\n先做 Y 再做 X\n",
    hand="*",
    project_scope="*",
    division="engineering",
    source="e2e",
)
listed = team_drafts.list_drafts()
ok = created.get("ok") and any(d.get("draft_id") == created["draft"]["draft_id"] for d in listed.get("drafts", []))
print(json.dumps({"ok": bool(ok), "draft_id": (created.get("draft") or {}).get("draft_id")}, ensure_ascii=False))
PY
)"
  local ok=0
  if printf '%s' "$out" | grep -qE '"ok": *true' && [ -f "$TD/core/skills/ln01-skill.md" ] \
     && grep -q "name: ln01-skill" "$TD/core/skills/ln01-skill.md" \
     && grep -q "from: session" "$TD/core/skills/ln01-skill.md" \
     && grep -q "^- name: ln01-skill" "$TD/core/catalog.yaml" \
     && grep -q '"kind": "skill_promoted"' "$T/usage.jsonl" 2>/dev/null \
     && grep -q '"outcome": "session"' "$T/usage.jsonl" 2>/dev/null \
     && printf '%s' "$draft" | grep -qE '"ok": *true'; then ok=1; fi   # 漏斗④(ADR 0056)
  rm -rf "$T"
  [ "$ok" = 1 ] && case_pass "Line A draft-first 队列可见;底层 learn-skill 带逐条 ack 后可落资源中心并入账" \
    || case_fail "Line A draft/write 漏斗异常:$(printf '%s' "$out $draft" | tail -c 220)"
}

CASE LN02 learn auto "Line B-lite:显式 learn_deposit 仍写 project-memory + pending;resource 分流不进 weekly reflect"
tc_LN02() {
  local T; T="$(mktemp -d)"
  local out
  out="$(HERMES_HOME="$T/hh" OC_MEMORY_ROOT="$T/memory" OC_CURATED_MEMORY_ROOT="$T/curated" \
      OC_REFLUX_DIR="$T/reflux" OC_RESOURCE_ROOT="$T/resources" OC_REFLUX_SLUG=one-creator python3 - "$REPO_DIR" <<'PY' 2>&1
import os, sys
sys.path.insert(0, sys.argv[1] + "/brain-mcp")
import _paths  # noqa: F401
import memory_space, principal_ctx, reflux, resource_tools
principal_ctx.set_current("founder")
r = reflux.deposit("LN02 project procedural lesson", role="dev", title="LN02 memory")
c = resource_tools.write_common("LN02 resource body", domain="tools", path="ln02-resource.md", title="LN02 resource")
pending = open(reflux._pending_path(), encoding="utf-8").read()
mem = open(os.path.join(memory_space.project_dir("one-creator"), "memory.md"), encoding="utf-8").read()
res = os.path.isfile(os.path.join(resource_tools.common_root(), "tools", "ln02-resource.md"))
print({"ok": "error" not in r and c.get("ok") and "LN02 project procedural lesson" in pending and "LN02 project procedural lesson" in mem and res and "LN02 resource body" not in pending})
PY
)"
  local ok=0
  printf '%s' "$out" | grep -q "'ok': True" && ok=1
  rm -rf "$T"
  [ "$ok" = 1 ] \
    && case_pass "显式 Line-B 兜底保留:project-memory 入 pending;resource 只落资料层不进 weekly reflect" \
    || case_fail "Line-B explicit deposit/resource 分流异常:$(printf '%s' "$out" | tail -c 220)"
}

CASE LN03 learn auto "搬运:promote-learned 把候选区 skill 搬进资源中心 + 删候选副本"
tc_LN03() {
  local T; T="$(mktemp -d)"; local HH="$T/hh" TD="$T/team"
  storage_fixture "$T/storage" oc-core
  mkdir -p "$HH/profiles/dev/skills/sd/cand-x" "$TD/core/skills"
  printf -- '---\nname: cand-x\ndescription: 候选一条\n---\n# b\nz\n' > "$HH/profiles/dev/skills/sd/cand-x/SKILL.md"
  printf 'resources:\n- name: existing\n  labels:\n    kind: skill\n    hand: "*"\n    project: "*"\n    division: engineering\n  description: x\n' > "$TD/core/catalog.yaml"
  printf 'roles:\n- name: dev\n  labels:\n    division: engineering\n' > "$TD/core/roster.yaml"
  local out; out="$(OC_STORAGE_ROOT="$T/storage" OC_USAGE_LEDGER="$T/usage.jsonl" python3 "$REPO_DIR/brain-mcp/offline/sourcing/promote-learned.py" --role dev --skill cand-x \
      --hermes-home "$HH" --team-dir "$TD" 2>&1)"
  local ok=0
  if printf '%s' "$out" | grep -qE '"ok": *true' && [ -f "$TD/core/skills/cand-x.md" ] \
     && grep -q "^- name: cand-x" "$TD/core/catalog.yaml" \
     && grep -q "from: candidate" "$TD/core/skills/cand-x.md" \
     && [ ! -d "$HH/profiles/dev/skills/sd/cand-x" ] \
     && grep -q '"kind": "skill_promoted"' "$T/usage.jsonl" 2>/dev/null \
     && grep -q '"outcome": "candidate"' "$T/usage.jsonl" 2>/dev/null; then ok=1; fi   # 漏斗④(ADR 0056)
  rm -rf "$T"
  [ "$ok" = 1 ] && case_pass "搬运:候选→资源中心(from:candidate)+ 候选副本已删 + 漏斗事件入账" \
    || case_fail "搬运/漏斗异常:$(printf '%s' "$out" | tail -c 140)"
}

CASE LN04 learn auto "通用性:codex adapter 保留 /learn + learn_deposit 工具面,不再投自定义回流 hook"
tc_LN04() {
  local H; H="$(mktemp -d)"
  CODEX_HOME="$H" TEAM_DIR="$REPO_DIR/team" bash "$REPO_DIR/team/materialize/compile/codex/apply.sh" >/dev/null 2>&1 || true
  local ok=0 had=no
  [ -f "$H/AGENTS.md" ] && had=yes
  if [ -f "$H/AGENTS.md" ] && grep -q "/learn" "$H/AGENTS.md" \
     && grep -q "oc-commands/learn.md" "$H/AGENTS.md" \
     && grep -q "learn_deposit" "$H/AGENTS.md" \
     && grep -q "跨机器、跨手、跨会话" "$H/AGENTS.md" \
     && grep -q "项目记忆、项目资料、共享 resource 或 team 资源 draft" "$H/AGENTS.md" \
     && ! grep -q "蒸馏成一条 skill" "$H/AGENTS.md" \
     && grep -q "oc-memory-tiering" "$REPO_DIR/CLAUDE.md"; then ok=1; fi
  rm -rf "$H"
  [ "$ok" = 1 ] \
	    && case_pass "codex AGENTS.md + 项目 CLAUDE.md 均带 /learn vs 本地 memory 分流轻说明" \
	    || case_fail "CLAUDE/AGENTS 缺 /learn 或 memory 分流轻说明(AGENTS.md=$had)= 平台通用性漂移"
}

CASE LN05 learn auto "一键多平台:oc-init 自动检测在装平台、逐个 project.sh --apply;cc 旧入口委托统一入口"
tc_LN05() {
  local U="$REPO_DIR/team/materialize/install/oc-init.sh" S="$REPO_DIR/team/materialize/compile/cc/oc-init.sh" ok=1
  bash -n "$U" 2>/dev/null || ok=0                                  # 统一入口语法
  bash -n "$S" 2>/dev/null || ok=0                                  # cc shim 语法
  grep -q "command -v claude" "$U" && grep -q "command -v codex" "$U" || ok=0   # 检测 cc+codex
  grep -q 'dispatch.sh "$p" --apply' "$U" || ok=0                    # 逐平台 apply
  grep -q "OC_INIT_PLATFORMS=cc" "$S" && grep -q "oc-init.sh" "$S" || ok=0      # cc 旧入口委托(锁 cc)
  [ "$ok" = 1 ] \
    && case_pass "统一 oc-init 检测 cc+codex 逐个 apply;cc 旧入口委托(锁 cc)= 一键多平台" \
    || case_fail "oc-init 多平台入口结构不符"
}

CASE LN06 learn auto "一键:同机有 codex 时 adapter 自动注册 brain-mcp 进 config.toml(无 codex→skip)"
tc_LN06() {
  command -v codex >/dev/null 2>&1 || { case_skip "本机无 codex CLI,跳过自动注册测"; return; }
  local H; H="$(mktemp -d)"   # CODEX_HOME 隔离 → 不碰真 ~/.codex
  OC_TS_IP=100.80.85.62 CODEX_HOME="$H" TEAM_DIR="$REPO_DIR/team" \
    bash "$REPO_DIR/team/materialize/compile/codex/apply.sh" >/dev/null 2>&1 || true
  local ok=0
  grep -q "mcp_servers.brain-mcp" "$H/config.toml" 2>/dev/null \
    && grep -q "100.80.85.62" "$H/config.toml" 2>/dev/null && ok=1
  rm -rf "$H"
  [ "$ok" = 1 ] && case_pass "同机 codex:自动注册 brain-mcp 进 CODEX_HOME/config.toml(无需人敲)" \
    || case_fail "自动注册未写进 config.toml"
}

CASE LN07 learn auto "webui promote:候选台账 → gen-portal-view 出 pending_promote + 全文 + promote 命令"
tc_LN07() {
  local H; H="$(mktemp -d)"
  storage_fixture "$H/storage" oc-core
  # resolve_hermes_home()/oc_ledger() 现在只经 Storage 解析(OC_HERMES_HOME 已是死参数,
  # ADR 0113 后 Provider Home 本身也是 OC_STORAGE_ROOT 下一段),先问 Storage 真实路径在哪,
  # 治具就写去哪 —— 不在 bash 里手搓一份平行的路径猜测。
  local out; out="$(OC_STORAGE_ROOT="$H/storage" python3 - "$REPO_DIR" <<'PY' 2>&1
import json, os, sys, importlib.util as u
repo = sys.argv[1]
sys.path.insert(0, repo + "/team/materialize/state")
sys.path.insert(0, repo + "/team/materialize/model")
import oc_paths
home = oc_paths.resolve_hermes_home()
sk = os.path.join(home, "profiles/dev/skills/sd/ln07-cand")
os.makedirs(sk, exist_ok=True)
with open(os.path.join(sk, "SKILL.md"), "w", encoding="utf-8") as f:
    f.write("---\nname: ln07-cand\ndescription: 测试候选\n---\n# 全文\nXYZ-marker\n")
led = oc_paths.oc_ledger(".oc-candidates.json", ensure_dir=True)
with open(led, "w", encoding="utf-8") as f:
    json.dump([{"role": "dev", "skill": "ln07-cand", "path": "profiles/dev/skills/sd/ln07-cand",
                "learned_at": "2026-06-22", "note": "测试来源"}], f)

# 直测 _candidates()(不跑 build/不写真 portal.json → 零副作用)
s = u.spec_from_file_location("g", repo + "/team/materialize/compile/views/gen-portal-view.py")
g = u.module_from_spec(s); s.loader.exec_module(g)
c = g._candidates(set())
ok = bool(c) and c[0]["skill"] == "ln07-cand" and "XYZ-marker" in (c[0].get("content") or "") \
     and "promote-learned.py --role dev --skill ln07-cand" in (c[0].get("promote_cmd") or "") \
     and c[0].get("note") == "测试来源"
print("OK" if ok else "FAIL " + str(c)[:120])
PY
)"
  rm -rf "$H"
  printf '%s' "$out" | grep -q "^OK" \
    && case_pass "候选 → portal:pending_promote + 全文 content + 可复制 promote 命令(webui 红点数据契约)" \
    || case_fail "gen-portal-view 候选数据契约不符:$(printf '%s' "$out" | tail -c 120)"
}

CASE LN08 learn auto "CC adapter 不再安装 reflux-deposit 自定义学习提醒 hook"
tc_LN08() {
  local H; H="$(mktemp -d)"
  OC_CC_HOME="$H" TEAM_DIR="$REPO_DIR/team" bash "$REPO_DIR/team/materialize/compile/cc/apply.sh" >/dev/null 2>&1 || true
  local ok=0
  if [ -f "$H/settings.json" ] \
     && ! grep -q "oc-reflux-deposit.sh" "$H/settings.json" \
     && [ ! -f "$H/hooks/oc-reflux-deposit.sh" ]; then ok=1; fi
  rm -rf "$H"
  [ "$ok" = 1 ] \
    && case_pass "CC apply 后 settings/hooks 均无 oc-reflux-deposit;学习提醒交给平台原生 memory 或显式 /learn" \
    || case_fail "reflux-deposit hook 仍被安装"
}

CASE LN09 learn auto "Line B-lite reflect:pending → 假 hermes 真跑脚本 → legacy candidate + team_resource_draft"
tc_LN09() {
  local T; T="$(mktemp -d)"; local HH="$T/hh"
  storage_fixture "$T/storage" oc-core
  mkdir -p "$T/bin" "$HH/profiles/dev" "$HH/projects/one-creator"
  cat > "$T/bin/hermes" <<'SH'
#!/usr/bin/env sh
set -eu
mkdir -p "$HERMES_HOME/skills/reflected/line-b-e2e"
cat > "$HERMES_HOME/skills/reflected/line-b-e2e/SKILL.md" <<'EOF'
---
name: line-b-e2e
description: Reflect produced e2e skill
---
# Line B E2E

Use project memory only for short procedural lessons.
EOF
echo '{"fake":"hermes-ok"}'
SH
  chmod +x "$T/bin/hermes"
  HERMES_HOME="$HH" OC_HERMES_HOME="$HH" OC_MEMORY_ROOT="$HH/memory" OC_REFLUX_DIR="$HH/memory/.reflux" \
      OC_CURATED_MEMORY_ROOT="$HH/curated" OC_REFLUX_SLUG=one-creator python3 - "$REPO_DIR" <<'PY'
import sys
sys.path.insert(0, sys.argv[1] + "/brain-mcp")
import _paths  # noqa: F401
import principal_ctx, reflux
principal_ctx.set_current("founder")
reflux.deposit("Line-B e2e: procedural lesson should become a reviewed draft", role="dev", title="LN09")
PY
  local out
  out="$(PATH="$T/bin:$PATH" HERMES_HOME="$HH" OC_HERMES_HOME="$HH" OC_BRAIN_MCP_DIR="$REPO_DIR/brain-mcp" \
      OC_STORAGE_ROOT="$T/storage" \
      OC_MEMORY_ROOT="$HH/memory" OC_REFLUX_DIR="$HH/memory/.reflux" OC_CURATED_MEMORY_ROOT="$HH/curated" \
      OC_REFLUX_TIMEOUT=30 OC_REFLUX_MAX_TURNS=3 \
      python3 "$REPO_DIR/brain-mcp/offline/sourcing/oc-reflux-reflect.py" 2>&1)"
  # drafts/candidates 现经 Storage 解析(ADR 0113),不再落 $HH/projects/one-creator/* ——
  # 问 Storage 真实路径在哪,断言就查那里,不手搓一份平行猜测。
  local ledgers; ledgers="$(OC_STORAGE_ROOT="$T/storage" python3 - "$REPO_DIR" <<'PY'
import sys
sys.path.insert(0, sys.argv[1] + "/team/materialize/state")
import oc_paths
print(oc_paths.oc_ledger(".oc-team-drafts.json"))
print(oc_paths.oc_ledger(".oc-candidates.json"))
PY
)"
  local draft; draft="$(sed -n '1p' <<<"$ledgers")"
  local cand;  cand="$(sed -n '2p' <<<"$ledgers")"
  local ok=0
  if printf '%s' "$out" | grep -q '"drafts"' \
     && [ -f "$draft" ] && grep -q '"source": "reflux_reflect"' "$draft" \
     && grep -q '"name": "line-b-e2e"' "$draft" \
     && [ -f "$cand" ] && grep -q '"skill": "line-b-e2e"' "$cand" \
     && [ -d "$HH/memory/.reflux/shipped" ]; then ok=1; fi
  rm -rf "$T"
  [ "$ok" = 1 ] \
    && case_pass "reflect 真跑脚本:fake hermes 产 skill → legacy candidate + team_resource_draft + pending rotate" \
    || case_fail "reflect draft 链异常:$(printf '%s' "$out" | tail -c 260)"
}

# ── live:真 reflect 链(取代旧 reflux-lab 的行为测;LLM+docker,仅 run.sh live)──
CASE LN10 learn live "★live★ deposit(dev)→ orchestrator 真炼 → 候选台账/draft + portal pending_promote(红点真链)"
tc_LN10() {
  command -v docker >/dev/null 2>&1 && docker ps --format '{{.Names}}' | grep -q oc-hermes-agent \
    || { case_skip "无 docker / agent 容器未起,跳过 live reflect 测"; return; }
  # 1) deposit 一条实质 dev 学习(distill-worthy,非可删探针)
  python3 "$REPO_DIR/e2e/lib/mcp_call.py" "${EP_ORCH:-http://${OC_TS_IP}:8932/mcp}" learn_deposit \
    "{\"content\":\"e2e LN08 $RUN_ID: 在 oc-e2e-demo 给 calc.py 加函数必须对非数字输入 raise CalcError、新函数登记进 OPS,否则 make check 红——这是可复用的项目约定。\",\"role\":\"dev\",\"title\":\"LN08 calc 约定\",\"project\":\"oc-e2e-demo\"}" >/dev/null 2>&1
  # 2) 跑 orchestrator(真 dev worker 炼 → 记候选 → 自动 regen portal)
  local r; r="$(docker exec oc-hermes-agent sh -c '
    export OC_BRAIN_MCP_DIR=/one-creator/brain-mcp OC_REFLUX_MAX_TURNS=12 OC_REFLUX_TIMEOUT=240 HERMES_HOME=/home/hermes/.hermes
    timeout 300 python3 /one-creator/brain-mcp/offline/sourcing/oc-reflux-reflect.py 2>&1 | tail -1' 2>&1)"
  # 3) 断言:reflect 记了候选(本次 ran 带 candidates)+ portal pending_promote ≥ 1
  local pend; pend="$(python3 -c "import json,os;p='$REPO_DIR/team/.gen/portal.json';print(json.load(open(p))['stats'].get('pending_promote',0) if os.path.isfile(p) else 0)" 2>/dev/null || echo 0)"
	  if printf '%s' "$r" | grep -q '"drafts"' && [ "${pend:-0}" -ge 1 ]; then
	    case_pass "真链通(强):reflect 本轮炼出新候选(ran.drafts)+ portal pending_promote=$pend"
  elif printf '%s' "$r" | grep -q '"ok": *true'; then
    case_pass "真链通:orchestrator 端到端跑完(deposit→worker→候选diff→portal regen 全经过;本轮 worker 判无新可沉淀,pend=$pend)"
  else
    case_fail "reflect 链异常:$(printf '%s' "$r" | tail -c 160)"
  fi
}
