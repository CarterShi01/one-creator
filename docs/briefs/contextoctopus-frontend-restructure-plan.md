# ContextOctopus 前端改造实施计划

Status: P1–P9 已完成；测试与需环境的验证见交付报告；待 owner 确认合入

Date: 2026-11-08

设计：[前端改造详细设计](contextoctopus-frontend-restructure-design.md)

分支：`feat/panel-into-oc-app`（worktree `.claude/worktrees/panel-merge`），起点 `master@fd5462c9`，已 rebase 到 `master@50708515`。
合入 master 前需 owner 确认。

---

## 0. 执行状态

| 阶段 | 状态 | 说明 |
|---|---|---|
| P0 文档 | 完成 | |
| P1 服务端 | 完成 | 会话、身份交接登录、设备登录（`app_session`）、OIDC、server-info、role-map（含托管图 Runtime 面） |
| P2 前端共享层 | 完成 | 视图层 `frontend/workspace/src/query/views/` |
| P3 网页版瘦身 | 完成 | 官网账户页移出产品网页版；`/account`、`/console`、`/app` 交给官网 |
| P4 客户端 | 完成 | 界面打包进安装包（`oc-app://workspace`）、主进程数据代理、钥匙串凭证、设备登录、连接页 |
| P5 官方后台与官网 | 完成 | `official/identity`（18787）、`website/account` |
| P6 部署 | 完成 | Personal 去掉 `panel`；兼容旧版已安装实例的维护、回滚、恢复 |
| P7 删除与引用清理 | 完成 | UI 合同与系统旅程改用 `/v1` |
| P8 目录搬迁 | 完成 | `cockpit/*` → `frontend/*`；Electron 主机 → `frontend/client/host`（Python 门面留在 `desktop/`）；`website/` → `official/site`；`deployment/release-host` → `deployment/official`；`deployment/personal` → `deployment/server`；发布/签名工作流已同步改路径，需在有环境的机器上跑通一次 |
| P9 CI 与文档 | 完成 | |
| P10 交付 | 等待 owner 确认 | 需在 CI/构建机复核：镜像构建、Electron 图形界面与打包、原生安装器、系统级 e2e 旅程 |

## 1. 执行原则

1. **先改行为、后搬目录。** P1–P7 在现有路径上完成行为改造；P8 才做目录搬迁，搬迁前先 rebase 到最新 master，
   降低与并行 session（主要修改 `deployment/`、`oc_app/`）的冲突面。
2. **每个阶段独立提交、独立可验证。** 提交信息写清范围；不把行为变化和搬迁混在一个提交里。
3. **不伪造证据。** 本机无法运行的验证（Docker 镜像构建、Electron 图形界面、原生安装器）明确记录为
   "需在 CI/构建机复核"，不写成已通过。
4. **基线已知失败不在本分支修复**，但要记录：`oc_app.tests.check_account_http_session` 等测试在
   `master@fd5462c9` 上因 `OC_CONTENT_PROVIDER=openviking` 已失败（并行 session 的 OpenViking 移除所致）。

## 2. 本机验证环境

- Python：`uv sync --frozen`（环境放在 session scratchpad），`PYTHONPATH=vendor/contexture:.`，
  测试以 `python -m oc_app.tests.<name>` 运行。
- Node 22（scratchpad 内的官方二进制）；各前端包 `npm ci`、`npm run build`、`npm test`、类型检查。
- 不可用：Docker、图形会话。Edge/compose 以静态检查脚本（`deployment/tests/*.mjs`、`personal_image.py`）验证。

## 3. 阶段

### P0 文档（本提交）

- 新增详细设计与本计划；更新上位文档第 7 节的客户端内部结构。

### P1 服务端：会话、登录、设备登录、OIDC、服务端信息、role-map

改动：
- `oc_app/platform/http/authentication.py`：cookie 回退（仅 `oc1.` 且 `account_session`）。
- `oc_app/hosts/service/application.py`：跨站请求伪造守卫。
- 新增 `oc_app/http_api/session/`：`config.py`（环境变量）、`cookies.py`、`handoff.py`（Ed25519 交接验证）、
  `browser.py`（`/v1/me`、`/v1/auth/start|callback|logout`、测试旁路）、`client.py`（`/v1/auth/client/start|approve|exchange`）。
- Account：新增凭证种类 `device`（`credentials.py` KINDS、verify scopes、issue 规则）；人类操作接受 `device`
  与 `account_session` 同等（`http_api/account.py` 中 `account_session` 判定处）。
- 新增 `oc_app/http_api/oidc/provider.py`（RS256，`cryptography`）。
- 新增 `oc_app/http_api/server_info.py`、`oc_app/http_api/role_map.py`（复用 `tools/architecture/generate_mcp_role_map.build`
  的实现，抽到 `oc_app/architecture/role_map.py` 供工具与服务共用）。
- `oc_app/http_api/application.py` 组合新应用；`path_owner` 与公开路由表更新。

验证：新增 `oc_app/tests/check_http_session.py`（cookie、CSRF、登录 start/callback/logout、交接验签正反例、
旁路）、`check_client_device_login.py`（PKCE、一次性码、凭证签发/吊销、凭证种类在人类路由可用）、
`check_oidc_provider.py`（发现文档、JWKS、授权码 + PKCE、id_token 验签、过期与重放）、
`check_server_info_role_map.py`；以及现有 `check_http_api`、`check_single_facade_host`、`check_account_*`（基线可过者）不回归。

### P2 前端共享层：API 改 `/v1`、视图层、平台桥、按端声明

改动：
- `query/api-client.ts`：`baseUrl` 默认 `""`，路径改为 `/v1/...`，登录/退出改为平台桥动作。
- 新增 `query/views/`：迁入 Panel 的整形/组合函数（`experience`、`assemble`、`project-tasks`、`messages`、
  `resident`、`cron`、`team-tree`、`mobile-next`、`runtime-onboarding`、`agent-center`、`notebook`、`intents`、
  `records`、`actions`）。迁入其依赖的合同文件。
- 逐个改写 `*.api.ts`（约 85 处）调用 `/v1` 或视图层函数；`home.api.ts` 移出（P5 进官网）。
- `platform/`：`PlatformKind` 增加 `desktop`；呈现由入口设置；`contextoctopus://` 改为平台动作；
  去掉 `PRODUCT_WEBSITE_URL`，官网地址取自 `/v1/server-info`。
- `frontend-core/src/surface.ts`：`platforms` 字段；导航与 `SurfaceWorkspace` 过滤。
- `provider-boundary.ts`：Workbench SSO 改为 `/v1/workbench/auth/start` 与 `/v1/oidc/resume`。

验证：workspace 类型检查、架构检查；视图层单测（由 Panel 原单测迁移：project-tasks、messages、resident、
team-tree、mobile-next、runtime-onboarding、agent-center、notebook、space-resources、cron）；web/desktop 构建。

### P3 网页版瘦身

改动：删除 `home/`、`DesktopSignInApplication`、`/milestones/m1`、`@cockpit/desktop` 依赖与桌面分支；
service worker 旁路 `/v1/`、删除 `/_oc_desktop`；Vite 代理 `/v1`、`/mcp`、`/api/setup`；UI 合同测试夹具改 `/v1`。

验证：web-next 构建、lint、UI 合同测试（若本机可装 Chromium）、包体预算。

### P4 客户端：本地界面、API 代理、设备登录、连接管理

改动（在现有 `desktop/` 与 `cockpit/desktop/` 路径上完成，P8 再搬）：
- 新增客户端界面工程（以 `cockpit/desktop` 为基础）：入口设置 `desktop` 呈现与 `window.oc` 平台桥；
  合并 `desktop/ui` 的连接与本机服务端页面为 React 页面；外壳增加连接状态与账户入口。
  构建 `base: "./"`，产物打进 Electron（`files` 增加界面 dist）。
- `main.cjs`：注册 `oc-app://` 协议并加载本地界面；删除远程视图与账户视图；新增 `lib/api-proxy.cjs`、
  `lib/device-auth.cjs`（回环 + PKCE + safeStorage）、`lib/connections.cjs`；`policy.cjs` 增加新 IPC 校验。
- `preload.cjs`：按设计第 4.5 节扩展。
- 删除 `lib/account-auth.cjs`、`ui/`、官网账户相关 UI 测试；新增对应单测。

验证：`npm test`（node 单测，含 api-proxy 路径/源限制、device-auth 回调与 PKCE、connections 持久化）、
界面工程类型检查与构建；Electron UI/packaged 测试标注为需 CI 复核。

### P5 官方后台与官网

改动：
- 新建 `official/identity`：从 Panel 复制官方部分（`home/*`、WorkOS、server 中官方路由、相关测试），
  删除实例耦合与桌面原生登录；交接回调改 `/v1/auth/callback`；`package.json`、`tsconfig`、`Dockerfile`。
- 官网：`website/` 增加 `account.html` React 入口与 `account/`（HomeApplication 等）；`main.js` 账户标签改探测 `/api/home`。

验证：identity 构建与官方测试；官网 `npm run verify` 中可在本机运行的部分（构建、node 测试、统一入口检查）。

### P6 部署

改动：`deployment/personal` 去 panel（compose、edge.Dockerfile、nginx 模板、panel.Dockerfile 删除、
generate-machine-routes 输入迁移）、发布与校验代码去 panel、`product-source-manifest.json`、`deployed_units.yaml`、
公开面生成器输出路径；官方后台 compose/Nginx 草案；相关测试与 `personal_image.py`。

验证：`python deployment/personal_image.py`、`deployment/tests/selftest_deployment.py`、`selftest_public_oci.py`、
`selftest_release_host.py`、`check_personal_nginx.mjs`、`personal-machine-routes.test.mjs`、
`oc_app.tests.check_public_surface`、`tools/gateway/generate_public_surface.py --check`。

### P7 删除与引用清理

删除 `cockpit/panel`、`cockpit/gateway`、`cockpit/shared`、`cockpit/operations`、`cockpit/deploy-*.sh`、
`cockpit/release-remote.sh`、`cockpit/docker-compose.yml`、`cockpit/DEPLOY.md`、`cockpit/.env.example`、
`tools/release-cockpit.sh` 及其引用；`hermes/ui`（同步 `check_external_agent_core_exit.py`、e2e inventory、
`runtime-layout.yml`）；更新 `check_external_agent_core_exit.py`、`test_product_artifact_gate.py`、
`distribution/tests/run_product_separation.py`、`check_compiled_boundaries.py`、`agent_interface_gate.py`、
`oc_app/tests/check_panel_single_facade.py`（改为直接针对 OC App 的单门面测试）、`test_graph_team_tree.py`、
`e2e/system/stack.mjs`（不再构建/启动 Panel，Web 预览代理到 OC App）。

验证：全仓 `grep` 无残留引用；P1–P6 的测试全部重跑。

### P8 目录搬迁与 npm workspaces

先 `git rebase master`（处理冲突后重跑 P1–P7 验证），再纯搬迁提交：

| 原 | 新 |
|---|---|
| `cockpit/workspace` | `frontend/shared/workspace` |
| `cockpit/contract` | `frontend/shared/contract` |
| `cockpit/frontend-core` | `frontend/shared/routing` |
| `cockpit/web-next` | `frontend/web` |
| `cockpit/desktop` + `desktop/`（Electron） | `frontend/client`（`main/`、`preload.cjs`、`app/`、`resources/`、`scripts/`、测试） |
| `desktop/*.py`、`runtime_tests/` | `deployment/control/` |
| `desktop/scripts` 发布类 + `lib/{interactive-acceptance,public-acquisition}.cjs` | `deployment/client/` |
| `website/`（除 operations） | `official/site` |
| `website/operations` + `deployment/release-host` | `deployment/official` |
| `deployment/personal` | `deployment/server` |

同步：所有相对路径、别名、`file:` 依赖、Dockerfile COPY、工作流、Python import（`desktop.runtime` →
`deployment.control.runtime`）、品牌校验脚本路径、`.dockerignore`、`product-source-manifest.json`、
`ops/startup-catalog.yaml`、e2e 清单。新增根 `package.json`（workspaces）与统一锁文件。

验证：重复 P1–P7 全部本机验证；全仓搜索旧路径为零（文档历史记录除外）。

### P9 CI 与文档

工作流改名与改路径；`docs/design`（`cockpit.md`、`topology.md`、术语表）、各 README、受影响 runbook 更新；
上位文档状态改为"已落地，待部署"；TODO 台账更新。

### P10 交付

最终 rebase、全量本机验证、交付报告（变更清单、验证结果、需 CI/构建机复核项、部署切换步骤），等待 owner 确认合入。

## 4. 风险与对策

| 风险 | 对策 |
|---|---|
| 与并行 session 冲突 | 行为改造在原路径；搬迁放最后并先 rebase；冲突时以 master 为准重放本分支意图 |
| 视图层迁移遗漏 Panel 中的校验 | 逐路由对照附录 A；Panel 中仅有的输入校验（资源路径、ref 格式）随视图层迁入前端，服务端本身已做权威校验 |
| 本机无法验证镜像与 Electron 图形界面 | 静态合同检查 + node 单测；交付报告列出 CI 复核项 |
| 旧客户端与新服务端不兼容 | 设计第 8 节；公开下载仍为预览版 |
| 设备凭证新种类影响现有权限判断 | 新增测试覆盖人类路由、账户管理、吊销与停用 |
