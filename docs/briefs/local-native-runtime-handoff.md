# 本机原生运行时：交接清单（给部署测试机）

Date: 2026-11-09
Branch: `feat/local-native-runtime`
Plan: [local-native-runtime-plan.md](local-native-runtime-plan.md)

这份清单写给接棒的部署测试机：开发机已经完成重构代码，以及开发机上能做的验证；下面列出
**已经验证过什么**、**还必须在真实环境里验证什么**、**已知的问题和后续工作**。每一项都写明
怎么做、什么算通过。

---

## 0. 一句话结论

OC 的本机中心已经不再需要 Docker、WSL、Nginx、PostgreSQL、PHP：它是安装包内置的
CPython 加上 4 个普通进程（`oc-app`、`omnigent-server`、`prefect-server`、`work-automation`），
全部只监听 127.0.0.1，数据全部是一个用户目录里的 SQLite 和文件。开发机（Linux aarch64）上，
**完全从安装包目录**启动的 OC 已经跑通：4 个服务健康、Web 边界行为与原 Nginx 一致、Workbench
单点登录跳转正确、MCP OAuth 发现链完整。Windows、真实 CPython 归档、前端构建、Electron 打包、
官方 Home 配对和真实 Agent 接入都**尚未**实测，必须由测试机完成。

---

## 1. 开发机上已经完成的验证

| # | 内容 | 结果 | 怎么复现 |
|---|---|---|---|
| V1 | Omnigent 0.14.0（OC 补丁 wheel）用 SQLite 原生启动 | ✅ | 见计划 §1 |
| V2 | Prefect 3.8.3 用 SQLite 原生启动 | ✅ | 见计划 §1 |
| V3 | 原生 `WorkStore` 跑完整 Work 契约 + 专项测试 + Kanboard 迁移测试 | ✅ 7/7 | `python -m unittest oc_app.tests.test_work_objectdb_store` |
| V4 | 原生运行时单测（状态、端口、服务环境隔离、supervisor 依赖顺序/崩溃重启/停止、Web edge、备份恢复、篡改备份拒绝、卸载、升级前自动备份） | ✅ 11/11 | `python -m unittest deployment.tests.test_native_runtime` |
| V5 | 桌面 facade 测试（含新增原生中心测试） | ✅ | 逐个运行 `desktop/runtime_tests/test_*.py` |
| V6 | 从仓库启动 4 个服务，整体 `ready` | ✅ | `python -m deployment.native create/start`（见 §3.1） |
| V7 | **从构建出的安装包目录启动**（不依赖仓库和开发虚拟环境） | ✅ | 见 §3.2；CPython 用的是本机 3.12 替代（见 T2） |
| V8 | 内置 edge：静态资源缓存头、SPA 回退、`/cockpit`、`/handbook`、`/v1` 404、`/api/*` 404、官方账户重定向、CSP/安全头、路径穿越回退、机器路由剥离 Cookie | ✅ | 运行中 `curl` 对照 `deployment/server/nginx.conf.template` |
| V9 | Workbench `/auth/login` → OC App `/v1/oidc/authorize`（一个账户，不二次登录） | ✅ 跳转正确 | 真正登录需官方 Home（T6） |
| V10 | MCP：`/mcp` 401 + `resource_metadata` → 资源文档 → 授权服务器文档 → `/oauth/register` 动态注册 → 未登录时 `/oauth/authorize` 跳到账户登录 | ✅ | 完成授权需真实登录（T7） |
| V11 | 崩溃恢复：`kill -9` Omnigent 后约 40 秒自动恢复健康 | ✅ | |
| V12 | 停止：所有子进程 8 秒内退出，不残留；supervisor 被 `kill -9` 时子进程随之退出（Linux PDEATHSIG） | ✅（Linux） | Windows 见 T3 |
| V13 | 备份 → 修改 → 恢复：数据回到备份时刻，旧状态保存在 `backups/pre-restore-*` | ✅ | `python -m deployment.native backup/restore` |
| V14 | 依赖锁：core / omnigent 两个环境在 Windows x86_64、Linux x86_64/arm64、macOS arm64 上全部能用二进制 wheel 解析 | ✅（dry-run） | 见计划 §4 P3 |
| V15 | 部署自检、存储自检、产品源码边界、Work 架构、领域布局、仓库卫生 | ✅ | 见 §5 |

本机实测资源：常驻内存约 **710 MB**（supervisor 54、oc-app 148、prefect 224、omnigent 185、
worker 98）。冷启动在这台 2 核 aarch64 上约 2–4 分钟，而且是**没有预编译字节码**的构建，
所以这个数字不代表真实电脑（见 T4）。

---

## 2. 必须在测试机上完成的验证

> 优先级：T1–T5 决定 Windows 安装包能否用；T6–T8 决定首次体验能否走通。

### T1 构建 Windows 安装包（Windows x64 机器）

```powershell
git checkout feat/local-native-runtime
python ops\source_manager.py prepare --id contexture
python -m pip install uv==0.13.7
npm ci --prefix frontend/client/host; npm ci --prefix frontend/client
npm ci --prefix frontend/workspace; npm ci --prefix frontend/web
npm --prefix frontend/client run build
npm --prefix frontend/web run build
npm --prefix frontend/client/host run dist        # 内部会调用 build-runtime.cjs
npm --prefix frontend/client/host run dist:check
```

- `build-runtime.cjs` 会自动下载并校验锁定的 CPython（`deployment/native/locks/python.json`，
  python-build-standalone 20261026 / CPython 3.12.16）。开发机的代理拦截了 GitHub release 资源，
  **这一步在开发机上没有真正跑过**。如果下载受限，用 `OC_PYTHON_ARCHIVE` + `OC_PYTHON_SHA256`
  指向本地归档。
- 通过标准：生成 `OC-*-win-x64.exe`；`dist:check` 的两次 status 探针都返回 `unconfigured`；
  记录安装包体积。

### T2 用真实 CPython 归档验证"可迁移"

开发机的 V7 用本机 `/usr/bin/python3.12` 替代了 `python/`。测试机必须用真实归档：

- 把 `resources/runtime` 整个复制到另一个路径（甚至另一台没有装过 Python 的 Windows），
  从那里运行，确认不依赖构建路径。
- 通过标准：`python\python.exe -s -m deployment.native doctor` 返回 `runtime-bundle: pass`。

### T3 Windows 上的进程生命周期

- 开始使用 → 4 个进程起来 → 关闭窗口选「后台运行」→ 托盘仍在、OC 可用。
- 任务管理器里**直接结束 supervisor 进程**（`python.exe -m deployment.native run`）：
  通过标准 = 4 个子进程随之全部消失（Windows Job Object，`deployment/native/winjob.py`）。
- 「停止 OC」：通过标准 = 30 秒内全部退出，端口 8787/6767 释放。Windows 上是 `taskkill /T /F`
  直接结束进程树（SQLite WAL 可以承受），需要确认重启后数据完整、Prefect 不残留锁。
- 注销/重启 Windows 后打开 OC：自动启动，数据都在。

### T4 冷启动时间（真实电脑）

- 首次「开始使用」到 `ready`，以及之后每次打开应用到 `ready` 的时间。
- 确认构建产物带有预编译的 `.pyc`（`build_bundle.py` 默认会预编译）。
- 若超过 60 秒，参考 §4 的优化项 O1。

### T5 Windows 原生运行 Omnigent / Prefect

开发机只在 Linux 上验证过。Windows 上重点看：

- Omnigent 的 `pexpect`/`pyte` 在 Windows 上不会安装（依赖标记），确认 server 角色不需要它们。
- Prefect server 在 Windows 上的 SQLite 路径、`aiosqlite`、子进程启动。
- `OMNIGENT_WEB_UI_DIST`：安装包需要 Workbench 前端产物（见 K2），否则 Workbench 只有 API。

### T6 首个 Owner 认领（会写入正式的官方 Home）

开发机**刻意没有**执行：它会在正式官方 Home 上注册实例、生成待认领记录。

- 在全新 Windows 上：开始使用 → 「在浏览器中确认」→ 官方 Home 认领页 → 确认 →
  回到 OC 点「我已确认」→ 状态变为可登录 → 「登录」→ 进入工作区。
- 通过标准：全程不出现命令行、端口、容器、密钥；重复点击安全；中途关掉应用后再打开能继续。

### T7 真实 Agent 接入（核心价值）

在已登录的 OC 上，对每种 Agent 按界面上复制的指令操作：

| Agent | 界面给出的指令 | 需要确认 |
|---|---|---|
| Claude Code | `claude mcp add --transport http oc http://127.0.0.1:8787/mcp`，然后 `/mcp` 授权 | 浏览器授权后 Claude Code 能列出 OC 工具 |
| Codex | `codex mcp add oc --url …/mcp` 与 `codex mcp login oc` | **这两条 Codex 命令的写法我无法在开发机验证**，请按当前 Codex 版本核对并修正 `ConnectionApplication.tsx` 中的 `agentInstructions` |
| 其他（WorkBuddy、Muse 等） | MCP 地址 + 让 Agent 按 `/setup` 指引自接入 | 这些产品是否支持 HTTP MCP + OAuth；**运行在云端的 Agent 无法访问 127.0.0.1**（见 K1） |

通过标准：Agent 能通过 OC 建项目、建任务；OC 工作区里能看到。

### T8 前端构建与界面测试

开发机没有 Node，**以下改动没有编译过**：

- `frontend/client/src/connection/ConnectionApplication.tsx`（首次体验重写）、`connection.css`、`native.ts`
- `frontend/client/host/lib/runtime.cjs`、`main.cjs`、`preload.cjs` 和 `scripts/*.cjs`
- `frontend/client/host/tests/*.test.cjs`、`ui-tests/*.cjs`

必须运行：`npm --prefix frontend/client run typecheck && npm --prefix frontend/client run lint`、
`npm --prefix frontend/client/host test`、`npm --prefix frontend/client/host run test:ui`，并修正问题。

### T9 普通用户实测

找 3–5 位会用 Agent、但不会编程的人，在干净的 Windows 电脑上不提供任何帮助，录屏。
通过标准：5 分钟内完成「下载 → 安装 → 开始使用 → 确认身份 → 登录 → 连上自己的 Agent → 在 OC 里看到第一个任务」。

### T10 回归：冻结的服务器 Compose 路径

本次改动了 `deployment/instance.py`、`pairing.py`、`first_boot.py`（跨平台化）以及 compose 文件（新增
`OC_WORK_STORE=kanboard`）。开发机的部署自检通过，但没有 Docker。请在有 Docker 的 Linux 上跑一次
`deployment/tests/live_personal_compose.py` 或完整的 Personal 安装，确认服务器路径不受影响。

---

## 3. 开发机上用过的命令（可直接复用）

### 3.1 从仓库运行（开发）

```bash
python ops/source_manager.py prepare --id contexture
uv sync
# Omnigent 需要独立环境（它要求 mcp<2）：
mkdir -p /tmp/omnigent-release
tar -xzf distribution/.gen/releases/omnigent-runtime.tar.gz -C /tmp/omnigent-release
uv venv /tmp/omni --python 3.12
uv pip install --python /tmp/omni/bin/python /tmp/omnigent-release/payload/omnigent-0.14.0-py3-none-any.whl
export PYTHONPATH=vendor/contexture:. OC_NATIVE_OMNIGENT_PYTHON=/tmp/omni/bin/python
python -m deployment.native create --root /tmp/oc/instance          # 首次（会从官方 Home 只读获取公钥）
python -m deployment.native start  --root /tmp/oc/instance
python -m deployment.native status --root /tmp/oc/instance
python -m deployment.native stop   --root /tmp/oc/instance
```

离线开发可以用 `--official-home https://home.example.com --handoff-public-key-file key.pem`。

### 3.2 构建并从安装包运行

```bash
python deployment/native/build_bundle.py --output /tmp/runtime --platform linux-x86_64 \
  --release-id 0.4.1-$(git rev-parse --short=12 HEAD) --web-dist frontend/web/dist
R=/tmp/runtime
env -i PATH=/usr/bin:/bin HOME=$HOME PYTHONPATH=$R/product:$R/envs/core PYTHONNOUSERSITE=1 \
  OC_NATIVE_RUNTIME=$R $R/python/bin/python3 -s -m deployment.native start --root /tmp/oc/instance
```

---

## 4. 已知问题与后续工作

| # | 问题 | 影响 | 建议 |
|---|---|---|---|
| K1 | 云端运行的个人 Agent 访问不到用户电脑上的 `127.0.0.1` | 这类 Agent 连不上 | 远程访问（计划中的 P2「官方中继」）；界面上已提示 |
| K2 | Omnigent wheel 不含 Workbench 前端 | Workbench 页面只有 API | 从上游镜像 `omnigent-server` 提取 `web/dist`，或在 `vendor/omnigent` 用 pnpm 构建，通过 `OC_OMNIGENT_WEB_DIST` 传给 `build-runtime.cjs` |
| K3 | **compose 路径的启动顺序可能存在死锁**：Omnigent 启动时必须拿到 OC App 的 OIDC discovery，而 compose 规定 OC App 依赖 Omnigent 健康 | 服务器版首次启动可能卡住 | 在 Docker 环境复核；原生版已改为 OC App 先启动 |
| K4 | `deployment/owner.py` 里 `ACCOUNT_DATABASE = /var/lib/one-creator/storage/state/oc.db`，而 compose 把存储挂在 `/var/lib/contextoctopus/storage` | 服务器版首个 Owner 写入可能失败 | 在 Docker 环境复核；原生版用真实路径，不受影响 |
| K5 | Windows 上「连接已有 OC」的设备登记、旧的 `connect-agent`、以及 Agent 侧 `oc` 客户端（`distribution/cli/oc.ps1`）仍然依赖 WSL | 只影响旧的接入方式 | 新界面改为 Agent 直接用 HTTP+OAuth 连 `/mcp`，不需要 `oc` 客户端；旧 WSL 桥可在确认无人使用后删除 |
| K6 | 服务器 compose 仍使用 Kanboard（`OC_WORK_STORE=kanboard`） | 两种 Work 存储并存 | 服务器侧迁移：`python -m oc_app.modules.work.migrate_kanboard --url … --apply`，然后从 compose、镜像清单、快照/恢复中移除 Kanboard |
| K7 | 「已连接 ✓」：界面每 5 秒读取 `/v1/account/hands`，出现未吊销的 `oauth_mcp`/`hand` 凭据即显示 | 只能说明"有 Agent 授权过"，无法区分是哪个 Agent | 测试机在 T7 中确认显示时机；如需按 Agent 显示名称，可让该接口带上 OAuth 客户端名 |
| K8 | Windows on Arm 不是构建目标 | 这类设备需用 x64 版本 | `cryptography` 没有 win-arm64 wheel |
| K9 | `package-validated-mac.cjs` 和 `lifecycle-tests/common.cjs` 依赖已退役的 PyInstaller 产物或旧界面文字 | macOS 手工流程不可用 | macOS 工作恢复时重做 |
| K10 | macOS 自动更新和钥匙串需要正式签名 | 测试版每次重新构建会弹钥匙串授权 | 签名资质到位后补测 |
| O1 | 冷启动优化 | 首次体验 | 若 T4 超过 60 秒：OC App 与 Prefect 并行启动；Workbench 和 worker 改为按需启动 |
| O2 | ~~更新前自动备份~~ ✅ 已实现 | 数据安全 | 有待执行迁移时先生成 `backups/pre-update-<版本>.zip`（保留最近 3 份）；测试机需在真实版本升级中验证 |

---

## 5. 开发机上跑过的检查

```bash
export PYTHONPATH=vendor/contexture:.
python -m unittest oc_app.tests.test_work_objectdb_store deployment.tests.test_native_runtime
python -m oc_app.tests.check_work
python -m oc_app.tests.check_work_architecture
python -m oc_app.tests.check_personal_runtime_profile
python -m oc_app.tests.check_product_topology
python -m oc_app.tests.check_architecture_disclosure
python -m unittest oc_app.tests.test_product_provider_separation
python tools/verification/check_domain_layout.py
python tools/verification/check_repository_hygiene.py
python deployment/tests/selftest_deployment.py
python deployment/tests/check_product_staging.py --contexture-source "$PWD/vendor/contexture"
python storage/storage-ops/selftest_oc_owned_preflight.py
python -m unittest tools.verification.test_product_artifact_gate
python deployment/product_sources.py --root . --payload native
for f in desktop/runtime_tests/test_*.py; do python -m unittest "$(echo ${f%.py} | tr / .)"; done
bash storage/storage-ops/run-selftests.sh
```

- `tools/architecture/check_vertical_ownership.py` 在本次改动前就失败（工作区里生成目录的
  `runtime.yaml` 副本导致 id 重复），与本次无关。
- `tools/verification/check_oc_app_module_contracts.py` 在开发机上超过 5 分钟未完成，请在测试机上跑完。
- `desktop/runtime_tests/test_wizard_config.py` 在 master 上就有 7 个失败（它测试的是已经过时的
  模型向导 + Docker 安装路径），本次已删除并由 `test_native_center.py` 取代。
