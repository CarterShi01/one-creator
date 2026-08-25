#!/usr/bin/env bash
# cc-mock.sh — MOCK the human↔Claude-Code interaction with headless `claude -p`.
#
# WHY: the OC+CC loop normally needs a human to sit at CC, run /work, and drive a
# card to completion. To make the e2e flow autonomous we replay that human turn
# with `claude -p` (print mode). Since 2026-06-15 this bills the metered Agent-SDK
# pool — so it is HARD-GATED OFF and only ever runs inside `run.sh --live`.
#
# TRIPLE COST GATE (all must hold, else refuse + exit 3, ZERO spend):
#   1. OC_E2E_ALLOW_CC=1   — set ONLY by run.sh live mode, inside a restore-OFF trap.
#   2. team/.cc-allow-headless present in $LIVE_HOME (the cc.sh on toggle).
#   3. not a dry run (E2E_MODE=live).
#
# Usage:
#   cc-mock.sh --label <id> --brief "<text>"  [--cwd DIR] [--model M]
#              [--max-turns N] [--permission-mode MODE] [--expect-tool NAME]
#
# Emits a compact JSON summary to stdout: {ok, result, tools_used[], turns, transcript}
# Full stream-json transcript saved under e2e/report/.
set -uo pipefail

E2E_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LIVE_HOME="${OC_E2E_LIVE_HOME:-/home/claude-user/workspace/one-creator}"
RUN_ID="${E2E_RUN_ID:-adhoc}"

LABEL="mock"; BRIEF=""; CWD="${OC_E2E_DEMO_DIR:-$PWD}"
MODEL="${E2E_CC_MODEL:-claude-sonnet-4-6}"   # mock proves plumbing; sonnet to economize. Override for fidelity.
MAX_TURNS="${E2E_CC_MAX_TURNS:-25}"
PERM="${E2E_CC_PERM:-bypassPermissions}"
EXPECT_TOOL=""
while [ $# -gt 0 ]; do
  case "$1" in
    --label) LABEL="$2"; shift 2;;
    --brief) BRIEF="$2"; shift 2;;
    --brief-file) BRIEF="$(cat "$2")"; shift 2;;
    --cwd) CWD="$2"; shift 2;;
    --model) MODEL="$2"; shift 2;;
    --max-turns) MAX_TURNS="$2"; shift 2;;
    --permission-mode) PERM="$2"; shift 2;;
    --expect-tool) EXPECT_TOOL="$2"; shift 2;;
    *) echo "cc-mock: unknown arg $1" >&2; exit 64;;
  esac
done

# ── 工具须知前导(Contexture 网关模型) ────────────────────────────────────────
# 新架构:wire 只有 4 个网关动词(contexture_discover/open/invoke/invoke_read_only)。
# 业务操作经 contexture_invoke_read_only(读) 或 contexture_invoke(写) 的 ref 参数路由。
# ref 格式:「<domain>/<tool>」,如 work-execution/next-work。
# 旧名(mcp__brain-mcp__*、recall_board、kanban_*、work_signal 等)全部退役。
BRIEF="【OC 工具须知 — Contexture 网关模型】
你的所有 OC 业务操作都经 MCP 服务器「oc-app」的单一网关接口:
  ★ 读操作: contexture_invoke_read_only(ref=\"<domain>/<tool>\", arguments={...})
  ★ 写操作: contexture_invoke(ref=\"<domain>/<tool>\", arguments={...})
探索可用工具: contexture_discover 或 contexture_open(ref=\"<domain>\")。
常用 ref:
  work-execution/pending-work   → 看等你处理的工作
  work-execution/next-work      → 领一张卡(WRITE,含 claim=true/false)
  work-execution/card-context   → 读某张卡的详情
  work-execution/respond-work   → 回写结果/答复(WRITE,替代旧 work_signal)
  work-execution/complete-card  → 完成卡(WRITE)
  work-execution/block-card     → 标阻塞(WRITE)
  workitem/list-workitems       → 列项目 workitem
  workitem/get-workitem         → 读单个 workitem
  team/team-discuss             → 召集议事(WRITE)
⚠️ 旧名(recall_board/kanban_*/work_next/work_signal/work_context 等)已全部退役,
   ToolSearch 也找不到,直接用上面的 ref 即可。

$BRIEF"

# ── Cost gates ────────────────────────────────────────────────────────────────
refuse() { echo "⛔ cc-mock REFUSED ($1) — no claude -p invoked, zero spend." >&2; exit 3; }
[ "${OC_E2E_ALLOW_CC:-0}" = "1" ]            || refuse "OC_E2E_ALLOW_CC!=1 (live mode only)"
[ "${E2E_MODE:-dry}" = "live" ]              || refuse "E2E_MODE!=live"
[ -f "${OC_E2E_HEADLESS_GATE:-$LIVE_HOME/team/.cc-allow-headless}" ]  || refuse "headless cost gate OFF"
[ -n "$BRIEF" ]                              || { echo "cc-mock: --brief required" >&2; exit 64; }
command -v claude >/dev/null 2>&1            || { echo "cc-mock: claude not on PATH" >&2; exit 127; }
python3 - "$CWD" "${OC_E2E_SANDBOX_ROOT:-}" <<'PY' || refuse "cwd escapes isolated sandbox"
import os, sys
if not sys.argv[2]: raise SystemExit(1)
cwd, root = map(os.path.realpath, sys.argv[1:])
if os.path.commonpath([cwd, root]) != root or cwd == root:
    raise SystemExit(1)
PY
[ -d "$CWD/.git" ] && [ -n "$(git -C "$CWD" remote 2>/dev/null)" ] && refuse "sandbox cwd still has a git remote"

TRANSCRIPT="$E2E_DIR/report/cc-${LABEL}-${RUN_ID}.jsonl"
mkdir -p "$(dirname "$TRANSCRIPT")"

# OC_SESSION=1 activates the OC work-mode hooks (session-start/report-back/reflux),
# exactly as `oc-cc.sh founder` would. brain-mcp is already user-scoped registered.
# cwd = demo dir so the project auto-resolves to oc-e2e-demo and the 7 hard gates
# (no push/deploy/money/creds) are structurally unreachable in a throwaway repo.
(
  cd "$CWD" || exit 1
  OC_SESSION=1 OC_MCP_PERSONA=orchestrator \
  claude -p "$BRIEF" \
    --model "$MODEL" \
    --output-format stream-json --verbose \
    --permission-mode "$PERM" \
    --max-turns "$MAX_TURNS"
) > "$TRANSCRIPT" 2>>"$TRANSCRIPT.err"
rc=$?

# ── Parse stream-json transcript ──────────────────────────────────────────────
python3 - "$TRANSCRIPT" "$EXPECT_TOOL" "$rc" <<'PY'
import json, sys
path, expect, rc = sys.argv[1], sys.argv[2], int(sys.argv[3])
result_text=""; tools=[]; turns=0; ok=False
try:
    for line in open(path, encoding="utf-8", errors="replace"):
        line=line.strip()
        if not line: continue
        try: ev=json.loads(line)
        except Exception: continue
        t=ev.get("type")
        if t=="assistant":
            turns+=1
            for c in ev.get("message",{}).get("content",[]):
                if c.get("type")=="tool_use":
                    name=c.get("name","")
                    tools.append(name)
                    # In the Contexture gateway model the hand calls contexture_invoke/
                    # contexture_invoke_read_only; the business operation is the `ref`
                    # argument (e.g. "work-execution/next-work"). Record both the gateway
                    # verb and the ref so --expect-tool can match either.
                    inp=c.get("input") or {}
                    ref=inp.get("ref","") if isinstance(inp,dict) else ""
                    if ref:
                        tools.append(ref)  # record the op ref so it's matchable
        elif t=="result":
            result_text=ev.get("result","") or ev.get("error","")
            ok = (ev.get("subtype")=="success") and not ev.get("is_error", False)
except FileNotFoundError:
    pass
# Matching strategy (new gateway model):
#   1. Exact match on tool name or ref ("work-execution/next-work")
#   2. Suffix match for legacy callers ("work_next" matches "mcp__oc-app__work_next" or
#      "work-execution/next-work" via underscore↔hyphen normalization)
#   3. Old brain-mcp suffix style still works for gradual migration
def _norm(s): return s.lower().replace("-","").replace("_","").replace("/","")
expect_ok = (expect=="") or any(
    t==expect or
    t.split("__")[-1]==expect or
    _norm(t)==_norm(expect) or
    _norm(t.split("/")[-1])==_norm(expect.split("/")[-1])
    for t in tools)
summary={"ok": bool(ok and rc==0 and expect_ok), "rc": rc, "turns": turns,
         "tools_used": sorted(set(tools)), "expect_tool": expect, "expect_met": expect_ok,
         "result": (result_text or "")[:600], "transcript": path}
print(json.dumps(summary, ensure_ascii=False))
PY
