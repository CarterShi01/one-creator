#!/usr/bin/env bash
# oc-discover.sh — team-ops-lifecycle「搜外部」薄 glue(ADR 0025 · ecosystem-glue-plan ③)。
# 在生态里发现 MCP server / skill,供 agent-ops(hand:none,容器内 terminal)调。
# 零安装:纯 curl + jq 打官方/公开只读源。真相源见 docs/design/team-ops-ecosystem-glue-plan.md。
#
# 用法:
#   oc-discover.sh mcp   <关键词>     # 官方 MCP Registry 子串搜 server
#   oc-discover.sh skill <关键词>     # awesome-list raw 索引里 grep skill(粗筛)
#
# 注:发现≠安装。命中后:MCP→走 vet→注册进 resources.yaml;skill→/skills search 取或自写。
set -euo pipefail

MODE="${1:-}"; KW="${2:-}"
MCP_REGISTRY="${OC_MCP_REGISTRY:-https://registry.modelcontextprotocol.io}"
# 可被 env 覆盖的 awesome-list raw 源(skill 粗筛;逗号分隔)
SKILL_INDEXES="${OC_SKILL_INDEXES:-https://raw.githubusercontent.com/travisvn/awesome-claude-skills/main/README.md}"

need() { command -v "$1" >/dev/null 2>&1 || { echo "✗ 缺 $1(装它或换环境);本脚本零业务依赖,只需 curl+jq" >&2; exit 3; }; }

case "$MODE" in
  mcp)
    [ -n "$KW" ] || { echo "用法: oc-discover.sh mcp <关键词>" >&2; exit 2; }
    need curl; need jq
    url="$MCP_REGISTRY/v0.1/servers?search=$(jq -rn --arg s "$KW" '$s|@uri')&limit=50"
    if ! out="$(curl -fsS --max-time 20 "$url" 2>/dev/null)"; then
      echo "✗ MCP Registry 不可达($MCP_REGISTRY)。沙箱 egress 受限时正常;deploy 环境重试。" >&2; exit 4
    fi
    echo "$out" | jq -r '.servers[]? | "• \(.name)\n    \(.description // "")\n    repo: \(.repository.url // "?")"'
    n="$(echo "$out" | jq '.servers | length')"
    echo "—— 命中 ${n} 个 MCP server(发现≠安装:命中→vet→注册 resources.yaml)"
    ;;
  skill)
    [ -n "$KW" ] || { echo "用法: oc-discover.sh skill <关键词>" >&2; exit 2; }
    need curl
    IFS=',' read -ra SRCS <<< "$SKILL_INDEXES"
    hit=0
    for u in "${SRCS[@]}"; do
      if md="$(curl -fsS --max-time 20 "$u" 2>/dev/null)"; then
        echo "## 源: $u"
        echo "$md" | grep -iE "$KW" | grep -iE 'skill|http' | head -20 && hit=1 || true
      fi
    done
    [ "$hit" = 1 ] || echo "✗ awesome-list 不可达或无命中(沙箱 egress 受限时正常)。也可原生 /skills search。" >&2
    echo "—— skill 粗筛(发现≠安装:命中→/skills search 取或自写 SKILL.md)"
    ;;
  *)
    echo "用法: oc-discover.sh {mcp|skill} <关键词>" >&2; exit 2 ;;
esac
