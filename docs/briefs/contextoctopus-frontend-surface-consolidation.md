# ContextOctopus 前端终态：官网、客户端、网页版

Status: 已在分支 `feat/panel-into-oc-app` 实现（见[实施计划](contextoctopus-frontend-restructure-plan.md)的执行状态），待 owner 确认合入与部署

Date: 2026-11-08

Related:

- [Local-first Personal product](../design/50-delivery/local-first-personal-product.md)
- [Local-first Personal delivery execution plan](contextoctopus-local-first-personal-delivery-execution-plan.md)
- [Website, Console, and Cockpit design](contextoctopus-website-console-cockpit-design.md)
- [Unified entry and identity](contextoctopus-unified-entry-auth-experience.md)

本文定义用户可见前端的终态：每个前端是什么、代码在哪、打包到哪、从哪里取数据。
身份、授权、存储、备份和不可变发布合同不变，除第 9 节明确列出的条款外，不改变上述文档。

## 1. 产品形态

ContextOctopus 的三个用户入口与 ChatGPT 官网 / Codex 客户端 / Codex 网页版是同一种关系：

| ChatGPT / Codex | ContextOctopus | 角色 |
|---|---|---|
| chatgpt.com 官网、账户、订阅付费 | 官网 `contextoctopus.com` | 了解、注册、下载、付费、账户；团队运营 |
| Codex 客户端 | OC 客户端（Windows / Mac） | 主力入口，完整功能；界面在安装包内 |
| Codex 网页版 | OC 网页版 / 手机 | 次要入口，打折版 |

唯一本质差别：Codex 的后端在 OpenAI 云上；OC 的后端（下称"服务端"）由用户自己部署在本机或自己的服务器上，
私有数据只在服务端。因此：

- 官网永远不存储、不代理私有数据；
- 网页版由服务端提供，而不是挂在官网域名下；官网只负责把用户无感跳转过去；
- "本地地址"和"远端地址"都是服务端的地址：本机 `http://127.0.0.1:8787`，或用户服务器的 HTTPS 域名。

## 2. 三样东西

| | 官网 | 客户端 | 服务端 |
|---|---|---|---|
| 是什么 | 网站 + 官方后台 | 安装在用户电脑上的应用，即用户看到的界面 | 后台服务（`server/` 与引擎） |
| 谁运营 | 团队 | 用户 | 用户 |
| 存什么 | 公开内容、账号、套餐、"我的 OC"登记 | 连接信息、设备凭证（系统钥匙串） | 全部私有数据 |
| 版本 | 持续发布 | 产品版本 | 产品版本 |
| 官网故障时 | — | 照常工作 | 照常工作（授权在宽限期内） |

### 2.1 多客户端部署：一主多从

客户端本身包含服务端能力。一套 OC 由 N 台机器组成，其中恰好一个是**主**（中央 OC），提供服务端；其余都是**从**。

| 角色 | 由谁担任 | 运行什么 | 数据 |
|---|---|---|---|
| 主（中央 OC） | 某一台客户端（选"在本机启动"），或一台用 `install.sh` 安装的 Linux 服务器（无界面，只有服务端） | 客户端界面 + 本机服务端 | 全部私有数据在这台机器 |
| 从 | 其余客户端（选"连接已有 OC"） | 只有客户端界面 | 不存业务数据，全部通过 `/api` 从主读取 |

规则：

- 每台客户端安装的是同一个安装包；角色由首次启动的选择决定，不是两种产品。
- 主机上的客户端也通过 `/api` 访问自己的服务端（`127.0.0.1:8787`），和从机走同一条代码路径，没有特殊通道。
- 同一套 OC 只有一个可写服务端。从机连不上主时只显示"中央 OC 不可达"，绝不自动在本机另建服务端。
- 从机要连上主，主必须对这些机器网络可达（局域网或 HTTPS 域名）；只监听 `127.0.0.1` 的主只服务本机。
- 换主 = 备份 → 在新机器恢复 → 各从机切换地址；不是两个服务端之间同步。
- 主所在机器休眠/关机时，从机不可用；需要全天在线的用户应把主放在服务器上。

## 3. 终态架构

```text
             官网 contextoctopus.com（团队运营）
             页面：介绍 · 定价 · 下载 · 登录注册 · 账户 · 订阅付费 · 我的 OC
             后台：OC 账号/OIDC · 支付回调 · 套餐授权签发 · 客户端更新源 · 安装包/镜像
                ▲ 浏览器授权登录      ▲ SSO 跳转            ▲ 套餐授权（签名，缓存，离线宽限）
                │ 升级→打开定价页      │                     │
 ┌── OC 客户端（界面全部在安装包内）─┐  ┌─ 浏览器 / 手机 ─┐     │
 │ 工作区（完整版）                  │  │ 打折版网页 PWA  │     │
 │ 连接管理 · 本机服务端管理           │  └───────┬────────┘     │
 │ 账户/套餐显示 · 升级入口          │          │ 同源 cookie  │
 └──────┬───────────────────────────┘          │              │
        │ HTTPS /api + 设备凭证（只取数据）      ▼              │
        └──────────────► 服务端（本机 127.0.0.1:8787 或用户自己的域名）
                         /api：人机 API（客户端与网页共用）· 会话与设备凭证
                         /mcp：Agent 接口 · /：打折版网页静态文件
                         OC App + 引擎：全部私有数据与执行
```

### 3.1 官网

- 页面：介绍、定价、下载、登录注册、账户设置、订阅与账单、"我的 OC"列表（版本/健康摘要、"打开网页版"）。
- 官方后台：OC 账号与 OIDC 身份（WorkOS 作为上游）、支付回调、套餐授权签发、客户端自动更新源、安装包与 OCI 镜像发布。
- 不包含任何私有数据界面。

### 3.2 客户端

- **界面全部打包在安装包内**：工作区、连接管理、本机服务端管理、账户/套餐显示是同一个应用、同一套界面。
  客户端运行时只从服务端的 `/api` 读取和提交数据，从不从服务端或官网加载页面或脚本。
- **登录**：点击登录打开系统浏览器到官网授权（OIDC + PKCE），经 `contextoctopus://` 回到客户端；
  客户端用官方身份向服务端换取**设备凭证**，保存在系统钥匙串，后续请求携带该凭证。
- **本机服务端**：客户端负责本机服务端的安装、启动、停止、升级、备份、恢复、卸载。
- **付费**：显示当前套餐；"升级"打开官网定价页，付款后服务端获取新授权，功能自动解锁。
- **自身更新**：从官网更新源自动更新。
- 连不上服务端时，客户端仍显示完整外壳，并给出可操作的状态（启动本机服务端、修复、切换服务端）。

### 3.3 网页版与手机

- 由服务端提供的打折版网页，浏览器与手机共用，可安装为 PWA。
- 入口：官网"我的 OC"→"打开"，SSO 无感跳转；或直接打开收藏的服务端地址，未登录时跳官网登录再返回。
- 只能访问网络可达的服务端；仅在本机运行的服务端只能通过本机客户端使用。

### 3.4 服务端

- 对客户端是纯数据后端；对浏览器额外提供打折版网页静态文件。
- `/api` 是唯一的人机 API：客户端用设备凭证，网页用同源会话，后端代码同一套。
- 付费功能开关由服务端依据官网签发的套餐授权判定，前端只负责展示。

## 4. 完整版与打折版

- 业务界面只写一份，在共享内核 `cockpit/workspace/`。
- 内核中每个界面声明支持的端：`desktop`、`web`、`mobile`。客户端挂载全部；网页/手机只挂载声明了本端的界面。
- 打折只影响展示；服务端授权不区分端。
- 原生能力（本机服务端管理、本机 Agent/MCP 安装、系统通知、托盘、本地文件）只在客户端提供。

## 5. 关键流程

1. 新用户：官网注册 → 下载 → 打开客户端 → 浏览器一键授权 → 选择"设为主（在本机启动）"或"连接已有 OC" → 主机认领 Owner → 工作区。
2. 加一台机器：另一台电脑装同一个客户端 → 登录 → 从"我的 OC"选择中央 OC → 成为从机。
3. 老用户（客户端）：打开即进入工作区。
4. 老用户（网页）：官网 → 我的 OC → 打开；或直接打开收藏的服务端地址。
5. 升级：客户端/网页"升级" → 官网付款 → 官网签发新授权 → 服务端解锁。
6. 换主：备份中央 OC → 新机器设为主并恢复 → 从机切换地址。
7. 换电脑：新电脑安装客户端 → 登录 → 列出"我的 OC" → 选择连接。

## 6. 版本合同

客户端与服务端属于同一产品版本，但分别升级。

- 服务端提供 `GET /api/version`（产品版本与 API 合同版本）。
- 客户端声明支持的服务端 API 版本范围（默认 N-1 至 N）；不兼容时明确提示升级客户端或服务端，不降级运行。
- 本机服务端由客户端升级，版本始终一致；网页版由服务端自带，天然一致。
- `cockpit/contract/` 是带版本号的 API 合同，客户端与网页共用同一份类型化 API 客户端。
- 官网不参与产品版本。

## 7. 代码组织与打包

### 7.1 顶层目录

落地级结构与迁移映射见 [前端改造详细设计](contextoctopus-frontend-restructure-design.md) 第 2 节。

```text
official/              官网（团队运营 · 不随产品发布）
  site/                官网前端：介绍 · 下载 · 隐私（静态页）+ 账户区 account.html（React）
  identity/            官方后台：账号/WorkOS · 支付 · 认领/激活 · 身份交接签发

frontend/              产品前端（用户看到的一切界面）
  shared/              客户端与网页共用：workspace（业务界面内核 + API/视图层）· contract · routing
  client/              客户端 → Win/Mac 安装包（完整版）
    main/              主进程：窗口 · app 协议 · API 代理 · 设备登录 · 连接管理 · 本机服务端
    preload.cjs        唯一受控桥
    app/               界面：入口 · 客户端外壳 · 连接与本机服务端页面（业务界面来自 shared）
    resources/         图标 · NSIS 脚本
  web/                 网页版 + 手机 PWA（打折版）→ 打进服务端镜像

oc_app/ 等             服务端（主机上运行的后台；全部私有数据）。Panel 并入 OC App，`/v1` 是唯一人机 API

deployment/            打包与部署
  server/              服务端 release：Nginx 配置 · 镜像 · compose · install.sh
  control/             本机服务端管理门面（客户端设为主与 install.sh 共用）
  client/              客户端发布与取证工具
  official/            官网与官方后台部署 · release host
```

### 7.2 退出的历史名词

| 历史名 | 去向 |
|---|---|
| Cockpit | 拆为 `frontend/` 与 `server/`，名词退役 |
| Panel | 先迁入 `server/`，最终合并进 OC App 的 HTTP 层（`oc_app/http_api/`），名词退役 |
| Edge | 不再是模块；Nginx 只是 `deployment/` 里的一份配置，负责 HTTPS、路由与网页版静态文件 |
| website | `official/site` |
| Home | `official/identity` |
| desktop（Electron）+ desktop/ui + cockpit/desktop | `frontend/client` |
| cockpit/web-next | `frontend/web` |
| cockpit/workspace、contract、shared、frontend-core | `frontend/shared` |
| desktop/runtime.py、deployment 生命周期代码 | `deployment/` 中的服务端管理工具 |
| cockpit/gateway | 删除 |

### 7.3 依赖规则

- 根目录 npm workspaces 统一管理 `official/*`、`frontend/*`，一份锁文件。
- `frontend/shared` 不依赖 `client`、`web`；`client` 与 `web` 互不依赖。
- `official/*` 只可依赖 `frontend/shared` 中的设计系统，不依赖业务界面内核。
- `frontend/client` 的界面不得使用 Node；本机能力只经 preload。
- 产品代码（`official/` 与官网部署以外）不得包含官方运营功能或硬编码运营方域名。

### 7.4 打包与部署

| 产物 | 来源 | 发布到 | 运行在 |
|---|---|---|---|
| 官网 | `official/site` | 官方服务器 | 官方 |
| 官方后台 | `official/identity` | 官方服务器 | 官方 |
| 客户端安装包 | `frontend/client` + `frontend/shared` + 服务端管理工具 | 官网下载 + 自动更新 | 用户 Win/Mac |
| 服务端 release | `server/` 镜像 + Nginx 镜像（含 `frontend/web` 产物）+ 引擎 + compose + 清单 | 官方镜像仓库 | 主客户端或 Linux 服务器 |
| `install.sh` | 服务端管理工具的无界面入口 | 官网 | Linux 服务器 |

- 后三者是同一个产品版本；官网与官方后台持续发布。
- 设为主：客户端调用服务端管理工具，安装同版本服务端 release，在本机 `127.0.0.1:8787` 运行。
- 从机：只运行客户端，经 `/api` 连接主。

### 7.5 删除

- `cockpit/gateway`、`cockpit/operations`、`cockpit/deploy-*.sh`、`cockpit/release-remote.sh`、`cockpit/docker-compose.yml`、`cockpit/DEPLOY.md`。
- 服务端中的 `/_oc_desktop/`。
- 网页版中的 `home/`（迁到官网）与 `/milestones/*`。
- `hermes/ui`。

## 8. 路由

### 官网 `contextoctopus.com`

| 路由 | 作用 |
|---|---|
| `/` | 介绍；登录后右上角显示账户与"我的 OC" |
| `/pricing` | 定价与升级入口 |
| `/#downloads`、`/downloads/*`、`/install.sh`、`/server/catalog.json` | 下载与 Linux 安装（保持现有合同） |
| `/login`、`/logout` | 官方身份 |
| `/account` | 账户、订阅与账单、我的 OC 列表 |
| `/account/oc/:id/open` | 校验归属，签发短期身份交接，跳转服务端网页版 |
| `/app`、`/console`、`/start` | 仅跳转 |

### 服务端

| 路由 | 作用 |
|---|---|
| `/`、`/m` | 打折版网页 / 手机 PWA |
| `/setup`、`/link` | 设备与 Agent 接入 |
| `/api/*` | 人机 API（客户端与网页共用） |
| `/api/version` | 版本合同 |
| `/mcp` | OC App MCP |
| `/handbook` | 内置离线帮助 |

## 9. 取代的条款

本文取代以下内容中与客户端界面来源相关的部分：

- `local-first-personal-product.md` §5.1"an unprivileged Workspace window connected to the selected center"：
  改为客户端内置界面，仅通过 `/api` 取数据。
- `local-first-personal-product.md` §5.2"serves the private Instance's Web and Desktop Workspace artifacts"：
  服务端只提供网页版静态文件。
- 执行计划 E3：可信本地窗口与业务窗口的隔离，改为"客户端只执行安装包内的签名代码；服务端只返回数据"。
- `contextoctopus-website-console-cockpit-design.md` 与 `contextoctopus-unified-entry-auth-experience.md` 中的路由表，以本文第 8 节为准。

## 10. 现状差距

| 现状 | 终态 |
|---|---|
| 客户端由 `desktop/ui`（本地）与远程加载的 `/cockpit?surface=desktop` 两套界面拼成 | 合并为 `client/renderer`，全部内置 |
| Edge 镜像打包 `cockpit/desktop` 到 `/_oc_desktop/` | 移除；服务端只含 `frontend/web` 产物 |
| 客户端业务窗口依赖服务端同源 cookie | 浏览器授权 + 设备凭证 + 钥匙串 |
| `cockpit/panel` 一份代码兼作官方后台（`workos` + `/api/home/*`）与服务端 API（`home_handoff`） | 官方部分移至 `official/identity` |
| `cockpit/web-next/src/home/HomeApplication.tsx` 随产品发布 | 移至 `official/site` |
| `cockpit/workspace/src/platform/product-entry.ts` 硬编码 `https://oc.enjoyapier.cloud` | 由配置注入 |
| `contextoctopus.com` 与 `oc.enjoyapier.cloud` 混部官网和运营方服务端 | 官网域名只含官网；运营方服务端独立域名 |
| `cockpit/deploy-web-next.sh`、`cockpit/release-remote.sh`、`cockpit/docker-compose.yml` | 退役，运营方服务端改用 服务端 release（`deployment/center`） |
| 无支付、无套餐授权签发 | 官网新增支付与授权；服务端按授权开关功能 |
| 无 API 版本合同 | `/api/version` + 客户端兼容范围 |

## 11. 迁移顺序

1. 本文进入 `docs/design/`，在第 9 节所列文档顶部标注被取代的条款。
2. 根目录建立 npm workspaces。
3. 机械搬迁（无行为变化，单独提交）：按 7.2 移动目录；同步 CI、Dockerfile、脚本、文档引用；Panel 迁入 `server/`。
4. 删除 7.5 所列历史目录。
5. 服务端：`/api/version`；设备凭证；套餐授权校验。
6. 客户端：浏览器授权登录、钥匙串、`contextoctopus://`；合并两套界面为 `frontend/client`；服务端移除 `/_oc_desktop/`。
7. 业务界面内核加端声明，网页版按声明挂载；抽出设计系统。
8. 官网：迁入官方账户页；拆出 `official/identity`；定价、支付、授权签发。
9. 服务端管理工具：收拢 `desktop/runtime.py` 与 `deployment/` 生命周期代码。
10. Panel 合并进 OC App HTTP 层（本轮 local-first 交付完成后）。
11. 域名与部署：官网与运营方服务端分离。

## 12. 待确认

- 运营方服务端的最终域名。
- 支付服务商（如 Stripe）与套餐授权格式（签名 JWT / 授权文件）、离线宽限期长度。
- 网页/手机的打折范围：哪些界面仅客户端提供。
- 主为个人电脑时，从机如何到达主：仅局域网、用户自备域名/HTTPS，还是内置隧道（不得经官网明文中转私有数据）。
- 服务端 release 是打进客户端安装包，还是设为主时再从官网下载（当前实现为后者）。
- 公网部署的 HTTPS 方案（内置自动证书，或用户自有反向代理）。本机与公网均保留 Nginx 入口（2026-11-08 决定）。
- 桌面主模式去掉 Docker Desktop 依赖：已登记为 `docs/TODO.md` 开放项。
