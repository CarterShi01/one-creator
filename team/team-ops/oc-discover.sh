#!/usr/bin/env bash
# oc-discover.sh — team-ops-lifecycle「搜外部」薄 glue(ADR 0025 · ecosystem-glue-plan ③)。
# 在生态里发现 4 类资源,供 team-builder(hand:none,容器内 terminal)调。
# 零安装:纯 curl + jq/grep 打官方/公开只读源(raw.githubusercontent.com 免 auth、无限流)。
# 真相源/选型见 docs/design/team-ops-ecosystem-glue-plan.md;本工具登记于 resources.yaml(kind:cli)。
#
# 用法:
#   oc-discover.sh mcp     <关键词>   # 官方 MCP Registry 子串搜 server
#   oc-discover.sh plugin  <关键词>   # 官方 plugin marketplace + ccpi 索引
#   oc-discover.sh profile <关键词>   # subagent 库(VoltAgent)索引 = 现成 agent 定义
#   oc-discover.sh skill   <关键词>   # awesome-list raw 索引粗筛
#
# 发现≠安装:命中后 → 走 vet → 进真相源(mcp/plugin→resources.yaml;profile→roster role + roles/<role>.md;skill→/skills search 取或自写)。
set -uo pipefail

MODE="${1:-}"; KW="${2:-}"
MCP_REGISTRY="${OC_MCP_REGISTRY:-https://registry.modelcontextprotocol.io}"
RAW="https://raw.githubusercontent.com"
PLUGIN_INDEXES="${OC_PLUGIN_INDEXES:-$RAW/anthropics/claude-plugins-official/main/.claude-plugin/marketplace.json,$RAW/jeremylongshore/claude-code-plugins-plus-skills/main/.claude-plugin/marketplace.extended.json}"
PROFILE_INDEX="${OC_PROFILE_INDEX:-$RAW/VoltAgent/awesome-claude-code-subagents/main/README.md}"
SKILL_INDEXES="${OC_SKILL_INDEXES:-$RAW/travisvn/awesome-claude-skills/main/README.md}"
# OpenAgentSkill:把"活"映射成 选中skill+备选+安全门 的排序/审计 API(免 auth,GET /api/agent/resolve)。
# 胜过 awesome-list grep 处:自带 match_score / 质量分 / 安全门(audit/credentials/shell/network 风险) / 安装计划。
OAS_API="${OC_OAS_API:-https://www.openagentskill.com}"

need() { command -v "$1" >/dev/null 2>&1 || { echo "✗ 缺 $1(本脚本只需 curl+jq)" >&2; exit 3; }; }
nokw() { [ -n "$KW" ] || { echo "用法: oc-discover.sh $MODE <关键词>" >&2; exit 2; }; }
fetch() { curl -fsSL --max-time 20 "$1" 2>/dev/null; }
egress() { echo "✗ $1 不可达(沙箱 egress 受限时正常;deploy 环境重试)。" >&2; }

case "$MODE" in
  mcp)
    nokw; need curl; need jq
    url="$MCP_REGISTRY/v0.1/servers?search=$(jq -rn --arg s "$KW" '$s|@uri')&limit=50"
    out="$(fetch "$url")" || { egress "MCP Registry"; exit 4; }
    # 响应结构:.servers[].server.{name,description,repository.url}(实测 2026-06,带 .server 包一层)
    echo "$out" | jq -r '.servers[]?.server | "• \(.name)\n    \(.description // "")\n    repo: \(.repository.url // "?")"'
    echo "—— MCP server 命中 $(echo "$out" | jq '.servers|length')(发现≠安装:命中→vet→注册 resources.yaml kind:mcp)"
    ;;
  plugin)
    nokw; need curl; need jq
    IFS=',' read -ra SRCS <<< "$PLUGIN_INDEXES"; hit=0
    for u in "${SRCS[@]}"; do
      out="$(fetch "$u")" || continue; hit=1
      echo "## 源: ${u##*/githubusercontent.com/}"
      echo "$out" | jq -r --arg kw "$KW" '.plugins[]?
        | select((.name+" "+(.description//"")+" "+((.keywords//.tags//[])|join(" ")))|ascii_downcase|contains($kw|ascii_downcase))
        | "• \(.name)  [\(.category // "-")\(if .verification.score then "; score="+(.verification.score|tostring) else "" end)]\n    \(.description // "")\n    src: \(.homepage // (.source.url? // .source))"'
    done
    [ "$hit" = 1 ] || { egress "plugin marketplace"; exit 4; }
    echo "—— plugin(发现≠安装:命中→vet→resources.yaml kind:plugin + 创始人 /plugin install)"
    ;;
  profile)
    nokw; need curl
    out="$(fetch "$PROFILE_INDEX")" || { egress "subagent 库"; exit 4; }
    echo "$out" | grep -iE '^- \[\*\*.*\]\(.*\.md\)' | grep -i "$KW" | sed 's/^- /• /' | head -30
    echo "—— profile/agent(发现≠安装:命中→curl 该 .md → 1:1 映射成 roster role + roles/<role>.md;路径拼 $PROFILE_INDEX 同级)"
    ;;
  skill)
    nokw; need curl; need jq
    # ① OpenAgentSkill resolve:活→选中skill+备选+安全门(排序/审计自带,胜过 grep)。task 用关键词即可。
    if oas="$(fetch "$OAS_API/api/agent/resolve?task=$(jq -rn --arg s "$KW" '$s|@uri')&agent=claude")"; then
      echo "## 源: OpenAgentSkill(排序+审计 API)"
      echo "$oas" | jq -r '
        ([.selected] + (.alternatives // [])) | map(select(.skill)) | .[]
        | "• \(.skill.name // .skill.slug)  [\(.skill.category // "-"); match=\(.match_score // "?")]"
          + "\n    \(.skill.description // "")"
          + "\n    repo: \(.skill.github_repo // "?")  | \((.recommendation_reasons // [])[0] // "")"
          + ((.safety_gate // .decision) as $g
             | if ($g|type)=="object"
               then "\n    gate: \($g.badge // $g.tier // "?") · \($g.recommended_action // "") [\(($g.reasons // [])|join("; "))]"
               else "\n    gate: \($g // "n/a" | tostring)" end)
      ' 2>/dev/null || echo "  (resolve 响应解析失败,看 ② 兜底)"
    else
      echo "## 源: OpenAgentSkill 不可达(沙箱 egress 受限时正常;deploy 重试)"
    fi
    # ② awesome-list raw 粗筛(兜底/补充,无排序无审计)
    IFS=',' read -ra SRCS <<< "$SKILL_INDEXES"
    for u in "${SRCS[@]}"; do
      md="$(fetch "$u")" || continue
      echo "## 源: ${u##*/githubusercontent.com/}"
      echo "$md" | grep -iE "$KW" | grep -iE 'skill|http' | head -20 || true
    done
    echo "—— skill(① OpenAgentSkill 排序+安全门优先,② awesome-list 粗筛兜底;也可原生 /skills search;命中→vet→取或自写 SKILL.md)"
    ;;
  *)
    echo "用法: oc-discover.sh {mcp|plugin|profile|skill} <关键词>" >&2; exit 2 ;;
esac
