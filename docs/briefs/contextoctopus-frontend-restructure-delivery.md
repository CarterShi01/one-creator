# ContextOctopus 前端改造交付报告

Status: owner 已确认合入 master（2026-11-09）；测试与需环境的验证由有环境的机器继续完成（见 §4）

Date: 2026-11-09

分支：`feat/panel-into-oc-app`（worktree `.claude/worktrees/panel-merge`），合入前已 rebase 到 `origin/master@597ffea8`。

相关：[前端终态](contextoctopus-frontend-surface-consolidation.md) ·
[详细设计](contextoctopus-frontend-restructure-design.md)（含"实施结果"差异表） ·
[实施计划](contextoctopus-frontend-restructure-plan.md)（含执行状态）

---

## 1. 结果一览

| 目标 | 结果 |
|---|---|
| 去掉 Node Panel（`cockpit/panel`） | 已删除；OC App 是唯一人机接口 `/v1`（浏览器 cookie 会话、官网身份交接登录、客户端设备登录、Workbench OIDC、server-info、role-map） |
| 客户端：界面打包、服务端只给数据 | 界面从安装包加载（`oc-app://workspace`）；主进程代理 `/v1` 并附加设备凭证（系统钥匙串保存，页面不可见）；preload 只剩小桥；`desktop/ui` 与远程 WebContentsView 删除 |
| renderer / packaging / preload 不再零散 | 客户端集中在 `frontend/client`（界面）与 `frontend/client/host`（Electron 主进程、preload、打包、原生测试）；与网页版共用 `frontend/workspace` 内核；按端声明 surface |
| 官网与官方后台独立 | `official/identity`（18787，不调用任何实例、不写实例 cookie）；官网与账户区 `official/site`；官方主机部署 `deployment/official` |
| 服务端部署 | `deployment/server`：8 个服务，无 panel；Edge 把 `/v1/` 带 cookie 转给 OC App |

最终目录：

```text
frontend/workspace  frontend/contract  frontend/frontend-core   共享内核与路由
frontend/web                                                    网页版
frontend/client     frontend/client/host                        客户端界面 + Electron 主机
desktop/                                                        Python 本机控制门面（冻结进安装包）
official/identity   official/site                               官方身份服务、官网与账户区
deployment/server   deployment/official                         服务端 release、官方主机部署
```

Python 门面保留在顶层 `desktop/`：`deployment/` 是服务端载荷，`product-source-manifest.json` 禁止载荷导入该门面。

## 2. 提交顺序（可按阶段审阅）

1. 文档：终态、详细设计、实施计划
2. `feat(oc-app)` 会话、登录、设备登录、OIDC、server-info、role-map
3. `feat(official)` 官方身份服务与账户区
4. `feat(frontend)` 前端直连 `/v1` 与客户端视图层
5. `feat(client)` 打包界面、主进程数据代理、设备登录、连接页
6. `feat(deployment)` 服务端去掉 panel
7. `chore` 删除 Panel/gateway/北京运维，测试与 CI 改 `/v1`
8. `feat(oc-app)` role-map 承接托管图 Runtime 面
9. `test` 网页版与客户端 UI 合同改用 `/v1`
10. `fix` 承接 master：官方 Home、托管图、启动目录、托管唯一 Team、CSP 安全交接页
11. `refactor` 目录搬迁：`frontend/`、`frontend/client/host`、`official/site`、`deployment/official`、`deployment/server`
12. `docs` 在用文档、设计差异、`action-inventory.yaml` 改为 `/v1`
13. `fix(security)` 安全复核修复
14. `fix(release-host)` 官方 Home 跨镜像切换期可部署
15. UI 合同的托管 Team 数据：最终采用 master 的 `managedM8TeamTree`（本分支中途的 WIP 构造器已被取代），`/v1/team/tree` 由它提供（见 §6）

## 3. 本机已完成的验证

本机：2 核共享虚机，无 Docker、无图形会话；浏览器与依赖装在内存盘。

| 范围 | 结果 |
|---|---|
| OC App：会话、OIDC、设备会话、凭证、HTTP API、人类门面、公共面、运行时 profile、拓扑、runtime HTTP | 通过 |
| 托管图测试（53 项） | 通过 |
| 部署：selftest、镜像合同、release host、公共 OCI、客户端传输、快照、启动目录、产物闸门、托管影子 | 通过 |
| 前端：workspace tsc/单测/架构检查，web 构建/lint/脚本/迁移校验，client 构建/lint，官方身份 36 项，官网 verify 36 项 | 通过 |
| 客户端主机单测（50 项，含读取工作流的测试）、Edge 路由（7 项）、e2e 清单 | 通过 |
| 安全复核（独立 agent）发现的问题 | 已修复并补测试，见 §7 |

本机失败、但已确认与本分支无关：

- `check_mcp_oauth_http`、`check_single_facade_host`、`check_distribution_facade`（及调用它的 `check_product_entrypoints`）：
  启动超时。master 改为强制托管图后，全新存储上 OC App 启动在本机实测 96 秒，超过测试的 25 秒/5 秒窗口；放宽窗口后
  `check_mcp_oauth_http` 全部断言通过。
- `desktop/runtime_tests/test_wizard_config`：在 `origin/master` 上同样失败（需要本机 Docker 等条件）。
- `tools/verification/check_external_agent_core_exit.py`：`frontend/web/public/sw.js` 含 `assistant_session`，master 同样存在。

## 4. 交给有环境机器的工作（按顺序）

1. **UI 合同**：网页版 12 个 spec 与客户端 49 项（`frontend/web`、`frontend/client` 的 `playwright.ui-contract.config.ts`）。
   若 §6 尚未写入最终数字，以该机器的运行结果为准；已知 3 个 worker 时有 2 个负载敏感用例
   （"degraded stale partial reports…"、"M8 Team catalogues a public Skill pack…"），单独重跑可通过。
2. **启动较慢的 OC App 测试**：在正常机器上重跑上节列出的三个测试，确认通过；若 CI 也超时，应放宽这些测试的启动窗口
   （托管图首次启动的固有成本），而不是改业务代码。
3. **Docker 与 Edge**：构建 edge、oc-app、`official/identity` 镜像；运行 `deployment/tests/check_personal_nginx.mjs`、
   `official/site/scripts/test-edge.mjs`、`deployment/tests/live_personal_compose.py`。
4. **客户端打包与图形界面**：`npm --prefix frontend/client/host run dist` / `dist:check` / `test:ui` / `test:packaged`
   （本机容器里 Electron 连最小空应用都启动即崩，属环境问题）。
5. **发布/签名工作流**：`desktop-validate`、`desktop-release-candidate`、`public-native-acquisition-validate`、
   `interactive-native-acceptance` 在新路径下各跑通一次（详见 `docs/TODO.md`"新目录在发布/签名工作流中跑通一次"）。
6. **系统级 e2e**：`frontend/web/e2e-system`（已改为 `/v1`，未在完整栈上跑过）。

## 5. 部署前必须完成

1. **官方 Home 切换到 `official/identity` 镜像。** 生产官方 Home 目前运行 Personal 发布物里的旧 Panel 镜像，
   `deployment/official/publish-personal-offer.sh` 也从发布物里选 Panel 镜像。发布不含 Panel 的版本前，需构建并发布
   `official/identity` 镜像、把 `OC_OFFICIAL_HOME_IMAGE` 切过去并验证 WorkOS 登录、认领、身份交接；脚本在此之前会拒绝
   发布此类版本（失败即停）。见 `docs/TODO.md`。
2. 官方主机部署 `official/site/operations` 的新片段（`/account` 由 `account.html` 提供，`/desktop-auth` 308 到 `/account`，
   `/api/` 到 18787）。主机上已部署文件的归属标记（`one-creator/website/operations/...`）未改动，安装脚本仍能识别。
3. 已安装实例升级：维护、回滚、恢复已兼容含 `panel` 的旧版本。

## 6. UI 合同现状

- 迁移到 `/v1` 之后、master 改为"托管图是唯一 Team 权威"之前：网页版 5 个 CI spec 104/104 通过、全部 12 个 spec 179/181
  （2 个为 3 worker 下的负载抖动，单独重跑通过）；客户端 49/49 通过。
- 之后 master 把 Team 测试数据改为托管 `oc.team-tree/2`，合入前最后一次 rebase 已采用 master 的 `managedM8TeamTree`
  并由 `/v1/team/tree` 提供。**这一版本尚未完整重跑 UI 合同**（本机最后一次完整运行被中途停止，其结果不可用）。
- 交接要求：在有环境的机器上完整运行网页版 12 个 spec 与客户端 UI 合同，并修正与托管 Team 相关的剩余断言。

## 7. 安全复核与需要 owner 决定的事项

已修复：会话 cookie 改 `SameSite=Lax`（避免从官网返回的登录循环）+ 登录流程绑定浏览器（防登录 CSRF）+ 写请求 Origin 校验；
设备审批页与 MCP OAuth 同意页的 `form-action` 放行回调源；Workbench OIDC 只接受浏览器会话且要求 `runtime.workbench`；
用户可自行吊销设备会话；Edge 在 `/oauth/authorize` 保留会话 cookie；客户端设备标签按安装区分、只在 `/v1/me` 确认失效时
丢弃凭证、代理流式限量读取。

| 待决定事项 | 现状 | 建议 |
|---|---|---|
| 客户端设备会话（`app_session`，90 天）能否创建机器凭证与执行管理操作 | 按"等同本人"允许 | 若担心设备被盗：限制为仅浏览器会话可创建机器凭证，或让其创建的凭证随设备会话吊销 |
| 退出登录可由 GET 触发 | 第三方站点可强制退出（不泄露数据） | 低风险；如需收紧改为 POST |
| 进行中登录流程放在进程内存（上限 1024） | 大量匿名请求可挤掉进行中登录；多进程不共享 | 低风险；可加按 IP 限速或改无状态签名 state |

## 8. 回退

本分支只在 owner 确认后合入。合入后若需回退：`git revert` 合并提交即可恢复 Panel；已安装实例的回滚由部署工具按旧版本
（含 `panel`）渲染环境，已在 selftest 覆盖。
