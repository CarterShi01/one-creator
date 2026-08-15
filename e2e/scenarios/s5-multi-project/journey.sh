#!/usr/bin/env bash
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
  cm="$(mcp team_commit "{\"board\":\"$PA\",\"goal\":\"S5 隔离探针\",\"subtasks\":[{\"title\":\"S5 板隔离探针(勿执行)\",\"description\":\"e2e 探针,建后即取消。\",\"assignee\":\"dev\"}]}")"
  pid="$(python3 -c "import json,sys; print(json.load(sys.stdin).get('staged',[{}])[0].get('id',''))" <<<"$cm" 2>/dev/null)"
  inB="$(mcp recall_board "{\"view\":\"list\",\"project\":\"$PB\"}" | grep -c 'S5 板隔离探针' || true)"
  inA="$(mcp recall_board "{\"view\":\"list\",\"project\":\"$PA\"}" | grep -c 'S5 板隔离探针' || true)"
  [ -n "$pid" ] && mcp kanban_cancel "{\"task_id\":\"$pid\",\"board\":\"$PA\",\"reason\":\"S5 探针清理\"}" >/dev/null
  if [ "${inA:-0}" -ge 1 ] && [ "${inB:-0}" = 0 ]; then
    rec S5_BOARD_ISO pass "A 板见探针($pid),B 板零可见;已 cancel"
  else rec S5_BOARD_ISO fail "inA=$inA inB=$inB pid=$pid"; fi
fi

# ── S5_RESOLVER:目录切换即身份切换(锚判据零漂移;免费)────────────────────────
if want S5_RESOLVER; then
  ra="$(cd "$DA" && python3 ~/.claude/hooks/lib/oc_project.py 2>/dev/null || true)"
  rb="$(cd "$DB" && python3 ~/.claude/hooks/lib/oc_project.py 2>/dev/null || true)"
  # oc_project.py 可能是库不是 CLI —— 兜底用 python -c 调 oc_slug()
  [ -z "$ra" ] && ra="$(cd "$DA" && python3 -c "import sys;sys.path.insert(0,'$HOME/.claude/hooks/lib');import oc_project;print(oc_project.oc_slug())" 2>/dev/null)"
  [ -z "$rb" ] && rb="$(cd "$DB" && python3 -c "import sys;sys.path.insert(0,'$HOME/.claude/hooks/lib');import oc_project;print(oc_project.oc_slug())" 2>/dev/null)"
  rz="$(cd /tmp && python3 -c "import sys;sys.path.insert(0,'$HOME/.claude/hooks/lib');import oc_project;print(repr(oc_project.oc_slug()))" 2>/dev/null)"
  if [ "$ra" = "$PA" ] && [ "$rb" = "$PB" ] && grep -q "''" <<<"$rz"; then
    rec S5_RESOLVER pass "resolver:A=$ra B=$rb 无锚目录=''(三态全对,快速切换零漂移)"
  else rec S5_RESOLVER fail "ra=$ra rb=$rb rz=$rz"; fi
fi

# ── S5_MEMORY_ISO:A 的 deposit 不见于 B 的项目记忆(脑侧文件级断言,免费)──────
if want S5_MEMORY_ISO; then
  marker="S5-iso-$(date +%s)"
  python3 "$E2E/lib/mcp_call.py" "$EP_COCKPIT" learn_deposit "{\"content\":\"[e2e S5 隔离探针 $marker] 测完即可忽略\",\"project\":\"$PA\"}" >/dev/null 2>&1
  inA="$(grep -c "$marker" "$REPO/hermes-home/projects/$PA/memory.md" 2>/dev/null || true)"; 
  inB="$(grep -c "$marker" "$REPO/hermes-home/projects/$PB/memory.md" 2>/dev/null || true)"; 
  if [ "${inA:-0}" -ge 1 ] && [ "${inB:-0}" = 0 ]; then
    rec S5_MEMORY_ISO pass "deposit 只落 A 项目记忆(marker=$marker);B 零可见"
  else rec S5_MEMORY_ISO fail "inA=$inA inB=$inB"; fi
fi

echo "== s5 done → $OUT =="
