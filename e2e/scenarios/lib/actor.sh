#!/usr/bin/env bash
# actor.sh — Mode B 盲测 actor:真 claude -p 扮演「坐在 CC 前的自然人」的一轮输入。
#
# 与 lib/cc-mock.sh 的三点不同(那边是功能 mock,这边是体验盲测):
#   1. 【零小抄】不注入任何工具须知/命令列表 —— 可发现性是被测项。
#   2. 【多轮】--session-file 持久化 session id,同一旅程各步 --resume 续同一会话。
#   3. 【可换 MCP 面】--mcp-config 可把 brain-mcp 钉到 thin :8930(partner 视角),
#      不动用户级注册(founder 视角用真实环境,一动就不真了)。
#
# 成本门与 cc-mock 完全同款(三重门,拒了零花费)。
# 产物:stream-json 原始 transcript + condensed .md(给 judge)+ 单行 JSON 摘要(stdout)。
set -uo pipefail

E2E_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LIVE_HOME="${OC_E2E_LIVE_HOME:-/home/claude-user/workspace/one-creator}"
RUN_ID="${E2E_RUN_ID:-adhoc}"
OUT_DIR="${MODEB_OUT:-$E2E_DIR/report/mode-b/$RUN_ID}"

LABEL="step"; MSG=""; CWD="$PWD"; MODEL="${E2E_CC_MODEL:-claude-sonnet-4-6}"
MAX_TURNS="${E2E_CC_MAX_TURNS:-25}"; PERM="${E2E_CC_PERM:-bypassPermissions}"
SESSION_FILE=""; MCP_CONFIG=""; APPEND_SYSTEM=""
while [ $# -gt 0 ]; do
  case "$1" in
    --label) LABEL="$2"; shift 2;;
    --msg) MSG="$2"; shift 2;;
    --cwd) CWD="$2"; shift 2;;
    --model) MODEL="$2"; shift 2;;
    --max-turns) MAX_TURNS="$2"; shift 2;;
    --session-file) SESSION_FILE="$2"; shift 2;;
    --mcp-config) MCP_CONFIG="$2"; shift 2;;
    --persona) APPEND_SYSTEM="$2"; shift 2;;   # persona 进 system 追加,不进用户消息
    *) echo "actor: unknown arg $1" >&2; exit 64;;
  esac
done

refuse() { echo "⛔ actor REFUSED ($1) — zero spend." >&2; exit 3; }
[ "${OC_E2E_ALLOW_CC:-0}" = "1" ]           || refuse "OC_E2E_ALLOW_CC!=1"
[ "${E2E_MODE:-dry}" = "live" ]             || refuse "E2E_MODE!=live"
[ -f "$LIVE_HOME/team/.cc-allow-headless" ] || refuse "cc toggle OFF"
[ -n "$MSG" ]                               || { echo "actor: --msg required" >&2; exit 64; }
command -v claude >/dev/null 2>&1           || { echo "actor: no claude" >&2; exit 127; }

mkdir -p "$OUT_DIR/steps"
TRANSCRIPT="$OUT_DIR/steps/${LABEL}.jsonl"

ARGS=( -p "$MSG" --model "$MODEL" --output-format stream-json --verbose
       --permission-mode "$PERM" --max-turns "$MAX_TURNS" )
[ -n "$APPEND_SYSTEM" ] && ARGS+=( --append-system-prompt "$APPEND_SYSTEM" )
[ -n "$MCP_CONFIG" ] && ARGS+=( --mcp-config "$MCP_CONFIG" --strict-mcp-config )
if [ -n "$SESSION_FILE" ] && [ -s "$SESSION_FILE" ]; then
  ARGS+=( --resume "$(cat "$SESSION_FILE")" )
fi

( cd "$CWD" && OC_SESSION=1 claude "${ARGS[@]}" ) > "$TRANSCRIPT" 2>>"$TRANSCRIPT.err"
rc=$?

python3 - "$TRANSCRIPT" "$OUT_DIR/steps/${LABEL}.md" "${SESSION_FILE:-}" "$rc" <<'PY'
import json, sys
tp, md, sf, rc = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
sid=""; turns=0; tools=[]; errs=0; result=""; lines=[]
for raw in open(tp, encoding="utf-8", errors="replace"):
    try: ev=json.loads(raw)
    except Exception: continue
    t=ev.get("type")
    if t=="system" and ev.get("subtype")=="init": sid=ev.get("session_id","")
    elif t=="assistant":
        turns+=1
        for b in ev.get("message",{}).get("content",[]):
            if b.get("type")=="text" and b.get("text","").strip():
                lines.append("**CC:** "+b["text"].strip())
            elif b.get("type")=="tool_use":
                tools.append(b.get("name","?"))
                lines.append(f"`tool: {b.get('name','?')}` args≈{json.dumps(b.get('input',{}),ensure_ascii=False)[:200]}")
    elif t=="user":
        for b in ev.get("message",{}).get("content",[]) if isinstance(ev.get("message",{}).get("content"),list) else []:
            if b.get("type")=="tool_result" and b.get("is_error"): errs+=1
    elif t=="result":
        result=(ev.get("result") or "")[:2000]
if sf and sid: open(sf,"w").write(sid)
open(md,"w",encoding="utf-8").write("\n\n".join(lines) or "(empty)")
print(json.dumps({"ok": rc==0, "rc": rc, "session": sid, "turns": turns,
                  "tools": tools, "tool_errors": errs, "result": result}, ensure_ascii=False))
PY
