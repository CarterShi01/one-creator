#!/usr/bin/env bash
# happy-server 启动:先把 prisma 迁移 apply 到 postgres(幂等,已 apply 的跳过),再起服务。
# DATABASE_URL / REDIS_URL / S3_* / HANDY_MASTER_SECRET 由 compose 注入(见 .env.happy)。
set -euo pipefail

echo "[happy-server] applying prisma migrations (migrate deploy)…"
npx prisma migrate deploy

echo "[happy-server] starting (yarn start = tsx ./sources/main.ts) on PORT=${PORT:-3005}…"
exec yarn start
