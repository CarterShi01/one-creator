#!/usr/bin/env bash
# One-Creator — build + bring up the stack.
#
# Images are built in two layers (glue-only, no vendored edits):
#   1. pinned upstream BASE   ← built from vendor/ (re-clonable by pinned commit)
#   2. thin CC OVERLAY        ← docker/<svc>/, bakes in Claude Code (first hand)
# That's why this replaces a bare `docker compose up -d --build`.
#
# Usage:  ./scripts/up.sh            (or: sudo ./scripts/up.sh)
#         HANDS_WORKSPACE=/path ./scripts/up.sh
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

echo "[up] 1/3 building pinned upstream bases from vendor/ ..."
docker build -t one-creator/hermes-agent:base ./vendor/hermes-agent
docker build -t one-creator/hermes-webui:base ./vendor/hermes-webui

echo "[up] 2/3 building CC overlays + starting stack ..."
docker compose up -d --build "$@"

echo "[up] 3/3 status:"
docker compose ps
echo
echo "下一步 1) 接通 gateway 健康探针(消除假 'Gateway not running');幂等,新机器必跑一次:"
echo "  ./scripts/ensure-api-server.sh"
echo "下一步 2)(可选,暂不接入 Claude Code 可跳过)接第一只手 Claude Code:"
echo "  无头 VPS 别在容器内 OAuth(回调够不到);拷宿主已登录凭证进容器,见 docs/claude-code.md"
