#!/usr/bin/env bash
# oss-health.sh — team-ops-lifecycle「评估 复用vs自写」薄 glue(ADR 0025 · ecosystem-glue-plan ④)。
# 给一个 GitHub repo 打客观健康信号(OpenSSF Scorecard 分 + license + stars/forks),
# 喂 team-builder 的"复用 vs 自写"决策门。零安装:打 Google deps.dev 公开 API(免 key)。
# 真相源见 docs/design/team-ops-ecosystem-glue-plan.md。
#
# 用法:  oss-health.sh <owner/repo>        例: oss-health.sh obra/superpowers
# 输出:  标准化 JSON {repo, scorecard, license, stars, forks}(字段缺=该信号不可得)
# 兜底:  deps.dev 无该 repo 或要最新全 24 项 → 跑 OpenSSF Scorecard CLI(需 GITHUB_AUTH_TOKEN);
#        license 存疑 → ScanCode(已 clone 时)。本脚本只做最薄的 deps.dev 一跳。
set -euo pipefail

REPO="${1:-}"
[ -n "$REPO" ] || { echo "用法: oss-health.sh <owner/repo>" >&2; exit 2; }
command -v curl >/dev/null 2>&1 || { echo "✗ 缺 curl" >&2; exit 3; }
command -v jq   >/dev/null 2>&1 || { echo "✗ 缺 jq" >&2; exit 3; }

# deps.dev v3:project_key 是单个路径参数,整体("github.com/owner/repo")percent-encode 成一段(斜杠→%2F)
PKEY="$(jq -rn --arg s "github.com/$REPO" '$s|@uri')"
API="${OC_DEPSDEV_API:-https://api.deps.dev}/v3/projects/$PKEY"
if ! out="$(curl -fsS --max-time 20 "$API" 2>/dev/null)"; then
  echo "✗ deps.dev 不可达或无该 repo($REPO)。沙箱 egress 受限时正常;deploy 重试或上 Scorecard CLI 兜底。" >&2
  exit 4
fi
# deps.dev project 端点(实测 2026-06)顶层有 license/starsCount/forksCount/openIssuesCount/description,
# 但【无 scorecard 字段】→ OpenSSF 安全分需 Scorecard CLI 兜底(见 ecosystem-glue-plan ④)。
echo "$out" | jq '{
  repo: "'"$REPO"'",
  license: (.license // null),
  stars: (.starsCount // null),
  forks: (.forksCount // null),
  open_issues: (.openIssuesCount // null),
  desc: (.description // null),
  scorecard: "n/a(deps.dev 此端点无;要 OpenSSF 分→跑 scorecard CLI)"
}'
