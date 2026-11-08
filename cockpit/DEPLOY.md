# Cockpit 部署

## 拓扑

Web 与完整 Desktop 业务客户端分别构建：`web-next/Dockerfile` 与 `desktop/Dockerfile`。
clean npm 安装顺序为 `workspace` → `desktop` → `web-next`；Desktop 构建只需前两者与
`frontend-core/contract`，绝不读取 Web 源码或依赖。`deploy-desktop.sh` 只构建/发布客户端，
采用独立 `/var/www/oc-cockpit-desktop/releases/<revision>` 与原子 `current` 指针；
不构建或更新 Web，并保留已打开客户端可能引用的旧哈希资源。完整 `deploy-web-next.sh`
分别调用客户端发布器与 Web 发布流程，Web 可维持旧发布物。

正式 native 入口仍是同一 OC HTTPS origin 的 `/cockpit?surface=desktop`。HTTP-context
`operations/oc-cockpit-desktop-map.conf` 为 `$oc_cockpit_document` 选择 Desktop index，
`oc-cockpit-next-app.conf` 用它为精确 `/cockpit` 路径选择文档，`/_oc_desktop/` 使用独立客户端目录 alias；
浏览器、Account/setup/mobile 路由不改。
Desktop 资产路径 `/_oc_desktop/` 缺失返回 404，选中的客户端 HTML 缺失返回 503，
不以 Web HTML 冒充成功。`install-cockpit-next-nginx.sh` 安装 map 与 app snippet；
首次迁移必须先发布独立客户端目录，再安装新版 map/app snippet。
身份、cookie、CSRF、API 与 Provider SSO 保持原 origin，renderer 不接管登录代理或 native IPC。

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

核心机 `.env` 至少设置 `OC_TS_IP`、`OC_STORAGE_ROOT`、`OC_ACCOUNT_SESSION_SECRET`、
`OC_KANBOARD_API_TOKEN`、`OC_APP_PUBLIC_URL` 与必要的 Account/Hand token，然后：

```bash
docker compose config
docker compose --profile omnigent --profile work-v1 up -d omnigent-server oc-app oc-work-automation
OC_TS_IP="$(sed -n 's/^OC_TS_IP=//p' .env | head -n 1)"
test -n "$OC_TS_IP"
curl -fsS "http://$OC_TS_IP:8932/health/live"
curl -fsS "http://$OC_TS_IP:8932/oc" | head
```

## iPhone 通知

原 Hermes Assistant 使用的录音转写与回复播报已随原生会话退出 Core；语音能力由需要它的外部 Agent
自行持有模型凭据和协议适配，OC 不再提供模型直连或语音 relay。

Web Push 需要一对长期稳定的 VAPID key。在仓库根目录执行：

```bash
uv run python tools/notifications/generate_vapid_keys.py
```

将输出安全写入核心机 `.env`，并设置 `OC_WEB_PUSH_SUBJECT=mailto:<运维邮箱>`。私钥不得进入
Panel、公网机、前端构建参数或 Git。更换这对 key 会使所有已订阅设备需要重新开启通知。

部署后必须先执行 OC Storage 显式升级，再启动新 OC App。iPhone 端使用 Safari 打开 Cockpit，
选择“分享 → 添加到主屏幕”，从主屏幕启动 Cockpit 后，在“今日 → 待我处理”点击
“在这台 iPhone 开启通知”。iOS 16.4+ 才支持主屏幕 Web App Push，权限请求必须由这个点击触发。

真实设备验收：测试通知可在锁屏和通知中心出现；点击通知返回 Cockpit；普通状态更新不触发通知，
阻塞/紧急事项会触发。

公网机 `cockpit/.env` 需要 OC App 根地址、两个 Tailscale auth key、公开 Panel 地址、Omnigent 浏览器
直达地址，以及仅由 Panel 使用的 OIDC Client/签名配置：

```dotenv
OC_APP_BASE_URL=http://<core-tailnet-ip>:8932
OC_PANEL_PUBLIC_URL=https://oc.example.com
OC_OMNIGENT_WORKBENCH_URL=https://runtime.example.com
OC_COOKIE_SECURE=1
OC_OIDC_PROVIDER_ENABLED=1
OC_OIDC_ISSUER=https://oc.example.com/api/oidc
OC_OMNIGENT_OIDC_CLIENT_ID=omnigent-cockpit
OC_OMNIGENT_OIDC_CLIENT_SECRET=<server-only random secret>
OC_OMNIGENT_OIDC_REDIRECT_URI=https://runtime.example.com/auth/callback
OC_OIDC_SIGNING_PRIVATE_KEY_B64=<server-only PKCS8 PEM base64>
OC_OIDC_IDENTITY_DOMAIN=accounts.one-creator.local
```

`release-remote.sh` 会把当前 deploy 用户的 UID/GID 原子写成
`OC_PANEL_RUNTIME_UID/GID`，并要求 `home-state/` 仍由同一用户以 `0700`
持有。Panel 以这组非 root 身份运行，因此开启官方 Home 后可以写入
`home-state.json`，同时不需要放宽宿主目录权限。

不要手工拼接密钥。使用 [`operations/bootstrap-omnigent-oidc.sh`](operations/bootstrap-omnigent-oidc.sh)
一次生成权限为 `0700/0600` 的 Cockpit 与 Omnigent 两份 env fragment；两份 secret 必须通过受控秘密分发进入各自宿主，
不能进入 Git、前端构建参数、URL 或日志。完整生产顺序、验证和回滚见
[`../docs/runbooks/cockpit-omnigent-oidc-cutover.md`](../docs/runbooks/cockpit-omnigent-oidc-cutover.md)。

`runtime.example.com` 必须满足：

- 与 Cockpit 属于同一 registrable site 且全程 HTTPS；OC Session Cookie 是 `SameSite=Strict`，
  跨 site 的 Omnigent→issuer 顶层返回不会携带现有 OC Session。正常认证由浏览器顶层经过 Omnigent 原生 `/auth/login` 和 Cockpit OIDC issuer 完成，
  再由固定 `/auth/oc-complete` 回到 Cockpit；不得依赖 iframe 内登录、共享父域 Cookie 或“先独立打开”；
- Nginx 的 `/auth/oc-complete` 必须是精确 location，固定跳到私有 Cockpit
  `/cockpit?omnigent_auth=complete`，不得复制任意 query/return URL，避免 open redirect；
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
npm --prefix cockpit/panel test
npm --prefix cockpit/web-next run test:ui-contract
docker compose config
docker compose -f cockpit/docker-compose.yml config
python3 ops/generate_runtime.py --check
```

`deploy-web-next.sh` 将构建写入不可变 release 目录，原子更新 `current` 指针，并安装 canonical
Nginx 配置。发布脚本会从公网读取当前 JS 并断言 `Content-Encoding: gzip`，避免配置存在但未生效。
