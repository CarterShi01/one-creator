# One Creator

One Creator 把人的项目管理与多机器 Agent 执行连接起来，同时让每种状态只由一个系统负责。

当前产品里程碑是 [v3.0.0](docs/releases/v3.0.0.md)：OC 已经与日常使用的 Agent 完成真实端到端
接入，并通过首轮 OC 功能实用测试。后续版本进入持续使用、反馈和打磨阶段。

## 产品定位与长期方向

OC 是跨人、跨 Agent、跨机器的业务事实与外环控制大脑，不是另一个 Agent Runtime、模型网关或
MCP 托管平台。它拥有 Project、Work、Expert Team、Message、身份权限、Agent desired/observed state、
自动化策略、运行回执与审计；Agent 拥有模型、内环推理、原生 Session、Workspace、MCP、Connector
及其凭据。OC 维护状态和推进确定性 loop，但不替 Agent 执行工具或持有供应商私有状态。

外部 Agent 通过公开 OC MCP/HTTP 主动读取工作、领取 lease、报告进度和提交结果。OC Web 与移动端
是查看事实、控制自动化、处理审批/阻塞/失败和审阅交付物的控制室。Agent 可以建立由自身发起的
long-poll/SSE/WebSocket 通道接收 desired state；连接发起方和工具凭据仍归 Agent。

### 极简产品边界

```text
Human ── Cockpit ───────────────→ OC 业务事实 / 治理 / 自动化外环
Agent ── OC MCP/HTTP ───────────→ claim / heartbeat / observation / result
Agent ── 自有模型、MCP、Connector ─→ 实际执行与工具证据
```

- **OC MCP/HTTP** 是任意 Agent 操作 OC 的统一业务合同，不为供应商复制 Project、Work、Team 接口。
- **Agent control** 只保存注册、能力快照、desired/observed state、lease、command/ack 与回执；未 ack
  的停止请求必须显示 requested/stale，不能伪装成已经强杀进程。
- **Team Tool** 在 OC 中只保存用途、条件、证据与安全指引；实际 MCP endpoint、credential 和 Session
  由各 Agent 自己管理。
- **能力可用性** 来自显式注册、heartbeat 和有期限的 observation；无法实时验证的能力只标为声明。

## 当前模型

```text
Project
  └─ Work Task / DAG           工作内容、依赖、状态、完成权威（OC Object DB）
       └─ Work lease           哪个 Agent 正在做、进度、期限、提问与提交证据
```

OC 不启动、不托管任何 Agent，也不运行自动化。Agent 经 MCP 的 `work/claim` 自己领取 Task，
在租约期内汇报进度、向人提问，最后带证据提交。OC App 只负责：

- Project、身份、权限、Goal、Team、Memory 等 OC 业务能力；
- Project Task、生命周期与依赖 DAG（OC Work）；
- Task 的工作租约、等待中工作的提醒，以及 Agent 自己的自动化记录（只记录，不触发）；
- Cockpit 和 Agent 所需的薄 API / MCP 能力：面向人的唯一 HTTP API 是 OC App `/v1`（浏览器 `oc_session` cookie 或客户端设备凭证），没有独立的 BFF。

## 安装与部署

同一个 OC 只有两种装法，装的是同一个运行时，数据可以互相迁移（[部署总览](deployment/README.md)，ADR 0150）：

- **本地**：下载桌面应用，双击安装，点「开始使用」。只有这台电脑上的应用和 Agent 能访问。
- **私有云**：在自己的 Linux 服务器上运行 `curl -fsSL https://oc.enjoyapier.cloud/install.sh | sudo bash`。
  自动获得 HTTPS，访问地址可以直接用服务器的公网 IP，也可以换成自己的域名。

两种都不需要 Docker、数据库或证书配置。官方只负责账户、会员和安装包更新，不保存也不经手用户数据。

## 目录

| 目录 | 职责 |
| --- | --- |
| `oc_app/` | OC 业务模块、HTTP/MCP 适配器和 Object DB 引用关系 |
| `hands/` | Agent 种类目录与接入分档（`hands/adapters`），不含任何运行时 |
| `frontend/` | 网页版、客户端界面与共享 Workspace 内核（数据只来自 OC App `/v1`） |
| `desktop/` | OC Windows/macOS 客户端的 Electron 主进程与本机服务端管理门面；界面来自 `frontend/client` 并打进安装包，当前为开发预览 |
| `official/` | 团队运营的官方后台：`official/identity` 官方身份服务（WorkOS 登录、账户、认领激活、身份交接签发） |
| `official/site/` | 官网静态页与官网账户区（`/account`），及官方主机 Nginx 片段（`official/site/operations/`） |
| `deployment/` | 唯一的交付物：原生运行时（`deployment/native`），两种部署形态（本地 / 私有云），以及签名发布与官方 release host |
| `distribution/` | Claude Code、Codex 等通用客户端 managed-unit 分发 |
| `storage/` | OC 自有数据的路径、介质、备份与恢复边界 |
| `ops/` | Compose、环境声明、部署和观察工具 |
| `substrate/` | Machine、推理路由和工具访问底座 |
| `docs/` | 当前设计、ADR、runbook 和历史材料 |

仓库中的外部 Agent mock、供应商兼容包和迁移档案不属于上述 Core；它们拥有独立构建、配置、状态、
发布与回滚入口，Core 构建和部署不会发现、装配或管理它们。

## 自动任务

Agent 种类为自动的 Task 由 Agent 自己领取：`register-agent` 声明它服务的 Project 和唤醒方式，
`next-task` 取下一件可做的事，`claim-task` 拿到租约，`report-progress` 续约，`submit-task` 带
`findings.md` 与 `acceptance.md` 证据完成。租约过期会重新开放，多次过期则阻塞并提醒人。
人可以在 Cockpit 暂停派发、停止或改派某个租约。Agent 自己的定时任务属于 Agent，OC 只记录。

## 验证

```bash
.venv/bin/python ops/source_manager.py prepare --id contexture
CONTEXTURE_SRC="$(.venv/bin/python ops/source_manager.py path --id contexture)"
export PYTHONPATH="$CONTEXTURE_SRC:."
.venv/bin/python tools/verification/check_domain_layout.py
.venv/bin/python tools/verification/check_oc_app_module_contracts.py
.venv/bin/python tools/verification/check_repository_hygiene.py
bash storage/storage-ops/run-selftests.sh
```

`CONTEXTURE_SRC` 必须指向经过仓库补丁物化的 content-addressed 构建源；直接使用
`vendor/contexture` 或 `.venv` 中未打补丁的基础包会缺少 OC 使用的扩展合同。

Cockpit 与其他模块各自还有就近的 build/selftest。生产发布前应同时跑离线门禁和一次真实 Agent 经 MCP 领取并提交 Task 的回归。

## 设计入口

- [系统拓扑](docs/design/00-system/topology.md)
- [工作模块](docs/design/20-modules/work.md)
- [数据权威](docs/design/60-data/authorities.md)
