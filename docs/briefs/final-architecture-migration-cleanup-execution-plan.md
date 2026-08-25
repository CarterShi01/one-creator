# One Creator 最终架构迁移与清理执行计划

> **已被替代：**新的分层目标和执行顺序以
> [`oc-app-target-architecture-execution-plan.md`](oc-app-target-architecture-execution-plan.md) 为准。
> 本文保留为旧迁移盘点材料，冲突内容不再具有规范性。

> **状态：最终设计已完成 Review；本文是后续实施与验收的主计划。**
>
> 当前代码基线：2026-08-22 `one-creator@120699b15765adbdc1fe5e6c45751a2eadfe35e7`。
> 真正实施时必须重新记录 SHA、工作区状态、Contexture SHA、部署版本和运行态清单，不得把本行
> 当成未来事实。
>
> 本文覆盖以下旧文档中与最终 Review 冲突的结论：
> [`contexture-oc-app-target-architecture.md`](contexture-oc-app-target-architecture.md)、
> [`contexture-oc-app-migration-program.md`](contexture-oc-app-migration-program.md)、
> [`../work/wi_contexture-oc-app-migration/terminal-retirement-inventory.yaml`](../work/wi_contexture-oc-app-migration/terminal-retirement-inventory.yaml)。
> 未冲突的事实盘点、测试基线和能力证据继续有效。

---

## 0. 最终目标

本轮迁移不是继续收缩 `brain-mcp`，而是完成以下终态：

1. `oc_app` 成为唯一业务 Application，业务能力通过 Contexture Role、Skill、Tool、Resource 和 Use Case
   表达。
2. `brain-mcp` 的业务能力、跨域流程、HTTP 路由、身份/审计装配和消费者全部迁出；两个 Brain 服务下线，
   `brain-mcp/` 整体删除。
3. 旧 `domain/` 的 Citizen、Manager、Field、reflector、surface compiler 全部退役，不在 `oc_app` 中复制
   第二套领域元框架。
4. `agent-profile/` 整体拆解：业务 Role/Skill 归 `oc_app`，团队资源归 Team，面向具体 Agent Provider 的
   物化与发布归 Distribution/Provider Adapter；原目录删除。
5. `runner/` 保持独立自动化 Agent 框架，只负责无人值守执行、工作区、Driver、Runner attempt、恢复和
   Supervisor；不吞并共享 Work Execution 业务状态。
6. 旧执行流程及其业务语义保持不变：

   ```text
   WorkItem
      → RuntimeBinding(board/root Card)
      → Card/DAG
      → work_next
      → Human Hand 或 Runner
      → work_signal / mailbox / HITL
      → Card/DAG 收敛
      → WorkItem accept/cancel/harvest
   ```

7. 当前已经进入 `oc_app` 的实现不是不可修改的遗产。若实现已符合最终边界，直接复用；若存在更好的
   聚合、模型、事务或 Contexture 表达，可以在同一能力切片内重构或替换。判断标准是终态质量和行为证据，
   不是“是否已经迁过一次”。
8. 迁移过程中每项事实只有一个权威写者；允许冻结副本上的差分测试和线上 shadow read，不允许生产双写。

## 1. 完成定义

只有同时满足以下条件，计划才可标记完成：

- `oc_app` 内所有保留业务能力都有清楚的 Controller、Use Case、Model、Repository/Adapter 与 Policy 归属；
- WorkItem 与 WorkExecution 边界清楚，旧 Card 级执行机制和状态迁移没有被改写；
- Runner、Cockpit、Hermes、Cron、Distribution、CLI、生命周期脚本和已安装 Hand 均已切换到新入口；
- Contexture 原生 MCP 服务直接承载 `oc_app`，不存在 Brain 兼容 MCP、手写业务 Gateway 或另一套 surface
  registry；
- Cockpit、Distribution、Provider 的非 MCP 能力由各自组件拥有，不再借 Brain 进程统一挂载；
- `domain/`、`agent-profile/`、`brain-mcp/` 均已删除；
- Compose 中不存在 `brain-mcp-orchestrator`、`brain-mcp-cockpit-bot`、8933 Bot 面及其依赖/mount；
- 生产代码和部署配置中以下审计归零：

  ```bash
  rg -n "brain-mcp|brain_mcp|OC_BRAIN|oc_app_bridge|WIRING\.wire|citizen_reflect" \
    --glob '!docs/adr/archive/**' --glob '!docs/handoff/**'
  ```

- 旧术语若因历史 ADR/归档必须保留，必须明确标注为 historical，不得出现在现行运行手册、安装包、服务名、
  环境变量和测试入口中；
- 完成真实部署验证并度过观察窗，期间无语义回退、无未知消费者、无旧 writer 回流。

## 2. 不可违反的实施纪律

### 2.1 以能力为单位，不以目录为单位

每个迁移切片必须完整覆盖：

```text
旧入口/消费者
  → 当前实现评估
  → 目标 owner
  → Model / Use Case / Repository / Policy
  → Contexture 或组件接口
  → 数据权威与事务语义
  → 测试与生产切换
  → 旧代码删除
```

单纯移动文件、改 import、把旧 Manager 包进 Tool，均不算迁移完成。

### 2.2 允许改进已迁实现

对每项已进入 `oc_app` 的能力，实施者必须作一次目标架构评估：

- **保留**：模型、Use Case、Repository 和 Contexture Controller 已经职责清楚；
- **收敛**：存在重复 Adapter、重复 DTO、重复策略或桥接层，合并到唯一实现；
- **重构**：功能正确但边界不佳，在行为基线保护下调整；
- **替换**：现有实现无法满足事务、安全或 Contexture 模型，使用更好实现替代。

“已迁移”不自动等于“不可改”；“更好”也不能仅凭代码形状判断，必须给出行为、依赖方向、数据权威和
运维复杂度证据。

### 2.3 单一权威与单写

- 写切换前，旧路径仍是唯一 writer；
- 新实现先在隔离数据库、临时目录或 Provider sandbox 上验证；
- 切换时，全部真实消费者共同转向新 writer；
- 切换后旧入口停止接收该能力的写请求；
- 禁止用 dual-write 掩盖切换不完整；
- 数据 schema 迁移必须与代码架构迁移分开提交、分开回滚。

### 2.4 旧执行流程是行为约束

不得借目录迁移改变以下事实：

- WorkItem 是业务工作的声明与生命周期权威；
- WorkItem 通过稳定 RuntimeBinding 指向 board/root Card；
- Card/DAG、Backlog、lease、run-id、mailbox、HITL 和执行事件属于共享 WorkExecution；
- Human Hand 与 Runner 消费同一套可执行事实和竞争/租约规则；
- Runner 不是第二套队列，也不复制 Card/DAG；
- WorkItem 只在执行图满足既有条件后 accept；
- 同卡单租约、幂等 signal、stale revision、恢复优先级与 exact-board 行为必须保持。

### 2.5 Contexture 是唯一 Agent 业务入口框架

- 业务 Tool 不再扁平注册进自制 FastMCP surface；
- Agent 通过 Contexture 固定 gateway 使用稳定 capability ref；
- Runner 等程序消费者可以直接 invoke 已知 ref，不要求每次 discover；
- Contexture 负责协议、图、披露和请求 Principal 传递；
- 业务授权、scope、approval、audit、CAS 和幂等仍由 Application/Domain 负责；
- 不再保留 `brain-mcp` 风格的 persona、surface registry、manifest compiler 或 protocol facade。

## 3. 目标组件与依赖关系

```text
Agent Host / Hand ───────────────┐
Runner ──────────────────────────┼── Contexture MCP ── oc_app
Cockpit Backend（服务身份）──────┘                         │
                                                         ├─ domains/*
                                                         ├─ use_cases/*
                                                         ├─ policies/*
                                                         └─ repository/provider ports

Cockpit Web/Gateway ── Cockpit Backend ── oc_app / Runner projections
Distribution CLI ───── Distribution bundle service
Schedule ───────────── Provider adapter ── Work lifecycle producer
Runner ─────────────── Provider drivers + WorkExecution consumer
Storage ────────────── physical custody / backup / recovery
External ───────────── independently deployed providers, gateways, connectors
```

依赖方向：

- `oc_app` 不 import `brain-mcp`、`domain` 或 `agent-profile`；
- Domain Model 不 import Contexture、MCP SDK、Cockpit、Runner 或具体 Provider；
- Runner 可以调用 WorkExecution 接口，但 WorkExecution 不依赖 Runner 调度循环；
- Cockpit 读取投影、发起 Use Case，不拥有 WorkItem、Card、Account、Schedule 等事实；
- Distribution 物化 Role/Skill/Provider 配置，但不拥有 Team Role 的业务声明；
- `external/` 只收独立部署或明确第三方生命周期的东西，不成为通用杂物目录。

## 4. 最终目录布局

```text
one-creator/
├── oc_app/
│   ├── app.py                       # 唯一 Contexture Application
│   ├── channels.py                  # 进程级依赖生命周期，不绑定固定请求身份
│   ├── runtime.py                   # 可选的极薄 Contexture serve/Auth 配置入口
│   ├── policies/
│   │   ├── authorization.py
│   │   ├── approval.py
│   │   ├── audit.py
│   │   ├── scope.py
│   │   └── visibility.py
│   ├── domains/
│   │   ├── activity/
│   │   ├── architecture/
│   │   ├── desk/
│   │   ├── goal/
│   │   ├── infra/
│   │   ├── memory/
│   │   ├── notebook/
│   │   ├── project/
│   │   ├── project_intent/
│   │   ├── team/
│   │   ├── workitem/
│   │   ├── work_execution/          # 非一级公民；共享执行事实与协议
│   │   ├── schedule/                # OC 所拥有的计划与调度语义（已建立 Hermes Provider port）
│   │   └── account/                 # Account、邀请、激活、状态、会话/准入事实
│   └── use_cases/
│       ├── work_lifecycle/           # WorkItem ↔ WorkExecution 跨域生命周期
│       ├── project_capabilities/     # Project + Team + Distribution 协调
│       ├── learning_lifecycle/       # Memory/Notebook/Team draft 学习沉淀
│       └── recall/                   # 必要时的跨域只读组合，不建 Recall Domain
│
├── runner/                           # 自动化 Agent 框架
├── cockpit/                          # 人机 View、私有 Backend、Session 与读模型
├── distribution/                     # bundle/manifest/render/apply
├── external/                         # 独立 Provider/Gateway/Connector 部署
├── storage/                          # 物理托管、备份、恢复
├── infra/                            # build/deploy/compose/doctor
├── docs/
└── e2e/
```

终态不存在：

```text
brain-mcp/
domain/
agent-profile/
oc_app/compat/legacy_brain.py
独立 brain Host/Gateway
```

`oc_app/runtime.py` 若确需存在，只允许做 Contexture `ContextureOptions`、`Auth/TokenVerifier` 和启动参数装配；
它不得注册业务 Tool、挂 Cockpit/Distribution 路由、决定领域授权或演化成新的万能 Host。若 Contexture CLI
已能表达全部部署参数，则不创建该文件，直接使用框架入口。

## 5. 能力归属总表

### 5.1 已有业务领域

| 能力 | 目标 owner | 实施要求 |
|---|---|---|
| Goal/Area/Focus | `oc_app/domains/goal` | 评估现有实现；清除 Brain facade 与旧 Manager 依赖 |
| Project | `oc_app/domains/project` | 保留声明、成员和生命周期权威；补齐隐藏 writer 的迁移 |
| Project Intent | `oc_app/domains/project_intent` | 保留独立聚合，不退回 Project 子对象 |
| WorkItem | `oc_app/domains/workitem` | 只拥有业务声明、策略、RuntimeBinding 和业务终态 |
| Team | `oc_app/domains/team` | Role/Skill/资源声明唯一权威；吸收适合的 Team draft/profile 语义 |
| Activity | `oc_app/domains/activity` | 观测事实与 query；Panorama 使用显式事实端口 |
| Architecture | `oc_app/domains/architecture` | 系统模型与查询；不保留 Brain self-index 副本 |
| Infra | `oc_app/domains/infra` | Infra 业务模型/查询；build/deploy 仍留顶层 `infra` |
| Memory | `oc_app/domains/memory` | 项目/全局记忆语义及 Repository；Storage 继续托管内容 |
| Notebook | `oc_app/domains/notebook` | 笔记协议和用例；Vault 仍是外部内容权威 |
| Desk | `oc_app/domains/desk` | principal-scoped 业务接口；必须改为逐请求 Principal 绑定 |

这些现有实现逐项选择保留、收敛、重构或替换，不做一刀切保护，也不因已有 bridge 测试就保留 bridge。

### 5.2 WorkItem、WorkExecution 与 Runner

| 事实/行为 | 目标 owner |
|---|---|
| WorkItem 标题、目标、owner、autonomy、execution policy、状态 | WorkItem |
| RuntimeBinding 的 board/root Card ref | WorkItem |
| Card/DAG、Backlog、graph mutation | WorkExecution |
| lease、holder、renew、run-id、single-run 竞争 | WorkExecution |
| Card mailbox、pending request、HITL response | WorkExecution |
| shared execution event/outbox/change cursor | WorkExecution |
| `work_next/context/signal/pending/respond/alive/renew/changes/report` | WorkExecution Controller/Use Case |
| open/bind/accept/cancel/harvest 跨域 saga | `oc_app/use_cases/work_lifecycle` |
| Supervisor、poll loop、workspace、driver、进程控制 | Runner |
| Runner node heartbeat、容量、attempt checkpoint、crash recovery | Runner |
| `work_execution_checkpoint/get/executions` | Runner 的 attempt/recovery API，不进入 WorkExecution truth |
| `work_runner_heartbeat/nodes/kick` | Runner control API；Cockpit 只读取其投影 |
| Cockpit board/run/history 展示 | Cockpit read model，读取上述权威 |

`work_workflow_start` 是 Work lifecycle producer，不属于 Card primitive；`work_reflux_start` 属于 Learning
lifecycle producer。两者最终都通过正式 Use Case 创建/绑定 WorkItem，不在 WorkExecution 中堆特殊入口。

### 5.3 Schedule、Provider、Gateway

| 能力 | 目标 owner |
|---|---|
| OC 拥有的 schedule 定义、ownership、启停语义、运行历史引用 | `oc_app/domains/schedule`；默认以 Provider job store 为物理 truth，不另建重复 schedule store |
| 调用 Hermes cron 的 client、DTO 转换、错误映射 | `schedule/infrastructure/providers/hermes.py` |
| Cron 到 WorkItem 的 producer | `oc_app/use_cases/work_lifecycle` 的调度入口 |
| Hermes Agent runtime/config | 独立 Provider 运行资产，源码配置归 `external/providers/hermes`，部署归 `infra` |
| Hermes mutable home/job/session state | Storage 的 Provider custody，不迁进源码目录或 Runner |
| AgentGateway 独立进程、路由配置 | `external/gateway/agentgateway` |
| Runner 调用某 Provider 的执行 Driver | `runner/drivers/<provider>` |
| 通用 Provider SDK/HTTP 机械客户端 | 最靠近消费者的 infrastructure adapter；只有真正复用时才抽公共包 |

Cron 不进入 Runner：Cron 产生工作，Runner 消费已产生的可执行工作。Provider runtime 也不进入 Runner；
Runner 只拥有如何驱动它执行一次 attempt。

### 5.4 Identity、Account、Admission、Session

| 事实/行为 | 目标 owner |
|---|---|
| 请求是谁、token 验证、`Principal` 传递 | Contexture Auth 边界 |
| Account、邀请、激活、密码、状态、session revocation | `oc_app/domains/account` |
| Hand admission credential 的签发、撤销、ownership | Account/Admission Use Case |
| Team Role 身份与能力声明 | Team |
| Cockpit UI 会话、thread、交互状态 | Cockpit Session |
| Provider 原生 conversation/run/session id | 对应 Provider adapter |

不新建泛化 `identity/records/conversation` 大域。只有未来出现“跨端共享、独立生命周期、稳定 ID、多个真实
消费者”的 Conversation 业务事实时，才通过单独 ADR 建域；当前 conversation 只是 Cockpit 或 Provider
运行上下文。

### 5.5 Records、History、Approval、Audit

`records` 不再作为独立业务权威：

| 记录种类 | 权威 owner |
|---|---|
| WorkItem status/history | WorkItem |
| Card、lease、mailbox、run event history | WorkExecution |
| Runner attempt/checkpoint/recovery history | Runner |
| 业务 mutation audit receipt | Audit Policy/Sink |
| human approval receipt | Approval Policy/Repository |
| Cockpit “Records” 页面 | 聚合上述引用的只读投影 |

现有 metadata-only Records 可作为迁移数据源和投影输入，但不得继续演化为第二份 WorkItem/Card/Run truth。
迁移后应把 `record_append` 的每类 receipt 路由到真正 owner，无法诚实归属的历史回执仅归档读取。

### 5.6 Team、Squad、Profile、学习与 Recall

| 旧能力 | 目标 |
|---|---|
| `squad_get/set` | Project runtime capability selection；由 `project_capabilities` 协调 Team refs 与 Distribution materialization |
| Team roster/resource declaration | Team Domain |
| Team draft | Team Domain 的 draft/review 用例 |
| `profile_ask`、`team_discuss` | Team consultation/deliberation Use Case + Provider adapter |
| `team_commit` | Work lifecycle：把已确认计划落为 WorkItem/Card graph |
| `learn_deposit`、reflux | Learning lifecycle，协调 Memory/Notebook/Team draft |
| `recall_memory/notebook/board` | 各 owner 的 Resource/Query；仅必要聚合进入跨域 read use case |
| `system://index` | Contexture discover/open/index，不迁移 Brain self-index |

### 5.7 Agent Profile

| 当前内容 | 目标 |
|---|---|
| 系统 Role policy/instructions | 对应 `oc_app` Role/Skill |
| 业务 Team profile | Team 声明及其资源 |
| Provider 所需 profile 文件形状 | Distribution compiler/Provider materializer |
| catalog/manifest/release | Contexture graph + Distribution release manifest |
| `profile_model/catalog/content_store/refs` | 逐项并入 Team/Distribution 或删除 |
| `profile_ask` 的运行选择 | Team consultation Use Case + Provider adapter |

不再把“业务角色”“Agent Provider 配置”“发布包”混成 AgentProfile 业务模型。

### 5.8 Brain 非 MCP HTTP 路由

| 当前路由 | 终态 |
|---|---|
| `/mcp` | Contexture 原生 Streamable HTTP MCP |
| `/cockpit/snapshot`、`/cockpit/health` | Cockpit 私有 Backend |
| `/oc`、`/bundle/<hand>`、bundle manifest | Distribution bundle service |
| `/admission` | Account/Admission 查询；Cockpit Gateway 调正式接口，不再挂 Brain route |
| `/mcp-client-manifest`、surface manifest | Contexture launch config + Distribution manifest |

Cockpit 公网页面不得直接连接一台“裁剪版万能 MCP”。原 8933 Bot 服务删除；Cockpit Backend 使用自己的
服务身份调用明确 Use Case，并用自身 action allowlist 控制对外能力。

## 6. 迁移账本

继续使用并修正现有目录：

```text
docs/work/wi_contexture-oc-app-migration/
├── capabilities.yaml
├── all-application.yaml
├── terminal-retirement-inventory.yaml
├── consumers.yaml                 # 新增：调用点、部署和升级状态
├── persistence.yaml               # 新增：truth、schema、writer、备份/回滚
└── baselines/
```

### 6.1 每项 capability 必填字段

```yaml
legacy_id:
legacy_entrypoints: []
legacy_consumers: []
current_oc_app_implementation:
current_assessment: keep | converge | refactor | replace | missing
target_owner:
target_controller_or_component_api:
target_use_case:
target_model:
target_repository_or_provider:
truth:
read_or_write:
principal_scope_visibility:
approval_audit:
transaction_cas_idempotency:
protocol_change:
behavior_fixtures: []
cutover_route:
rollback_route:
deletion_targets: []
status:
evidence: []
```

### 6.2 状态机

```text
discovered
  → characterized
  → current-implementation-reviewed
  → target-approved
  → behavior-baselined
  → implemented
  → isolated-green
  → consumer-ready
  → cutover
  → production-observed
  → legacy-deleted
  → complete
```

不得再使用 `retained Brain host facade` 作为终态。迁移开始时，现有所有 `characterized` 行必须改为明确
owner 和删除目标；现有所有 `cutover` 行也要检查是否仍以 `brain-mcp/app/oc_app_bridge.py` 为生产入口。

## 7. 分阶段执行计划

### Wave 0：冻结基线与修正总账

目标：在改代码前获得完整、可重放的事实基线。

步骤：

1. 记录 Git、Contexture、镜像和生产部署 SHA；确认用户工作区改动并隔离本次分支。
2. 生成 Brain 的 tools/resources/prompts/HTTP route 清单，不依赖手写文档。
3. 扫描全部消费者：Compose、Runner、Hermes、Cockpit、Distribution、CLI、生命周期脚本、E2E、外部 Hand
   配置和运行中的 MCP client registration。
4. 冻结 Object DB schema、Storage Catalog、YAML schema、Hermes job、Card/lease/run 表和 Records 文件格式。
5. 为每个写能力保存成功、冲突、幂等、权限、审计、CAS、异常和重放基线。
6. 更新三本现有台账，删除“Brain 是非删除候选”的结论，并为每项遗留能力指定 owner。
7. 给每个已迁 `oc_app` 能力填写 keep/converge/refactor/replace 评估。

验收：

- 所有 Brain 注册项、HTTP route 和消费者都在账；
- 所有写能力有 truth、writer、transaction、rollback；
- `characterized` 但无 target 的数量为零；
- 未开始任何生产写切换。

提交建议：只提交文档、台账、fixture 和检查脚本，不改业务实现。

### Wave 1：建立新运行边界与横切策略

目标：让 `oc_app` 能在没有 Brain 的情况下被真实服务和鉴权。

步骤：

1. 用 Contexture `build_server(app)` 或原生 `serve` 建立 Streamable HTTP 运行入口。
2. 实现 TokenVerifier，把每个请求绑定为 Contexture `Principal`；禁止环境变量默认 founder。
3. 调整 `OneCreatorChannels`：只保存进程级 Repository/Provider factory，不在构造时固定请求 principal、scope、
   founder 或 Desk 实例。
4. Controller/Use Case 从 `current_principal()` 和显式 Policy Port 读取请求身份；并发请求不得串身份。
5. 把 approval、audit、scope、visibility 从 Brain kernel 提炼为 `oc_app/policies`，保持既有语义和 sink。
6. Audit 必须覆盖 Contexture invoke 的 capability ref、principal、结果、耗时和 trace/run ref，但不记录敏感正文。
7. 建立真实 stdio/HTTP/Auth 并发测试；测试匿名、失效 token、跨项目、非 founder、session revoke。

验收：

- `uv run contexture check` 通过；
- MCP HTTP 可以在无 `brain-mcp` import 的测试进程中启动；
- 两个并发 Principal 的 Desk/Memory/WorkItem 结果不串线；
- 写能力无认证时 fail-closed；
- 横切策略没有退回每域复制。

回滚：该阶段尚不接生产写流量，直接回退新服务部署即可。

### Wave 2：复核并收敛现有 `oc_app` 领域

目标：完成 11 个现有领域的终态质量评估，并消除 Brain bridge 依赖。

每个领域逐一执行：

1. 对照 legacy capability 与现有 Controller/Use Case/Repository；
2. 选择 keep、converge、refactor 或 replace；
3. 补齐未迁 write、Resource、Policy、异常、CAS 和幂等；
4. 让所有入口调用同一 Use Case，不保留 legacy Manager 旁路；
5. 用旧实现与新实现对同一冻结副本做差分；
6. 将 Brain bridge contract test 改写为 `oc_app` application/Contexture contract test；
7. 标记该领域的 Brain facade、旧一级目录和 `domain` import 可删除项。

推荐顺序：纯读领域先行（Architecture/Infra），再做外部内容 Adapter（Notebook/Memory/Desk），再做声明和
写领域（Goal/Project/Project Intent/Team/Activity/WorkItem）。

验收：每个完成领域都可从 Contexture 直接调用，且生产路径不需要 `oc_app_bridge`。

### Wave 3：迁移 WorkExecution 与 Work lifecycle

目标：这是全计划的最高风险阶段；迁移位置和接口，但不改变旧执行流程。

步骤：

1. 从 `brain-mcp/domains/execution`、`domains/work`、`usecases/*work*` 和 `app/work_api.py` 建立行为映射。
2. 在 `oc_app/domains/work_execution` 定义 Card、Graph、Lease、Mailbox、Pending、RunEvent 等模型/值对象和
   Repository Port；不把旧模块原样复制进去。
3. 让 Infrastructure Adapter 先兼容现有 Backlog/Card/lease/outbox truth，避免同时改数据 schema。
4. 实现共享执行 Use Case：claim next、load context、signal、pending/respond、alive/renew、changes/report。
5. 在 `oc_app/use_cases/work_lifecycle` 实现 open-and-bind、plan/extend、accept、cancel、abandon、harvest；
   WorkItem 与 Card 更新遵守现有原子性/补偿规则。
6. 保留 stable RuntimeBinding、root Card、run-id、holder、expected revision 和幂等 request id。
7. 将 Runner node/attempt/checkpoint/recovery 代码归 `runner`，通过明确端口与 WorkExecution 协作。
8. Runner 直接 invoke WorkExecution 的稳定 Contexture ref；人工 Hand 使用同一业务用例。
9. 完成 Card 级 E2E 后，再切换 `work_*` 生产 writer；不得先切部分 signal、后切 claim。

必测场景：

- 人工 Hand 正常 claim → context → signal → accept；
- 自动 Runner 正常 claim、heartbeat、renew、checkpoint、signal；
- 两个 Runner 同时领取同卡只能一个成功；
- Runner 崩溃后恢复已有 lease，不错误搬家；
- pending/HITL 提问、重试、回复、冷恢复；
- stale run-id、stale revision、重复 signal、重复 accept；
- exact project board 与 project/unit board；
- root/child DAG 收敛、cancel、abandon、harvest；
- WorkItem 业务 history 与 Card/Run history 分属正确 owner。

切换门槛：旧 `work_api` 全部行为有新 ref；Runner 和至少一种人工 Hand 已在隔离环境跑完整旅程。

### Wave 4：迁移 Schedule、Account 与 Admission

目标：清空 Brain 中剩余的平台事实和 Provider facade。

Schedule：

1. 建 Schedule 模型、ownership、状态、运行引用和 Repository Port；
2. 把 Hermes cron list/get/create/update/delete/pause/resume/run-now 封进 Provider Adapter；默认继续使用 Hermes
   job store 作为物理 truth，不平行复制一份 Schedule 数据库；
3. 由 Work lifecycle producer 把业务 Cron 触发转换为既有 WorkItem 流程；
4. 保留周期 run-id 和 dedupe 语义，禁止 Cron 进程直接执行业务 Agent；
5. 验证重启、重复周期、Provider unavailable、输出读取和 ownership。

Account/Admission：

1. 迁移 invitation、activation、password、account status、session revocation 和 Hand admission credential；
2. 保持 secret hash、TTL、owner guard、撤销和 session 失效语义；
3. Contexture Auth 只验证请求身份，Account Use Case 决定业务权限；两者不得混成一个模型；
4. Cockpit onboarding/admission 改调正式 Account 能力，不再使用 Brain `/admission` route；
5. Account Repository 先兼容现有用户/会话物理 truth；若有必要再单独做 data migration，不平行维护两套账户，
   也不静默重置凭据。

验收：Cron 和账户全链路均可在无 Brain 进程环境运行。

### Wave 5：迁移 Team runtime、学习、Recall、Records 与 Cockpit 私有能力

目标：处理最容易继续堆进“万能宿主”的跨域能力。

步骤：

1. `squad_get/set` 拆为 Project capability selection、Team resource refs 和 Distribution materialization；
2. Team draft 进入 Team review workflow；
3. `profile_ask/team_discuss` 使用 Team consultation Use Case 和 Provider adapter；
4. `team_commit` 调 Work lifecycle，不能直接写 Backlog；
5. `learn_deposit/reflux` 调 Learning lifecycle，按 destination 调 Memory/Notebook/Team；
6. Recall 优先使用各域 Resource/Query，只有真正跨域的聚合才建立 read use case；
7. 将 Records receipt 分流至 WorkItem、WorkExecution、Runner、Approval、Audit；Cockpit 只保留读模型；
8. Session、agent relay、snapshot、health 进入 Cockpit Backend；Provider run relay 使用 Cockpit 的私有 Adapter；
9. 删除 Brain self-index，以 Contexture discover/open 取代；
10. 将离线 housekeeping 脚本分别归 Memory/Team/Cockpit/Infra ops，不建立新的 `misc` 或 `offline` 万能目录。

验收：`brain-mcp/app/{squad,dispatch,learn,recall,cockpit}_api.py` 与 Records/Session/Agent relay 均已有唯一
终态 owner 和通过的行为测试。

### Wave 6：拆除 `agent-profile/` 与 `domain/`

Agent Profile：

1. 盘点每个 policy、skill、profile schema、catalog、release 和 projector 的消费者；
2. Role/Skill 内容迁入对应 `oc_app` 领域；
3. Provider 文件生成进入 Distribution materializer；
4. Team projector 进入 Team/Distribution 边界；
5. 更新 Hermes、Claude Code、Codex 等安装包，不再读取 `agent-profile`；
6. 删除 catalog/compiler/store/ref 的旧实现和目录。

Domain：

1. 将旧 Citizen schema/test 只作为迁移 oracle 使用，不再新增消费者；
2. 把剩余 Manager.invoke、citizen_reflect、DomainSurface、compiler、manifest 消费者迁到 Contexture；
3. 将仍有价值的普通类型、ref 规范或原子文件机械能力放到真正 owner，避免复制整个内核；
4. 删除 `.gen/domain-surfaces*` 的现行生成链和 CI gate；必要历史 fixture 归档；
5. 删除 `domain/`。

关于 Role 基类：可以在出现至少三个真实重复点后引入一个很薄的 `BusinessRole(Contexture Role)`，统一 ref、
策略接缝或 publication 约定；它不得拥有 Field、Store、Manager、reflection、业务对象生命周期，也不得成为
新 Citizen。没有真实重复时，各 Role 直接使用 Contexture 原生类型。

验收：生产 import 和测试入口对 `agent-profile`、`domain` 均归零，然后才删除目录。

### Wave 7：消费者与协议切换

目标：所有真实调用者离开 Brain 名称、端点和扁平工具协议。

建议顺序：

1. **内部程序消费者**：Runner、Hermes、Cockpit Backend；
2. **内部脚本**：Cron wrapper、housekeeping、E2E、ops；
3. **Distribution**：bundle、manifest、CLI、Claude Code lifecycle；
4. **新安装 Hand**：只发布 Contexture 配置；
5. **存量 Hand**：执行升级，删除本地 `brain-mcp` registration，验证新 ref；
6. **公网/远程面**：Cockpit Gateway、tailnet 配置、部署环境变量和 runbook。

协议映射示例：

```text
mcp__brain-mcp__work_next
  → Contexture invoke(ref="work-execution/claim-next", input=...)

mcp__brain-mcp__work_signal
  → Contexture invoke(ref="work-execution/signal", input=...)

OC_BRAIN=http://brain-mcp-orchestrator:8932
  → OC_APP_MCP_URL=http://oc-app:<configured-port>/mcp
```

最终 ref 以 Contexture graph 实际声明为准，确定后写入生成的 Distribution manifest，禁止各客户端各写一份。

切换策略：

- 新旧服务可在迁移期并存，但不新增兼容 facade；
- 按能力切 writer，读路径可 shadow compare；
- 已发布存量 Hand 必须有升级回执，不能只验证仓库内脚本；
- 原 8933 Cockpit Bot 不迁成第二个 `oc-app-bot` MCP；由 Cockpit Backend 收口公共动作；
- 所有 `OC_BRAIN*` 环境变量改为 owner-specific 名称，例如 `OC_APP_MCP_URL`、
  `OC_COCKPIT_BACKEND_URL`、`OC_DISTRIBUTION_URL`、`OC_HERMES_PROVIDER_URL`。

验收：消费者账中每项状态为 migrated 或 explicitly retired，unknown 为零。

### Wave 8：服务下线与目录删除

进入条件：

- 所有能力已经 production-observed；
- 所有 writer 已切走；
- 存量 Hand 升级完成；
- 新服务重启/恢复演练通过；
- 回滚镜像、Git tag 和数据备份可用。

删除顺序：

1. 将 `brain-mcp-orchestrator` 和 `brain-mcp-cockpit-bot` 从入口流量摘除；
2. 观察无请求、无消费者重连、无 Cron/Runner 错误；
3. 停止两个容器并删除 Compose service、depends_on、port、mount、healthcheck；
4. 删除 Brain 专属 surface/client manifest、schema、ops compiler、self-index；
5. 删除已完成迁移的 Brain app/domain/usecase/kernel/offline/test；
6. 删除整个 `brain-mcp/`；
7. 删除已满足门槛的 `agent-profile/` 与 `domain/`；
8. 清理 `.gen`、文档、E2E、Dockerfile、CI、README、示例配置和脚本引用；
9. 重建全量镜像并从空环境安装一次。

不得先删数据。Records、Object DB、Card/lease/run、Account、Schedule 和 Provider Home 的历史数据按 owner 的
数据迁移/归档计划处理；代码删除不授权物理数据删除。

### Wave 9：生产观察与文档收口

观察窗至少覆盖：

- 一次人工 WorkItem 完整生命周期；
- 一次自动 Runner 完整生命周期和一次崩溃恢复；
- 一次 HITL；
- 每种 active schedule 至少一个周期；
- 一次 Cockpit 登录/操作/查询；
- 一次新 Hand 安装和一次存量 Hand 升级；
- 一次服务重启和 Storage/Provider 短暂不可用恢复。

完成后：

- 将行为 fixture 和结构检查转入正常测试套件；
- 迁移台账归档为 receipt，不继续充当运行时 registry；
- 更新 `docs/design`、部署手册、开发入口、架构图和 ADR；
- 对 Brain、Citizen、AgentProfile 的现行文档全部标记 retired 或移入 archive；
- 出具最终 closeout，列出删除内容、数据去向、测试证据、生产观察和回滚 tag。

## 8. 验证矩阵

| 层级 | 必须证明 |
|---|---|
| Static | 依赖方向、旧 import/字符串归零、Contexture graph 可编译 |
| Unit | Model rule、Use Case、Policy、Provider error mapping |
| Repository | 现有 truth 兼容、事务、CAS、幂等、并发 |
| Differential | 同一冻结输入/数据副本下旧新输出与副作用等价，或差异有批准说明 |
| MCP | discover/open/invoke、read-only/write、Resource、Auth、错误 envelope |
| Consumer | Runner、Cockpit、Hermes、CLI、Cron、Distribution、Hand |
| E2E | WorkItem/Card/Runner/HITL/Account/Schedule/Cockpit 全旅程 |
| Deployment | Compose、网络、secret、volume、restart、health、rollback |
| Security | 匿名拒绝、跨项目拒绝、非 founder、撤销 session、approval/audit、正文不泄漏 |

每个 Wave 的测试清单必须记录：命令、SHA、环境、结果、已知跳过、fixture/data snapshot 和证据路径。旧 baseline
本来失败只能证明“未新增失败”，不能替代新链成功证明。

## 9. 回滚策略

### 9.1 代码与服务

- 每个能力切片一个可独立回滚的提交；
- 每个 Wave 保留绿色 tag；
- Brain 删除前保留最后生产镜像和 Git tag，但不在主分支保留 compatibility 代码；
- 切换入口通过部署配置完成，失败时整体路由回旧 writer，不同时启用新旧 writer。

### 9.2 数据

- 架构迁移优先复用现有 schema；
- schema 变化必须 expand → migrate → verify → contract，且 contract 在观察窗后执行；
- 删除前完成 Object DB、Storage、Provider Home、Card/lease/run 和账户数据的 restore drill；
- 回滚不得通过清空新数据或重建账户完成。

### 9.3 不可回滚或外部消费者

- Distribution 发布物必须支持明确 upgrade/uninstall；
- 存量 Hand 切换前记录 MCP registration 和版本；
- 外部 Provider job 修改前导出 job id/config；
- 公网 Gateway/DNS 变更保留快速回切配置，但不保留永久 Brain proxy。

## 10. 删除闸门

### 10.1 `domain/`

- [ ] 无生产 `import domain`；
- [ ] 无 Manager.invoke/citizen_reflect；
- [ ] Contexture graph、schema 和测试已接管必要能力；
- [ ] `.gen/domain-surfaces*` 不再是现行输入；
- [ ] 普通机械能力已归正确 owner；
- [ ] 目录删除后全量测试通过。

### 10.2 `agent-profile/`

- [ ] Role/Skill 内容已有 owner；
- [ ] Team/Distribution/Provider 物化完整；
- [ ] Hermes/Claude Code/Codex 不读取旧 catalog；
- [ ] profile ask/discuss 已切新 Use Case；
- [ ] 新安装和升级验证通过；
- [ ] 目录删除后 release manifest 可重建。

### 10.3 `brain-mcp/`

- [ ] `all-application.yaml` 无 retained/characterized Brain owner；
- [ ] 所有 `work_*` 已由 WorkExecution/Runner/Work lifecycle 接管；
- [ ] Schedule、Account、Admission、Records、Session、Relay 均已迁出；
- [ ] Cockpit/Distribution HTTP 路由已迁出；
- [ ] 所有消费者已迁移；
- [ ] 两个 Compose 服务已下线；
- [ ] `OC_BRAIN*`、Brain MCP server name 和扁平工具名归零；
- [ ] 无生产写请求、连接或 Cron 回流；
- [ ] 删除目录后 fresh deploy + full E2E 通过。

## 11. 推荐提交序列

```text
docs(migration): freeze final capability and consumer ledgers
feat(oc-app): establish native contexture runtime identity and policies
refactor(oc-app): converge existing domain implementations
feat(work-execution): migrate shared card execution authority
refactor(work-lifecycle): preserve workitem-card saga on new boundaries
feat(schedule): move owned scheduling semantics and provider adapter
feat(account): move account admission and revocation facts
refactor(team): converge squad consultation drafts and distribution boundary
refactor(cockpit): own private session relay snapshot and records projection
refactor(runner): own automation attempts drivers and recovery
refactor(distribution): publish contexture-native hand manifests
refactor(profiles): move role skills and provider materialization
refactor(consumers): cut all callers from brain-mcp to owner interfaces
chore(runtime): remove brain services and deployment references
chore(legacy): delete domain agent-profile and brain-mcp
docs(migration): record production closeout and archive legacy design
```

提交序列是风险边界，不要求机械使用这些 message；禁止把 WorkExecution、账户、安全、消费者切换和三个目录
删除压进一个不可审查的大提交。

## 12. 最终验收命令模板

实际命令由实施时的测试入口补齐，至少包含：

```bash
git status --short
uv run contexture check
uv run python -m oc_app.tests.check_app
uv run python tools/migration/check_final_architecture_readiness.py --strict

rg -n "brain-mcp|brain_mcp|OC_BRAIN|oc_app_bridge|WIRING\.wire" \
  --glob '!docs/adr/archive/**' --glob '!docs/handoff/**'
rg -n "(^|[[:space:]])import domain|from domain|citizen_reflect|Manager\.invoke" \
  --glob '*.py'
rg -n "agent-profile|agent_profile" \
  --glob '!docs/adr/archive/**' --glob '!docs/handoff/**'

docker compose config
# oc_app、Runner、Cockpit、Distribution、Schedule、Account 专项测试
# WorkItem/Card/Runner/HITL 全旅程 E2E
# fresh install 与 existing Hand upgrade E2E
```

若搜索结果来自现行代码、部署或运行手册，迁移未完成；若仅来自历史 ADR、归档 handoff 或最终 closeout，必须
由检查脚本通过 allowlist 明确解释，不能用全局排除掩盖未知依赖。

---

本计划的最终原则是：**按更合理的终态重构能力，保持业务事实与旧执行语义；让每项能力回到自己的 owner，
让 Contexture 直接承载 Application，最终不留下 Brain、Citizen 或 AgentProfile 的替代壳。**
