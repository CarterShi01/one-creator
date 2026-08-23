# `oc_app` 目标架构设计

> **终态更新（2026-08-23）：**最终 Review 已决定完整退役并删除 `brain-mcp/`、`domain/` 和
> `agent-profile/`，并补充 WorkExecution、Runner、Schedule、Account、Records、Conversation、Provider
> 的最终归属。后续实施以
> [`final-architecture-migration-cleanup-execution-plan.md`](final-architecture-migration-cleanup-execution-plan.md)
> 为准；本文未冲突的 Domain-first 分层、数据 authority 和 Contexture 建模原则继续有效。

> **状态：设计已达成共识，尚未实施。** 本文是迁移期间的目标架构规格，不是当前实现说明；
> 当前代码事实仍以源码、测试、`.gen/domain-surfaces.v2.json` 与 `docs/design/` 为准。
>
> **配套执行文档：**[`contexture-oc-app-migration-program.md`](contexture-oc-app-migration-program.md)。
> **起点交接：**[`../handoff/2026-08-22-contexture-domain-migration-planning/001-dev-brief.md`](../handoff/2026-08-22-contexture-domain-migration-planning/001-dev-brief.md)。
>
> **最重要的实施解释：**迁移不是把现有一级目录整体搬进 `oc_app/`，也不是给旧
> Manager 套一层 Contexture。每个旧功能都必须按目标职责重新识别、拆分和归类，再落到
> Controller、Model、Use Case、Repository/Adapter 或仍留在 `oc_app` 之外的正确位置。

---

## 0. 决策摘要

1. 新的 Contexture 业务应用使用仓根一级目录 **`oc_app/`**。
2. `oc_app` 是 one-creator 最主要的业务应用组成部分，但不是整个 one-creator；`storage/`、
   `cockpit/`、`runner/`、`distribution/`、`external/`、基础设施交付等继续是平级组成部分。
3. 迁移期采用新旧并存：旧一级目录继续运行，新实现进入 `oc_app/`；只有新链完成真实请求、
   数据、安全与消费者验证后，旧链才按能力逐项退出。
4. `oc_app` 采用 **Domain-first, Layer-second**：一级先按业务领域聚合，领域内部再按
   `controllers / models / use_cases / infrastructure` 分层。
5. 保留 `use_cases/` 这个明确层名。它承载一个业务动作的应用级协调，位于 Contexture
   Controller 与业务 Model/Repository 之间，但不拥有核心业务规则。
6. 11 个业务领域默认都是 Application 的平级根 Role。Project、Project Intent、WorkItem
   在业务上有引用和归属，不因此形成 Role 的父子树。
7. Project Intent 和 WorkItem 不是 Project Role 持有的业务对象；它们有自己的 truth、
   Model、Repository/Adapter、Controller 与生命周期。
8. 领域对象之间通过稳定 ID/ref 建立关系。Contexture Index 只索引 Controller ref，不承担
   业务对象索引或外键职责。
9. 顶层 `storage/` 保留并继续负责逻辑存储位到物理位置、托管、备份与恢复；Domain Repository
   负责业务查询、事务、CAS、幂等和对象重建。两者不是替代关系。
10. 不在 `oc_app` 内建立 `views/`：系统级 MVC 的最终 View 是外部 Agent Host、Cockpit、IDE。
    Host-facing Resource/Prompt 放在 `publications/`；业务读取投影按其 owner 放在 Model、
    Repository 或 Adapter 中。

## 1. 范围与非目标

### 1.1 `oc_app` 拥有

- one-creator 的 Contexture Application 声明与 Channels 组合；
- 业务 Role、Skill、Tool；
- 11 个领域的业务模型、领域规则、领域 Repository 契约；
- 每个领域的应用用例；
- 连接 Object DB、YAML、文件树、外部服务的业务 Adapter；
- 跨领域 approval、audit、principal、scope、visibility 策略接缝；
- Contexture Prompt/Resource 的 host-facing 发布声明；
- 迁移期必要且有明确退役条件的 compatibility adapters。

### 1.2 `oc_app` 不拥有

- Agent Host、Chat UI、Cockpit Web UI；
- Runner 的调度循环、Hand driver、工作区进程管理；
- Storage Catalog、物理路径分配、备份与恢复；
- Distribution 的多目标安装、bundle、render/apply；
- `external/` 中独立部署的第三方服务、gateway 或 connector；
- Infra 的 Docker build、compose、deploy 脚本；
- Contexture 框架自己的 ControllerManager、Index、Disclosure 和 MCP Surface；
- 通过复制旧 `domain/` 得到的第二套 Citizen/Manager/reflector/schema framework。

判据不是“当前文件在哪”，而是“谁拥有这项事实与生命周期”。例如：

- `infra/core/*.yaml` 的业务读取与模型可以进入 `oc_app/domains/infra`；
- `infra/build/`、`infra/compose/`、`infra/deploy/` 仍属于 one-creator 的基础设施交付面；
- Project 文档读取 Adapter 可进入 Project Domain，但文档治理工具不因此全部变成 Project Tool；
- Notebook truth 继续留在外部/文件系统，`oc_app` 只拥有协议、用例和 Adapter。

## 2. 两个同时成立的架构尺度

### 2.1 系统级 MVC

```text
View         Agent Host / Chat UI / IDE / Cockpit
Controller   Contexture Application + Role / Skill / Tool + 路由与披露
Model        one-creator 领域对象、规则、Repository、数据库或外部 truth
```

Contexture 是 Controller Framework。Role、Skill、Tool 都属于 Controller；Tool 只是其中可由
程序确定执行的一种 action。业务数据实例不是 Role，Repository 与持久化在 MVC 的宏观尺度属于
Model 一侧。

### 2.2 `oc_app` 内部依赖尺度

```text
Contexture Controller
        │
        ▼
     Use Case
        │
        ├────────► Domain Model
        │                │
        └────────► Repository Port
                         ▲
                         │ implements
                  Infrastructure Adapter
                         │
                         ▼
               Persistence / Storage / External truth
```

MVC 回答“谁呈现、谁控制、谁拥有业务事实”；内部分层回答“代码依赖朝哪里走”。两者不冲突。

## 3. 仓根目标布局

```text
one-creator/
├── oc_app/                         # 新的 Contexture 业务应用
│   ├── __init__.py
│   ├── app.py                      # 唯一惰性 Contexture 声明
│   ├── channels.py                 # 运行时依赖与生命周期
│   ├── domains/                    # 11 个平级业务领域
│   ├── use_cases/                  # 仅真正跨领域、无单域 owner 的应用用例
│   ├── policies/                   # approval/audit/scope/visibility 等横切闸
│   ├── persistence/                # 共享 DB 机械能力
│   ├── publications/               # Prompt/Resource 的第二地址
│   ├── compat/                     # 迁移期适配，必须有删除期限
│   └── tests/                      # Application 级与真实 gateway 测试
│
├── storage/                        # 物理托管、备份、恢复；保持平级
├── cockpit/                        # 人的 View
├── runner/                         # 自动执行与 Hand driver
├── distribution/                   # 多目标安装与分发
├── external/                       # 独立外部服务/connector
├── infra/                          # 构建、部署、运行基础设施
├── brain-mcp/                      # 迁移期旧入口；完成后按剩余责任收缩/退役
└── 现有领域一级目录...              # 迁移期保留，逐能力退出
```

`oc_app` 不能命名为 `contexture`：那会与依赖包名发生导入遮蔽。`oc_app` 也不能被理解为仓库
根的替代品；它只拥有业务应用这一部分。

## 4. `oc_app` 内部完整布局

```text
oc_app/
├── __init__.py                     # 只公开 app；不得触发 I/O
├── app.py                          # Contexture(name="one-creator", roots=...)
├── channels.py                     # Repository/Adapter/Policy 生命周期装配
│
├── domains/
│   ├── activity/
│   ├── architecture/
│   ├── desk/
│   ├── goal/
│   ├── infra/
│   ├── memory/
│   ├── notebook/
│   ├── project/
│   ├── project_intent/
│   ├── team/
│   └── workitem/
│
├── use_cases/
│   ├── work_lifecycle/
│   ├── project_governance/
│   └── ...                         # 只有无法诚实归属单域的流程才出现
│
├── policies/
│   ├── approval.py
│   ├── audit.py
│   ├── principal.py
│   ├── scope.py
│   └── visibility.py
│
├── persistence/
│   ├── object_db.py                # 连接、事务、schema version
│   ├── unit_of_work.py
│   └── migrations/                 # 仅真正共享的 DB migration
│
├── publications/
│   ├── prompts.py
│   └── resources.py
│
├── compat/
│   ├── legacy_brain.py
│   ├── legacy_bus.py
│   └── routing.py
│
└── tests/
    ├── test_app_compile.py
    ├── test_mcp_stdio.py
    ├── test_mcp_http.py
    ├── test_cross_domain_policies.py
    └── test_legacy_parity.py
```

目录是职责边界，不要求一开始就建立所有空文件。只有真实责任出现时才创建对应模块；禁止为了
对称生成没有使用者的 framework skeleton。

## 5. 领域内部统一形状

每个领域使用以下标准形状：

```text
oc_app/domains/<domain>/
├── __init__.py                     # 领域公开边界；默认只导出 Role/factory
├── controllers/
│   ├── role.py
│   ├── skills/
│   └── tools/
├── models/
│   ├── entities.py
│   ├── values.py
│   ├── rules.py
│   └── repository.py               # 领域侧 Repository Protocol
├── use_cases/
│   ├── queries.py
│   ├── commands.py
│   └── <明确业务动作>.py
├── infrastructure/
│   ├── repository.py               # Protocol 的具体实现
│   ├── adapters.py
│   └── legacy.py                    # 仅迁移期；可选
└── tests/
```

简单领域可以合并文件，例如只有一个 `queries.py`；复杂领域按业务动作继续拆分。目录名固定，文件
是否拆分由复杂度决定。

### 5.1 `controllers/`

只放 Contexture Controller 声明：

- `role.py`：责任边界、instructions、直接成员；
- `skills/`：需要模型阅读证据、权衡、判断、按步骤调用 Tool 的方法；
- `tools/`：typed input、read-only/write 分类、调用 Use Case、翻译稳定业务错误。

Controller 不得：

- 拼 SQL 或物理路径；
- 实现 CAS/幂等/事务；
- 复制业务字段校验；
- 自建审批、审计、路由和 schema compiler；
- 直接 import 具体 Repository 实现。

### 5.2 `models/`

这是 MVC 的业务 M，包含：

- Entity、Value Object、稳定业务引用；
- 一个值或一个聚合内部即可判断的不变量；
- 状态迁移方法；
- 领域错误；
- Repository Protocol 和领域查询结果形状。

`models/` 不得 import：

- `contexture`；
- `oc_app.controllers`；
- `oc_app.persistence` 或顶层 `storage`；
- SQLite、HTTP SDK、MCP SDK；
- 旧 `domain.Citizen/Manager/Field/OperationSpec`。

允许 Pydantic 或等价的普通类型系统作为值形状实现，但它不能重新长成 one-creator 特有的领域
元框架。

### 5.3 `use_cases/`

Use Case 是一次完整的应用动作，负责协调而不拥有核心业务规则。例如：

```text
AssignGoalToProject
  读取 Project
  确认 Goal 存在且可引用
  调用 Project.assign_goal(goal_ref)
  在事务中保存 Project
  记录审计结果
```

它可以：

- 调用一个或多个 Model、Repository Port、Policy；
- 管理用例级事务边界；
- 协调跨对象读取与保存；
- 组装返回 DTO；
- 对一个业务动作建立幂等入口。

它不可以：

- 接受 MCP/Contexture 特有 request object；
- 返回 Host 专有 payload；
- 把实体应拥有的状态机和不变量搬成 transaction script；
- 选择物理存储路径；
- 成为含糊的 helpers/services 杂物箱。

即使一个 Tool 当前只调用一个 Use Case，也保留这一层。理由不是增加转发，而是固定 Controller 与
业务应用的依赖边界，使同一 Use Case 可以被 Contexture Tool、bus adapter、定时任务或测试通过同一
语义入口调用。简单 Use Case 可以是一个短函数，不要求一律创建 class hierarchy。

### 5.4 `infrastructure/`

实现领域所需的 driven adapters：

- Object DB Repository；
- YAML declaration Repository；
- 文件树/Markdown Adapter；
- 外部 Project Intent/Notebook Adapter；
- legacy implementation adapter。

它知道外部格式和错误，但不决定业务策略。Adapter 必须把外部错误翻译为领域可理解的错误族，
不能让 SQLite/HTTP/文件系统异常泄漏到 Controller。

### 5.5 `tests/`

测试与生产边界同构：

- Model 不变量测试；
- Repository contract 测试；
- Use Case orchestration 测试；
- Controller schema/ref/read-only 测试；
- 真实 Application binding/gateway 测试；
- legacy/new differential 测试。

只直接调用 Tool 或 Repository 的测试不能单独证明迁移完成。

## 6. 依赖方向与机器闸

允许的主依赖：

```text
app.py ─────────────► domain controllers
app.py ─────────────► publications
channels.py ────────► infrastructure implementations

controllers ───────► use_cases
use_cases ─────────► models
use_cases ─────────► repository protocols
use_cases ─────────► policies
infrastructure ────► models/repository protocols
infrastructure ────► persistence / storage API / external SDK
```

禁止的依赖：

```text
models          -X-> controllers/contexture/infrastructure
use_cases       -X-> Contexture/MCP concrete types
controllers     -X-> SQLite/storage physical paths
domain A model  -X-> domain B concrete repository
storage         -X-> Project/Goal/WorkItem business types
compat          -X-> 成为新功能的永久入口
```

实施时必须新增静态 layering test，至少检查上述 import 方向和 `compat/` 被生产新代码反向依赖的情况。

## 7. Application、Channels 与生命周期

### 7.1 `app.py`

目标声明：

```text
Contexture(name="one-creator")
  roots = (
    ActivityRole,
    ArchitectureRole,
    DeskRole,
    GoalRole,
    InfraRole,
    MemoryRole,
    NotebookRole,
    ProjectRole,
    ProjectIntentRole,
    TeamRole,
    WorkItemRole,
  )
  channels = OneCreatorChannels
  prompts/resources = publications 中的指针
```

顺序只影响稳定输出时必须固定，不表达业务层级。

惰性不变量：

- import `oc_app` 不连接数据库、不扫描文件、不读网络；
- 构造 `app` 不实例化业务节点和 Channels；
- Contexture build 时才构造独立 Controller 森林；
- Channels `open()` 才建立外部连接；
- 每次 build 不共享 Controller 实例；
- Application 的 Controller 表面不随数据库实例数量变化。

### 7.2 `channels.py`

Channels 是运行时依赖容器和生命周期 owner，不是 service locator。它提供显式、typed 的：

- 各领域 Repository；
- Storage API；
- Project Intent、Notebook 等外部 client；
- principal/request context；
- approval/audit/policy gateway；
- clock/id allocator；
- transaction/unit-of-work factory。

Controller/Use Case 不通过字符串向 Channels 随意取对象。每个依赖必须在构造或 typed property 上可见。

## 8. Role、Skill、Tool 和业务对象

### 8.1 Role 的组合语义

Role 表示责任与导航组合：进入这个责任分支后，主要继续使用它拥有的 Skill/Tool/child Role。
它不是目录、数据表、外键或业务实例容器。

默认只有以下关系：

```text
Application
├── ProjectRole
├── ProjectIntentRole
├── WorkItemRole
├── GoalRole
├── TeamRole
└── ...其余平级 Role
```

只有同时满足以下条件才允许 child Role：

1. 它是稳定的责任分支，不是数据实例；
2. 进入后大多数任务不再需要同级兄弟能力；
3. child 能显著降低披露噪声；
4. 使用路径和测试证明多一次导航值得；
5. 不是为了复刻旧目录嵌套。

### 8.2 Skill

Skill 负责模型执行的方法：阅读哪些证据、怎样判断、何时调用哪些 Tool、什么情况下停止或请求确认。
例如 Goal attention review、Project chain review、Project Intent 演进评审。

Skill 可以通过完整 ref 使用其他平级 Role 的 Tool，这叫横向引用，不叫所有权。

### 8.3 Tool

Tool 是程序可确定执行的 Controller action。其签名是 agent 输入 schema 的唯一来源。Tool 的职责固定为：

```text
typed input → 调用 Use Case → 稳定结果/错误
```

读 Tool 和写 Tool 必须准确标记；写操作不能因 legacy 入口绕过 Contexture read/write 门。

### 8.4 业务对象关系

领域对象一律用稳定 ref/ID 建关系：

```text
Project.area_ref               → Area
Project.goal_refs[]            → Goal
ProjectIntent.project_ref      → Project
WorkItem.project_ref           → Project
WorkItem.goal_refs[]           → Goal
WorkItem planner/hand refs     → Team/Infra identity
```

原则：

- 同一聚合内、与 owner 同生共死的小对象才使用组合；
- 跨领域对象默认保存 ref，不保存活对象引用；
- 引用存在性、当前状态和跨记录约束由 Use Case + Repository 权威检查；
- Model 可以检查 ref 的语法和值形状；
- 不把业务 ref 注册进 Contexture Index。

## 9. Project 领域完整示例

### 9.1 目标目录

```text
oc_app/domains/project/
├── __init__.py
├── controllers/
│   ├── role.py
│   ├── skills/
│   │   └── review_project_chain.py
│   └── tools/
│       ├── queries.py
│       ├── commands.py
│       └── lifecycle.py
├── models/
│   ├── project.py
│   ├── components.py
│   ├── context.py
│   ├── refs.py
│   ├── rules.py
│   └── repository.py
├── use_cases/
│   ├── queries.py
│   ├── upsert_project.py
│   ├── update_components.py
│   ├── update_context.py
│   ├── change_lifecycle.py
│   └── review_material.py
├── infrastructure/
│   ├── objectdb_repository.py
│   ├── document_reader.py
│   └── legacy_repository.py
└── tests/
```

### 9.2 Project Controller

`ProjectRole` 直接拥有：

- 查询 Tool：list/get project、读取 context/session/document；
- 命令 Tool：upsert、update components、update context；
- 生命周期 Tool：pause、resume、archive；
- `ReviewProjectChain` Skill。

它不拥有 `ProjectIntentRole` 或 `WorkItemRole`。Review Skill 如需 Goal/WorkItem 证据，通过完整 Tool ref
横向使用。

### 9.3 Project Model

Project 只拥有：

- 项目标识、标题、描述、owner/membership、status、revision；
- 单值 `area_ref`；
- 多值 `goal_refs`；
- Project 自己是否启用 workitem/intent/memory/documents 能力的 component 声明；
- Project 自己的 context configuration；
- exposure 单向变化、状态变化、组件闭集等业务不变量。

Project 不拥有：

- Goal/Area 实例或配额；
- Project Intent 图节点；
- WorkItem 的目标、验收、台账、执行状态；
- Memory/Project document 正文；
- Runner lease、card graph、Hand driver。

### 9.4 Project Use Cases

以 `UpsertProject` 为例：

1. 校验 typed command；
2. 通过 Goal Repository 确认 `area_ref` 与 `goal_refs`；
3. 读取现有 Project 与 revision；
4. 调用 Project Model 合并允许修改的字段；
5. Repository 在事务中执行 CAS；
6. Audit Policy 记录统一审计事实；
7. 返回稳定 result DTO。

以 `ReviewProjectChain` 为例：

1. `review_material.py` 确定性 join Project、Area、Goal、WorkItem 摘要；
2. Tool 返回证据材料；
3. Skill 指导模型判断 broken links、错配、风险和建议；
4. Skill 本身不写 Project；若要修改，必须显式调用写 Tool 并通过 approval。

### 9.5 Project Intent 与 WorkItem

它们分别位于：

```text
oc_app/domains/project_intent/
oc_app/domains/workitem/
```

Project 的 `components` 可以声明某项目启用这些能力，但这只是 feature availability；它不改变
两个领域的 ownership，也不让它们成为 Project Model 的组合子对象。

## 10. 11 个领域的目标形状

| Domain | Root Role | Model/truth 形状 | Controller 重点 | Infrastructure 重点 |
|---|---|---|---|---|
| Goal | `GoalRole` | Area/Goal/Focus，Object DB | attention review Skill；查询与 CAS Tool | Object DB Repository |
| Project | `ProjectRole` | Project identity/membership/components/context | chain review Skill；查询、命令、生命周期 Tool | Object DB + document reader |
| Project Intent | `ProjectIntentRole` | 项目内规范图，外部 truth | graph evolution Skill；query/validate/dream packet/写 Tool | external graph Adapter |
| WorkItem | `WorkItemRole` | 目标、验收、状态、ledger、runtime binding | work lifecycle Skills；create/update/append/amend/transition Tool | Object DB + Work Unit/Backlog adapters |
| Team | `TeamRole` | Role/Resource/YAML declarations | roster/surface/resource Tool；团队选择/评审 Skill | YAML Repository + routing/read adapters |
| Infra | `InfraRole` | Machine/Hand/Component/Expectation/Procedure declarations | graph query Tool；基础设施判断 Skill | YAML Repository；build/deploy 留域外 |
| Architecture | `ArchitectureRole` | 只读系统模型与 join 规则 | map/locate/impact Tool | declaration/view Adapter；零写口 |
| Activity | `ActivityRole` | 运行态观测，不是期望 truth | beat/scan/dismiss/query Tool | Object DB + probe Adapter |
| Desk | `DeskRole` | principal-owned 文件树 | list/stat/read/write/move/trash/restore Tool | Storage-backed FileSpace Adapter |
| Memory | `MemoryRole` | global/project/work-unit/ledger 正文 | list/read/append/open/deposit Tool | Storage-backed Markdown Repository |
| Notebook | `NotebookRole` | 外部 federated Markdown authority | list/search/read/capture Tool | external Notebook Adapter |

表中的目标只是责任分型；最终 Tool 数量和名称必须以迁移 mapping ledger 逐项核对旧行为后冻结，不能
从本表直接生成代码。

## 11. Storage、Persistence 与 Repository

### 11.1 分层关系

```text
Use Case
   ↓ domain semantics
Repository Protocol
   ↓ implementation
Domain Infrastructure Repository
   ↓ mechanical persistence
oc_app/persistence
   ↓ logical location / custody
top-level storage API
   ↓
SQLite / YAML / file tree / external provider
```

### 11.2 顶层 `storage/`

继续负责：

- `storage://...` 逻辑位解析；
- 物理根与路径边界；
- custody role；
- 备份、snapshot、恢复；
- secret policy；
- normal-read 与 recovery-only 区分。

它不知道 Project/Goal/WorkItem 业务语义，不做权限判断和事务业务规则。

### 11.3 `oc_app/persistence/`

只负责共享机械能力：

- Object DB connection/session；
- transaction/unit of work；
- schema version 与 migration runner；
- SQLite error 和锁重试的低层归一化。

它不提供 `save_any_object()` 之类万能业务接口，不拥有表到领域对象的语义映射。

### 11.4 Domain Repository

例如 `ProjectRepository` 负责：

- `get/list/save` Project；
- Project 表与 row/document mapping；
- CAS、幂等与项目级查询；
- 同一事务需要的当前状态检查；
- 把底层错误翻译成 `ProjectNotFound/ProjectConflict`。

Repository 不能决定审批、调用者 visibility 或 Host 披露策略；这些在 Policy/Use Case 层。

## 12. 横切策略

### 12.1 Approval

写 Tool 只声明“需要哪种 approval”，统一 Policy Gateway 必须在进入 Use Case 的写事务之前验证真实
回执。只把 approval 参数记进 audit 而不验证，不算审批。

### 12.2 Audit

Contexture Tool、legacy MCP、bus、Cockpit、定时任务如果触发同一 Use Case，必须通过同一个 audit
入口。审计包围 Use Case，而不是只包围某一种 transport。

### 12.3 Principal、Scope、Visibility

- Principal 是每请求事实，由 Host/gateway 注入；
- Scope 是 Use Case 的授权输入，不能由客户端任意声明后直接相信；
- Visibility 在 Repository query 前形成约束，避免先读出再裁剪；
- Model 不保存当前 request principal；
- Storage 不决定业务授权。

### 12.4 事务、CAS、幂等

- 一个业务写动作只有一个 authoritative transaction；
- CAS 比较与写在同一事务；
- create/request-id 与 append identity 的幂等语义不得在迁移中降级；
- 外部系统不支持事务时由 Adapter 暴露真实能力，Use Case 定义补偿/失败语义，不能伪装原子。

## 13. Resource、Prompt 与 View

### 13.1 Resource

Resource 是 host-facing 稳定地址，不拥有第二份内容。内容必须先存在于一个只读 Tool/查询能力中，
Resource 再指向它。

当前旧系统存在大量参数化 URI template。Contexture 当前 Resource 是否足以表达这些地址必须逐项验证：

- 能直接表达：建立 Resource 指针；
- 不能表达：保留 typed read Tool 作为能力，并把“参数化 Resource”记录为 Contexture/组合层决策门；
- 禁止在单个领域复制一套动态 Resource router。

### 13.2 Prompt

Prompt 是面向人的高价值入口，指向既有 Role/Skill/Tool，不复制业务说明和执行逻辑。

### 13.3 为什么没有 `views/`

外部 Host/Cockpit 才是系统 MVC 的 View。若业务需要 read model，使用准确名称：

- `models/projections.py`：领域拥有、可重算的读取模型；
- `infrastructure/*_reader.py`：外部读取 Adapter；
- `publications/`：Host-facing Resource/Prompt。

不建立含义混杂的 `oc_app/views/`。

## 14. 跨领域 Use Case

优先把 Use Case 放在拥有最终业务结果的领域中。只有一个动作同时改变多个领域，且任何单一领域都不能
诚实拥有它时，才进入 `oc_app/use_cases/`。

每个跨域 Use Case 必须声明：

- initiating Controller owner；
- 读取和写入的 Repository；
- 事务边界或补偿策略；
- approval/audit/scope；
- 幂等 key；
- 部分失败语义；
- 是否同步或通过 domain event。

`oc_app/use_cases/` 不得成为从旧 `brain-mcp/usecases/` 原样搬来的目录。旧文件必须逐个拆解：真正的
业务协调保留；transport、路径、进程、bus polling、MCP payload 等分别回到 Adapter、Runner 或兼容层。

## 15. 不同 truth 形状的实现规则

### 15.1 SQLite 事务型

Goal、Project、WorkItem：Model + Repository Protocol + Object DB Repository。优先保持现有表和落盘
字节，代码架构迁移与 schema/data migration 分开。

### 15.2 外部图/系统

Project Intent、Notebook：Model 表达应用接受的业务形状和规则；Adapter 持有外部协议、重试、错误
翻译和能力限制。外部系统仍是 authority。

### 15.3 YAML 声明型

Team、Infra、Architecture：人工维护的声明不因进入 `oc_app` 就搬进 SQLite。Repository 读取并验证
声明；写能力只在业务确实允许的领域出现。Architecture 保持零写口。

### 15.4 文件内容型

Desk、Memory：Repository/Adapter 通过顶层 Storage API 获取逻辑位置，处理 ETag/CAS、原子写和内容
预算；Use Case 处理 owner/scope/audit；Model 表达 URI/ref 与请求形状。

### 15.5 运行态观测型

Activity：只记录 observation，陈旧即 unknown；不能反向成为 Infra 期望 truth。probe/service 的进程
调度留在 `oc_app` 外，写入 Use Case 和 Repository 进入 `oc_app`。

## 16. Compatibility 的规则

`compat/` 只允许三类代码：

1. 旧调用名到新 Use Case 的参数/结果翻译；
2. 新 Repository 到旧实现的临时 Adapter；
3. 能力级路由开关和 shadow-read compare。

每个 compatibility item 必须同时记录：owner、引入阶段、命中的旧消费者、删除条件、最迟删除波次。

禁止：

- 在 compat 中实现新业务规则；
- legacy fallback 吞掉新链错误；
- 同一写操作长期 dual-write；
- 新代码反向依赖 legacy Manager/Citizen 类型；
- 迁移完成后以“可能还有人用”为由无限保留。

## 17. 架构不变量

实施必须把以下规则变成测试或静态闸：

1. `oc_app` import 零 I/O。
2. 11 个领域是平级 root Role；业务实例不进入 Controller 树。
3. Tool signature 是 Contexture schema 唯一来源。
4. Model 不依赖 Contexture、MCP、SQLite、Storage 物理路径。
5. Tool 不直接操作 DB/文件/HTTP。
6. Use Case 不含核心实体不变量，不依赖 transport 类型。
7. Repository 不做 approval/visibility 决策。
8. Storage 不理解业务类型，Domain 不拼物理路径。
9. 所有写入口汇合到同一 Use Case + Policy + Audit 路径。
10. 每个业务写只有一个 authoritative writer，不长期 dual-write。
11. 所有跨域关系存稳定 ref，Repository 在需要时做实时权威检查。
12. Resource/Prompt 不复制 Tool/Skill 的业务内容。
13. `compat/` 中每项都有机器可查的删除条件。
14. 新的共享抽象至少由两个已经迁移且通过生产链验证的领域证明。
15. 旧功能未进入 mapping ledger 或没有验收证据时，禁止删除。

## 18. 已知框架/组合层决策门

以下问题不得由第一个领域私自实现：

| 问题 | 临时边界 | 终态决策门 |
|---|---|---|
| live enum | Tool 类型表达静态形状，Repository 权威拒绝不存在引用 | 是否扩展 Contexture Binding |
| 参数化 Resource | 使用 typed read Tool，不复制 router | Contexture Resource 能力或明确取消旧 URI |
| approval 回执 | 写 cutover 前必须有统一 fail-closed gate | Host/gateway/Application Policy 的唯一 owner |
| audit | Use Case 周围统一记录 | 事件 schema、失败审计、bus 收敛 |
| 实例级 context compile | 保留在应用组合/Host 策略 | 不进入静态 Role 树 |
| visibility/scope | 每请求 Policy + Repository query constraint | 统一身份事实来源 |
| 跨 Repository 事务 | 能同库则 Unit of Work；外部则显式补偿 | 不伪装分布式原子事务 |

## 19. 设计完成标准

实现最终状态必须能证明：

- `oc_app` 是可独立 build/check/list/call/serve 的惰性 Contexture Application；
- 11 个领域均有明确 Controller/Model/Use Case/Infrastructure 边界；
- Project、Project Intent、WorkItem 为平级 Role 和平级业务领域，通过 ref 协作；
- Storage、Persistence、Repository 三层没有职责重叠；
- legacy MCP、bus、Cockpit、Runner 等消费者通过统一 Use Case 语义进入新链或明确留在应用之外；
- 业务行为、数据兼容、事务、CAS、幂等、权限、approval、audit 均有生产 binding 级证据；
- 旧 `domain/`、Manager、reflector、DomainSurface 与 Brain 注册链只在所有映射项完成后删除；
- 迁移完成时把已实施终态回写到 `docs/design/`，本文随后按文档生命周期退役。

## 20. 设计依据

- Contexture 系统级 MVC：`/home/claude-user/workspace/Contexture/docs/05-controller-framework-and-mvc.md`
- Contexture Application 用户模型：`/home/claude-user/workspace/Contexture/docs/03-application-user-model.md`
- Contexture oc-goal 实验：`/home/claude-user/workspace/Contexture/docs/case-studies/oc-goal/`
- 当前领域 catalog：`.gen/domain-surfaces.v2.json`
- 当前 Citizen 实现审计：`docs/research/citizen-line-audit-2026-08.md`
- Storage 当前边界：`docs/design/1-storage/storage.md`
- 领域当前设计：`docs/design/2-citizens/`

组织方式借鉴的是成熟框架共同演进出的“业务模块优先、模块内部再分层”，不是照搬某一框架的目录：

- Rails MVC：[Action Controller Overview](https://guides.rubyonrails.org/action_controller_overview.html)
- Django Applications：[Applications](https://docs.djangoproject.com/en/3.2/ref/applications/)
- Spring Modulith：[Application Modules](https://docs.spring.io/spring-modulith/reference/fundamentals.html)
- Application Service 的职责：[Microsoft Tactical DDD](https://learn.microsoft.com/en-ca/azure/architecture/microservices/model/tactical-ddd)
