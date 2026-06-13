# syntax=docker/dockerfile:1
# ── happy-server 服务镜像(Happy 自托管 relay,E2E 哑中继)─────────────────────
# 从官方 slopus/happy-server 构建,钉死 commit(仓库已于 2026-02-14 归档,开发并入
# 主仓 slopus/happy;此 commit 为归档点的可复现快照)。源 Dockerfile:
#   https://github.com/slopus/happy-server/blob/master/Dockerfile
#
# 我们在官方基础上修了一处自托管必需的缺口:官方 runner 阶段**不拷 prisma/**(把迁移
# 交给外部托管 DB),自托管要自己迁——故 runner 补 COPY ./prisma + entrypoint 启动时
# `prisma migrate deploy`,实现"一键 up 即自动建表"。run 命令仍用官方 `yarn start`(tsx)。
#
# 升级:改 HAPPY_SERVER_COMMIT 重 build。
ARG HAPPY_SERVER_COMMIT=922a62fab5a6563ec0b636f3b26520e6bbec6af4

# Stage 1: build(typecheck + 装全量依赖,含 prisma CLI 供迁移)
FROM node:20-bookworm AS builder
RUN apt-get update \
  && apt-get install -y --no-install-recommends git python3 make g++ build-essential ca-certificates \
  && rm -rf /var/lib/apt/lists/*
WORKDIR /app
ARG HAPPY_SERVER_COMMIT
RUN git clone https://github.com/slopus/happy-server.git . \
  && git checkout ${HAPPY_SERVER_COMMIT}
RUN yarn install --frozen-lockfile --ignore-engines
RUN yarn build

# Stage 2: runtime
FROM node:20-bookworm AS runner
RUN apt-get update \
  && apt-get install -y --no-install-recommends python3 ffmpeg ca-certificates \
  && rm -rf /var/lib/apt/lists/*
ENV NODE_ENV=production
WORKDIR /app
COPY --from=builder /app/package.json   ./package.json
COPY --from=builder /app/yarn.lock      ./yarn.lock
COPY --from=builder /app/node_modules   ./node_modules
COPY --from=builder /app/sources        ./sources
COPY --from=builder /app/tsconfig.json  ./tsconfig.json
COPY --from=builder /app/prisma         ./prisma
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod +x /usr/local/bin/docker-entrypoint.sh
EXPOSE 3005
ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
