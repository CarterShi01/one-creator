#!/usr/bin/env bash
# ⚠ MIGRATING (2026-08-25): MCP tool names updated to Contexture gateway model.
# Old: recall_board/kanban_*/work_next → New: work-execution/*/workitem/* via contexture_invoke.
# This scenario is operator-driven (COCKPIT/live); auto-runnable steps verified in e2e/cases/.
# S5 journey — 一脑 N 项目并行零串扰(Zone-0 为主,免费;两真项目:algorithm_practice + oc-e2e-demo)。
set -uo pipefail
SCEN=s5
source "$(dirname "${BASH_SOURCE[0]}")/../lib/journey-common.sh" "$@"

PA="algorithm_practice"; PB="oc-e2e-demo"
jc_git_clone_sandbox DA "${OC_S5_PROJECT_A:-/home/claude-user/workspace/algorithm_practice}" s5-a || exit 2
jc_git_clone_sandbox DB "${OC_S5_PROJECT_B:-/home/claude-user/workspace/oc-e2e-demo}" s5-b || exit 2
mkdir -p "$DA/.oc" "$DB/.oc"
printf '%s\n' "$PA" > "$DA/.oc/project"; printf '%s\n' "$PB" > "$DB/.oc/project"

sq_en() { mcp squad_get "{\"project\":\"$1\"}" | python3 -c "import json,sys; e=json.load(sys.stdin).get('enabled',{}); print(json.dumps(e,sort_keys=True))" 2>/dev/null; }
project_cards() { # project_cards <project>: all explicit work units, never ambiguous project=list
  local project="$1" b
  mcp recall_board '{"view":"boards"}' | \
    python3 -c "import json,sys; [print(x['slug']) for x in json.load(sys.stdin).get('boards',[]) if x['slug'].startswith('$project/')]" 2>/dev/null | \
  while IFS= read -r b; do
    [ -n "$b" ] && mcp recall_board "{\"view\":\"list\",\"board\":\"$b\",\"status\":\"\"}"
  done
}

# ── S5_SQUAD_ISO:A 开资源,B 不得跟着出现;还原后两边全空 ─────────────────────
if want S5_SQUAD_ISO; then
  b0="$(sq_en "$PB")"
  mcp squad_set "{\"project\":\"$PA\",\"kind\":\"skill\",\"enable\":[\"software-development\"]}" >/dev/null
  a1="$(sq_en "$PA")"; b1="$(sq_en "$PB")"
  mcp squad_set "{\"project\":\"$PA\",\"kind\":\"skill\",\"disable\":[\"software-development\"]}" >/dev/null
  if grep -q software-development <<<"$a1" && [ "$b0" = "$b1" ] && ! grep -q software-development <<<"$b1"; then
    rec S5_SQUAD_ISO pass "A enable 只落 A;B squad 前后零变化(隔离成立)"
  else rec S5_SQUAD_ISO fail "a1=$a1 b0=$b0 b1=$b1"; fi
fi

# ── S5_BOARD_ISO:两板卡互不可见(A 落探针卡,B 板查不到;随即 cancel)──────────
if want S5_BOARD_ISO; then
  marker="S5 板隔离探针 $(date +%s%N)"
  cm="$(mcp team_commit "{\"project\":\"$PA\",\"goal\":\"S5 隔离探针\",\"subtasks\":[{\"title\":\"$marker\",\"body\":\"e2e 探针,建后即取消。\",\"assignee\":\"dev\"}]}")"
  pid="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('staged',[{}])[0].get('id',''))" <<<"$cm" 2>/dev/null)"
  root_id="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('root_id',''))" <<<"$cm" 2>/dev/null)"
  pboard="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('board',''))" <<<"$cm" 2>/dev/null)"
  inB="$(project_cards "$PB" | grep -Fc "$marker" || true)"
  inA="$([ -n "$pboard" ] && mcp recall_board "{\"view\":\"list\",\"board\":\"$pboard\",\"status\":\"\"}" | grep -Fc "$marker" || true)"
  [ -n "$pid" ] && [ -n "$pboard" ] && mcp kanban_cancel "{\"task_id\":\"$pid\",\"board\":\"$pboard\",\"reason\":\"S5 探针清理\"}" >/dev/null
  [ -n "$root_id" ] && [ -n "$pboard" ] && mcp kanban_cancel "{\"task_id\":\"$root_id\",\"board\":\"$pboard\",\"reason\":\"S5 探针根卡清理\"}" >/dev/null 2>&1 || true
  left="$([ -n "$pboard" ] && mcp recall_board "{\"view\":\"list\",\"board\":\"$pboard\",\"status\":\"\"}" | \
    python3 -c "import json,sys; print(sum(c.get('status') not in ('done','cancelled','archived') for c in json.load(sys.stdin).get('cards',[])))" 2>/dev/null || echo 1)"
  if [ "${inA:-0}" -ge 1 ] && [ "${inB:-0}" = 0 ] && [ "${left:-1}" = 0 ]; then
    rec S5_BOARD_ISO pass "A 板见探针($pid),B 板零可见;子卡与根卡均已清理"
  else rec S5_BOARD_ISO fail "inA=$inA inB=$inB pid=$pid root=$root_id left=$left"; fi
fi

# ── S5_RESOLVER:目录切换即身份切换(锚判据零漂移;免费)────────────────────────
if want S5_RESOLVER; then
  RESOLVER="$HOME/.claude/skills/one-creator/hooks/lib/oc_project.py"
  ra="$(cd "$DA" && python3 "$RESOLVER" 2>/dev/null || true)"
  rb="$(cd "$DB" && python3 "$RESOLVER" 2>/dev/null || true)"
  # oc_project.py 可能是库不是 CLI —— 兜底用 python -c 调 oc_slug()
  [ -z "$ra" ] && ra="$(cd "$DA" && python3 -c "import sys;sys.path.insert(0,'$HOME/.claude/skills/one-creator/hooks/lib');import oc_project;print(oc_project.oc_slug())" 2>/dev/null)"
  [ -z "$rb" ] && rb="$(cd "$DB" && python3 -c "import sys;sys.path.insert(0,'$HOME/.claude/skills/one-creator/hooks/lib');import oc_project;print(oc_project.oc_slug())" 2>/dev/null)"
  rz="$(cd /tmp && python3 -c "import sys;sys.path.insert(0,'$HOME/.claude/skills/one-creator/hooks/lib');import oc_project;print(repr(oc_project.oc_slug()))" 2>/dev/null)"
  if [ "$ra" = "$PA" ] && [ "$rb" = "$PB" ] && grep -q "''" <<<"$rz"; then
    rec S5_RESOLVER pass "resolver:A=$ra B=$rb 无锚目录=''(三态全对,快速切换零漂移)"
  else rec S5_RESOLVER fail "ra=$ra rb=$rb rz=$rz"; fi
fi

# ── S5_MEMORY_ISO:A 的 deposit 不见于 B 的项目记忆(仅走公开协议)───────────
if want S5_MEMORY_ISO; then
  marker="S5-iso-$(date +%s)"
  deposited="$(mcp learn_deposit "{\"content\":\"[e2e S5 隔离探针 $marker] 测完即可忽略\",\"project\":\"$PA\"}")"
  inA="$(mcp recall_memory "{\"query\":\"$marker\",\"scope\":\"project\",\"project\":\"$PA\"}" | python3 -c "import json,sys;print(json.load(sys.stdin).get('count',0))" 2>/dev/null || echo 0)"
  inB="$(mcp recall_memory "{\"query\":\"$marker\",\"scope\":\"project\",\"project\":\"$PB\"}" | python3 -c "import json,sys;print(json.load(sys.stdin).get('count',0))" 2>/dev/null || echo 0)"
  if [ "${inA:-0}" -ge 1 ] && [ "${inB:-0}" = 0 ]; then
    rec S5_MEMORY_ISO pass "公开 learn/recall 协议确认 deposit 只落 A；B 零可见"
  else rec S5_MEMORY_ISO fail "deposit=$deposited inA=$inA inB=$inB"; fi
fi

echo "== s5 done → $OUT =="
