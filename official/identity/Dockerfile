# syntax=docker/dockerfile:1
#
# official-identity — ContextOctopus 官方后台（官网账户区背后的 /api/*）
#
# 构建上下文：official/identity
#   docker build -t contextoctopus/official-identity official/identity
#
# 只服务 `/api/*`；官网静态文件（含 account.html）由官网 Nginx 直接提供。

FROM node:24-alpine AS build
WORKDIR /src

COPY package.json package-lock.json ./
RUN npm ci

COPY tsconfig.json ./
COPY contract ./contract
COPY src ./src
RUN npm run build

FROM node:24-alpine
WORKDIR /app
ENV NODE_ENV=production

# 零运行时依赖（只用 node: 内置），运行层不需要 node_modules
COPY --from=build /src/dist ./dist

USER node
EXPOSE 18787

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:'+(process.env.OC_IDENTITY_PORT||18787)+'/api/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"

CMD ["node", "dist/src/server.js"]
