# syntax=docker/dockerfile:1
#
# web — 面板前端(Vite + React)
#
# 这个镜像**不跑服务**,只是把 `dist/` 产出来交给宿主 nginx 发。
# 为什么不做成 nginx 镜像:北京机宿主已经有 nginx 占着 80/443(还服务着别的站点),
# 再起一个容器内 nginx 就是两层反代、两处配置、两个证书来源 —— 没有收益。
#
# 用法(见 docker-compose.yml 的 web 服务):
#   构建后把 /dist 拷进宿主的 ./web-dist,nginx 直接 root 到那儿。

FROM node:24-alpine AS build
WORKDIR /src

COPY web/package.json web/package-lock.json ./web/
RUN cd web && npm ci

COPY contract ./contract
COPY web ./web
ARG VITE_OMNIGENT_WORKBENCH_URL=""
ARG VITE_OMNIGENT_SSO_ENABLED="0"
ENV VITE_OMNIGENT_WORKBENCH_URL=${VITE_OMNIGENT_WORKBENCH_URL}
ENV VITE_OMNIGENT_SSO_ENABLED=${VITE_OMNIGENT_SSO_ENABLED}
RUN cd web && npm run build

# ── 产物层:只有静态文件,没有运行时 ──────────────────────────────────
FROM alpine:3.20
WORKDIR /dist
COPY --from=build /src/web/dist ./

# compose 起它时执行:把产物拷到挂载出去的卷,然后退出(oneshot,不常驻)
CMD ["sh", "-c", "cp -r /dist/. /out/ && echo '✅ web/dist 已输出到挂载卷' && ls -la /out"]
