# Cockpit 部署

## 拓扑

```text
Agent   ─ HTTPS → Gateway :8790 ─┐
Browser ─ HTTPS → Panel   :8787 ─┴→ OC App :8932 (MCP + REST)
        └ HTTPS → runtime.example.com ─────→ Omnigent Server (UI/API/WS/SSE)
                                      ├─ Account / Project Task / Automation
                                      ├─ Omnigent Workbench（浏览器直连）
                                      └─ Distribution bootstrap/release
```

Gateway 和 Panel 可使用彼此独立的最小权限 tailnet 身份，但它们只连接同一个 `OC_APP_BASE_URL`。
Gateway 不签发身份；Panel cookie 是 OC App Account 签发的 opaque session。
Workbench 的浏览器流量走独立 Omnigent origin，既不进 Panel API，也不进 OC App。公网边缘只做 TLS/WS/SSE
反代，不持有 Omnigent 用户 token；Session ACL 由 Omnigent 自己校验。

核心机 `.env` 至少设置 `OC_STORAGE_ROOT`、`OC_ACCOUNT_SESSION_SECRET`、
`OC_KANBOARD_API_TOKEN`、`OC_APP_PUBLIC_URL` 与必要的 Account/Hand token，然后：

```bash
docker compose config
docker compose --profile omnigent --profile work-v1 up -d omnigent-server oc-app oc-work-automation
curl -fsS http://127.0.0.1:8932/health/live
curl -fsS http://127.0.0.1:8932/oc | head
```

公网机 `cockpit/.env` 只需要 OC App 根地址、两个 Tailscale auth key、公开 Panel 地址和 Omnigent 的浏览器
直达地址：

```dotenv
OC_APP_BASE_URL=http://<core-tailnet-ip>:8932
OC_PANEL_PUBLIC_URL=https://oc.example.com
OC_OMNIGENT_WORKBENCH_URL=https://runtime.example.com
OC_COOKIE_SECURE=1
```

`runtime.example.com` 必须满足：

- 与 Cockpit 同一 registrable site 且全程 HTTPS；固定上游 accounts cookie 是 `SameSite=Lax`，跨站 iframe
  登录会循环。首次使用可先点“独立打开”在顶层完成登录；
- 反代完整 origin（静态文件、`/v1`、`/api`、WebSocket、SSE），不能只把某个 `/runtime` 子路径转发；
- 禁止缓存 API/SSE，关闭响应缓冲，WebSocket 保留 Upgrade；长会话超时不得沿用普通短 REST 默认值；
- 不向静态 Vite 构建参数、URL query 或 localStorage 注入 Omnigent bearer token；
- tailnet ACL 只允许该 runtime edge identity 访问核心机 Omnigent 入口。核心机 `6767` 仍只绑定 loopback，
  应通过受 ACL 约束的 Tailscale Serve/专用反代导出，不能改成 `0.0.0.0` 裸露。

当前北京部署使用
[`../hands/providers/omnigent/operations/omnigent-edge.compose.yml`](../hands/providers/omnigent/operations/omnigent-edge.compose.yml) 和
[`../hands/providers/omnigent/operations/omnigent-edge.nginx.conf`](../hands/providers/omnigent/operations/omnigent-edge.nginx.conf)
作为 Hands Provider 自己的 Runtime edge；正式 443 站点由 `omnigent-studio.nginx.conf` 承载。
`studio.enjoyapier.cloud` 已从外网通过 TLS、WebSocket、登录 cookie 和 ACL 验证。公网不可达时，
保持 `OC_OMNIGENT_WORKBENCH_URL` 为空或回滚前端构建，避免把线上用户导向超时页面。

可从
[`../hands/providers/omnigent/operations/omnigent-ingress.nginx.example.conf`](../hands/providers/omnigent/operations/omnigent-ingress.nginx.example.conf)
生成 Runtime 专用 ingress。替换域名和证书后，必须同时验证两个方向：Runtime 响应的
`frame-ancestors` 只允许 Cockpit origin；Cockpit 现有 CSP 的 `frame-src` 精确加入 Runtime
origin。北京宿主 nginx 使用 `operations/omnigent-frame-src.nginx.conf`，并在 HTTPS server 与
`location = /index.html` 中各 include 一次，避免被该 location 自己的 `add_header Cache-Control` 截断继承。
两者都不得用 `*`。

发布前门禁：

```bash
uv run python tools/verification/agent_interface_gate.py offline
npm --prefix cockpit/gateway run build
npm --prefix cockpit/gateway run smoke
npm --prefix cockpit/panel run build
docker compose config
docker compose -f cockpit/docker-compose.yml config
```

`deploy-web.sh` 会幂等安装 `operations/performance.nginx.conf` 到公网 nginx 的 HTTPS
`server`，以压缩 Vite 的 JS/CSS 以及 Panel JSON；不要把 `text/event-stream` 加进 gzip 类型。
发布脚本会从公网读取当前 JS 并断言 `Content-Encoding: gzip`，避免配置存在但未生效。
