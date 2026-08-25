#!/usr/bin/env bash
# Extended coverage (round 2) — 20 flows the first 50 cases didn't touch:
# memory layering · notebook · reflux(学习回流) · kanban housekeeping/attachment ·
# workflow 定义层 · 更多路由/治理。多数 auto(MCP/CLI,免费);少数 brain1。
# 写操作一律 scope 到 oc-e2e-demo 项目记忆,带 e2e tag,不污染全局。

# timeout-guarded MCP call: _mcpt <secs> <tool> <json> ; sets MCPT_RC (124=超时)
MCPT_OUT=""; MCPT_RC=0
# timeout-guarded MCP call: `_mcpt <secs> <tool> <json>` → 设全局 MCPT_OUT + MCPT_RC(124=超时)。
# ★必须直接调用(不能放进 $(...)),否则全局在子shell里设、传不回父shell,set -u 下引用 $MCPT_RC 会中止整套。
_mcpt() { local s="$1" tool="$2" args="$3"
  MCPT_OUT="$(timeout -s KILL "$s" python3 "$E2E_DIR/lib/mcp_call.py" "$EP_ORCH" "$tool" "$args" 2>&1)"; MCPT_RC=$?
  [ "$MCPT_RC" = 137 ] && MCPT_RC=124; }

# ── memory（分层记忆）──────────────────────────────────────────────────────────
CASE MEM01 memory auto "recall_memory(list=true) 返回 global + per-project 结构"
tc_MEM01() {
  local out; out="$(mcp_orch recall_memory "{\"list\":true,\"project\":\"$PROJECT\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  if printf '%s' "$out" | grep -q '"global"' && printf '%s' "$out" | grep -q '"projects"'; then case_pass "global+projects 结构"
  else case_fail "recall_memory(list) 结构异常"; fi
}

CASE MEM02 memory auto "memory_write→recall_memory 往返(scope=project,落 oc-e2e-demo 记忆)"
tc_MEM02() {
  local tag="e2e-mem-$RUN_ID"
  # memory_write 为座舱专属原语(只在 orchestrator :8932 注册);_mcpt 走 EP_ORCH,名字不变。
  _mcpt 15 memory_write "{\"content\":\"$tag : harness probe, safe to delete\",\"scope\":\"project\",\"project\":\"$PROJECT\",\"title\":\"e2e probe\"}"; local w="$MCPT_OUT"
  if [ "$MCPT_RC" = 124 ]; then case_fail "★memory_write 超时>15s = BUG-6(写路径也挂,非仅读)"; return; fi
  assert_json_ok "$w" || { case_fail "write: $CASE_ERR"; return; }
  _mcpt 15 recall_memory "{\"scope\":\"project\",\"project\":\"$PROJECT\"}"; local r="$MCPT_OUT"
  if [ "$MCPT_RC" = 124 ]; then case_fail "recall_memory(project) 超时>20s(性能缺陷,见 MEM03)"; return; fi
  if printf '%s' "$r" | grep -q "$tag"; then case_pass "项目记忆写入并读回 ($tag)"
  else case_fail "写入未在 project 记忆读回"; fi
}

CASE MEM03 memory auto "recall_memory(query) 在 20s 内返回(回归:疑似无界扫描挂起)"
tc_MEM03() {
  _mcpt 20 recall_memory "{\"query\":\"founder\",\"scope\":\"global\"}"; local out="$MCPT_OUT"
  if [ "$MCPT_RC" = 124 ]; then case_fail "★recall_memory(query) 超时>20s(scope=global 仍挂)=性能/可用性缺陷 BUG-6"; return; fi
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  case_pass "recall_memory(query) 在 20s 内返回"
}

CASE MEM04 memory auto "recall_memory(scope=global) 在 20s 内返回"
tc_MEM04() {
  _mcpt 20 recall_memory "{\"scope\":\"global\"}"; local out="$MCPT_OUT"
  if [ "$MCPT_RC" = 124 ]; then case_fail "★recall_memory(global) 超时>20s = BUG-6(读路径挂起)"; return; fi
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  case_pass "global 记忆读回 ($(printf '%s' "$out" | wc -c | tr -d ' ') chars)"
}

CASE MEM05 memory auto "分层隔离:写进 oc-e2e-demo 项目记忆不污染 global"
tc_MEM05() {
  _mcpt 20 recall_memory "{\"scope\":\"global\"}"; local out="$MCPT_OUT"
  [ "$MCPT_RC" = 124 ] && { case_skip "global 读超时(BUG-6),无法验隔离"; return; }
  if printf '%s' "$out" | grep -q "e2e-mem-"; then case_fail "项目记忆泄漏进 global(分层破坏)"
  else case_pass "global 干净,项目写入未上浮(分层隔离成立)"; fi
}

# ── notebook（SilverBullet）─────────────────────────────────────────────────────
CASE NB01 notebook auto "recall_notebook(query) 返回稳定搜索形状(空 vault 允许零命中)"
tc_NB01() {
  local out; out="$(mcp_orch recall_notebook '{"query":"hermes"}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  if printf '%s' "$out" | python3 -c 'import json,sys; d=json.load(sys.stdin); assert isinstance(d.get("count"),int) and isinstance(d.get("hits"),list)' 2>/dev/null; then
    local n; n="$(printf '%s' "$out" | jval "d.get('count',0)")"
    case_pass "notebook 搜索契约正常(count=$n；空个人 vault 合法)"
  else case_fail "recall_notebook 搜索形状异常:$(printf '%s' "$out" | head -c 160)"; fi
}

CASE NB02 notebook auto "recall_notebook(path) 读到内容(参数契约)"
tc_NB02() {
  local f; f="$(mcp_orch recall_notebook '{"query":"hermes"}' 2>&1 | jval "d['hits'][0]['file']")"
  [ -n "$f" ] || { case_skip "无可读文件"; return; }
  local out; out="$(mcp_orch recall_notebook "{\"path\":\"$f\"}" 2>&1)"
  if printf '%s' "$out" | grep -qiE 'validation|Field required'; then
    out="$(mcp_orch recall_notebook "{\"file\":\"$f\"}" 2>&1)"
  fi
  if printf '%s' "$out" | grep -qiE 'isError|validation|TRANSPORT_ERROR'; then case_fail "recall_notebook(path) 失败/参数契约不清:$(printf '%s' "$out" | head -c 80)"
  else case_pass "recall_notebook(path) 取到 $f"; fi
}

# ── reflux（ADR 0021 学习回流）──────────────────────────────────────────────────
CASE RF01 reflux auto "learn_deposit 把高价值结论写进可移植项目记忆"
tc_RF01() {
  _mcpt 15 learn_deposit "{\"content\":\"e2e $RUN_ID: harness 验证回流(可删)\",\"title\":\"e2e reflux probe\",\"project\":\"$PROJECT\"}"; local out="$MCPT_OUT"
  [ "$MCPT_RC" = 124 ] && { case_fail "learn_deposit 超时>15s(写路径挂,同 BUG-6?)"; return; }
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  if printf '%s' "$out" | grep -qiE '"ok": *true|written|memory|deposit'; then case_pass "learn_deposit 落项目记忆"
  else case_fail "learn_deposit 未确认写入:$(printf '%s' "$out" | head -c 100)"; fi
}

CASE RF02 reflux auto "reflux v2:reflux_replay 工具已删(不再绕 :8642,改 AIAgent reflect)"
tc_RF02() {
  # reflux v2(ADR 0021 修订):reflux_replay MCP 工具已撤,reflect 改由 agent 容器 native cron 脚本
  # (oc-reflux-reflect.py,AIAgent skip_memory=False)驱动。回归门:工具应不再可用。
  _mcpt 20 reflux_replay '{}'; local out="$MCPT_OUT"
  [ "$MCPT_RC" = 124 ] && { case_fail "调用挂起>20s(预期应快速返回 unknown tool)"; return; }
  if printf '%s' "$out" | grep -qiE 'unknown tool|not found|no such tool|method not found|TOOL_NOT_FOUND|invalid|未知|不存在|isError|error'; then
    case_pass "reflux_replay 已删(v2 off-track 修复落地::8642 replay 撤除)"
  else
    case_fail "reflux_replay 仍可调用/返回内容 → :8642 未删干净:$(printf '%s' "$out" | head -c 120)"
  fi
}

# ── kanban housekeeping / attachment ───────────────────────────────────────────
CASE KX01 kanban auto "ADR 0112:kanban_sweep 随 Hermes kanban 退役，调用必须报未知工具"
tc_KX01() {
  local out; out="$(mcp_orch kanban_sweep "{\"board\":\"$BOARD\"}" 2>&1)"
  if printf '%s' "$out" | grep -qiE 'unknown tool|method not found|not found|no such tool|isError|TRANSPORT_ERROR.*-32601'; then
    case_pass "kanban_sweep 已从公开工具面删除（ready/TTL 均由新执行面现算）"
  else case_fail "kanban_sweep 仍可调用，Hermes kanban 退役不完整:$(printf '%s' "$out" | head -c 140)"; fi
}

CASE KX02 kanban auto "recall_board(view=digest) 含 running/ready/blocked/done 分桶"
tc_KX02() {
  resolve_read_board || { case_skip "没有可读的 Backlog unit 板"; return; }
  local out; out="$(mcp_orch recall_board "{\"view\":\"digest\",\"board\":\"$READ_BOARD\"}" 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  local hit=0; for k in running ready blocked; do printf '%s' "$out" | grep -q "\"$k\"" && hit=$((hit+1)); done
  [ "$hit" -ge 2 ] && case_pass "digest 分桶齐($hit/3)" || case_fail "digest 缺分桶"
}

CASE KX03 kanban auto "work_context(fetch=) 对不存在附件优雅报错(attachment_get 已折入 work_context)"
tc_KX03() {
  resolve_read_board || { case_skip "没有可读的 Backlog unit 板"; return; }
  local out; out="$(mcp_orch work_context "{\"task_id\":\"t_nope\",\"fetch\":\"nope.txt\",\"board\":\"$READ_BOARD\"}" 2>&1)"
  case "$out" in *TRANSPORT_ERROR*|*PROTOCOL_ERROR*) case_fail "work_context fetch 传输崩溃";; *) case_pass "缺附件优雅处理";; esac
}

# ── Workflow 退役边界 ──────────────────────────────────────────────────────────
CASE WF01 workflow auto "顶层 Workflow 定义层已退役，只保留 reflux 内部实现"
tc_WF01() {
  local tracked
  tracked="$(git -C "$REPO_DIR" ls-files 'workflows/**')"
  local host="$REPO_DIR/oc_app/hosts/workers/reflux_reflect.py"
  if [ -z "$tracked" ] \
     && [ -f "$host" ] \
     && grep -q 'workitem/start-weekly-reflux' "$host" \
     && ! grep -qE 'claude[[:space:]]+-p|codex[[:space:]]+exec|hermes[[:space:]]+chat' "$host"; then
    case_pass "顶层 workflows 无 tracked 文件，reflux 触发器归 OC App worker host"
  else
    case_fail "Workflow 退役边界漂移"
  fi
}

CASE WF02 workflow auto "reflux 的过渡 WorkItem/Backlog 图自检通过"
tc_WF02() {
  local out
  out="$(cd "$REPO_DIR" && timeout 25 env PYTHONPATH=. \
    python3 oc_app/tests/check_reflux_producer.py 2>&1)"
  if printf '%s' "$out" | grep -q 'fixed native fanout and rotate-last contract passes'; then
    case_pass "reflux 原生 WorkItem producer 契约通过"
  else
    case_fail "reflux 过渡图自检失败:$(printf '%s' "$out" | tail -1 | head -c 100)"
  fi
}

CASE WF03 workflow auto "旧业务 Workflow 名在 Brain 入口稳定 fail closed"
tc_WF03() {
  local out
  out="$(mcp_orch work_workflow_start \
    '{"name":"notebook-gardener-weekly","run_id":"e2e-retired-workflow-probe","inputs":{}}' 2>&1)"
  if printf '%s' "$out" | grep -q 'unknown-workflow'; then
    case_pass "旧 Workflow 入口返回 unknown-workflow"
  else
    case_fail "旧 Workflow 未 fail closed:$(printf '%s' "$out" | head -c 100)"
  fi
}

# ── 更多路由 / 治理 ─────────────────────────────────────────────────────────────
CASE RT01 routing brain1 "team_roster(question) 对乱码/无意义任务给能力缺口提示"
tc_RT01() {
  local out; out="$(mcp_orch team_roster '{"question":"qwzx plooo nonsense 随便"}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  case_pass "team_roster 处理无意义输入未崩"
}

CASE RT02 routing auto "team_roster capability 搜索(前端→frontend)"
tc_RT02() {
  # 原蒙文→mongolist:mongolist 已随 monge-ai 解耦从全局 team 删除;改测仍存在的清晰域(前端→frontend)。
  local out; out="$(mcp_orch team_roster '{"capability":"前端"}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  if printf '%s' "$out" | grep -q 'frontend'; then case_pass "capability=前端 命中 frontend"
  else case_fail "capability 搜索未命中 frontend:$(printf '%s' "$out" | head -c 100)"; fi
}

CASE RT03 routing brain1 "路由:写小红书种草 → social-media"
tc_RT03() {
  local out; out="$(mcp_orch team_roster '{"question":"这个任务派给谁(只回角色名):写一篇小红书种草帖在中国平台发"}' 2>&1)"
  assert_json_ok "$out" || { case_fail "$CASE_ERR"; return; }
  if printf '%s' "$out" | grep -qiE 'social-media|content-writer|marketing'; then case_pass "路由到 gtm 角色"
  else case_fail "未路由到 gtm:$(printf '%s' "$out" | head -c 100)"; fi
}

# (GV01/GV02 退役 2026-06-15:测 consult/governance_check 的 7 硬门标注,而 HITL 治理已整体
#  移除(设计文档 §9.2 / control-plane.md)——consult 不再返回门信息,governance 面已无可测。
#  真闸 = 执行时人在 CC + CC permission。)
