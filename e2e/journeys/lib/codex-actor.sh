#!/usr/bin/env bash
# codex-actor.sh — 全景层的**第二只手**(臂③):`codex exec` 接 brain-mcp。
#
# ## ⚠️ ADR 0091 之后这只臂的含义变了
#
# 原来它叫"远程不可信手":接失明的 thin 面 `:8930`,与臂②(claude -p 接座舱面 `:8932`)
# 形成"两种信任等级"的对照。**0091 把那个对照整个取消了** —— 认证是唯一的权限边界,
# 已认证的手之间没有能力差,`:8930` 已退役。
#
# 所以它现在测的**不再是**"不可信手能不能越权",而是:
#   · **换一个引擎**(codex 而不是 claude)走同一条链,证协议面不绑引擎;
#   · 跨用户隔离由**数据侧**的归属过滤守(`intent/control/scope.py`),
#     而不是"你连哪个端口"。
#
# ## 与 actor.sh(臂②)的分工
#
#   actor.sh       claude -p → brain-mcp → 一只手
#   codex-actor.sh codex exec → brain-mcp → 另一只手(不同引擎,同一个面)
#
# 两者共用同一套三重成本门:拒了零花费、根本不调引擎。
#
# ## 隔离
#
# 用一次性的 `CODEX_HOME`(与 `team/core/hands.yaml` 的 `config_dir_env: CODEX_HOME` 同款杠杆),
# 只从创始人的 `~/.codex` 里拷 `auth.json` —— **不碰他的 config.toml / sessions / memories**,
# 跑完即弃。这样旅程既有真凭证可用,又不会把测试痕迹留进日常 codex 状态。
set -uo pipefail

CA_LIB="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
E2E_DIR="$(cd "$CA_LIB/../.." && pwd)"
LIVE_HOME="${OC_E2E_LIVE_HOME:-/home/claude-user/workspace/one-creator}"
RUN_ID="${E2E_RUN_ID:-adhoc}"
OUT_DIR="${MODEB_OUT:-$E2E_DIR/report/panorama/$RUN_ID}"
TS_IP="${OC_TS_IP:-127.0.0.1}"

LABEL="step"; MSG=""; CWD="$PWD"; MODEL="${E2E_CODEX_MODEL:-}"
SANDBOX="${E2E_CODEX_SANDBOX:-workspace-write}"
ENDPOINT="${E2E_CODEX_MCP:-http://$TS_IP:8932/mcp}"
PERSONA_ID=""
while [ $# -gt 0 ]; do
  case "$1" in
    --label) LABEL="$2"; shift 2;;
    --msg) MSG="$2"; shift 2;;
    --cwd) CWD="$2"; shift 2;;
    --model) MODEL="$2"; shift 2;;
    --sandbox) SANDBOX="$2"; shift 2;;
    --endpoint) ENDPOINT="$2"; shift 2;;   # 验"连错地方会怎样"时可指到别处
    --persona-id) PERSONA_ID="$2"; shift 2;;
    *) echo "codex-actor: unknown arg $1" >&2; exit 64;;
  esac
done

# `codex exec` 没有 `--append-system-prompt` 这类通道,只有一个 prompt 位置参数 ——
# 与 actor.sh(system 追加)效果对齐但走的是 user 通道,如实记在这里,别假装两者等价。
if [ -n "$PERSONA_ID" ]; then
  _persona_text="$(python3 "$E2E_DIR/persona/render.py" "$PERSONA_ID" actor)" \
    || { echo "codex-actor: persona 渲染失败:$PERSONA_ID" >&2; exit 1; }
  MSG="$_persona_text

---

$MSG"
fi

# ── 三重成本门(与 actor.sh / cc-mock.sh 逐条同款)──────────────────────────────
refuse() { echo "⛔ codex-actor REFUSED ($1) — zero spend." >&2; exit 3; }
[ "${OC_E2E_ALLOW_CC:-0}" = "1" ]           || refuse "OC_E2E_ALLOW_CC!=1"
[ "${E2E_MODE:-dry}" = "live" ]             || refuse "E2E_MODE!=live"
[ -f "${OC_E2E_HEADLESS_GATE:-$LIVE_HOME/team/.cc-allow-headless}" ] || refuse "cc toggle OFF"
[ -n "$MSG" ]                               || { echo "codex-actor: --msg required" >&2; exit 64; }
command -v codex >/dev/null 2>&1            || { echo "codex-actor: no codex" >&2; exit 127; }

python3 - "$CWD" "${OC_E2E_SANDBOX_ROOT:-}" <<'PY' || refuse "cwd escapes isolated sandbox"
import os, sys
if not sys.argv[2]: raise SystemExit(1)
cwd, root = map(os.path.realpath, sys.argv[1:])
if os.path.commonpath([cwd, root]) != root or cwd == root:
    raise SystemExit(1)
PY
[ -d "$CWD/.git" ] && [ -n "$(git -C "$CWD" remote 2>/dev/null)" ] && refuse "sandbox cwd still has a git remote"

mkdir -p "$OUT_DIR/steps"
TRANSCRIPT="$OUT_DIR/steps/${LABEL}.codex.jsonl"

# ── 一次性 CODEX_HOME ────────────────────────────────────────────────────────
CH="$(mktemp -d "${TMPDIR:-/tmp}/codex-actor-XXXXXX")"
cleanup() { rm -rf "$CH"; }
trap cleanup EXIT INT TERM
[ -f "$HOME/.codex/auth.json" ] && cp "$HOME/.codex/auth.json" "$CH/auth.json"
{
  printf 'model_reasoning_effort = "medium"\n'
  # ★ 非交互模式下**必须**关掉审批,否则每个 MCP 工具调用都会停下来等人点,
  #   而 `exec` 没有人可点 —— 表现是工具调用返回 `user cancelled MCP tool call`,
  #   手看起来"跑完了"却一个工具都没调成(第一轮 P1 就栽在这里,tools 全空)。
  #   这不是放宽安全:沙箱与 7 硬门另有其人,审批弹窗在无人值守里只会变成静默失败。
  printf 'approval_policy = "never"\n'
  # 项目信任:不写这一条,codex 会在非交互模式下停下来问,而 `exec` 没人可问。
  printf '[projects."%s"]\ntrust_level = "trusted"\n' "$CWD"
  # 唯一的 MCP 面(0091 后只有一个面;换端点只用于验"连错地方会怎样")。
  printf '[mcp_servers.oc-app]\nurl = "%s"\nbearer_token_env_var = "OC_TOKEN"\n' "$ENDPOINT"
} > "$CH/config.toml"

ARGS=( exec --cd "$CWD" --sandbox "$SANDBOX" --skip-git-repo-check --json )
# ★ 实测(codex-cli 0.133):`approval_policy = "never"` **管不住 MCP 工具调用** ——
#   工具仍会等审批,而 `exec` 里没人可点,于是每次都返回 `user cancelled MCP tool call`,
#   手看起来"跑完了"却一个工具都没调成。只有这个 flag 能让 MCP 调用真的发出去。
#
#   与 `actor.sh` 用 `--permission-mode bypassPermissions` 是同一个取舍,保护也同款:
#   **靠结构不靠审批门** —— 手跑在一个无 remote 的一次性 demo 仓里、以它为 cwd,
#   push/deploy/改凭证在结构上够不到(e2e/README §安全保证)。
#   `E2E_CODEX_NO_BYPASS=1` 可关掉,用来验"审批门本身还在不在"。
[ "${E2E_CODEX_NO_BYPASS:-0}" = "1" ] || ARGS+=( --dangerously-bypass-approvals-and-sandbox )
[ -n "$MODEL" ] && ARGS+=( --model "$MODEL" )
ARGS+=( "$MSG" )

OC_TOKEN="${OC_TOKEN:-${OC_APP_TOKEN:-}}" CODEX_HOME="$CH" codex "${ARGS[@]}" > "$TRANSCRIPT" 2>>"$TRANSCRIPT.err"
rc=$?

# 摘要形状与 actor.sh 保持一致 —— 上层 rec() 与 judge 不必分辨这是哪只手。
python3 - "$TRANSCRIPT" "$OUT_DIR/steps/${LABEL}.md" "$rc" "$PERSONA_ID" <<'PY'
import json, sys
tp, md, rc, persona = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
turns = 0; tools = []; lines = []; result = ""
for raw in open(tp, encoding="utf-8", errors="replace"):
    raw = raw.strip()
    if not raw:
        continue
    try:
        ev = json.loads(raw)
    except Exception:
        lines.append(raw[:400]); continue
    # codex 0.133 的事件形状是 {"type":"item.completed","item":{"type":"mcp_tool_call",...}} ——
    # 顶层 type 是**信封**(item.started/item.completed),真正的种类在 `item.type` 里。
    # 第一版只看顶层 type,于是 `tools` 永远是空的:手明明调了工具,报告里却显示"一个都没调",
    # 把"活没干"和"没记上"混成了同一种红。判据必须落在 item 上。
    env = ev.get("type") or ""
    item = ev.get("item") if isinstance(ev.get("item"), dict) else None
    payload = item or ev.get("msg") or ev
    kind = (item or {}).get("type") or ev.get("msg", {}).get("type") or env
    if kind == "agent_message":
        if env.endswith(".completed") or env == "agent_message":
            text = payload.get("text") or payload.get("message") or ""
            if text.strip():
                turns += 1
                lines.append("**Codex:** " + text.strip())
                result = text.strip()[:2000]
    elif "tool_call" in kind or "mcp" in kind or "command_execution" in kind or "exec_command" in kind:
        if env.endswith(".completed") or not env.startswith("item."):
            name = payload.get("tool") or payload.get("command") or kind
            status = payload.get("status", "")
            err = (payload.get("error") or {}).get("message") if isinstance(payload.get("error"), dict) else None
            tools.append(f"{name}{'' if status == 'completed' else '!' + str(status)}")
            if err:
                # 工具被拒/取消也要记 —— 「调了但没成」与「压根没调」是两种病。
                lines.append(f"`tool: {name}` ⚠ {err}")
            else:
                lines.append(f"`tool: {name}` {json.dumps(payload, ensure_ascii=False)[:200]}")
open(md, "w", encoding="utf-8").write("\n\n".join(lines) or "(empty)")
print(json.dumps({"ok": rc == 0, "rc": rc, "engine": "codex", "turns": turns,
                  "tools": tools, "tool_errors": 0, "result": result,
                  "persona": persona or None}, ensure_ascii=False))
PY
