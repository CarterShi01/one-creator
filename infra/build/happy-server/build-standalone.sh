#!/usr/bin/env bash
# 构建 standalone happy-server 镜像(one-creator/happy-server:v3),源 = slopus/happy MONOREPO。
#
# 为什么不是旧的 slopus/happy-server:那个 repo 已于 2026-02 archived,只有 /v3 之前的 API;
#   而现在的手机 app(1.7)/ cli(1.1.8)走 /v3 → 旧 server 对 /v3/sessions/.../messages 一律 404,
#   消息发不出。monorepo 的 standalone server 自带 /v3 + 内嵌 PGlite + 本地文件存储 + 内存事件总线,
#   单容器、无外部依赖(不再需要 postgres/redis/minio)。
#
# 钉死 commit、可复现;不把整个 monorepo 纳入本仓(太大),按需 clone 到临时目录。
# 升级:改 PIN 重跑本脚本。
set -euo pipefail

PIN=ff7a10d77119b014e656d9fe14aa96c0135ec4aa   # slopus/happy @ 2026-06-10
IMAGE=one-creator/happy-server:v3
WORK="${HAPPY_BUILD_DIR:-/tmp/happy-src}"

echo "▶ 取 slopus/happy monorepo @ ${PIN} → ${WORK}"
if [ ! -d "$WORK/.git" ]; then
  git clone https://github.com/slopus/happy.git "$WORK"
fi
git -C "$WORK" fetch origin "$PIN" 2>/dev/null || git -C "$WORK" fetch origin
git -C "$WORK" checkout "$PIN"

# monorepo 自带 Dockerfile(standalone)的 server build 步会因 spec 文件引用未 COPY 进来的
# happy-app 而 typecheck 失败;但运行时 CMD 是 `tsx standalone.ts`(直跑 TS 源码,不需 build 产物)
# → 把这步设成 no-op,让 build 走到 runner stage 出镜像。
echo "▶ patch:server build 步 → no-op"
python3 - "$WORK" <<'PY'
import sys, os, shutil
root = sys.argv[1]
df = os.path.join(root, 'Dockerfile')
src = open(df).read()
old = 'RUN pnpm --filter happy-server build'
new = ('RUN true   # OC: server runs via tsx standalone.ts; build step skipped '
       '(typecheck fails on spec importing happy-app)')
out = os.path.join(root, 'Dockerfile.ocfix')
if old in src:
    open(out, 'w').write(src.replace(old, new))
    print('  patched -> Dockerfile.ocfix')
else:
    shutil.copy(df, out)
    print('  anchor not found (upstream changed?); copied Dockerfile as-is -> Dockerfile.ocfix')
PY

echo "▶ docker build -t ${IMAGE}"
docker build -t "$IMAGE" -f "$WORK/Dockerfile.ocfix" "$WORK"
echo "✓ built ${IMAGE}"
echo "  起停见 docker-compose.happy.yml / infra/build/happy-server/README.md"
