# syntax=docker/dockerfile:1
#
# panel — Cockpit 面板服务(给创始人的浏览器)
#
# ⚠️ 它**只服务 `/api/*`**,不服务 `web/dist` 静态文件。
#    前端静态资源由 nginx 直接发(见 DEPLOY.md 的 nginx 段)——
#    让 Node 去发静态文件既慢又多一份出错面,nginx 本来就在那儿。

FROM node:24-alpine AS build
WORKDIR /src

COPY panel/package.json panel/package-lock.json ./panel/
RUN cd panel && npm ci

# panel 的 tsconfig include 了 ../contract 与 ../shared,两个都得在
COPY contract ./contract
COPY shared ./shared
COPY panel ./panel
RUN cd panel && npm run build

FROM node:24-alpine
WORKDIR /app
ENV NODE_ENV=production

# 同 gateway:零运行时依赖(只用 node: 内置),运行层不需要 node_modules
COPY --from=build /src/panel/dist ./dist
# 单一消毒 core export + Cockpit Surface metadata 随镜像发布；运行时按 principal 投影。
COPY --from=build /src/panel/resources/semantic ./resources/semantic
COPY --from=build /src/panel/resources/role-map ./resources/role-map

USER node
EXPOSE 8787

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:'+(process.env.OC_PANEL_PORT||8787)+'/api/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"

CMD ["node", "dist/panel/src/server.js"]
