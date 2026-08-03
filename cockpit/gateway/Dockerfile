# syntax=docker/dockerfile:1
#
# gateway — 公网手面网关(ADR 0072)
#
# 为什么钉 Node 24:panel 的 smoke 用 `--experimental-strip-types`(Node 22+ 才有),
# 两个包共用同一个基础镜像版本,避免"本地能跑、镜像里不行"这类版本漂移。
# 北京机没有宿主 node/npm —— 一切构建都发生在镜像里,这是有意的:少一层宿主依赖。

FROM node:24-alpine AS build
WORKDIR /src

# 只拷贝构建这个包真正需要的东西。gateway 的 tsconfig 引用了 ../shared,
# 所以 shared/ 必须在;contract/ 它不用,不拷 —— 少一个目录就少一次无谓的缓存失效。
COPY gateway/package.json gateway/package-lock.json ./gateway/
RUN cd gateway && npm ci

COPY shared ./shared
COPY gateway ./gateway
RUN cd gateway && npm run build && npm run smoke

# ── 运行层:只带产物,不带 node_modules(gateway 零运行时依赖)──────────────
FROM node:24-alpine
WORKDIR /app
ENV NODE_ENV=production

# 零运行时依赖是 gateway 的设计约束(只用 node: 内置)——
# 所以运行层不需要 npm ci,直接拷编译产物即可。公网机少一个包就少一片供应链攻击面。
COPY --from=build /src/gateway/dist ./dist

# 非 root 运行:node 镜像自带 uid 1000 的 node 用户
USER node
EXPOSE 8790

# 健康检查用自己的 /health(免准入、不碰数据源、恒定极轻)
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:'+(process.env.OC_GATEWAY_PORT||8790)+'/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"

CMD ["node", "dist/gateway/src/server.js"]
