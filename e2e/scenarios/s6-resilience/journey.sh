#!/usr/bin/env bash
# ⚠ MIGRATING (2026-08-25): MCP tool names updated to Contexture gateway model.
# Old: recall_board/kanban_*/work_next → New: work-execution/*/workitem/* via contexture_invoke.
# This scenario is operator-driven (COCKPIT/live); auto-runnable steps verified in e2e/cases/.
# S6 journey — 韧性:脑挂(停两个 brain-mcp 容器,创始人已授权)→ 手侧降级诚实 → 脑回 → 对齐。
# ⚠️ 涉运行栈:仅停 brain-mcp 两容器 2-3 分钟(不动 hermes-agent/webui);trap 兜底必恢复。
set -uo pipefail
SCEN=s6
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"

S6_SOURCE="${OC_S6_PROJECT_DIR:-/home/claude-user/workspace/oc-e2e-demo}"
jc_git_clone_sandbox DEMO "$S6_SOURCE" s6-demo || exit 2
mkdir -p "$DEMO/.oc"
[ -f "$S6_SOURCE/.oc/project" ] && cp "$S6_SOURCE/.oc/project" "$DEMO/.oc/project" || printf '%s\n' oc-e2e-demo > "$DEMO/.oc/project"
[ -f "$S6_SOURCE/.oc/team.json" ] && cp "$S6_SOURCE/.oc/team.json" "$DEMO/.oc/team.json" || true
restore_brain() { docker start oc-brain-mcp-orchestrator oc-brain-mcp-cockpit-bot >/dev/null 2>&1 || true; }
s6_cleanup() { restore_brain; jc_cleanup; }
trap s6_cleanup EXIT INT TERM

# ── S6_DOWN:停脑(授权动作)+ 手侧 squad-sync 降级如实报因 ─────────────────────
if want S6_DOWN; then
  docker stop oc-brain-mcp-orchestrator oc-brain-mcp-cockpit-bot > "$OUT/steps/S6_DOWN.log" 2>&1
  sleep 3
  sync_out="$(cd "$DEMO" && python3 ~/.claude/skills/one-creator/hooks/lib/squad-sync.py sync 2>&1)"
  printf '%s\n' "$sync_out" >> "$OUT/steps/S6_DOWN.log"
  if grep -q "脑不可达(传输失败)" <<<"$sync_out" && grep -qE "cache|缓存|全拦" <<<"$sync_out"; then
    rec S6_DOWN pass "脑停后如实报传输失败；有缓存则保留、无缓存则 fail-closed 全拦"
  else rec S6_DOWN fail "降级话术不符:$(head -c 200 <<<"$sync_out")"; fi
fi

# ── S6_OFFLINE_CACHE:脑不在,手侧 /team 咨询缓存(.oc/team.json)仍可用 ─────────
if want S6_OFFLINE_CACHE; then
  if [ -s "$DEMO/.oc/team.json" ] && python3 -c "import json;d=json.load(open('$DEMO/.oc/team.json'));assert d.get('roster')" 2>/dev/null; then
    rec S6_OFFLINE_CACHE pass "离线期 .oc/team.json(roster+资源候选)在位可读——/team 咨询有本地底"
  else rec S6_OFFLINE_CACHE fail ".oc/team.json 缺失/无 roster——离线咨询无底"; fi
fi

# ── S6_UP:脑回 → sync 一次收敛(via brain)─────────────────────────────────────
if want S6_UP; then
  restore_brain; sleep 8
  sync_out="$(cd "$DEMO" && python3 ~/.claude/skills/one-creator/hooks/lib/squad-sync.py sync 2>&1)"
  printf '%s\n' "$sync_out" > "$OUT/steps/S6_UP.log"
  doctor_out="$(cd "$DEMO" && OC_BRAIN=http://$TS_IP:8932 bash "$SOURCE_REPO/distribution/cli/oc" doctor 2>&1)"
  printf '%s\n' "$doctor_out" >> "$OUT/steps/S6_UP.log"
  if grep -q "via brain" <<<"$sync_out" && grep -q "✓ 探活可达" <<<"$doctor_out"; then
    rec S6_UP pass "脑回后一次 sync 即 via brain 收敛;doctor 探活全绿"
  else rec S6_UP fail "恢复后未收敛,见 S6_UP.log"; fi
fi

echo "== s6 done → $OUT =="
