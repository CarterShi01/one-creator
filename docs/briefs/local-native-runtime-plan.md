# OC 本机原生运行时：去 Docker 重构计划

Status: development complete on `feat/local-native-runtime` (three phases, see §6 and §7); real-environment validation handed off
（[交接清单](local-native-runtime-handoff.md)）
Date: 2026-11-09
Owner decision: 目标用户是会用 Code Agent / 个人 Agent、但不一定会编程的普通用户。
安装包必须做到「下载 → 双击 → 登录 → 就绪」，不依赖 Docker、WSL、Nginx、PostgreSQL、PHP。

## 0. 约束

- 开发机：Linux aarch64、2 核、7 GiB、无 Docker、无 Node、磁盘紧张。只做能在本机完成的验证；
  Windows / 前端构建 / Electron 打包的实测写进交接清单，由部署测试机接棒。
- macOS 本轮跳过（结构上保持可移植，不做专门适配）。
- A0（基线测量）跳过。
- 签名不阻塞测试：非 `OC_DESKTOP_RELEASE=1` 构建保持不签名。

## 1. A1 原型结论（2026-11-09，本机实测）

| 引擎 | 原生启动方式 | 结果 |
|---|---|---|
| Omnigent 0.14.0（OC 补丁 wheel） | 独立 venv，`omnigent server --database-uri sqlite:///…` | ✅ `/health` ok，冷启动约 40 s（本机弱 CPU） |
| Prefect 3.8.3 | `prefect server start`，`PREFECT_API_DATABASE_CONNECTION_URL=sqlite+aiosqlite:///…` | ✅ `/api/health` true，首次迁移约 2 min，RSS 约 230 MB |

发现：

1. **依赖冲突**：Omnigent 要求 `mcp<2`，OC App 使用 `mcp==2.1.1` → 安装包内需要**两个独立
   Python 环境**（core / omnigent），共享同一个内置 CPython。
2. Omnigent wheel **不含 Workbench 前端**；服务端支持 `OMNIGENT_WEB_UI_DIST` 指向外部目录，
   安装包构建时需提供该前端产物。
3. 两个上游原生支持 SQLite，PostgreSQL 可以直接移除。

## 2. 目标形态

```text
OC 安装包
 ├─ Electron 主进程（界面已打包）
 └─ resources/runtime/
     ├─ python/                内置 CPython 3.12（python-build-standalone）
     ├─ envs/core/             oc-app + prefect + worker 依赖
     ├─ envs/omnigent/         omnigent 依赖（mcp<2）
     ├─ product/               OC 源码（product_sources 选择器产物）
     ├─ web/                   OC Web Workspace 静态产物
     └─ omnigent-web/          Workbench 静态产物

运行时（全部只监听 127.0.0.1）：
  supervisor ─┬─ oc-app            :8787  UI + /v1 + /mcp + 机器路由（吸收 Nginx edge）
              ├─ omnigent-server   :6767  SQLite（吸收 omnigent-postgres）
              ├─ prefect-server    :随机  SQLite（吸收 prefect-postgres）
              └─ work-automation          Prefect worker
  Work 持久化：OC Object DB（吸收 Kanboard）
数据：一个用户数据目录（Windows %LOCALAPPDATA%\OC，Linux ~/.local/share/oc）
```

## 3. 关键决策

| # | 决策 | 理由 |
|---|---|---|
| D1 | 本机中心 = 一个 supervisor 管理 4 个 OS 进程，全部 SQLite | 零前置依赖 |
| D2 | 两个 Python 环境（core / omnigent），共用内置 CPython | `mcp` 主版本冲突 |
| D3 | 端口在初始化时选定并持久化（默认 8787 / 6767，被占用则另选空闲端口）；Prefect 端口每次启动可变 | MCP OAuth issuer、OIDC redirect、Agent 配置都绑定 origin，必须稳定；Prefect 仅内部使用 |
| D4 | Kanboard → `ObjectDbWorkStore`（OC Object DB 新 owner `work.tasks`），原生形态默认使用；冻结的 compose 形态以 `OC_WORK_STORE=kanboard` 显式保留 Kanboard | **修订**：Kanboard 深度嵌在服务器发布链路（镜像清单、快照、恢复、OCI 镜像），开发机无 Docker 无法验证对它的改动。提供一次性迁移工具 `oc_app.modules.work.migrate_kanboard`，服务器侧退役另行完成（交接清单 K6） |
| D5 | Task 引用格式 `kanban://<project>/_work/<id>` 保持不变 | 它是已持久化到 Prefect、Omnigent、回执中的引用身份；改名是独立重构，不与本次耦合 |
| D6 | Prefect 保留（SQLite、子进程） | 3 个 flow 依赖其重试、超时、挂起/恢复；替换另行评估 |
| D7 | OC App 内置 Web 托管：静态文件、SPA 回退、缓存头、安全头、`/healthz`、官方 Home 重定向、机器路由剥离 Cookie | 等价替换 Nginx edge 的职责 |
| D8 | 桌面端本机中心不再走「签名 release 下载 + 容器安装」：运行时随安装包分发，版本即 App 版本，更新即 App 更新 | 普通用户只有一个东西要更新 |
| D9 | Windows 本机中心原生运行，不再经过 WSL | 卡点 #1 |
| D12 | Agent 直接以 HTTP + OAuth 连接本机 OC 的 `/mcp`，不再需要安装 `oc` 客户端 | Windows 上的 `oc` 客户端（`oc.ps1`）同样依赖 WSL；OC App 已提供完整的 MCP OAuth（发现、动态注册、授权） |
| D13 | 启动顺序：OC App 先于 Omnigent | Omnigent 启动时必须拿到 OC App 的 OIDC discovery，否则直接退出（compose 的依赖顺序与此相反，见交接清单 K3） |
| D10 | Linux 服务器 Docker Compose 部署冻结（继续可用、不再扩展），仅随 D4 移除 kanboard | 用户已同意「先冻结」 |
| D11 | 首次体验：去掉 create/join 选择题，默认本机中心；「连接已有 OC」移入次级入口 | 卡点 #3 |

## 4. 阶段与任务

### P1 原生运行时核心（A1–A3）
- [x] `deployment/native/`：布局、端口、密钥生成、服务定义、supervisor（启动顺序、健康检查、
      崩溃退避重启、优雅停止、单实例锁、日志落盘、状态文件）、CLI（`init/run/start/stop/status/doctor`，JSON 输出）
- [x] OC App 内置 Web 托管（`oc_app/hosts/service/web.py`），由 `OC_WEB_ROOT` 启用
- [x] Omnigent / Prefect 的 SQLite 与原生环境变量组装
- [x] 本机集成冒烟：4 进程拉起并全部健康（Linux）

### P2 Kanboard 替换（A5）
- [x] `oc_app/modules/work/adapters/objectdb_store.py` 实现 `WorkStore`
- [x] Object DB 迁移 `work.tasks.v1`（追加到注册表末尾）
- [x] `services.py` / `automation/runtime.py` 经 `work_store()` 选择（原生默认 Object DB）
- [x] 一次性迁移工具 `python -m oc_app.modules.work.migrate_kanboard`
- [ ] ~~compose 移除 kanboard~~ → 改为显式 `OC_WORK_STORE=kanboard`，服务器侧退役转交（K6）
- [x] 单元测试（契约与 Kanboard 适配器行为一致）

### P3 安装包运行时构建（A4）
- [x] `deployment/native/build_bundle.py`：内置 CPython、两个环境（哈希锁定依赖）、产品源码、
      Web 产物、Workbench 产物 → `frontend/client/host/build/runtime`
- [x] 锁文件 `deployment/native/requirements-core.lock`、`requirements-omnigent.lock`
- [x] Electron `runtime.cjs` 指向内置 Python 运行 facade（替代 PyInstaller 冻结）

### P4 桌面 facade 原生化
- [x] `desktop/runtime.py` 本机 `create/start/stop/status/doctor/owner` 改走 `deployment.native`
- [x] 移除本机中心路径上的 Docker、WSL、release 下载依赖
- [x] Owner 首次认领：Account CLI 由 `docker exec` 改为原生进程调用
- [x] App 退出、重启时 supervisor 生命周期（后台常驻 / 随 App 停止）

### P5 生命周期（A6）
- [x] 备份：SQLite 在线备份（OC、Omnigent、Prefect）+ 内容目录 + 配置 → 单个归档
- [x] 恢复：停止 → 校验 → 替换 → 启动
- [x] 卸载：移除运行时状态，业务数据需显式确认才删除
- [x] doctor：端口、磁盘、目录权限、进程健康

### P6 首次体验（B1–B4）
- [x] 连接页去掉选择题：首次打开直接「正在准备你的 OC」→ 登录
- [x] Agent 接入向导（Claude Code / Codex / 其他 Agent：HTTP MCP + OAuth）
- [x] 实时显示「已连接」（轮询 `/v1/account/hands`，K7）
- [x] 错误信息改为用户语言，提供「重试 / 导出诊断」

### P7 文档与交接
- [x] 更新设计文档、README、部署文档
- [x] 交接清单 `docs/briefs/local-native-runtime-handoff.md`

## 5. 进度记录

| 日期 | 提交 | 内容 |
|---|---|---|
| 2026-11-09 | `6fb10189` | 原生运行时核心、内置 edge、ObjectDB WorkStore、跨平台实例/配对状态 |
| 2026-11-09 | — | 备份/恢复/卸载与离线测试 |
| 2026-11-09 | — | 安装包运行时构建器与依赖锁 |
| 2026-11-09 | `5c95c658` | 桌面 facade 与 Electron 宿主改用内置运行时 |
| 2026-11-09 | `9e93e78d` | CI 工作流 |
| 2026-11-09 | `37b5e491` | 一键首次体验与 Agent 接入向导 |

验证结果与剩余工作见[交接清单](local-native-runtime-handoff.md)。

## 6. 第二阶段：两种部署形态统一（2026-11-09）

产品负责人确认的终态（[终态设计](oc-commercial-end-state-design.md)，ADR 0150）取代了本文 §3 中的两条决策：

- **D4 作废**：Kanboard 不再以任何形式保留，适配器、迁移工具和依赖全部删除（没有带真实数据的旧实例）。
- **D10 作废**：服务器不再使用 Docker Compose，而是安装同一个运行时；整条容器发布链删除。

| 内容 | 状态 |
|---|---|
| 私有云形态：公网 IP 或自有域名、内置 Caddy 入口、所有签发地址跟随公网地址、登录限速 | 已实现 |
| 服务器命令：systemd、服务用户、安装、地址切换、更新与回滚、卸载 | 已实现（模拟系统调用测试） |
| 签名运行时发布、发布主机接收端、`install.sh`、更新器 | 已实现 |
| 删除容器发布链；Kanboard 从产品、运维栈、架构模型、Agent 指令中移除 | 已完成 |
| 官网、官方 Home 安装选项、CI、发布脚本 | 已改，未在真实环境运行 |
| 文档：部署总览、官方发布指南、手册、设计页、ADR 0150 | 已完成 |

验证结果与剩余工作见[交接清单](local-native-runtime-handoff.md)。

## 7. 第三阶段：收尾（2026-11-09）

第二阶段交付时留下的三处缺口已补上：

| 内容 | 状态 |
|---|---|
| 系统 E2E 框架去掉 Kanboard：种子任务写入 OC 的 Work 数据集，测试读 OC 自己的 `/v1/work`，自动任务准入信号来自只读监视 Work 数据集 | 已完成；整套 E2E 的实际运行留给测试机 |
| 访问地址设置页：`/v1/system/address` 读取与修改、supervisor 在同一进程内换地址重启、Workspace 面板 | 已完成；真实进程集成测试通过，真实证书与浏览器测试留给测试机 |
| 前端编译与测试：Workspace、桌面客户端、Electron 宿主、Web、官网、官方身份服务 | 类型检查、lint、单元测试、生产构建全部在开发机实际运行并通过；浏览器与 Electron 层面的测试留给测试机 |

结果与剩余工作见[交接清单](local-native-runtime-handoff.md) 的 V14–V16、T7、T13、T14。
