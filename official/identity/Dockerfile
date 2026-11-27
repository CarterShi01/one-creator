# syntax=docker/dockerfile:1
#
# official-identity — ContextOctopus 官方后台（官网账户区背后的 /api/*）
#
# 构建上下文：official/identity
#   docker build -t contextoctopus/official-identity official/identity
#
# 只服务 `/api/*`；官网静态文件（含 account.html）由官网 Nginx 直接提供。

ARG NODE_IMAGE=node:24-alpine@sha256:8a32c8cf649a49915a66e81e7a609223c708d0adabf288ee3f4077d765542f85

FROM ${NODE_IMAGE} AS build
WORKDIR /src

COPY package.json package-lock.json ./
RUN npm ci

COPY tsconfig.json ./
COPY contract ./contract
COPY src ./src
RUN npm run build && npm prune --omit=dev

FROM ${NODE_IMAGE}
ARG SOURCE_REVISION=unknown
LABEL org.opencontainers.image.title="ContextOctopus Official Identity" \
      org.opencontainers.image.description="Official account, instance claim and identity handoff authority" \
      org.opencontainers.image.source="https://oc.enjoyapier.cloud" \
      org.opencontainers.image.revision="${SOURCE_REVISION}"
WORKDIR /app
ENV NODE_ENV=production

# Only production dependencies accompany the compiled official service.
COPY --from=build /src/package.json /src/package-lock.json ./
COPY --from=build /src/dist ./dist
COPY --from=build /src/node_modules ./node_modules

USER node
EXPOSE 18787

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:'+(process.env.OC_IDENTITY_PORT||18787)+'/api/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"

CMD ["node", "dist/src/server.js"]
