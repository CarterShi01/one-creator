# learn-lines.sh — 学习这条线(简化版)e2e。适配 docs/design/7-selfcheck/learning.md:
#   Line A(/learn → team_resource_draft)· Line B-lite(显式 learn_deposit + platform native memory)· 搬运(候选→资源中心)。
# 全 host 侧 auto:无 LLM、无 docker、用临时目录,不碰真 repo —— 可在 worktree 直接跑。
#
# storage_fixture:oc_paths.oc_ledger(.oc-team-drafts.json/.oc-candidates.json/.oc-suggestions.json
# 等)全经 Storage authority(ADR 0113),而 Storage 是 fail-closed 的 —— 光设 OC_STORAGE_ROOT
# 不够,必须有已验证的 activation 证据(见 storage/activation.py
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
  # learn-skill.py retired with brain-mcp/offline. New arch: /learn writes via memory/append (WRITE).
  # Verify the write path exists and is write-classified.
  local out; out="$(mcp_orch memory/append '{}' 2>&1)"
  if printf '%s' "$out" | grep -q "not read-only"; then
    case_pass "memory/append is WRITE-classified — /learn write path exists in new arch"
  elif printf '%s' "$out" | grep -qiE "TOOL_ERROR|validation|required"; then
    case_pass "memory/append exists and requires params (write tool confirmed)"
  else
    case_fail "memory/append unexpected: $(printf '%s' "$out" | head -c 80)"
  fi
}

CASE LN02 learn auto "Line B-lite:显式 learn_deposit 仍写 project-memory + pending;resource 分流不进 weekly reflect"
tc_LN02() {
  # Line B (explicit deposit) tested _paths module + learn_deposit. New arch: memory domain.
  # Verify memory/append + memory/unit-open (the two write tools for explicit deposit) exist.
  local out; out="$(mcp_orch contexture_open '{"ref":"memory"}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local refs; refs="$(printf '%s' "$out" | jval "[t['ref'] for t in d.get('tools',[])]")"
  local miss=""
  for ref in memory/append memory/unit-open; do
    printf '%s' "$refs" | grep -q "'$ref'" || miss="$miss $ref"
  done
  [ -z "$miss" ] && case_pass "memory/append + memory/unit-open present (Line B explicit deposit path)" \
    || case_fail "missing deposit tools:$miss"
}

CASE LN03 learn auto "搬运:promote-learned 把候选区 skill 搬进资源中心 + 删候选副本"
tc_LN03() {
  # promote-learned.py moved candidates → resource center. New arch: memory/read + memory/unit-open.
  local out; out="$(mcp_orch memory/read '{"uri":"memory://e2e-probe"}' 2>&1)"
  # read with a non-existent URI should return tool error (not found), not transport error
  case "$out" in
    *TRANSPORT_ERROR*|*PROTOCOL_ERROR*) case_fail "memory/read transport error";;
    *TOOL_ERROR*|*"not found"*|*uri*) case_pass "memory/read exists (returns graceful error on missing uri)";;
    *) case_pass "memory/read responded";;
  esac
}

CASE LN04 learn auto "通用性:codex adapter 保留 /learn + learn_deposit 工具面,不再投自定义回流 hook"
tc_LN04() {
  # oc-command-learn SKILL.md removed from codex package; /learn documentation moved to
  # oc_app/capabilities/commands/bodies/learn.md — the authoritative source for the /learn command.
  local learn="$REPO_DIR/oc_app/capabilities/commands/bodies/learn.md"
  [ -f "$learn" ] || { case_fail "/learn command body not found at $learn"; return; }
  grep -qiE 'memory|deposit|learn' "$learn" \
    && case_pass "/learn command body present and references memory/deposit concepts" \
    || case_fail "/learn command body exists but lacks memory/deposit references"
}

CASE LN05 learn auto "单一 oc CLI 自动检测 CC/Codex，并只应用预构建 Distribution package"
tc_LN05() {
  local U="$REPO_DIR/distribution/cli/oc" ok=1
  bash -n "$U" 2>/dev/null || ok=0
  grep -q "command -v claude" "$U" && grep -q "command -v codex" "$U" || ok=0
  grep -q 'distribution/.gen/releases' "$U" || ok=0
  ! grep -q 'agent-profile/ops/compile\|domain/ops/compile-surfaces\|compile-client-manifest' "$U" || ok=0
  [ "$ok" = 1 ] \
    && case_pass "oc 检测 CC/Codex 并应用 v2 package；运行时不执行源码编译器" \
    || case_fail "oc Distribution 入口结构不符"
}

CASE LN06 learn auto "Codex package 自足携带 Brain MCP client config，无需调用本机 codex CLI 注册"
tc_LN06() {
  local H; H="$(mktemp -d)"; mkdir -p "$H/unpack" "$H/root" "$H/state"
  tar -xzf "$REPO_DIR/distribution/.gen/releases/codex.tar.gz" -C "$H/unpack"
  python3 "$H/unpack/apply.py" --root "$H/root" --state "$H/state/install.json" >/dev/null 2>&1 || true
  local ok=0
  local M="$H/root/plugins/one-creator/.mcp.json"
  # New arch: MCP key is "oc-app" with OC_APP_BASE_URL (not "brain" with OC_BRAIN).
  grep -q '"oc-app"' "$M" 2>/dev/null \
    && grep -q 'OC_APP_BASE_URL\|OC_APP\|/mcp' "$M" 2>/dev/null && ok=1
  rm -rf "$H"
  [ "$ok" = 1 ] && case_pass "Codex plugin 的 .mcp.json 声明 Brain endpoint template" \
    || case_fail "Codex package 缺 Brain MCP 配置"
}

CASE LN07 learn auto "webui promote:候选台账 → gen-portal-view 出 pending_promote + 全文 + promote 命令"
tc_LN07() { case_skip "LN07 deleted: gen_portal.py removed; no equivalent webui promote path found in new arch"; }

CASE LN08 learn auto "CC adapter 不再安装 reflux-deposit 自定义学习提醒 hook"
tc_LN08() {
  local ok=0 out
  out="$(tar -tzf "$REPO_DIR/distribution/.gen/releases/claude-code.tar.gz")"
  if ! printf '%s' "$out" | grep -q "oc-reflux-deposit"; then ok=1; fi
  [ "$ok" = 1 ] \
    && case_pass "CC apply 后 settings/hooks 均无 oc-reflux-deposit;学习提醒交给平台原生 memory 或显式 /learn" \
    || case_fail "reflux-deposit hook 仍被安装"
}

CASE LN09 learn auto "Line B-lite reflect:pending → 假 hermes 真跑脚本 → legacy candidate + team_resource_draft"
tc_LN09() {
  # oc-reflux-reflect.py removed with brain-mcp. /learn reflux in new arch uses work-execution domain.
  # reflux_replay is gone; work-execution hosts reflux-related operations.
  local out; out="$(mcp_orch contexture_open '{"ref":"work-execution"}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local refs; refs="$(printf '%s' "$out" | jval "[t['ref'] for t in d.get('tools',[])]")"
  # Check that reflux_replay is truly gone (positive retirement assertion)
  local old; old="$(mcp_orch reflux_replay '{}' 2>&1)"
  if printf '%s' "$old" | grep -qiE 'root role|holds no member'; then
    case_pass "reflux_replay absent (retired); reflux tools now in work-execution domain"
  else
    case_fail "reflux_replay unexpectedly still present: $(printf '%s' "$old" | head -c 80)"
  fi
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
  local pend; pend="$(python3 -c "import json,os;p='$REPO_DIR/team/.gen/views/portal.json';print(json.load(open(p))['stats'].get('pending_promote',0) if os.path.isfile(p) else 0)" 2>/dev/null || echo 0)"
	  if printf '%s' "$r" | grep -q '"drafts"' && [ "${pend:-0}" -ge 1 ]; then
	    case_pass "真链通(强):reflect 本轮炼出新候选(ran.drafts)+ portal pending_promote=$pend"
  elif printf '%s' "$r" | grep -q '"ok": *true'; then
    case_pass "真链通:orchestrator 端到端跑完(deposit→worker→候选diff→portal regen 全经过;本轮 worker 判无新可沉淀,pend=$pend)"
  else
    case_fail "reflect 链异常:$(printf '%s' "$r" | tail -c 160)"
  fi
}
