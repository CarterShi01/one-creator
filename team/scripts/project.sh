#!/usr/bin/env bash
# team/scripts/project.sh — ADR 0007 projector(③物化层)
#
# 从 team/toolhands.yaml(① 声明真相源)派生某执行器的 tool-hand 注册命令。
# 一次声明、处处派生:CC / Codex / 大脑各取自己 targets 命中的端点,物理表征永不手写。
#
# 用法:  team/scripts/project.sh <cc|codex|brain>
#   生成(generate)模式:打印该执行器应跑的注册命令。复制去跑,或将来加 --apply 真执行。
# 真相源 = team/toolhands.yaml;${OC_WIN_TS_IP} 等部署值从环境取,未设则原样保留供你填。
set -euo pipefail
TEAM_DIR="$(cd "$(dirname "$0")/.." && pwd)"
EXEC="${1:?用法: project.sh <cc|codex|brain>}"

python3 - "$TEAM_DIR/toolhands.yaml" "$EXEC" <<'PY'
import os
import re
import sys
import yaml

path, ex = sys.argv[1], sys.argv[2]
if ex not in ("cc", "codex", "brain"):
    sys.exit(f"executor 必须是 cc|codex|brain,收到 {ex!r}")
d = yaml.safe_load(open(path, encoding="utf-8")) or {}
toolhands = d.get("toolhands") or {}


def wants(targets):
    targets = targets or []
    if ex in ("cc", "codex"):
        return ("any-mcp" in targets) or (ex in targets)
    return True   # brain 取全部


def sub(s):  # ${VAR} → env,未设留原样供填
    return re.sub(r"\$\{(\w+)\}", lambda m: os.environ.get(m.group(1), m.group(0)), s or "")


print(f"# ADR 0007 projector → executor='{ex}'  (源:team/toolhands.yaml)")
n = 0
for name, h in toolhands.items():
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
        print(f"# codex MCP '{name}' ({tr}) {ep}   (Codex 配置格式见 engines.yaml codex.config)")
    else:  # brain
        print(f"# hermes-home/config.yaml mcp_servers.{name}: {{transport: {tr}, url: {ep}}}")
if n == 0:
    print("# (无 targets 命中此执行器的 toolhand)")
PY
