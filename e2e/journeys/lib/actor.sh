#!/usr/bin/env bash
# actor.sh — Mode B 盲测 actor:真 claude -p 扮演「坐在 CC 前的自然人」的一轮输入。
#
# 与 lib/cc-mock.sh 的三点不同(那边是功能 mock,这边是体验盲测):
#   1. 【零小抄】不注入任何工具须知/命令列表 —— 可发现性是被测项。
#   2. 【多轮】--session-file 持久化 session id,同一旅程各步 --resume 续同一会话。
#   3. 【可换 MCP 配置】--mcp-config 可给 partner 会话注入隔离配置,
#      但仍指向统一 :8932；不动用户级注册。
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
SESSION_FILE=""; MCP_CONFIG=""; APPEND_SYSTEM=""; PERSONA_ID=""
while [ $# -gt 0 ]; do
  case "$1" in
    --label) LABEL="$2"; shift 2;;
    --msg) MSG="$2"; shift 2;;
    --cwd) CWD="$2"; shift 2;;
    --model) MODEL="$2"; shift 2;;
    --max-turns) MAX_TURNS="$2"; shift 2;;
    --session-file) SESSION_FILE="$2"; shift 2;;
    --mcp-config) MCP_CONFIG="$2"; shift 2;;
    --persona) APPEND_SYSTEM="$2"; shift 2;;   # 裸文本 persona 追加(旧用法,仍支持)
    --persona-id) PERSONA_ID="$2"; shift 2;;   # e2e/persona/<id>.yaml → render.py actor 视图
    *) echo "actor: unknown arg $1" >&2; exit 64;;
  esac
done

# 全局强制模型(省钱开关):设了就无视 journey 里硬编码的 --model,一律用它(如 haiku)。
[ -n "${OC_E2E_FORCE_MODEL:-}" ] && MODEL="$OC_E2E_FORCE_MODEL"

refuse() { echo "⛔ actor REFUSED ($1) — zero spend." >&2; exit 3; }
[ "${OC_E2E_ALLOW_CC:-0}" = "1" ]           || refuse "OC_E2E_ALLOW_CC!=1"
[ "${E2E_MODE:-dry}" = "live" ]             || refuse "E2E_MODE!=live"
[ -f "${OC_E2E_HEADLESS_GATE:-$LIVE_HOME/team/.cc-allow-headless}" ] || refuse "cc toggle OFF"
[ -n "$MSG" ]                               || { echo "actor: --msg required" >&2; exit 64; }
command -v claude >/dev/null 2>&1           || { echo "actor: no claude" >&2; exit 127; }

# 高权限模型只能在本轮临时根中工作；存在 remote 的 cwd 一律拒绝。
python3 - "$CWD" "${OC_E2E_SANDBOX_ROOT:-}" <<'PY' || refuse "cwd escapes isolated sandbox"
import os, sys
if not sys.argv[2]: raise SystemExit(1)
cwd, root = map(os.path.realpath, sys.argv[1:])
if os.path.commonpath([cwd, root]) != root or cwd == root:
    raise SystemExit(1)
PY
[ -d "$CWD/.git" ] && [ -n "$(git -C "$CWD" remote 2>/dev/null)" ] && refuse "sandbox cwd still has a git remote"

mkdir -p "$OUT_DIR/steps"
TRANSCRIPT="$OUT_DIR/steps/${LABEL}.jsonl"

ARGS=( -p "$MSG" --model "$MODEL" --output-format stream-json --verbose
       --permission-mode "$PERM" --max-turns "$MAX_TURNS" )
# OC 最小身份 context(测试保真度修复 2026-07-15):真实 OC 用户 onboarding 时天然知道
# "自己在用 one-creator + 有这些斜杠入口";盲测 actor 零小抄到不知道自己在 OC,会把
# "这活谁干"当普通编码任务干 → 一连串假失败。这里补上"你在哪 + 有哪些入口",但每个命令
# 具体怎么用/背后哪些工具仍要 actor 自探(可发现性下限保住)。OC_E2E_NO_IDENTITY=1 可关(纯冷启动测)。
#
# ⚠️ `--persona-id` 与这条默认注入**互斥**:那段默认身份原话就是「常用 /team /work
# /learn /brain」—— 对一个 persona 声明「除此之外什么都不知道」的冷启动角色(如
# junior-dev),这四个命令名本身就是小抄,会让「他不知道该敲哪个命令」这条可发现性判据
# 失真。给了 --persona-id 就自动等价于 OC_E2E_NO_IDENTITY=1,persona 渲染文本取而代之
# (persona 的 knows/starts_from 就是这段默认注入該做的事,只是做得更精确)。
OC_IDENTITY=""
if [ -n "$PERSONA_ID" ]; then
  OC_IDENTITY="$(python3 "$E2E_DIR/persona/render.py" "$PERSONA_ID" actor)" \
    || { echo "actor: persona 渲染失败:$PERSONA_ID" >&2; exit 1; }
elif [ "${OC_E2E_NO_IDENTITY:-0}" != 1 ]; then
  OC_IDENTITY="${OC_E2E_IDENTITY:-你正在使用 one-creator——你自己的一人公司 AI 操作系统。它给你配了:团队(找角色干活/配能力)、任务看板(领卡·拆卡干活)、经验沉淀与学习、系统速览,都通过 Claude Code 斜杠命令进入(输入 / 可见;常用 /team /work /learn /brain)。遇到超出\"我自己直接写代码\"的事——如\"这活谁干\"\"把任务安排到看板\"\"沉淀这条经验\"——优先走这套系统的对应入口,别当孤立任务自己单干。每个命令具体怎么用、背后哪些工具,你需要自己探索。}"
fi
FULL_SYS="$OC_IDENTITY"
[ -n "$APPEND_SYSTEM" ] && FULL_SYS="${FULL_SYS:+$FULL_SYS

}$APPEND_SYSTEM"
[ -n "$FULL_SYS" ] && ARGS+=( --append-system-prompt "$FULL_SYS" )
[ -n "$MCP_CONFIG" ] && ARGS+=( --mcp-config "$MCP_CONFIG" --strict-mcp-config )
if [ -n "$SESSION_FILE" ] && [ -s "$SESSION_FILE" ]; then
  ARGS+=( --resume "$(cat "$SESSION_FILE")" )
fi

( cd "$CWD" && OC_SESSION=1 claude "${ARGS[@]}" ) > "$TRANSCRIPT" 2>>"$TRANSCRIPT.err"
rc=$?

python3 - "$TRANSCRIPT" "$OUT_DIR/steps/${LABEL}.md" "${SESSION_FILE:-}" "$rc" "$PERSONA_ID" <<'PY'
import json, sys
tp, md, sf, rc, persona = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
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
                  "tools": tools, "tool_errors": errs, "result": result,
                  "persona": persona or None}, ensure_ascii=False))
PY

# Keep usage/cost evidence out-of-band from the condensed human transcript.
# Provider/accounting are explicit inputs; unknown accounting intentionally
# produces usage-only receipts and never a fabricated cash amount.
python3 "$E2E_DIR/lib/interaction_receipt.py" "$TRANSCRIPT" \
  --out "$OUT_DIR/steps/${LABEL}.receipt.json" \
  --run-id "${E2E_RUN_ID}:${LABEL}" --case "$LABEL" \
  --hand "${OC_E2E_HAND:-claude-code}" --adapter "${OC_E2E_ADAPTER:-host-cli}" \
  --provider "${OC_E2E_PROVIDER:-anthropic}" \
  --accounting "${OC_E2E_ACCOUNTING:-unknown}" --model "$MODEL" \
  || echo "actor: interaction receipt unavailable" >&2
