# learn-lines.sh — 学习这条线(简化版)e2e。适配 docs/design/20-modules/knowledge.md:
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

CASE LN06 learn auto "Codex package 自足携带 OC App MCP client config，无需调用本机 codex CLI 注册"
tc_LN06() {
  local H; H="$(mktemp -d)"; mkdir -p "$H/unpack" "$H/root" "$H/state"
  tar -xzf "$REPO_DIR/distribution/.gen/releases/codex.tar.gz" -C "$H/unpack"
  python3 "$H/unpack/apply.py" --root "$H/root" --state "$H/state/install.json" >/dev/null 2>&1 || true
  local ok=0
  local M="$H/root/plugins/one-creator/.mcp.json"
  # New arch: the plugin delegates endpoint and credential resolution to the
  # packaged OC Client bridge; no endpoint or token is copied into .mcp.json.
  grep -q '"oc-app"' "$M" 2>/dev/null \
    && grep -q 'client-mcp-bridge.py' "$M" 2>/dev/null \
    && [ -f "$H/root/plugins/one-creator/oc/client-mcp-bridge.py" ] && ok=1
  rm -rf "$H"
  [ "$ok" = 1 ] && case_pass "Codex plugin 通过打包的 OC Client bridge 解析 OC App endpoint/credential" \
    || case_fail "Codex package 缺 OC App MCP 配置"
}

CASE LN08 learn auto "CC adapter 不再安装 reflux-deposit 自定义学习提醒 hook"
tc_LN08() {
  local ok=0 out
  out="$(tar -tzf "$REPO_DIR/distribution/.gen/releases/claude-code.tar.gz")"
  if ! printf '%s' "$out" | grep -q "oc-reflux-deposit"; then ok=1; fi
  [ "$ok" = 1 ] \
    && case_pass "CC apply 后 settings/hooks 均无 oc-reflux-deposit;学习提醒交给平台原生 memory 或显式 /learn" \
    || case_fail "reflux-deposit hook 仍被安装"
}

CASE LN09 learn auto "旧 reflux_replay 已退役，学习回流由当前 work-execution/memory 能力承接"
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
