#!/usr/bin/env bash
# team/bridge/project.sh — ADR 0007 projector 派发器(③物化层;Phase 2 抽成 dispatcher + per-platform adapter)
#
# 两个职责:
#   ① generate 模式(默认):从 capability/core/catalog.yaml(能力真相源,mcp/cli)派生某执行器的 MCP 端点注册命令。
#      平台无关(wants() 参数化 cc/codex/brain),打印供复制/手动跑。
#   ② --apply 模式:派发到平台 adapter `bridge/<platform>/apply.sh` 真物化(commands/hooks/agents/
#      settings/MCP 注册)。CC = bridge/cc/apply.sh。**加一个 L2 平台 = 加一个 adapter 文件,不碰本派发器。**
#
# 用法:  team/bridge/project.sh <cc|codex|brain> [--apply]
# 真相源 = capability/core/catalog.yaml;${OC_WIN_TS_IP} 等部署值从环境取,未设则原样保留供你填。
# (ADR 0034:旧 team/scripts/project.sh softlink 已删,所有引用统一到本路径。)
set -euo pipefail
# 经 readlink 解到真实位置 → softlink 调用也能正确定位 render/(否则 RENDER_DIR 会落错)。
SELF="$(readlink -f "$0" 2>/dev/null || echo "$0")"
RENDER_DIR="$(cd "$(dirname "$SELF")" && pwd)"          # materialize/compile/
TEAM_DIR="$(cd "$RENDER_DIR/../.." && pwd)"             # render → materialize → team
EXEC="${1:?用法: dispatch.sh <cc|codex|brain> [--apply]}"
MODE="${2:-generate}"
PYTHON_BIN="${PYTHON:-python3}"

# ── --apply:派发到平台 adapter(materialize)──────────────────────────────────────
if [ "$MODE" = "--apply" ]; then
  ADAPTER="$RENDER_DIR/$EXEC/apply.sh"
  if [ -f "$ADAPTER" ]; then
    exec env TEAM_DIR="$TEAM_DIR" bash "$ADAPTER"
  fi
  _avail="$(for d in "$RENDER_DIR"/*/apply.sh; do [ -f "$d" ] && basename "$(dirname "$d")"; done | paste -sd' ' -)"
  echo "✗ 平台 '$EXEC' 暂无物化 adapter(缺 materialize/compile/$EXEC/apply.sh)。已支持:${_avail:-<none>}" >&2
  echo "  加一路 = 写 materialize/compile/$EXEC/apply.sh(一个 adapter 文件)。" >&2
  exit 1
fi

# ── generate:capability catalog(mcp/cli)→ 各执行器 MCP 端点(平台无关,wants() 参数化)────────────
# ADR 0036 底座对称:tools 端点派生自 capability catalog(单一真相源,经 roster_resolver.tools_view)。
"$PYTHON_BIN" - "$TEAM_DIR/materialize/model" "$EXEC" <<'PY'
import os
import re
import sys

scripts_dir, ex = sys.argv[1], sys.argv[2]
if ex not in ("cc", "codex", "brain"):
    sys.exit(f"executor 必须是 cc|codex|brain,收到 {ex!r}")
sys.path.insert(0, scripts_dir)
import roster_resolver as rres
tools = rres.tools_view()   # {name: {transport, endpoint, targets, kind, ...}} —— 派生自 capability catalog


def wants(targets):
    targets = targets or []
    if ex in ("cc", "codex"):
        return ("any-mcp" in targets) or (ex in targets)
    return True   # brain 取全部


def sub(s):  # ${VAR} → env,未设留原样供填
    return re.sub(r"\$\{(\w+)\}", lambda m: os.environ.get(m.group(1), m.group(0)), s or "")


print(f"# ADR 0007 projector → executor='{ex}'  (源:capability/core/catalog.yaml)")
n = 0
for name, h in tools.items():
    if not wants(h.get("targets")):
        continue
    n += 1
    tr, ep = h.get("transport"), sub(h.get("endpoint", ""))
    if tr == "cli":
        print(f"# {name}: CLI(非 MCP),本地装 '{ep}';见 {h.get('ref', 'docs')}")
    elif ex == "cc":
        flag = "--transport http" if tr == "http" else "--transport stdio --"
        print(f"claude mcp add --scope user {name} {flag} {ep}")
    elif ex == "codex":
        # codex-cli 0.138+:codex mcp add <name> (--url <URL> | -- <CMD>...) → 写 config.toml [mcp_servers]
        if tr == "http":
            print(f"codex mcp add {name} --url {ep}")
        else:  # stdio
            print(f"codex mcp add {name} -- {ep}")
    else:  # brain
        print(f"# hermes-home/config.yaml mcp_servers.{name}: {{transport: {tr}, url: {ep}}}")
if n == 0:
    print("# (无 targets 命中此执行器的 tool)")
PY
