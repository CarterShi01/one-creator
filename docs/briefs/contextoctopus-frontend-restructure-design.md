# ContextOctopus 前端改造详细设计

Status: 已在分支 `feat/panel-into-oc-app` 实现，待 owner 确认合入（实现与本文的差异见"实施结果"）

Date: 2026-11-08

上位文档：[前端终态：官网、客户端、网页版](contextoctopus-frontend-surface-consolidation.md)

实施计划：[前端改造实施计划](contextoctopus-frontend-restructure-plan.md)

本文是落地级设计：每个模块的职责、接口、数据流、安全边界和迁移映射。它以 2026-11-08 的仓库摸底为依据，
所有"现状"描述都可在该日期的 `master@fd5462c9` 上复核。

---

## 实施结果（2026-11-08，rebase 到 `master@50708515` 之后）

本文第 1–8 节保留为设计依据。实际落地与设计的差异如下，以代码为准：

| 设计 | 实际 | 原因 |
|---|---|---|
| 设备凭证 `kind="device"`、`oc_device_` 前缀 | `kind="app_session"`、`oc_app_session_` 前缀，默认 90 天、上限 180 天；`HUMAN_SESSION_KINDS = {account_session, app_session}`；不进入机器准入哈希表 | 与机器凭证在命名上明确区分 |
| role-map 运行时由已编译应用计算 | 服务静态产物 `oc_app/architecture/mcp-role-map.v2.json`（生成器 `--check` 校验）；托管图开启时以 `/v1/graph/role-map-surface` 的 Runtime 面替换（与 master 的 Panel 行为一致），`x-oc-role-map-source` 标明来源 | 避免启动期副作用；承接 master 新增的托管图能力 |
| 浏览器会话 cookie `SameSite=Lax`，无额外 CSRF 措施 | `SameSite=Lax` + 主机级跨站防护（带 cookie 的写请求须有允许的 `Origin`、与 `Host` 同源的 `Origin` 或 `Sec-Fetch-Site: same-origin`）+ 登录流程绑定发起浏览器的 `__Host-oc_login` 短期 cookie | Strict 会让从官网返回的登录重定向链丢失新 cookie；写请求由 Origin 校验防护，登录 CSRF 由绑定 cookie 防护（安全复核结论） |
| 官方身份服务监听 8787 | `127.0.0.1:18787`（与私有 OC 的 `127.0.0.1:8787` 隔离），由 `deployment/release-host/official-home.compose.yaml` 部署 | 与 master 同期的官方 Home 隔离一致 |
| P8 目录：`frontend/shared/*`、`frontend/client`（含 Python 门面）、`deployment/control`、`official/site`、`deployment/official` | `cockpit/*` → `frontend/{workspace,contract,frontend-core,web,client}`（包作用域 `@frontend/*`）；Electron 主进程/preload/打包/原生测试 → `frontend/client/host`；Python 本机控制门面**保留为顶层 `desktop/` 包**；`website/`（含其 operations）→ `official/site`；`deployment/release-host` → `deployment/official`；`deployment/personal` → `deployment/server` | `deployment/` 是服务端载荷，`product-source-manifest.json` 禁止载荷导入该门面，所以门面不能进 `deployment/control`；官网 operations 与其构建、测试强耦合，随官网一起搬；发布物把 `compose.yaml` 复制到自身根目录，改名不影响已安装实例与回滚 |
| 旧版 Personal（含 `panel` 服务）无专门处理 | 维护、回滚、恢复仍识别含 `panel` 服务/镜像的已安装旧版本，保证可快照、升级与回滚 | 升级路径不能被新合同阻断 |
| 官网"打开客户端"链接 | `contextoctopus://connect?origin=<cockpit origin>`，客户端只预填连接，仍需本人确认与登录 | — |
| 客户端内嵌 Workbench | 原生客户端在系统浏览器打开 Workbench（设备凭证不是浏览器 cookie，跨源嵌入无法复用会话） | — |

## 0. 结论摘要

1. 仓库收敛为四块：`official/`（团队运营的官网与官方后台）、`frontend/`（产品前端）、`oc_app/` 等后端
   （服务端）、`deployment/`（打包与部署）。`cockpit/`、`website/`、顶层 `desktop/` 消失。
2. **Panel 退出。** 服务端只有一套面向人的 API：OC App 的 `/v1`。浏览器用 `oc_session` cookie，
   客户端用设备凭证（Bearer），两者访问同一套接口。
3. **原 Panel 的"界面拼装"逻辑迁入前端**（`frontend/shared/api/views`，TypeScript 原样迁移），
   因为它们只是对 `/v1` 读写结果的组合与整形，不承担任何授权判断。服务端只新增前端无法完成的部分：
   浏览器会话与登录、客户端设备登录、Omnigent OIDC 登录服务、role-map、服务端信息。
4. **客户端界面全部打进安装包**，通过 Electron 自定义协议从本地加载；访问服务端数据由主进程代发
   HTTPS 请求并附加钥匙串中的设备凭证，凭证永不进入网页 JavaScript。
5. **官方后台与任何用户的 OC 解耦**：官网只签发身份交接，OC 自己建立会话。客户端不再登录官网。
6. Edge（Nginx）降级为服务端部署配置：只提供网页版静态文件并把 `/v1`、`/mcp`、分发路径转给 OC App。

---

## 1. 摸底结论（2026-11-08）

### 1.1 Panel（`cockpit/panel`，约 12k 行 TS）

- 98 个路由：官方约 25 个（home、WorkOS、支付、认领/激活、桌面登录、身份交接签发），产品约 70 个。
- **Panel 不持有服务凭证。** 它把浏览器 `oc_session`（`oc1.` 前缀，OC App Account 签发）原样作为
  `Authorization: Bearer` 转发给 OC App `/v1`；每个请求用 `GET /v1/account/self` 解析 principal。
  授权完全由 OC App 执行。
- 产品路由中约 50 个是 1:1 转发，约 20 个组合多个 `/v1` 读取并整形，其余为本地逻辑：
  Omnigent OIDC provider（RS256、内存授权码）、role-map（读取离线生成的 1.15MB JSON）、
  身份交接登录（Ed25519 验签后调用 `/v1/account/identity-session`）、审计重试 HMAC、静态动作目录。
- 官方部分两处违反"只经身份交接"原则：WorkOS 回调直接调用实例 OC App 建会话
  （`server.ts:618-635`），`/api/home/cockpits/:id/open` 同源时直接写实例 cookie（`server.ts:721-736`）。

### 1.2 前端

- 共享内核 `cockpit/workspace`：139 个文件 / 11,160 行；24 个 surface；全部 HTTP 调用集中在
  `query/*.api.ts`（`ApiClient`，基址 `VITE_API_BASE ?? "/api"`），例外是 `home.api.ts` 的裸 `fetch`
  与少数绝对路径（登录、Workbench SSO）。
- `cockpit/desktop` 是很薄的客户端外壳：`DesktopWorkspaceShell`（80 行）+ 命令面板（79 行）+ 入口；
  构建到 `/_oc_desktop/` 由服务端 Edge 提供；`cockpit/web-next` 反向依赖它以在浏览器中渲染桌面布局。
- `cockpit/web-next`：浏览器外壳、手机 `/m`、设备接入 `/setup` `/link`、桌面登录 `/desktop-auth`、
  官方账户页 `/account`（`HomeApplication` 720 行 + 634 行 CSS）、`/milestones/m1` 预览。
- `cockpit/shared`（`admission.ts`）只被 Panel 与 gateway 使用；`cockpit/contract` 中 7 个文件只被
  Panel 使用，`creation.ts`、`ui-action.ts` 无人使用。
- 没有任何 surface 级的端（desktop/web/mobile）可用性标记。
- 品牌校验脚本 `tools/verify-contextoctopus-visual-contract.mjs` 按路径读取 tokens、BrandMark、产品承诺。

### 1.3 客户端（顶层 `desktop/`）

- `main.cjs`（454 行）：本地 `ui/index.html` 引导窗口 + 两个远程 `WebContentsView`（工作区加载
  `${origin}/cockpit?surface=desktop`，官方账户页加载 `${official}/account?surface=desktop`）。
- `preload.cjs`（35 行）只服务 `desktop/ui/app.js`；React 工作区通过两个 `contextoctopus://` 链接与原生通信。
- `lib/account-auth.cjs` 让客户端通过官方 `native-auth` 登录**官网**，把 `oc_home_session` 写进 Electron 会话。
- Python 控制门面 `runtime.py`（1,727 行）以 stdin/stdout JSON 协议被主进程调用，复用 `deployment.*`
  生命周期函数；`distribution/client/product_rpc.py` 与产品 bridge zip 也依赖 `desktop.runtime`。
- 打包脚本分两类：构建期必须紧邻 Electron `package.json` 的（builder 钩子、图标、packaged 测试），
  以及发布/取证工具（release request、签名环境、公开下载验证、交互实验室证据）。

### 1.4 部署与 CI

- `deployment/personal`：Edge 镜像同时打包 web-next 与 cockpit/desktop；Nginx `/api/` → `panel:8787`；
  compose 9 个服务含 panel；Omnigent OIDC 指向 `panel:8787`。
- `cockpit/gateway/src/public-surface.generated.ts` 被 Edge 路由生成、OC App 测试、部署测试读取，必须先迁走。
- role-map JSON 位于 Panel 目录内，被生成工具与 OC App 测试引用。
- `hermes/ui` 被外部 Agent 核心退出检查与 e2e inventory 引用。
- 没有根 `package.json`；各前端包各自 `npm ci`，通过 `file:` 链接和别名组合。
- 本机验证限制：无 Docker、无图形会话；可运行 Python 自测、Node 单测、TypeScript 构建与 Vite 构建。

---

## 2. 目标代码结构

```text
one-creator/
├── package.json                    npm workspaces：official/site、official/identity、frontend/*
├── official/                       团队运营，不随产品发布
│   ├── site/                       官网前端（Vite 多页）
│   │   ├── index.html start.html privacy.html   静态页（原生 JS，保持现有下载合同）
│   │   ├── account.html            账户区入口（React）
│   │   ├── src/                    静态页脚本（原 website/src）
│   │   ├── account/                账户区：HomeApplication、home API/queries、账户菜单
│   │   ├── downloads/ public/ scripts/ tests/
│   │   └── package.json
│   └── identity/                   官方后台（Node/TS，零运行时依赖）
│       ├── src/                    server.ts + home/*（账号、会话、认领、激活、支付、交接签发）+ workos
│       ├── contract/home.ts        官网前后端共享的 Home 合同
│       ├── tests/ Dockerfile package.json
├── frontend/                       产品前端
│   ├── shared/                     客户端与网页版共用，不单独发布
│   │   ├── workspace/              业务界面内核（原 cockpit/workspace）
│   │   ├── contract/               前端数据合同（原 cockpit/contract，去掉只服务 Panel 的文件）
│   │   ├── routing/                纯 TS 路由与 surface 清单（原 cockpit/frontend-core）
│   │   └── （api 层位于 workspace/src/query 与 workspace/src/query/views）
│   ├── client/                     Windows/Mac 客户端（Electron）
│   │   ├── main/                   主进程：窗口、托盘、app 协议、API 代理、设备登录、连接、本机服务端
│   │   ├── preload.cjs             唯一的受控桥
│   │   ├── app/                    界面：入口、客户端外壳、命令面板、连接与本机服务端页面
│   │   ├── resources/              图标、NSIS 脚本（electron-builder buildResources）
│   │   ├── scripts/                构建期脚本（builder 钩子、图标、packaged/lifecycle 测试驱动）
│   │   ├── tests/ ui-tests/ lifecycle-tests/
│   │   ├── electron-builder.config.cjs package.json
│   └── web/                        网页版 + 手机 PWA（原 cockpit/web-next）
├── oc_app/                         服务端（Python）
│   └── http_api/
│       ├── session/                cookie 会话、登录/退出、身份交接、客户端设备登录、/v1/me
│       ├── oidc/                   Omnigent OIDC provider
│       └── server_info.py role_map.py   服务端信息、role-map
├── deployment/
│   ├── server/                     服务端 release（原 deployment/personal，去掉 panel）
│   ├── control/                    本机服务端管理门面（原 desktop/runtime.py 等 Python）
│   ├── client/                     客户端发布/取证工具（原 desktop/scripts 中的发布类脚本）
│   ├── official/                   官网与官方后台部署、release host（原 website/operations + release-host）
│   └── *.py                        现有生命周期代码保持原位
└── e2e/ tools/ docs/ …
```

删除：`cockpit/`（全部）、`website/`、顶层 `desktop/`、`hermes/ui/`。

### 2.1 为什么 `frontend/client` 是这四块（回答"renderer、packaging、preload 是否必要"）

| 部分 | 是否必须 | 理由 | 与 shared / 其他的关系 |
|---|---|---|---|
| `main/` | 必须 | Node 权限只能存在于主进程：窗口、托盘、app 协议、钥匙串、设备登录回调、调用本机服务端管理门面、代发 API 请求 | 与 shared 无重叠；与 `deployment/control` 通过 JSON 进程协议交互，不复制逻辑 |
| `preload.cjs` | 必须，但只是一个文件 | Electron 安全模型下渲染进程不能有 Node，preload 是唯一受控桥。原方案的独立 `preload/` 目录没有必要 | 与 shared 无重叠 |
| `app/` | 必须，但很薄 | 客户端自己的入口与外壳：把 `WorkspaceApplication` 包上桌面布局，加上连接/本机服务端页面。业务界面一律来自 `frontend/shared/workspace` | 原 `cockpit/desktop` 的外壳（约 160 行）与 `desktop/ui` 的引导页（434 行）合并于此；不复制任何业务界面 |
| `resources/` | 必须 | electron-builder 打包需要的图标与 NSIS 脚本。原方案的 `packaging/` 命名不准确：打包**配置**只能放在 Electron `package.json` 旁，打包**素材**放 `resources/` | 发布、签名环境检查、公开下载验证、交互实验室证据等**发布工具**不属于客户端源码，迁到 `deployment/client/` |

### 2.2 依赖规则（由架构检查脚本强制）

- `frontend/shared/*` 不依赖 `frontend/client`、`frontend/web`、`official/*`。
- `frontend/client` 与 `frontend/web` 互不依赖。
- `official/*` 只可依赖 `frontend/shared/workspace/src/design` 与 `ui/primitives/BrandMark`（品牌），不依赖业务内核。
- `frontend/client/app` 不得使用 Node API；本机能力只经 `window.oc`。
- 产品代码（`official/` 与 `deployment/official/` 以外）不得硬编码运营方域名，不得包含官方运营功能。

---

## 3. 服务端设计（OC App）

### 3.1 统一的人机 API

- 面向人的接口全部位于 `/v1`。原 `/api/*` 路由不在服务端保留（`/api/setup` 例外：它是现有分发合同，
  由 OC App distribution 提供，保持不变）。
- 现有 `/v1` 业务路由不改变语义。前端直接调用它们（映射见附录 A）。

### 3.2 认证：cookie 与 Bearer

`BearerAuthenticator` 增加 cookie 回退：

1. 有 `Authorization: Bearer` → 现有逻辑。
2. 否则若有 `oc_session` cookie 且值以 `oc1.` 开头 → 以该值作为 Bearer 验证，并要求
   `credential_kind == "account_session"`；cookie 永不承载其他种类凭证。
3. 否则未认证。

跨站请求伪造防护（`ServiceHost` 统一执行，先于路由）：

- 方法不是 `GET`/`HEAD`/`OPTIONS`、请求**没有** `Authorization` 头、且携带 `oc_session` cookie 时，
  必须满足其一：`Origin` 属于允许的浏览器源（`OC_PRIVATE_PUBLIC_ORIGIN` 与 `OC_APP_ALLOWED_ORIGINS`），
  或 `Sec-Fetch-Site: same-origin`。否则 `403 {"error":"cross_site_request"}`。
- cookie 属性：`HttpOnly; SameSite=Lax; Path=/; Max-Age=<ttl>`，HTTPS 时 `Secure`；登录流程另设绑定发起浏览器的 `__Host-oc_login`
  （`OC_COOKIE_SECURE=0` 仅用于本机回环测试）。
- Edge 不再剥离 `/v1` 请求上的 cookie（原 `oc-app-proxy.conf` 为机器路由剥离 cookie，保留给机器路由）。

### 3.3 浏览器登录（`oc_app/http_api/session/`）

| 路由 | 行为 |
|---|---|
| `GET /v1/me` | 公开。返回 `{login_required, authed, user, principal, bypass, login_url}`，与原 `/api/me` 形状一致 |
| `GET /v1/auth/start?return_to=` | 未配置身份提供方 → 503。否则记录 `state → {nonce, return_to}`（内存，10 分钟，上限 1024），302 到 `${OC_OFFICIAL_HOME_ORIGIN}/api/home/identity-handoff?instance_id&state&nonce` |
| `GET /v1/auth/callback?handoff=&state=` | 校验 flow；Ed25519 验证 `ih1.` 交接令牌（与 `home/handoff.ts verifyIdentityHandoff` 完全一致：规范化 JSON、15 个字段、key_id、issuer、instance、thumbprint、callback origin、nonce、90 秒 TTL）；在进程内调用 Account `authenticate_identity` 并签发会话；303 回 `return_to` 并写 cookie。失败 303 回 `return_to?auth_error=identity_not_linked|sign_in_failed` |
| `GET /v1/auth/logout` | 清除 cookie，303 到 `${OC_OFFICIAL_HOME_ORIGIN}/api/auth/logout`（未配置时到 `/`） |

- `return_to` 规则与原 `safeReturnTo` 相同：只允许本源相对路径，默认 `/cockpit`。
- 进程内签发：不再经 HTTP 与 HMAC 断言，直接调用 `account_api.authenticate_identity(...)` 与
  `account_api.issue_session(...)`；`OC_IDENTITY_ASSERTION_SECRET` 仍保留给 `/v1/account/identity-session`
  （测试与运维工具仍使用该接口）。
- 测试旁路：`OC_LOGIN_BYPASS=1` 且 `OC_LOGIN_BYPASS_PRINCIPAL_TOKEN` 非空且服务只监听回环地址时，
  无会话请求按该令牌解析（与原 Panel 语义一致），`/v1/me` 返回 `bypass: true`。

配置（OC App 环境变量，原 Panel 同名变量迁入）：
`OC_IDENTITY_PROVIDER=home_handoff`、`OC_OFFICIAL_HOME_ORIGIN`、`OC_PRIVATE_PUBLIC_ORIGIN`、
`CONTEXTOCTOPUS_INSTANCE_ID`、`CONTEXTOCTOPUS_INSTANCE_KEY_THUMBPRINT`、`OC_HOME_HANDOFF_VERIFY_PUBLIC_KEY_B64`、
`OC_SESSION_TTL_SEC`（映射为会话 TTL，受 Account 上限 7 天约束）、`OC_COOKIE_SECURE`。

### 3.4 客户端设备登录

目标：客户端获得一个**每台设备一枚、可单独吊销、长期有效**的人类凭证，用于访问 `/v1`。

1. 客户端在 `127.0.0.1:<随机端口>/oc-client/callback` 开启一次性回环监听，生成 PKCE verifier。
2. 系统浏览器打开 `GET <server>/v1/auth/client/start?redirect_uri=<loopback>&state=<s>&code_challenge=<c>&device_label=<l>`。
   服务端只接受 `http://127.0.0.1:<port>/oc-client/callback` 形式的回调；记录 flow（10 分钟）。
3. 若浏览器尚无会话 → 303 到 `/v1/auth/start?return_to=/v1/auth/client/approve?flow=<id>`，走 3.3 的正常登录。
4. `GET /v1/auth/client/approve?flow=<id>`（需要浏览器会话）：签发一次性授权码（60 秒），
   303 到 `redirect_uri?code=<code>&state=<s>`。
5. 客户端 `POST /v1/auth/client/exchange {code, code_verifier, device_label}`：校验 PKCE S256，
   在 Account 中签发 `kind="app_session"` 凭证（`oc_app_session_<random>`，仅存 SHA-256，默认 90 天、上限 180 天），返回
   `{token, label, account}`。客户端存入系统钥匙串（Electron `safeStorage` 加密后落盘）。
6. `app_session` 凭证的 principal：`credential_kind="app_session"`，无机器/MCP scope；所有要求
   `account_session` 的人类操作同样接受 `app_session`（`HUMAN_SESSION_KINDS`）；不进入机器准入哈希表；在"成员 → 凭证"中可见并可单独吊销；
   账户停用或 `revoke-sessions` 时一并失效。

### 3.5 Omnigent OIDC provider（`oc_app/http_api/oidc/`）

Python 实现，与原 `oidc-provider.ts` 行为一致：

- issuer：`${OC_PRIVATE_PUBLIC_ORIGIN}/v1/oidc`（`OC_OIDC_ISSUER` 可覆盖）。
- 路由：`/.well-known/openid-configuration`、`/jwks`、`/authorize`、`/resume`、`/token`（相对 issuer 路径）；
  `GET /v1/workbench/auth/start`（需要 `runtime.workbench` 权限）。
- 只支持 `authorization_code` + `client_secret_post` + PKCE S256；授权码 60 秒、内存、上限 1024；
  pending cookie 5 分钟、HMAC 签名、进程级随机密钥；id_token RS256、5 分钟，
  `sub=urn:one-creator:account:<id>`。
- 配置变量沿用：`OC_OIDC_PROVIDER_ENABLED`、`OC_OMNIGENT_OIDC_CLIENT_ID/SECRET/REDIRECT_URI`、
  `OC_OIDC_SIGNING_PRIVATE_KEY_B64`、`OC_OIDC_IDENTITY_DOMAIN`、`OC_OMNIGENT_WORKBENCH_URL`。
- Omnigent 侧：`OMNIGENT_OIDC_ISSUER=<origin>/v1/oidc`，`OMNIGENT_OIDC_INTERNAL_BASE_URL=http://oc-app:8932`。

### 3.6 服务端信息与 role-map

- `GET /v1/server-info`（公开）：`{schema:"oc.server-info/1", product_version, api_contract:1,
  official_origin, public_origin, workbench:{url, sso_enabled}}`。客户端用它做版本兼容检查；
  前端用它替代原 Panel 从环境变量注入的地址（安装命令、Workbench 地址）。
- `GET /v1/system/role-map`（需要登录）：提供由 `tools/architecture/generate_mcp_role_map.py` 生成、CI 以 `--check`
  校验的 `oc_app/architecture/mcp-role-map.v2.json`（原位于 Panel 目录），`ETag = content_digest`，支持 304。
  不在运行时重新编译应用，避免启动期副作用与额外内存。

### 3.7 删除的 Panel 能力

| 能力 | 去向 |
|---|---|
| Hand 准入令牌访问 `/api` | 不再需要：Hand 直接以 Bearer 调用 `/v1`，由现有凭证种类规则约束 |
| 审计重试 HMAC（`/api/records/retry`） | 前端直接以本人凭证 `POST /v1/receipts`，重试即重发同一记录 |
| 静态动作目录（`/api/actions`） | 前端内置（数据本就来自 `contract/action-flow.ts`） |
| `/api/health` | `GET /health/live`（OC App 现有） |

---

## 4. 前端设计

### 4.1 API 层（`frontend/shared/workspace/src/query`）

- `ApiClient`：`baseUrl` 默认 `""`；所有路径写全 `/v1/...`；`fetch` 可注入。
  - 网页版：同源 `fetch`，`credentials: "same-origin"`。
  - 客户端：注入 `window.oc.api.fetch`（经主进程代发），返回标准 `Response`。
- 认证事件不变：401 派发 `cockpit-authentication-required`；登录入口改为
  `/v1/auth/start?return_to=`（网页）或 `window.oc.auth.signIn()`（客户端），由平台桥决定。
- **视图层 `query/views/`**：原 Panel 的整形与组合函数原样迁入（TS→TS）：
  `experience`（空间/自动化/笔记本/系统/创建选项/概览）、`space-resources`、`project-tasks`、`messages`、
  `resident`、`cron`、`team-tree`、`mobile-next`、`runtime-onboarding`、`agent-center`、`notebook`、
  `intents`、`records`、`actions`。它们只调用 `/v1` 并整形，不做授权判断。
- 合同：`frontend/shared/contract` 保留前端用到的文件；只服务 Panel 的 `action-flow`、`consult`、`cron`、
  `intent`、`receipt`、`surface`、`board` 随视图层一并迁入（视图层就是它们的新消费者），
  `creation.ts`、`ui-action.ts` 删除。

### 4.2 按端声明 surface

- `frontend/shared/routing/src/surface.ts` 的 `SURFACE_MANIFEST` 每项增加 `platforms: ("desktop"|"web"|"mobile")[]`。
- 初始取值：全部 surface 含 `desktop` 与 `web`（与当前网页版功能一致，不在本次改造中删减功能）；
  `mobile` 只用于 `/m` 已有的消息、外部 Agent、工作三项。打折范围由产品后续调整取值即可。
- 导航模型与 `SurfaceWorkspace` 按当前平台过滤；访问不支持的 surface 显示"请在客户端中使用"。

### 4.3 平台桥

- `PlatformKind` 扩展为 `"desktop" | "browser" | "mobile-web"`。
- `presentation=desktop` 不再由 `?surface=desktop` 查询参数决定，而由客户端入口在启动时设置；
  网页版移除桌面呈现分支和对客户端外壳的依赖。
- `contextoctopus://account`、`contextoctopus://connection` 改为平台桥动作：客户端调用 `window.oc`，
  网页版分别打开官网账户页与无动作。
- 运营方域名不再硬编码：官网地址取自 `/v1/server-info.official_origin`。

### 4.4 网页版（`frontend/web`）

- 删除：`home/`（迁官网）、`/desktop-auth`（客户端不再登录官网）、`/milestones/m1`、
  `@cockpit/desktop` 依赖与桌面呈现分支。
- 保留：浏览器外壳、手机 `/m`、`/setup` `/link` 设备接入、service worker（移除 `/_oc_desktop` 分支，
  旁路 `/v1/` 而非 `/api/`）、handbook 构建。
- 开发代理：`/v1`、`/mcp`、`/api/setup` → `OC_API_ORIGIN`（OC App）。

### 4.5 客户端（`frontend/client`）

- **加载**：注册特权协议 `oc-app://workspace/`（standard、secure、supportFetchAPI），主进程把请求映射到
  打包内的 `app/dist`，非文件路径回退 `index.html`（SPA）。窗口只加载该协议；不再有远程 `WebContentsView`。
- **API 代理**：`window.oc.api.fetch(path, init)` → IPC `oc:api` → 主进程用 `net.fetch(<serverOrigin>+path)`
  附加 `Authorization: Bearer <device token>`；只允许 `/v1/` 前缀路径、只允许当前连接的服务端源；
  401 时清除凭证并通知界面重新登录。凭证只在主进程内存与 `safeStorage` 加密文件中。
- **设备登录**：按 3.4，主进程实现回环回调与 PKCE；界面只看到"已登录/未登录/登录中"。
- **连接管理**：保存已知服务端列表（origin、名称、角色 primary/secondary、最后使用时间）；
  "设为主"调用本机服务端管理门面（`deployment/control`）安装并启动本机服务端，地址为 `http://127.0.0.1:8787`；
  "连接已有 OC"校验 HTTPS 或回环地址后添加。
- **版本检查**：连接后读取 `/v1/server-info`，`api_contract` 不在客户端支持范围时阻止进入工作区并提示升级。
- **界面**（`app/`）：React 单页。路由：`/connect`（首次与连接管理）、`/server`（本机服务端：启停、
  首个 Owner 认领、Agent 接入指令、卸载、诊断）、其余路径交给 `WorkspaceApplication` + 客户端外壳。
  客户端外壳 = 原 `DesktopWorkspaceShell` + 命令面板 + 连接状态与"账户（打开官网）"入口。
- **官网关系**：账户管理与升级用系统浏览器打开官网；官网"我的 OC"可用
  `contextoctopus://connect?origin=<https-origin>` 拉起客户端并预填连接。删除 `account-auth.cjs` 与账户视图。
- **preload**：`window.oc = { platform, api:{fetch}, auth:{status, signIn, signOut, onChange},
  connection:{list, current, select, add, remove, onChange}, server:{invoke, onState}, openExternal,
  selectFile, history, openMenu }`，全部经主进程校验（沿用 `policy.cjs` 的发送方校验与动作白名单）。

---

## 5. 官网与官方后台设计

### 5.1 `official/identity`

- 来源：`cockpit/panel` 的官方部分（`home/*`、WorkOS 客户端、相关路由与测试）。
- 删除与实例 OC App 的耦合：
  - WorkOS 回调只建立官方会话（`oc_home_session`）并跳回 `return_to`，不再调用 `/v1/account/identity-session`。
  - `/api/home/cockpits/:id/open` 一律 303 到 `<cockpit origin>/v1/auth/start?return_to=<cockpit path>`，
    由实例经身份交接自行登录。
  - 删除 `bootstrapInstance` 自动挂接；归属只来自认领流程。
  - 删除 `OC_APP_BASE_URL` 依赖。
- 删除桌面原生登录（`native-auth`、`/desktop-auth`）：客户端不再登录官网。
- 身份交接回调路径改为 `<cockpit origin>/v1/auth/callback`。
- 官方 API 路径保持 `/api/...`（已发布实例的 `deployment/pairing.py` 依赖 `/api/instances/*`）。

### 5.2 `official/site`

- 静态页保持原生 JS 与现有下载合同（`downloads/release.json`、Nginx 下载白名单生成等）。
- 新增 `account.html`（React）：迁入 `HomeApplication`、`home.api.ts`、`home.queries.ts`、账户菜单与样式；
  品牌 tokens 与 BrandMark 从 `frontend/shared/workspace` 引入；`/account` 由官网 Nginx 指向 `account.html`。
- `/api/me` 账户标签逻辑改为调用官方后台的会话探测 `GET /api/home`（官网不再探测实例会话）。

---

## 6. 部署设计

### 6.1 `deployment/server`（原 `deployment/personal`）

- compose：删除 `panel` 服务；`edge.depends_on` 改为 `oc-app`；原 panel 的身份/OIDC 环境变量迁到 `oc-app`；
  Omnigent `OMNIGENT_OIDC_ISSUER=<origin>/v1/oidc`、`OMNIGENT_OIDC_INTERNAL_BASE_URL=http://oc-app:8932`。
- Edge 镜像：只构建 `frontend/web`（含 handbook）；删除 desktop 构建阶段与 `/_oc_desktop/`。
- Nginx：`/v1/` → oc-app（保留 cookie、`Host`、`X-Forwarded-*`）；`/mcp` 与机器路由不变；
  `/api/setup` → oc-app；删除 `/api/` → panel、`surface=desktop` 重写；`/account|/console|/app` 继续 303 到官网。
- 机器路由生成输入从 `cockpit/gateway/src/public-surface.generated.ts` 迁到
  `deployment/server/public-surface.generated.ts`（生成器 `tools/gateway/generate_public_surface.py` 改输出路径）。
- 发布与校验代码去掉 panel 镜像：`personal_image.py`、`build_personal_release.py`、`public_oci.py`、
  `release_host.py`、`config.py`、`delivery.py`、`executor.py`、`personal_maintenance.py`、`personal_restore.py`、
  `schemas/release.schema.json`、`product-source-manifest.json`、`release-host/build-official-release.sh` 与相关测试；
  `deployed_units.yaml` 删除 `core/panel` 单元。

### 6.2 `deployment/control`

- `desktop/runtime.py`、`bundle_check.py`、`build_runtime.py`、`verify_personal_release.py`、`runtime_tests/`
  迁入 `deployment/control/`；模块名 `deployment.control.runtime`。
- `distribution/client/product_rpc.py`、`distribution/package/build_product_bridge.py` 与 bundle 自检相应更新。
- 客户端 `main/runtime.cjs` 开发态调用 `python -m deployment.control.runtime`，打包态调用 `resources/runtime/oc-runtime`。

### 6.3 `deployment/client` 与 `deployment/official`

- `deployment/client/`：发布与取证工具（`check-release-request`、`check-release-environment`、
  `prepare-release-inputs`、`verify-release-artifact`、`package-validated-mac`、`test-public-native-acquisition`、
  `check-public-native-evidence`、`check-interactive-lab`、`interactive-acceptance-evidence` 及其库
  `interactive-acceptance.cjs`、`public-acquisition.cjs`）。
- `deployment/official/`：`website/operations/*`（去掉 Cockpit 片段依赖）、`deployment/release-host/*`、
  官方后台 compose 与 Nginx（`/api/` → identity，`/account` → `account.html`）。

### 6.4 CI

工作流按新路径与新产物更新：`cockpit-validate.yml` 改为 `frontend-validate.yml`（shared/web/client 构建、
架构检查、UI 合同），`desktop-validate.yml` 改为客户端校验，`oc-app-selftest.yml` 去掉 Panel 构建、
增加会话/OIDC/设备登录自测，官网相关工作流改路径。删除 `runtime-layout.yml` 中的 `hermes/ui` 步骤。

---

## 7. 安全边界汇总

| 边界 | 措施 |
|---|---|
| 浏览器会话 | HttpOnly + SameSite=Lax cookie；修改类请求 Origin/Sec-Fetch-Site 校验；登录流程绑定浏览器；cookie 只承载 `account_session` |
| 客户端凭证 | 每设备一枚、仅存哈希、可单独吊销；明文只在主进程与 `safeStorage`；渲染进程不可见 |
| 客户端代码 | 只执行安装包内签名代码；不加载远程页面；服务端只返回数据 |
| API 代理 | 只允许 `/v1/` 路径、只允许当前连接源；不跟随跨源重定向 |
| 官方面 | 不调用任何实例后台；实例登录只经 Ed25519 身份交接（90 秒、绑定实例/指纹/回调源/nonce） |
| Omnigent | OIDC 授权码 + PKCE；同一 principal；无独立登录表单 |

---

## 8. 兼容与切换

- 本分支合入后需要按新模式重新部署官网与运营方 OC（owner 已确认）。
- 已安装的旧版客户端会加载 `/cockpit?surface=desktop`，新服务端不再提供；旧客户端需要升级。
  当前公开下载仍是 0.2.1 预览版，影响面可控。
- 官方身份交接回调路径改为 `/v1/auth/callback`，官方后台与实例需同批升级。

---

## 附录 A：原 Panel 产品路由去向

| 原路由 | 新去向 |
|---|---|
| `/api/me`、`/api/auth/*` | `/v1/me`、`/v1/auth/*`（服务端） |
| OIDC 路由、`/api/workbench/auth/start` | `/v1/oidc/*`、`/v1/workbench/auth/start`（服务端） |
| `/api/system/role-map` | `/v1/system/role-map`（服务端） |
| `/api/device-authorizations/:code` | `/v1/account/device-authorizations/:code` |
| `/api/my-permissions` | `/v1/account/access` |
| `/api/project-access/:p/members` | `/v1/account/project-access/:p/members` |
| `/api/members*` | `/v1/account/accounts*` + `/v1/account/permission-catalog`（组合在前端） |
| `/api/notifications/*` | `/v1/notifications/*` |
| `/api/agent-knowledge*` | `/v1/reconciliation/*` |
| `/api/runtime-center`、`/api/runtime/*`、`/api/projects/:p/automation*` | `/v1/runtime-center`、`/v1/runtime-session/*`、`/v1/automation/*`、`/v1/workspaces` |
| `/api/tasks/*`、`/api/projects/:p/tasks*`、`/api/attempts/*`、`/api/task-session-bindings/*` | `/v1/work/*`、`/v1/hands/task-session*`（整形在前端视图层） |
| `/api/projects/:p/resources/*`、`/documents/*`、`/knowledge/*`、`/api/project-intent/read` | `/v1/project-resources/*`、`/v1/project-documents/*`、`/v1/project-context/*`、`/v1/project-knowledge/*`、`/v1/project-intent/read` |
| `/api/space*`、`/api/overview`、`/api/automation`、`/api/notebook`、`/api/system/status`、`/api/create/options` | 前端视图层组合 `/v1/projects`、`/v1/team/*`、`/v1/schedule/list`、`/v1/notebook/*`、`/v1/receipts`、`/v1/storage/health`、`/v1/operations/catalog` 等 |
| `/api/resident/*`、`/api/information*` | `/v1/resident/*`、`/v1/information/*`（整形在前端） |
| `/api/messages*` | `/v1/messages*`（整形在前端） |
| `/api/cron/*` | `/v1/schedule/*` + `/v1/receipts`（前端） |
| `/api/hands*` | `/v1/account/hands*`（安装命令由前端用服务端源生成） |
| `/api/team/*` | `/v1/team/*` |
| `/api/intent`、`/api/notebook/capture`、`/api/records/retry` | 对应 `/v1` 写接口 + `/v1/receipts`（前端） |
| `/api/agent-center`、`/api/runtime/onboarding`、`/api/runtime/connection-setup`、`/api/mobile-next/work-items` | 前端视图层组合 `/v1/runtime-center`、`/v1/hands/*`、`/v1/account/hands`、`/v1/work/dag`、`/v1/server-info` |
| `/api/actions` | 前端内置目录 |
| `/api/health` | `/health/live` |
