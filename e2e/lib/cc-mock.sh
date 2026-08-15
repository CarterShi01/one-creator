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

# ── 工具须知前导(钉死意图工具名,防 mock 去 ToolSearch 已重命名的旧名)──────────────
# brain-mcp 工具是 deferred(经 ToolSearch 加载);mock(真 claude -p)有时凭旧习惯搜 my_work/kanban_*
# 这些【已重命名】的名字 → 找不到 → 误判"未挂载"(CC07 实测)。前导明确新意图名 + 旧名已废。
BRIEF="【brain-mcp 工具须知】你的看板/团队能力 = brain-mcp 意图工具(MCP 名 mcp__brain-mcp__<name>):
work_next(领等你的卡)· work_context(读卡,fetch=取附件)· work_signal(回写 done/blocked/failed)·
work_alive(轮询存活)· work_report(跨界发现)· recall_board(看板,view=mine/list/boards/digest)·
recall_memory · recall_notebook · team_surface/team_commit/team_roster(座舱)。
若工具未直接出现在列表(deferred),用 ToolSearch 搜**这些新意图名**加载;
⚠️**旧名 my_work / kanban_get / kanban_complete / kanban_list / signal 等已全部重命名,搜不到是正常,改用上面的新名**。
回写卡只能 work_signal(桥做原生 complete),别直接 complete。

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
                    tools.append(c.get("name"))
        elif t=="result":
            result_text=ev.get("result","") or ev.get("error","")
            ok = (ev.get("subtype")=="success") and not ev.get("is_error", False)
except FileNotFoundError:
    pass
# expect 用裸意图名(work_next),但 MCP 工具记录为全名(mcp__brain-mcp__work_next)→ 按后缀匹配
expect_ok = (expect=="") or any(t==expect or t.split("__")[-1]==expect for t in tools)
summary={"ok": bool(ok and rc==0 and expect_ok), "rc": rc, "turns": turns,
         "tools_used": sorted(set(tools)), "expect_tool": expect, "expect_met": expect_ok,
         "result": (result_text or "")[:600], "transcript": path}
print(json.dumps(summary, ensure_ascii=False))
PY
