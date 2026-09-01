#!/usr/bin/env bash
# 构建 standalone happy-server 镜像(one-creator/happy-server:v3),源 = slopus/happy MONOREPO。
#
# 为什么不是旧的 slopus/happy-server:那个 repo 已于 2026-02 archived,只有 /v3 之前的 API;
#   而现在的手机 app(1.7)/ cli(1.1.8)走 /v3 → 旧 server 对 /v3/sessions/.../messages 一律 404,
#   消息发不出。monorepo 的 standalone server 自带 /v3 + 内嵌 PGlite + 本地文件存储 + 内存事件总线,
#   单容器、无外部依赖(不再需要 postgres/redis/minio)。
#
# Source commit and the OC patch are owned by source.lock.yaml. This compatibility
# entry delegates to the same source manager used by the full deployment.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
IMAGE=one-creator/happy-server:v3
python3 ops/source_manager.py prepare --environment core --id happy
WORK="$(python3 ops/source_manager.py path --environment core --id happy)"

echo "▶ docker build -t ${IMAGE}"
docker build -t "$IMAGE" "$WORK"
echo "✓ built ${IMAGE}"
echo "  起停见 hands/remote_access/happy/docker-compose.yml"
