#!/usr/bin/env bash
# team/scripts/project-workspace-shared.sh — 【已退役 → 重定向 shim】(ADR 0040 续)
#
# 旧职责(全员软链全局 workspaces.json)已被统一物化器取代:
#   brain-mcp/projects_sync.py:materialize_views() —— registry × squad → 全局(default)+
#   per-profile scoped 视图(实文件,无 scope 漏、无绝对软链跨容器 dangling)。
# 旧绝对软链在多容器(webui=/home/hermeswebui · agent=/home/hermes · 宿主)间会 dangling,
# 且"全员共享"违背 profile 的项目粒度 scope —— 故退役。保留本文件仅作重定向,免旧调用点炸。
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
echo "ℹ️ project-workspace-shared 已退役 → 调统一物化器 projects_sync.py"
exec python3 "$DIR/../brain-mcp/projects_sync.py"
