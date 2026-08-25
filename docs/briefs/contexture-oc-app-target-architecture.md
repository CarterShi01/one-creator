# `oc_app` 目标架构设计

> **状态：已实施并通过最终验收。** 本文同时是 `oc_app` 的权威结构约束；落地证据和剩余档案例外见
> `oc-app-target-architecture-execution-plan.md` 与机器可读迁移台账。
>
> **基础框架：** [Contexture](https://github.com/CarterShi01/contexture-mcp)。本文不复制或修改 Contexture 的
> `Role / Skill / Tool`、渐进式披露和 MCP Host 语义，而是在这些既有边界内设计
> one-creator 的业务应用。
>
> **实施纪律：**后续迁移不是按目录机械搬运。每项现有能力必须先识别 owner、业务事实、调用者、
> 事务、外部副作用和退役对象，再落入本文定义的边界。

---

## 0. 文档目的

本文回答以下问题：

1. Agent、Cockpit 和机器调用者怎样进入同一个 `oc_app`；
2. Contexture Capability 与业务模块是什么关系；
3. `api / application / domain / adapters` 四个模块内目录分别负责什么；
4. 数据库、本地逻辑、本地工具、Prefect、Kanboard、Hermes 等依赖放在哪里；
5. 业务模块怎样通信，谁拥有事务和业务事实；
6. 长流程、Cockpit 聚合读模型、权限、审批、审计和幂等怎样统一处理；
7. 哪些规则必须由机器检查，才能阻止架构再次退化。

本文使用“必须”“禁止”表示目标架构不变量；使用“可以”表示实现选择。

## 1. 决策摘要

`oc_app` 的目标架构定义为：

> **一个以 Module API 为统一业务边界、以 Contexture 为 Agent Controller Runtime 的能力型模块化单体；代码按细粒度业务领域纵向
> 分模块，复杂模块内部采用六边形依赖，写侧使用领域模型，读侧按需使用轻量 CQRS，长事务使用
> 持久化 Process Manager。**

核心决定如下：

1. 部署形态首先保持模块化单体，不预先拆微服务；
2. MCP Agent 与 Cockpit REST 使用并列入站 Adapter，共享同一个 Module API 对象图；
3. Cockpit 直接访问固定 REST URL，不复用或绕行 Capability Tool；
4. Health、登录、OAuth metadata、Webhook、流式文件和 Runner 机器协议可以作为特殊 Host endpoint，
   但只能调用模块 API，禁止直接访问 Repository；
5. Contexture Capability 按细分领域平铺，不设 `portfolio / work / knowledge / operations` 聚合目录；
6. 业务模块同样按细分领域平铺，不建立覆盖多个业务 owner 的大模块；
7. 每个模块内部统一使用 `api / application / domain / adapters`；
8. `api` 是进程内模块 API，不是 HTTP API；HTTP 只属于顶层 `http_api`；
9. Application 定义用例和 Port；Adapter 实现 Port；Domain 不依赖任何外部技术；
10. Contexture Tool 只能调用对应模块的 `api`，不能访问其 Application、Domain 或 Adapter 内部；
11. 一个业务事实只有一个 owner；外部系统必须被明确标注为 authority、adapter 或 projection；
12. Cockpit 页面聚合位于 Panel 接收者投影；只有具备独立 store/checkpoint 时才建立 read model；
13. 外部副作用不与数据库事务混在一起，可靠派发使用 Outbox、幂等和持久化流程状态；
14. Contexture 的 `read_only` 是读写门，不代替业务授权、审批和审计；
15. 模块依赖无环、只能访问公开 API、Capability 与政策覆盖完整，全部由静态检查守住。

## 2. 为什么选择这套形态

### 2.1 模块化单体

当前业务能力之间仍有大量本地事务、同步校验和共享运行生命周期。立即拆成微服务会把代码边界问题
转化为网络、部署、分布式事务、可观测性和版本兼容问题，却不自动带来更清楚的业务所有权。

模块化单体保留一个 Contexture Application、一套能力树和进程内调用模型，并允许必要的本地 ACID
事务。将来只有出现独立扩缩容、故障隔离、合规或团队所有权需求时，才沿已经稳定的模块 API 拆服务。

### 2.2 不止是 MVC

MVC 可以解释 View 和 Controller，但不能充分表达多个事实 owner、Repository、外部系统、Agent
披露、长流程和跨模块 read model。系统尺度仍可类比：

```text
View         Agent Host / Cockpit UI / IDE
Controller   Contexture Application + Role / Skill / Tool + Host Surface
Model        Application、Domain、Repository、业务数据库和外部 authority
```

`oc_app` 内部则采用模块化和 Ports & Adapters 结构。

### 2.3 选择性使用 DDD、CQRS 和事件

- 简单 CRUD 模块可以保持 `Tool → API → Application → Repository Port`；
- 只有存在真实不变量和状态机的模块才建立丰富 Domain；
- Command 与 Query 在代码职责上分开，但默认可以使用同一数据库；
- 只有 Cockpit 聚合、Activity 等复杂读取才建立物化 read model；
- Domain Event 和 Outbox 不等于 Event Sourcing，主事实默认仍保存当前状态。

## 3. 两条正交架构轴

### 3.1 Capability 轴

Capability 回答“调用者能发现什么、怎样理解、怎样调用”。

```text
Role
├── Skill
└── Tool
```

- `Role`：能力责任和导航边界，不是 RBAC 角色；
- `Skill`：模型应遵循的程序性知识；
- `Tool`：程序可确定执行的命令或查询。

### 3.2 Business Module 轴

业务模块回答“谁拥有业务事实、规则、事务、数据和生命周期”。

```text
Goal · Project · ProjectIntent · WorkItem · Execution · ...
```

Capability 和业务模块默认一一对应，但含义不同：

```text
capabilities/goal       Agent / Cockpit 如何调用 Goal
modules/goal            Goal 业务实际怎样运行
```

禁止为了缩短根列表，把多个业务领域合并成一个物理 Capability 或大业务模块。若未来根 roster 预算
出现实测问题，应单独设计稳定责任树，而不是恢复含糊的聚合目录。

## 4. 运行时总图

```text
Agent ── MCP ───────► Contexture MCP Host ───────────┐
                                                     │
Cockpit ── REST ────► Contexture REST Surface ───────┤
                      explicit routes only           │
                                                     ▼
                                           one compiled Runtime
                                           ref · schema · principal
                                           read/write door · call
                                                     │
                                                     ▼
                                             Contexture Tool
                                                     │
                                                typed API call
                                                     ▼
                                         Module Application API
                                                     │
                              policy · idempotency · UoW · handler
                                                     ▼
                                                  Domain
                                                     │
                                               outbound Ports
                                                     ▲
                                                     │ implements
                                                  Adapters
                                    DB · filesystem · local tool · server

Cockpit HTTP ── http_api ──► Module Application API
Runner ── machine_api ─────► Module Application API
```

Agent 与 Cockpit 可以获得不同导航、URL、HTTP 状态和展示 DTO，但不能获得不同业务规则。

## 5. 三类入站调用链

### 5.1 Agent MCP

```text
discover/open → 获得 Role/Skill/Tool → 读取 Tool schema/read_only
→ invoke_read_only 或 invoke → Runtime 绑定 Principal
→ Tool 构造 Command/Query → Module API → Application pipeline
```

Agent 决定调用哪个 Tool；Contexture 不运行 Agent loop，也不选择工具。

### 5.2 Cockpit REST

```text
Browser → 固定 URL → http_api 显式 Route → 同一个 Module API
→ Application 授权/事务 → HTTP result/problem projection
```

Cockpit 与 Capability 是并列入站 Adapter。Cockpit 不复用 Tool ref/schema；两者共享 Module API、授权、
事务与事实。

禁止提供任意 ref 网关：

```text
POST /v1/invoke?ref=<caller supplied ref>
```

所有 Cockpit route 必须显式列入闭集合同，并解析到公开 Module API operation。

### 5.3 特殊 Host

下列入口可以不建 Contexture Tool：health、OAuth metadata、登录/token exchange、未认证 bootstrap、
大文件流式传输、外部 webhook/callback、Runner heartbeat/长轮询/批量机器协议和 MCP 自身端点。

这些入口只能遵循：

```text
Host Adapter → Module API
```

禁止：

```text
Host Adapter → Repository / SQL / Prefect / Kanboard
```

## 6. 顶层目录与依赖

```text
oc_app/
├── __init__.py
├── bootstrap/                     # Contexture 声明、对象图工厂和配置
├── hosts/                         # service/cli/workers 运行容器
├── capabilities/                  # 细粒度 Role / Skill / Tool
├── http_api/                      # 人类/通用 HTTP 入站 Adapter
├── machine_api/                   # Runner 等机器协议 Adapter
├── modules/                       # 细粒度业务模块
├── platform/                      # 通用技术底座
├── kernel/                        # 极小跨模块稳定类型
└── tests/                         # 架构、合同与跨模块 journey
```

不属于应用包的内容按用途放在仓库边界：

```text
docs/archive/notebook-vault/       # 只读迁移证据，运行时永不读取
docs/reference/team-sources/       # Team 外部研究来源与挖掘记录，只挖不跑
external/tools/chubbyskills/       # ContentIngress 使用的固定版本第三方工具
```

禁止重新建立 `oc_app/domains` 或 `oc_app/integrations` 作为归档桶。Notebook 生产正文只由
`OC_NOTEBOOK_DIR` 指向的外部 Authority 承担；第三方运行依赖归 `external`，其 OC 语义适配归对应
Module 的 `adapters`。

允许的依赖总方向：

```text
capabilities ────────► modules/*/api
http_api ────────────► modules/*/api
machine_api ─────────► modules/*/api
hosts ───────────────► mounted protocol applications（不依赖业务 Module）
modules/*/application► modules/*/api + modules/*/domain + application ports
modules/*/adapters ──► application ports + domain + platform
bootstrap ───────────► 所有具体实现，仅用于装配
```

反向依赖全部禁止。

## 7. Bootstrap 和 Host

### 7.1 Bootstrap

```text
bootstrap/
├── application.py                 # Contexture app/Role/Resource 声明
├── services.py                    # Module Application + Adapter 对象图
├── service.py                     # service Host 工厂，不监听端口
├── authentication.py              # verifier/auth 组合
├── operations.py                  # CLI/Worker 对象图工厂
└── declarations.py                # 声明源组合
```

`app.py` 平铺注册细分 Role，顺序固定只为稳定编译输出，不表达父子关系。import `oc_app` 不连接数据库、
扫描文件或访问网络；compile 时才构造 Controller forest；Channels `open()` 才打开依赖；MCP 与 REST
共用一个 Index 和 Channels 生命周期。

### 7.2 Host

```text
hosts/
├── service/                       # 常驻进程容器；挂载 MCP、HTTP 与 health
│   ├── application.py
│   ├── main.py
│   ├── mcp.py
│   └── health.py
├── cli/                           # 人工/运维一次性入口
└── workers/                       # 定时和后台任务入口
```

HTTP Route 按细分领域拆在 `http_api/`；Runner 等机器协议拆在 `machine_api/`。Host 只负责进程生命周期、
监听和协议挂载，不再同时充当入站 API 目录。

## 8. Capability 层

```text
capabilities/
├── account/
├── goal/
├── project/
├── project_intent/
├── workitem/
├── work_plan/
├── execution/
├── team/
├── distribution/
├── memory/
├── notebook/
├── conversation/
├── workspace/
├── schedule/
├── agent_run/
├── activity/
├── audit/
├── architecture/
├── infra/
└── cockpit/
```

禁止重新引入 `portfolio / work / knowledge / operations` 聚合 Capability。

简单领域使用 `role.py / skills.py / tools.py`；复杂领域可以展开：

```text
capabilities/execution/
├── role.py
├── skills/
│   ├── execution.py
│   ├── hitl.py
│   └── recovery.py
└── tools/
    ├── commands.py
    ├── queries.py
    └── diagnostics.py
```

Capability 只能导入对应 `modules/<name>/api`，禁止导入 Application、Domain、Adapter 或具体外部 SDK。

若流程必须保证原子性、幂等、补偿或安全，必须实现成 Application Workflow，不能只写在 Skill
instructions 中。Tool 的固定职责是：

```text
typed input → 构造 Command/Query → 调用 Module API → 稳定 output
```

## 9. 业务模块和标准模板

初始细分模块：

```text
modules/
├── account/
├── goal/
├── project/
├── project_intent/
├── workitem/
├── work_plan/
├── execution/
├── team/
├── distribution/
├── memory/
├── notebook/
├── conversation/
├── workspace/
├── schedule/
├── agent_run/
├── activity/
├── audit/
├── architecture/
└── infra/
```

Runner 是 Execution 的机器入站协议；Cockpit 是 read model 和 Capability；Prefect、Kanboard、Hermes
是 Adapter 或外部 authority。未来新增 Content Ingress 等能力时，必须作为独立细分模块，不能塞进
Conversation、AgentRun 或所谓 Operations 大模块。

复杂模块统一采用：

```text
modules/<module>/
├── api/
│   ├── __init__.py
│   ├── facade.py
│   ├── commands.py
│   ├── queries.py
│   ├── dto.py
│   └── events.py
├── application/
│   ├── service.py
│   ├── command_handlers/
│   ├── query_handlers/
│   ├── workflows/
│   └── ports/
├── domain/
│   ├── entities.py
│   ├── value_objects.py
│   ├── rules.py
│   ├── events.py
│   └── errors.py
└── adapters/
    ├── persistence/
    ├── external/
    ├── filesystem/
    └── migrations/
```

这是一种职责模板，不要求生成空目录。简单模块可折叠为 `api.py / application.py / domain.py /
ports.py / adapters/`；复杂后应迁入标准目录，不能长期形成两套术语。

## 10. 四个模块内目录

### 10.1 `api/`

模块对 Capability 和其他模块暴露的唯一进程内接口，包含 Facade Protocol、Command、Query、稳定 DTO、
Integration Event 和公开错误。这里的 API 不是 HTTP。

```python
class WorkItemAPI(Protocol):
    async def create(self, command: CreateWorkItem) -> WorkItemDTO: ...
    async def get(self, query: GetWorkItem) -> WorkItemDTO: ...
```

`api` 只依赖标准库、稳定校验库和 `kernel`，禁止依赖 Application 实现、Domain 内部或 Adapter。

### 10.2 `application/`

Application 实现模块 API，包含 Command Handler、Query Handler、Workflow/Process Manager、outbound
Port、事务、幂等和跨对象协调。它可以依赖本模块 API、Domain、Port 和 Kernel，不能依赖具体 Adapter。

### 10.3 `domain/`

Domain 包含 Entity/Aggregate、Value Object、状态机、不变量、Domain Rule/Event/Error。它禁止依赖
Contexture、HTTP、Application、数据库、文件系统、Prefect、Kanboard、Hermes 或 Platform。

没有独立业务规则时 Domain 可以很薄，不能为了“DDD 完整”制造无意义类型。

### 10.4 `adapters/`

Adapter 实现 Application Port，包括 SQL/ObjectDB Repository、Markdown/Git/文件系统、Prefect、
Kanboard、Hermes、本地 shell/process 和外部 HTTP client。Adapter 负责外部 DTO 映射、错误翻译、
重试边界和能力限制，不决定业务策略。

通用数据库连接、Outbox runner 等放 `platform`；业务对象与存储的映射留在 owner Module Adapter。

## 11. 一个完整用例

创建 WorkItem 的调用链：

```text
CreateWorkItemTool
  → WorkItemAPI.create(CreateWorkItem)
  → CreateWorkItemHandler
  → ProjectAPI.require_active
  → WorkItem.create
  → WorkItemRepository.add
  → UnitOfWork.outbox.add(WorkItemCreated)
  → commit
  → WorkItemDTO
```

示意 Port：

```python
class WorkItemRepository(Protocol):
    async def get(self, ref: WorkItemRef) -> WorkItem: ...
    async def add(self, item: WorkItem) -> None: ...
    async def save(self, item: WorkItem, expected_revision: int) -> None: ...
```

ObjectDB 实现只在 `modules/workitem/adapters/persistence`。MCP 和 REST 的差别在 Tool 之前和结果投影
之后，中间业务路径完全共享。

## 12. 各模块责任

| Module | Domain 事实 | Application 重点 | Adapter 重点 |
|---|---|---|---|
| Account | Account、Credential、MachineIdentity | credential/session 生命周期、principal 解析 | ledger、token verifier、IdP |
| Goal | Goal、Area、配额、状态 | create/update/archive/query | Object DB |
| Project | Project、Membership、Exposure | 生命周期、成员、可见性 | Object DB、document reader |
| ProjectIntent | Intent graph、Decision、State | propose/approve/reject/withdraw | Object DB 或 external graph |
| WorkItem | WorkItem、Ask、Ledger、Policy、Binding | create/update/accept/cancel、provision | Object DB、Workspace |
| WorkPlan | Plan、Task、Dependency、DAG | commit/revise/assign/query | Plan Repository、Kanboard projection |
| Execution | Execution、Attempt、Lease、HITL、Recovery | claim/run/checkpoint/recover/complete | Prefect、Runner notification |
| Team | Squad、Assignment、PlacementPolicy、DraftDecision | roster projection、placement、squad/draft 生命周期 | ProfileCatalog projection、runtime repository |
| Distribution | Bundle、Target、InstallPlan、Receipt | render/install/bootstrap | installer、artifact store |
| Memory | Entry、Scope、Provenance、Retention | append/deposit/harvest | Markdown、Storage、Git |
| Notebook | Note、NotebookRef、Revision | list/search/read/capture | Git/Markdown/external authority |
| Conversation | Conversation、Message、Participant | open/append/get/list | repository、provider |
| Workspace | Workspace、WorkUnit、Artifact、FilePolicy | provision、file lifecycle、publish | filesystem、Storage、Git |
| Schedule | Schedule、Trigger、Recurrence | create/pause/resume/fire | repository、scheduler、dispatcher |
| AgentRun | AgentRun、Session、RunState | start/get/cancel/list | Hermes AgentRuntime |
| Activity | Observation、Presence、Freshness | beat/observe/dismiss/query | Object DB、probe |
| Audit | AuditRecord、Outcome、Actor、Target | append-only write/query | append-only store |
| Architecture | Component、Relation、SourceRef、Axis | map/locate/impact/validate | source scanner、YAML、snapshot |
| Infra | Machine/Hand/Component/Expectation/Procedure | declaration/reconciliation use cases | YAML、probe/deploy reader |
| ContentIngress | TrustTier、RouteDecision、ExecutionGate | 外部事件信任分级、路由、HITL 决策 | YAML policy、内容抽取器 |

Project 不拥有 ProjectIntent 或 WorkItem 实例。Distribution 不拥有 Profile 定义。Activity 只拥有观测。
Architecture 与 Infra 保持两个独立细分领域。Team 和 Infra 的特殊内部形态见下两节，不能机械套普通
CRUD Domain 模板。

WorkPlan 的理想权威是 OC 自有 Card DAG、Kanboard 为投影；若最终保留 Kanboard authority，必须显式
记录，禁止 OC 与 Kanboard 同时成为同一事实的写者。

### 12.1 Team：Contexture-native declaration + runtime domain

Team 同时管理两种生命周期不同的事实：

| 事实 | 本质 | 变更方式 |
|---|---|---|
| Profile、Skill、Tool、Roster | Contexture Capability 声明 | 代码、PR、重新编译 |
| Squad、Assignment、Placement override、Draft decision | 运行态 Team 业务 | Application Command、Repository |

Profile 本来就在表达一个 Agent 身份在 Contexture 树里是谁、会什么和能调用什么，因此不再复制一套
`DomainProfile → compiler → ContextureRole` 元模型。Profile 可以作为 `Role` 的 Contexture-native
声明，但它属于 `capabilities/team`，不是 `modules/team/domain` 的运行态 Entity。

```text
capabilities/team/
├── role.py
├── profile.py                      # Profile(Role)
├── declarations.py                # Profile/Hand 声明 → typed descriptor
├── profiles/
├── skills/
├── tools/
└── hands.py

modules/team/
├── api/                            # TeamAPI、ProfileDescriptor、ProfileCatalog SPI
├── application/                    # roster、placement、squad/draft、governance operations
├── domain/                         # Squad、Assignment、PlacementPolicy、DraftDecision
└── adapters/                       # repository、usage ledger、OTLP/Gateway/Hermes adapter

hosts/
├── telemetry/team_usage.py         # OTLP 常驻协议入口
├── workers/team_usage.py           # pull collectors 定时入口
├── workers/team_learning_report.py
└── cli/team_suggestions.py
```

其他模块和 Cockpit 不得接触 `Profile(Role)` 实例，只能通过 TeamAPI 获得普通 DTO：

```text
Profile(Role) declarations
        ↓ ContextureProfileCatalog
ProfileDescriptor / PlacementDecision
        ↓ TeamAPI
Execution · WorkPlan · Distribution · Cockpit
```

Capability declaration projection 实现 Team API 中公开的只读 SPI，由 Bootstrap 注入 Team Application。这样
Capability 可以依赖 Team API，而 Team 的运行态 Domain 不反向依赖 Contexture。WorkPlan/Execution
调用 `TeamAPI.resolve_placement`，禁止直接 import roster/profile classes。

本设计中“Team Domain 不依赖 Contexture”的准确含义是：**运行态 Team Domain 不依赖 Contexture；
Profile 本身就是 Capability declaration，可以继承 Role，但 Role 对象不得泄漏到 Application、其他
Module 或持久化 DTO。**

### 12.2 Infra：typed declaration graph domain

Infra 的业务真相是一套 as-code 声明图，不是普通 CRUD 实体。Machine、HandSeat、Component、
Expectation、Procedure、KnownGap 和派生 Edge 需要共同完成跨引用校验，因此保持一个 Infra bounded
context，但在 Domain 内按 topology、assurance、procedures 和 graph 继续细分：

```text
modules/infra/
├── api/
│   ├── facade.py
│   └── types.py
├── application/
│   ├── service.py                  # overview/traverse/diff/validate
│   └── ports.py                    # declaration repository
├── domain/
│   ├── topology.py                 # Machine/HandSeat/Component
│   ├── assurance.py                # Probe/Expectation/KnownGap
│   ├── procedures.py               # Procedure 与终态差集
│   └── graph.py                    # typed graph、edge、跨引用与遍历
└── adapters/
    └── declarations.py             # YAML decode、JSON Schema、declaration data
```

职责必须分开：

```text
YAML/JSON Schema 结构校验           → declaration Adapter
跨表引用、唯一性、闭集、不变量       → Infra Domain
遍历、procedure diff、查询 DTO      → Infra Application
实际 probe 结果                     → Activity observation
compose/crontab/部署动作             → Ops/Automation/原生 authority
```

Edge 始终从 typed declaration 派生，不持久化第二份关系 truth。Procedure 描述可验证终态并计算差集，
不是命令脚本。Infra 默认保持零运行时写口；需要变更时产生声明 patch/PR，再由原生部署机制执行和
Activity 重新观测，不能直接写 YAML 后声称机器已经改变。

Team、Infra 和 Activity 中容易混淆的 Hand 必须使用不同语义：Team `RuntimeKind` 表示 Claude Code/
Codex/Hermes 类型；Infra `HandSeat` 表示某台机器上的部署实例；Activity `HandPresence` 表示某时刻的
观测。三者通过稳定 ref 和公开 API 关联，不互相 import 内部模型。

### 12.3 ContentIngress：有业务规则、但没有公共 Capability 的细领域

ContentIngress 的访问控制、信任级别、内容路由和 HITL gate 是业务决定，因此属于独立 Module，而不是
`external/` 或 Conversation 的杂项。当前入口是连接器/运维调用，尚无 Agent 可发现的公共能力，所以
不为了目录对称强造 `capabilities/content_ingress`；若将来产品化为 MCP Tool，必须新增同名细 Capability。
纯决定在 Domain，YAML policy 和网络/本地内容抽取在 Adapter，调用链仍为特殊 Host/脚本 → Module API。

## 13. Module API 和跨模块通信

其他模块只能导入：

```python
from oc_app.modules.project.api import ProjectAPI, GetProject
```

禁止导入对方 Application、Domain 或 Adapter。

三种交互：

1. 同步 Query：立即需要稳定公开事实，如 `ProjectAPI.require_active`；
2. 同步 Command：要求另一个模块立即完成动作，如 `AgentRunAPI.start`；
3. Integration Event：通知已经发生的事实，如 `ExecutionCompleted`。

Event 不是万能解耦。要求立即一致的校验使用 Query；要求立即结果的动作使用 Command；真正的后续
反应才使用 Event。

模块依赖必须形成 DAG。出现循环时依次检查：是否错误拆分；能否用事件维护本地 projection；是否应由
明确 Workflow owner 协调；是否有极小稳定 Kernel 类型。禁止直接导入对方内部实现解决循环。

## 14. Application Pipeline

Contexture Runtime 负责 Principal 绑定和读写门；`oc_app` 负责业务政策。

写调用：

```text
Host authentication
→ Contexture Principal + read/write door
→ Tool schema
→ InvocationContext
→ capability policy
→ authorization + resource scope
→ approval receipt
→ idempotency reservation
→ Unit of Work
→ Handler + Domain
→ Repository + Outbox + audit receipt
→ commit
→ DTO
```

读调用：

```text
authentication → read-only door → authorization/scope
→ Query Handler/Read Model → field filtering → DTO
```

查询应尽量在读取前应用 scope，避免先加载未授权数据再裁剪。

每个 Tool ref 必须有静态政策：

```python
CapabilityPolicy(
    ref="workitem/create-workitem",
    action="workitem.create",
    scope="project",
    approval=ApprovalMode.NONE,
    audit=AuditMode.REQUIRED,
    idempotency=IdempotencyMode.REQUIRED,
)
```

CI/启动必须校验 Tool policy 覆盖、read_only 一致性、写 Tool 的 audit/idempotency、高风险 approval
和 REST method 匹配。

## 15. Principal、授权、审批、审计

Principal 是 Host 验证后传入 Contexture 的请求事实，区分实际 `subject` 和连接应用 `client_id`，并
携带受控 issuer/scopes/claims。客户端自报 principal header 不能成为身份。

授权分三层：

```text
Capability 授权：能否执行 workitem.create        → Application Policy
资源授权：能否操作 project://alpha 下的对象       → Application Use Case
Domain 规则：WorkItem 当前是否允许 accept          → Domain
```

Agent Host 对写 Tool 弹出的确认只是客户端控制。业务审批必须验证并消费可信 Approval Receipt；参数
`approved=true` 不构成审批。

写审计与业务写入应处于同一事务或可靠 Outbox 中，记录 actor、client、capability、target、request/
idempotency/correlation ID、approval、outcome 和变更摘要，不记录 raw token、secret 或不必要正文。

## 16. Persistence、Unit of Work 和 Authority

一个物理 SQLite/Object DB 可以承载多个模块，但每张表或 collection 必须有唯一模块 owner；只有 owner
Adapter 可以写；其他模块禁止跨表 SQL；migration 按 owner 模块归档；connection/UoW 位于 Platform；
row 到 Domain 的映射位于 owner Adapter。

一个同步 Command 对本地状态只有一个 authoritative Unit of Work。Repository 不得各自偷偷 commit。

每类事实必须标记为：

| 分类 | 含义 |
|---|---|
| OC authority | OC 拥有并保存业务事实 |
| External authority | 外部系统拥有，OC 通过 Adapter 操作 |
| Projection | 可从 authority 重建，优化查询或交互 |
| Observation | 有时效观测，不是期望或业务权威 |

禁止模糊双权威和长期 dual-write。

## 17. 外部副作用、Outbox 和幂等

数据库事务中禁止等待 Prefect、Kanboard、Hermes、网络 server 或不受控本地工具完成。

```text
Command transaction
├── 修改本地 Domain
├── 写 Outbox
└── commit

Outbox worker
├── 调外部 Adapter
├── 记录 correlation/result
├── 成功 ack
└── 失败重试或转人工
```

Outbox consumer 必须幂等。确实需要同步外部确认的操作也应先持久化 intent/operation，再执行并收敛
结果；不能把一次网络调用假装成原子事务。

## 18. Execution Process Manager

Execution 持久化 execution/workitem/task ref、state、attempt、runner、lease、external run correlation、
checkpoint、HITL、recovery decision、retry 和 audit refs。

```text
requested → scheduled → claimed → running → succeeded
                                  │
                                  ├→ waiting_human → running
                                  ├→ suspect → recovering → running/blocked/failed
                                  └→ canceled
```

每个 transition 定义前置状态、幂等 key、本地事务、外部副作用、retry、补偿、不可逆点和人工恢复。

Prefect 拥有 Flow Run 运行事实；OC Execution 拥有业务执行状态。两者通过 correlation 和 reconciliation
对齐。Prefect 不可访问不能直接解释为 run 已死。

## 19. Cockpit 接收者投影

当前 Cockpit snapshot 没有独立 store、event consumer 或 checkpoint，因此不建立虚假的 Python
`read_models` 层。Panel 通过 `http_api` 调用各 Module 的 consumer-neutral Query，在
`cockpit/panel/src/snapshot` 完成并行获取、fail-soft、新鲜度和页面 DTO 投影。

如果未来读侧拥有独立 projection store、checkpoint、重建流程和最终一致性 SLA，再建立正式的
projection module；它只能消费公开 Event/Query，不能写源业务事实。

## 20. Platform、Kernel 和 Channels

### 20.1 Platform

```text
platform/
├── persistence/        database · unit_of_work · transaction · migration runner
├── messaging/          outbox · inbox · dispatcher · event bus
├── invocation/         context · authorization · approval · idempotency · audit
├── observability/      logging · tracing · metrics
├── local_tools/        process · shell · sandbox
└── workers/            outbox · projection · reconciliation
```

Platform 提供技术机制，不拥有业务语义，也不能反向 import 模块。

### 20.2 Kernel

```text
kernel/
├── ids.py
├── time.py
├── errors.py
├── events.py
├── result.py
└── invocation.py
```

Kernel 只放稳定 ref/ID、Clock、通用错误 envelope、Event/Invocation metadata 和无业务词汇 Result。
禁止放业务 Domain、万能 Repository、Contexture Tool、外部 SDK、`utils.py` 或无 owner service。

### 20.3 Channels

`OCChannels` 是 Contexture 生命周期句柄和组合根入口，不是公共 Service Locator。它只暴露模块级 API：

```python
self.channels.services.workitem.create(...)
self.channels.services.execution.claim(...)
```

禁止 Tool 访问 `workitem_repository / prefect_client / kanboard_client`。测试可注入 Fake Module API 或
Fake Port，不要求启动完整服务器。

### 20.4 顶层 `tools/` 不是应用层

顶层 `tools/` 只容纳开发者、CI、构建和一次性迁移工具。它可以调用 OC App 的公开 API 或 Bootstrap
组合根，但生产依赖方向永远不能反过来：

```text
developer / CI → tools → bootstrap / module API
production host → bootstrap → application → port ← adapter
```

以下内容禁止放入 `tools/`：常驻 HTTP 服务、Compose entrypoint、cron/worker、领域政策、正式 Storage
写入责任。`oc_app`、`distribution`、`ops` 和 `external` 的运行时代码禁止 import `tools.*`，Compose 与
lifecycle 脚本也禁止执行 `/one-creator/tools/...`。生产 CLI、worker、telemetry 协议入口统一放在
`oc_app/hosts/`；具体文件、网络和供应商实现放对应模块 `adapters/`。

## 21. 错误和可观测性

Application 公开稳定错误族：ValidationFailure、NotFound、Conflict、Forbidden、ApprovalRequired、
DependencyUnavailable、OperationInProgress、OperationFailed。Adapter 将 SQLite/HTTP/Prefect 异常翻译
成 Port 错误，Domain 错误由 Application 映射，外部 SDK 异常不能穿透 Tool。

REST 映射为稳定 problem JSON/HTTP status；MCP 返回适合 Agent 恢复的结构化事实。两边事实一致，
表现可以不同。

所有入口共享 request、principal、capability、target、UoW、event 和 external run correlation。指标覆盖
Tool 延迟/错误、授权拒绝、CAS/idempotent replay、Outbox backlog、Execution state age、projection lag
和依赖健康。日志禁止记录 token、secret 和不必要正文。

## 22. 测试策略

1. **Domain test**：纯内存验证状态机、不变量、Value Object 和 Event；
2. **Application test**：Fake Port 验证用例、政策、UoW、Outbox、失败和恢复；
3. **Adapter contract test**：同一契约验证 Memory/ObjectDB Repository 和外部 Adapter；
4. **Capability test**：编译、schema、read_only、ref、policy、API-only import；
5. **双 Surface test**：同一 Tool 经 MCP/REST 得到相同业务和权限事实；
6. **Journey test**：覆盖 Goal → Project → Intent → WorkItem → Plan → Execution → HITL → Complete →
   Artifact → Accept → Memory，以及崩溃、重放和依赖不可用。

## 23. Architecture Fitness Functions

CI 必须检查：

### 23.1 Import

1. Domain 不 import Contexture、Application、Adapter、Platform；
2. Application 不 import 具体 Adapter；
3. Capability 只 import 对应 Module API；
4. Host 不 import Repository/Module Adapter；
5. 跨模块只 import `modules/<name>/api`；
6. Platform 不 import 业务模块；
7. Module API 不反向 import Application 实现；
8. 模块依赖图无环。
9. 任何生产代码或部署命令都不依赖顶层 `tools/`。

### 23.2 Contexture

1. Application 可编译且 import/compile 零业务 I/O；
2. ref 唯一稳定；
3. 每个 Tool 有 policy；
4. 每个 REST Route 指向真实 Tool；
5. method 和 read_only 匹配；
6. MCP 与 REST 共用一个 Runtime/Index。

### 23.3 数据

1. 每张表/文件 truth 有唯一 owner；
2. 非 owner 禁止直接 SQL；
3. migration 位于 owner 模块；
4. 外部副作用不在本地长事务中；
5. Outbox consumer 幂等；
6. 写用例明确 CAS/idempotency。

## 24. 明确不采用

1. 第二套 Cockpit business gateway；
2. 任意 Tool ref 的 REST invoke endpoint；
3. 把 Role 当权限角色或业务聚合；
4. 用 Skill 替代服务端 Workflow；
5. Tool 直接访问 Repository；
6. Application 直接 import Prefect/Kanboard/Hermes；
7. 全局 Repository、Manager、Service 或 `utils` 垃圾场；
8. 为目录对称制造无意义 DDD 类型；
9. 长期 dual-write；
10. 把 schema/data migration 与代码分层迁移强绑；
11. 为未来微服务提前引入网络；
12. 从现有目录位置反推目标 owner。

## 25. 开始清旧账前的四张清单

### 25.1 Capability inventory

每个现有 Tool/REST/machine endpoint 记录当前 ref/route、目标 Capability、Module API、Command/Query、
read/write、principal/scope/approval/audit、消费者、parity test 和删除条件。

### 25.2 Fact authority inventory

每类事实记录 owner、authority、writer、readers、transaction/CAS、projection、backup/recovery 和冲突收敛。

### 25.3 Module dependency map

记录所有公开同步 Query、Command 和 Integration Event，证明依赖图无环。

### 25.4 Migration disposition

每个旧目录或资产只能选择：

```text
keep       已符合目标边界
refactor   owner 正确，内部依赖需治理
move       owner 错误，迁入目标模块
archive    只保留历史价值，不进入运行包
delete     无消费者、重复或已替代
```

临时兼容 Adapter 必须有 owner、消费者、删除条件和验收测试，禁止永久 `legacy/` 垃圾场。

## 26. 目标架构验收

迁移完成必须同时满足：

1. Contexture Application 编译通过，Capability 按细分领域平铺；
2. MCP Capability 和 REST Adapter 调用同一个 Module API 对象图；
3. 所有业务 Host endpoint 只调用 Module API；
4. 模块采用 `api / application / domain / adapters` 或批准的简单折叠形态；
5. Capability 只导入对应 Module API；
6. Module API 是唯一跨模块入口且依赖无环；
7. 所有写 Tool 有 authorization、approval、audit、idempotency 声明；
8. 每类业务事实有唯一 owner 和 authority；
9. WorkExecution Controller 不再持有完整调度、恢复和外部系统编排；
10. Cockpit 聚合使用 read model 或领域 Query，不在 HTTP 层现场跨系统拼接；
11. Repository、Prefect、Kanboard、Hermes、filesystem 只通过 Adapter 进入；
12. 外部副作用具备 intent、幂等、重试和恢复语义；
13. Domain、Application、Adapter、Capability、双 Surface 和 Journey 测试齐全；
14. 旧入口、旧资产和一次性迁移工具按 disposition 清理完成；
15. `docs/design/` 已按实际落地形态更新，本文随后退役。

## 27. 参考依据

- Contexture 应用、双 Host 和身份边界：
  [`Contexture/README.md`](https://github.com/CarterShi01/contexture-mcp/blob/master/README.md)、
  [`multiple-host-surfaces`](https://github.com/CarterShi01/contexture-mcp/blob/master/docs/06-multiple-host-surfaces-plan.md)、
  [`identity-is-the-frameworks-permission-is-not`](https://github.com/CarterShi01/contexture-mcp/blob/master/docs/adr/011-identity-is-the-frameworks-permission-is-not.md)；
- Alistair Cockburn，*Hexagonal Architecture*；
- Microsoft，*Designing a DDD-oriented microservice*；
- Martin Fowler，*CQRS*；
- AWS Prescriptive Guidance，*Transactional Outbox pattern*；
- Spring Modulith，*Verifying Application Module Structure*。

本地设计约束优先于参考材料；参考材料解释模式来源，不替代本文的具体决定。
