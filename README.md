# One Creator

One Creator 把人的项目管理与多机器 Agent 执行连接起来，同时让每种状态只由一个系统负责。

当前产品里程碑是 [v3.0.0](docs/releases/v3.0.0.md)：OC 已经与日常使用的 Agent 完成真实端到端
接入，并通过首轮 OC 功能实用测试。后续版本进入持续使用、反馈和打磨阶段。

## 产品定位与长期方向

OC 是跨 Agent 的共享工作大脑，而不是另一个 Agent Runtime 或聊天软件。OC 负责项目、目标、团队、
任务、文档、权限、审批、交付物和可审计的工作事实；外部 Agent 负责理解用户、日常沟通、长期记忆、
主动工作、调度、Connector、事件响应和云电脑。用户可以像插拔配件一样连接 Agent，而不把供应商、
协议或 Session 变成新的产品心智。

用户日常与 Muse、Grok Bot 等常驻 Agent 对话；常驻 Agent 通过现有 OC MCP 读取和更新权威业务对象，
也可以要求 OC 把专业工作委托给 Claude Code、Codex 等 Code Agent。OC Web 和移动端是查看事实、
管理工作、审阅成果、处理审批与异常的控制室。当前「消息」与「聊天」仍作为兼容界面保留；当外部
常驻 Agent 完成真实接入和持续使用验证后，聊天将退出核心导航，消息将收敛为审批、阻塞、失败和
重要变更组成的“待处理”工作面。

### 三条独立平面

```text
常驻 Agent ── OC MCP ────────→ OC 业务能力与工作事实
Team 中的 Agent ── agentgateway ──→ Team Tools
OC ── Omnigent ──────────────→ Claude Code / Codex / 其他 Code Agent
```

- **OC MCP** 已经是常驻 Agent 操作 OC 的统一业务合同，不为每个供应商复制项目、任务和文档接口。
- **agentgateway** 是 Team Tool 的统一入口，负责工具路由、鉴权、安全和可观测性；它不与常驻 Agent
  Connector 合并，也不被其替代。
- **Omnigent** 继续负责 OC 可直接控制的 Code Agent Host、Harness 和 Session，不负责运行 Muse、
  Grok Bot 等供应商托管的个人常驻 Agent。
- **能力发现** 依据安装 Manifest、运行时 identity/capabilities、health/readiness 和授权状态生成能力
  快照；不能实时验证的供应商能力只标为声明，不伪装成可用。

Hermes 是独立部署的外部常驻 Agent mock，继续承担日常对话、定时工作、信息、笔记和 Team 协作，
不是“仅测试、等待下线”的临时服务。它以五个普通身份经公开 OC MCP 办事，不是 OC 产品内置助理，
也不进入产品镜像、installer 或 Marketplace，不提供隐藏选装入口。Muse/Grok Bot 将来可以替换或与之
并存；分离不等待这些供应商接入，不删除现有 Home、Session、任务或日程。

**Hermes 专用源码和资产统一位于 [hermes/](hermes/README.md)**：原生运行、独立构建、客户端、私有 UI、
迁移工具和兼容归档都由该目录拥有。产品不导入该目录；Hermes 运行也不导入 OC 私有模块，双方只通过
公开 MCP 交互。源码迁移不下线 mock，也不迁移用户的实际 Home。产品通用边界测试和历史设计仍留原处。
阶段一部署分离提交为 `1722e214`；阶段二源码布局与验证见
[源码隔离说明](hermes/SOURCE-ISOLATION.md)。离线证据不等于部署或生产验收。部署 owner 的精确操作、验收与回滚见
[Hermes 独立 mock 部署手册](docs/runbooks/hermes-mock-deployment.md)；旧方向研究仅作
[历史背景](docs/research/resident-agent-first-product-direction-2026-10-27.md)。

## 当前模型

```text
Project
  └─ Kanboard Task / DAG       工作内容、依赖、状态、完成权威
       └─ Prefect flow run     调度、重试、超时、暂停与恢复
            └─ Omnigent Session
                               Agent、Host、Harness、现场与模型用量
```

OC App 不再维护 WorkItem、WorkPlan、Execution 或自研 Runner。它只负责：

- Project、身份、权限、Goal、Team、Memory 等 OC 业务能力；
- Project 与 Kanboard board 的作用域约束；
- Task ↔ Prefect attempt ↔ Omnigent Session 的引用关联；
- Cockpit 和 Agent 所需的薄 API / MCP 能力。

## 目录

| 目录 | 职责 |
| --- | --- |
| `oc_app/` | OC 业务模块、HTTP/MCP 适配器和 Object DB 引用关系 |
| `automation/` | Prefect Task 自动化 flow 与生产组合 |
| `hands/` | Omnigent Provider、Host/Harness/Session 清单和 Task-Session 关联 |
| `cockpit/` | Panel BFF 与 Web 界面；Project 内展示 Task 看板和 DAG |
| `hermes/` | 独立日常常驻 Agent mock 的运行、原生状态桥与部署入口；不拥有 OC 业务状态 |
| `distribution/` | Claude Code、Codex 等通用客户端 managed-unit 分发；不装配独立 Hermes mock |
| `storage/` | OC 自有数据的路径、介质、备份与恢复边界 |
| `ops/` | Compose、环境声明、部署和观察工具 |
| `substrate/` | Machine、推理路由和工具访问底座 |
| `docs/` | 当前设计、ADR、runbook 和历史材料 |

## 自动任务

Kanboard Task 选择 `execution.mode=automatic` 和 `lane_ref`。Project Automation Policy 决定 Project
是否进入中心 dispatcher；Automation Lane 固定 registered Omnigent Agent 与逻辑 placement selector。
部署配置再把 selector 解析为 Omnigent Host 与绝对 workspace，这些机器路径不会写回 Kanboard。

```bash
export OC_AUTOMATION_PLACEMENTS_JSON='{"beijing":{"provider_host_ref":"<host-id>","workspace":"/workspace"}}'
docker compose --profile work-v1 up -d oc-kanboard oc-prefect oc-work-automation
```

服务启动后在 Cockpit「运行中心」创建并 probe Lane，确认 Agent/Host ready 后启用 Lane 和对应 Project
Policy。Resident worker 只读持久化 Policy，不读取环境变量 Project allow-list。

完成判定以 Omnigent 为准：Session 回到 `idle` 且已有模型用量，才把 Task 移到 `done`；`failed` 会阻塞 Task，elicitation 会暂停 Prefect 等待人工处理。OC 不复制 transcript 或 Session 生命周期。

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

Cockpit 与其他模块各自还有就近的 build/selftest。生产发布前应同时跑离线门禁和 Kanboard → Prefect → Omnigent 的真实模型回归。

## 设计入口

- [Hermes 独立 mock：部署、迁移、验收与回滚](docs/runbooks/hermes-mock-deployment.md)
- [系统拓扑](docs/design/00-system/topology.md)
- [工作模块](docs/design/20-modules/work.md)
- [数据权威](docs/design/60-data/authorities.md)
- [Omnigent 运行权威 runbook](docs/runbooks/omnigent-runtime-authority.md)
