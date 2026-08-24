# `oc_app` 完整迁移规格与执行计划

> **终态更新（2026-08-23）：**最终 Review 已决定完整退役并删除 `brain-mcp/`、`domain/` 和
> `agent-profile/`，不保留 Brain Host/Gateway 兼容壳；WorkExecution、Runner、Schedule、Account、
> Records 等边界也已进一步确定。后续实施以
> [`final-architecture-migration-cleanup-execution-plan.md`](final-architecture-migration-cleanup-execution-plan.md)
> 为主计划。本文未冲突的能力盘点、基线方法和测试证据继续有效。

> **状态：迁移实施中；本文件仍是完成门槛，而非已完成声明。** 基线为 2026-08-22 的
> `one-creator@3942d860`、`Contexture@ff8f443`；实施 Session 必须重新记录实际 SHA、工作区状态和
> catalog digest，不能把本文的日期基线当成未来事实。
>
> **现行边界更正（2026-08-22）：**ADR-0072 已经退役 Git bus，跨域主路是私有 tailnet
> 隧道。本文中任何把 bus 列为现役消费者或待迁移宿主的历史表述，都应读作“历史 bus
> 代码/仍待收敛的隧道 ingress”；不得据此恢复、迁移或保留 bus。
>
> **目标设计：**[`contexture-oc-app-target-architecture.md`](contexture-oc-app-target-architecture.md)。
> **起点交接：**[`../handoff/2026-08-22-contexture-domain-migration-planning/001-dev-brief.md`](../handoff/2026-08-22-contexture-domain-migration-planning/001-dev-brief.md)。
>
> **迁移总原则：这不是平移。** 不允许把 `goal/`、`project/`、`brain-mcp/domains/*` 或
> `brain-mcp/usecases/*` 原样搬到 `oc_app/` 后宣称完成。必须先以功能为单位恢复真实语义，再按
> `controllers / models / use_cases / infrastructure` 重新拆分、合并和归属。一个旧文件可以拆到多个
> 新位置；多个旧文件也可以收敛到一个 Use Case。文件路径相似度不是验收项，业务语义完整性才是。

---

## 0. 迁移目标与完成定义

完成后：

1. 仓根存在独立 `oc_app/`，是 one-creator 的 Contexture Application，而不是整个仓库。
2. 11 个领域均作为平级 root Role 进入同一个惰性 Application。
3. 每个领域的 Controller、Model、Use Case、Repository/Adapter 有清楚边界。
4. 旧 53 个 catalog operation、28 个 Resource、18 个对象形状均有逐项去向和证据。
5. catalog 之外的 Brain MCP 手写工具、私有隧道 ingress、Cockpit、Runner、脚本消费者也全部入账；已退役 bus 只作为删除/历史代码核查对象。
6. 同一业务能力从所有入口汇合到同一个 Use Case、Policy、Audit、Repository 语义路径。
7. 现有数据 authority、表、落盘字节、CAS、幂等和外部 truth 不因代码重组发生静默变化。
8. Contexture 固定 gateway 的协议变化有旧→新映射和消费者迁移，不以“框架变了”掩盖能力丢失。
9. 每个能力有可独立验证、切换、观察和回滚的绿点。
10. 只有在全量账本归零、真实 Host E2E 通过并度过观察窗后，旧 Citizen/Manager/reflector/
    DomainSurface/Brain 注册链才删除。

“代码能 import”“单元测试通过”“新 Tool 能直接调用”都不是单独的完成证明。

## 1. 不可违反的迁移纪律

### 1.1 先建账，再动代码

任何实现提交之前，必须建立机器可读迁移台账。未入账的旧入口不允许删除；发现漏项时先补台账、补基线，
不能顺手处理后继续。

### 1.2 逐能力纵切，不按目录横搬

一个能力的最小完整切片包括：

```text
旧入口与消费者
  → 目标 Tool/Skill/Resource
  → Use Case
  → Model/Repository
  → truth
  → Policy/Audit
  → 生产 binding/gateway
  → 回归与回滚
```

不允许先把所有 Model 搬完、再把所有 Manager 搬完、最后才发现入口或安全语义对不上。

### 1.3 每一刻只有一个 authoritative writer

允许 shadow read + compare，不允许无明确原子协议的 dual-write。写切换以单个 capability 为单位：

- 切换前：所有入口仍写旧 authoritative path；
- 切换提交：所有入口路由到新 Use Case；
- 切换后：旧入口若暂存，只能做参数翻译并调用新 Use Case；
- 回滚：整体路由回旧 writer；
- 禁止一半入口写旧 Manager、一半入口写新 Repository。

### 1.4 代码架构迁移与数据 schema 迁移分开

优先让新 Repository 兼容现有 SQLite 表、YAML、文件树和外部 Adapter。若确需改 schema：

1. 单独设计 data migration；
2. 先备份与 restore drill；
3. 明确 forward/backward compatibility；
4. 独立提交与回滚点；
5. 不能与 Controller/Model 重组混在一个不可归因提交里。

### 1.5 不修饰缺失的证明

测试因环境缺失而跳过、旧 baseline 本来就红、外部系统不可用，都必须记录为未证明。不得把“与旧 baseline
一样红”写成新架构已经正确；它只能证明没有增加已知失败。

### 1.6 不复制旧框架

迁移终态禁止出现以下本地副本：

- Citizen/Field/Manager 元框架；
- decorator reflector/registration chain；
- 第二份 Tool JSON schema；
- operation context/store registry；
- DomainSurface compiler 作为 Contexture Controller 的替代品；
- 每个领域私建 approval/audit/router。

## 2. 两本迁移账

### 2.1 领域账

来源：`.gen/domain-surfaces.v2.json`、领域源码、领域测试。当前已知基线：

| 项目 | 数量 |
|---|---:|
| Domain | 11 |
| catalog operation | 53 |
| Resource | 28 |
| 对象形状 | 18（17 Citizen + Focus Document） |

### 2.2 全应用公开面账

领域 catalog 不是整个 Brain MCP。2026-08-19 审计曾记录 catalog 之外约 89 个手写工具；该数字会漂移，
实施时必须从真实 server registration、surface registry、persona、MCP `tools/list`、Prompt/Resource、
Cockpit route、bus applier、Runner/cron/CLI 重新生成。

全应用账必须把每个入口分类为：

| 分类 | 目标 |
|---|---|
| 业务领域能力 | 进入某个 Domain Controller/Use Case |
| 真正跨域业务流程 | 进入 `oc_app/use_cases/`，由一个 Controller owner 发起 |
| Contexture 框架能力 | 使用 Contexture 自带 gateway，不搬入业务域 |
| View/Cockpit 能力 | 留在 `cockpit/`，调用 `oc_app` |
| Runner/Hand 能力 | 留在 `runner/`，调用业务 Use Case/接口 |
| Distribution 能力 | 留在 `distribution/` |
| Storage/backup 能力 | 留在 `storage/` |
| Infra build/deploy | 留在 `infra/` |
| 旧重复 plumbing | 有证据后删除 |

## 3. Migration ledger：完成判定的唯一账本

实施 Wave 0 必须新增机器可读 ledger；建议路径：

```text
docs/work/wi_contexture-oc-app-migration/
├── capabilities.yaml
├── consumers.yaml
├── persistence.yaml
├── policies.yaml
└── baselines/
    ├── domain-surfaces.v2.json
    ├── mcp-tools-list.json
    ├── mcp-resources-list.json
    ├── mcp-prompts-list.json
    └── behavior/
```

`docs/work/wi_contexture-oc-app-migration/` 是临时迁移工件，迁移完成后把最终契约收进正常测试，台账归档或删除，不成为第二套
运行时 registry。

### 3.1 每个 capability 必填字段

```yaml
legacy_id:
legacy_kind: operation | resource | handwritten-tool | bus | cli | http | cron
legacy_entrypoints: []
legacy_consumers: []
owner_domain:
truth:
read_or_write:
approval:
principal_scope_visibility:
transaction_cas_idempotency:
target_controller:
target_use_case:
target_model:
target_repository_or_adapter:
protocol_change:
behavior_fixtures: []
cutover_route:
rollback_route:
deletion_targets: []
status:
evidence: []
```

### 3.2 状态机

```text
discovered
  → characterized
  → target-approved
  → implemented
  → repository-contract-green
  → application-call-green
  → shadow-read-green（读能力）
  → cutover-ready
  → cutover
  → production-observed
  → consumers-migrated
  → legacy-deleted
  → complete
```

写能力没有 `shadow-write-green`。需要比对时，在同一份冻结输入/数据库副本上分别运行旧新实现，不能同时
写生产 truth。

### 3.3 归零规则

以下查询任一非空，迁移不得完成：

- 没有 target 的 legacy capability；
- 没有消费者结论的入口；
- 没有 Policy 结论的写能力；
- 没有 CAS/幂等结论的写能力；
- cutover 后仍直接调用旧 Manager/Store 的生产调用点；
- deletion target 已删除但没有 production evidence；
- `compat/` 中没有 expiry 的 item；
- 新 Tool/Resource 没有对应旧能力或明确新需求来源。

## 4. Wave 0：冻结事实基线

### 4.1 进入条件

```bash
git status --short --branch
git log -1 --oneline
git -C /home/claude-user/workspace/Contexture status --short
git -C /home/claude-user/workspace/Contexture log -1 --oneline
```

要求：

- 识别并保留所有用户改动；
- Contexture 基线至少包含 `ff8f443`；
- 记录 Python/uv/Contexture/依赖版本；
- 不在基线提交中修改业务代码。

### 4.2 冻结机器清单

必须保存并计算 digest：

- `.gen/domain-surfaces.v2.json`；
- 当前 `tools/list`、`resources/list`、`prompts/list`；
- persona/disclosure catalog；
- Brain surface/client manifests；
- DB schema、`PRAGMA user_version`、表/索引/trigger 清单；
- Storage Catalog/layout；
- YAML schema 与生成 views/contracts；
- HTTP/Cockpit/bus/cron/CLI 入口清单。

### 4.3 冻结行为基线

每个 capability 至少记录：

- 成功请求/响应；
- 参数边界与未知字段；
- not-found/conflict/invalid-transition；
- principal/scope/visibility；
- approval 缺失、无效、有效；
- audit 成功与失败记录；
- CAS stale revision；
- create/append 重放；
- 资源读取与 byte budget；
- 外部 Adapter 不可用；
- bus/Cockpit 与 MCP 是否经过同一语义。

响应可以规范化时间戳和随机 ID，但规范化规则必须入库，不能人工目测“差不多”。

### 4.4 消费者反查

对 operation 名、URI scheme、Manager 类、表名、环境变量分别全仓 `rg`，并把调用点分类：

- production direct caller；
- registration/wiring；
- generated output；
- test/fixture；
- active docs；
- history/archive；
- external deployment/config。

只有前五类需要迁移或更新；history/ADR 不改正文。

### 4.5 退出门

- 11 个 Domain 全部入账；
- 53 operation、28 Resource、18 object shape 数量对上；
- catalog 外所有公开面已生成清单；
- 每个生产入口有 owner；
- 所有现有测试按 PASS/FAIL/SKIP 和原因冻结；
- 无代码架构改动。

## 5. 当前 11 域的完整 operation 基线与目标分类

以下是规划起点，不替代实施时 ledger。`Tool` 表示确定性动作；`Skill material` 表示程序提供证据，Skill
指导模型判断；最终名称需通过 Contexture ref 编译和消费者 mapping 冻结。

### 5.1 Activity

| 旧 operation | 目标 | 关键语义 |
|---|---|---|
| `beat` | write Tool + `record_beat` Use Case | authenticated principal、upsert observation |
| `scan` | write Tool + `record_scan` Use Case | machine session inventory |
| `dismiss` | write Tool + `dismiss_sighting` Use Case | append identity 幂等 |
| `query` | read Tool + query Use Case | observation 陈旧为 unknown |

旧源：`activity/model.py`、`activity/manager.py`、`activity/probe/`、Object DB 表。probe service/timer 留在
`activity/` 或 infra/service 面，调用新 Use Case；不能把进程调度塞进 Role。

### 5.2 Architecture

| 旧 operation | 目标 | 关键语义 |
|---|---|---|
| `map` | read Tool | 六轴全景 join |
| `locate` | read Tool | 稳定定位，不猜测 |
| `impact` | read Tool | 一跳影响面 |

Architecture 保持零写口。当前声明和生成 view 由 Adapter 读取；不把 whole-system projection 变为第二 truth。

### 5.3 Desk

| 旧 operation | 目标 | 关键语义 |
|---|---|---|
| `mkdir` | write Tool | principal-owned 路径、安全边界 |
| `move` | write Tool | ETag/CAS |
| `restore` | write Tool | trash identity |
| `trash` | write Tool | 可恢复删除、ETag |
| `write` | write Tool | upsert file、byte/path policy |

旧 `DeskManager` 还有 list/stat/read，虽不在 operation 列表，也必须作为 read Tool 入账。Repository/Adapter
只能通过顶层 Storage API 解析 `storage://desk.files`。

### 5.4 Goal

| 旧 operation | 目标 | 关键语义 |
|---|---|---|
| `area-upsert` | write Tool + Use Case | 新 Area paused/0 budget；active budget 总和 |
| `context-update` | write Tool + Use Case | CAS、ContextConfig |
| `focus-update` | write Tool + Use Case | 单例、空更新拒绝、revision |
| `review` | evidence Tool + ReviewAttention Skill | join 确定，结论由模型判断 |
| `upsert` | write Tool + Use Case | active Area 外键、human-owned status |

同时以 oc-goal 已证明的读 Tool 为起点：list/get Area/Goal、current focus、object shapes。旧 7 个 URI 必须
逐项决定保留为 Resource、改由 typed Tool 替代或有意退役，并迁移消费者。

### 5.5 Infra

| 旧 operation | 目标 | 关键语义 |
|---|---|---|
| `query` | read Tool + 可选判断 Skill | type graph/traverse/procedure gaps，服务器 join、模型判断 |

`infra/core/*.yaml` 的模型与读取进入 Domain；`infra/build/compose/deploy` 不迁入 `oc_app`。Infra declaration
是否可写必须另立需求，不能从旧 Manager 缺少 write 推断出通用 YAML editor。

### 5.6 Memory

| 旧 operation | 目标 | 关键语义 |
|---|---|---|
| `doc-write` | write Tool + Use Case | workitem scope、文档 upsert |
| `ingest-adr` | write Tool 或跨域 Use Case | human approval、ADR 内容归属核对 |
| `learn-deposit` | write Tool/跨域 Use Case | workitem scope、reflux/learning 归属 |
| `unit-open` | write Tool + Use Case | Work Unit 建立，幂等 |
| `write` | write Tool + Use Case | human approval、append note |

旧 `MemoryManager.list/read/append` 和两个 Resource 同样入账。四个 storage truth 位分别保持 scope，不能把
Memory 整体误放进 Project。

### 5.7 Notebook

| 旧 operation | 目标 | 关键语义 |
|---|---|---|
| `capture` | write Tool + Use Case | authenticated principal、external effect |

旧 list/search/read 与 `notebook://{path}` 进入读 Tool/Resource mapping。Notebook 外部 authority、Vault
配置、Git/Markdown 错误全部留在 Adapter。

### 5.8 Project

| 旧 operation | 目标 | 关键语义 |
|---|---|---|
| `archive` | lifecycle Tool + Use Case | CAS、单向退出、approval |
| `components-update` | command Tool + Use Case | 组件闭集、CAS |
| `context-update` | command Tool + Use Case | ContextConfig、CAS |
| `pause` | lifecycle Tool + Use Case | CAS、approval |
| `resume` | lifecycle Tool + Use Case | CAS、approval |
| `review` | evidence Tool + Project review Skill | Project→Area→Goal/WorkItem evidence |
| `upsert` | command Tool + Use Case | area 单值、goals refs、exposure 保护 |

另有 5 个 read Resource 对应的读能力：index、project、context、document、session。全部进入 queries Use Case；
Resource 只是可能的第二地址。

### 5.9 Project Intent

| 旧 operation | 目标 | 关键语义 |
|---|---|---|
| `get` | read Tool | full ref 单节点读取 |
| `query` | read Tool | bounded subgraph，depth 0..8 |
| `validate` | read Tool | 只报告，不修复 |
| `ask-context` | read/compile Tool | 确定性 context material |
| `dream` | read/compile Tool + evolution Skill | DreamPacket 确定性构造；模型形成 proposal，不自动写 |
| `create` | write Tool | request-id 幂等、derived ID |
| `patch` | write Tool | CAS、字段边界 |
| `set-links` | write Tool | 图边约束、环/引用校验 |
| `accept` | lifecycle Tool | CAS、approval |
| `reject` | lifecycle Tool | CAS、approval |
| `archive` | lifecycle Tool | CAS、approval |
| `supersede` | lifecycle Tool | replacement ref 同次落盘 |

两个旧 Resource（graph/node）分别映射到查询 Tool 或可表达的 Resource。Project Intent Role 与 Project Role
平级；`project_ref` 是业务引用，不是 Controller composition。

### 5.10 Team

| 旧 operation | 目标 | 关键语义 |
|---|---|---|
| `role-upsert` | write Tool + Use Case | YAML/声明写、approval、fail-closed validator |
| `resource-upsert` | write Tool + Use Case | YAML/声明写、approval、fail-closed validator |

5 个旧 Resource 对应 roster/role/surface/scoped-surface/resources read Tools。Team routing、profile ask、usage、
eval、reference、governance 必须逐文件判断：业务 Model/Skill、应用 Use Case、Distribution material、离线治理
和参考资料不能整体搬进同一目录。

### 5.11 WorkItem

| 旧 operation | 目标 | 关键语义 |
|---|---|---|
| `create` | command Tool + Use Case | create-only、request-id 幂等、人确认 |
| `update` | command Tool + Use Case | CAS、禁止修改 ledger/status |
| `accept` | lifecycle Tool + Use Case | 状态与验收证据原子写 |
| `cancel` | lifecycle Tool + Use Case | active→canceled、CAS |
| `ledger-append` | command Tool + Use Case | append-only、identity 去重、no-op 不 bump |
| `ledger-ack` | command Tool + Use Case | amend 限定字段、no-op 不写 |
| `record-planner` | internal Tool/Use Case | trusted principal/workitem scope |
| `bind-runtime` | internal Tool/Use Case | binding 三方一致性 |

5 个旧 Resource 对应 workitem/context/board/work-unit/artifact reads。WorkItem 只拥有业务工作事实；Backlog
正文、lease/run event、Runner driver 分别留在其 owner，并通过明确 Port/Use Case 协作。

### 5.12 18 个对象形状的初始去向

| Domain | 旧对象形状 | 目标 |
|---|---|---|
| Activity | `AgentNode`、`MachineActivity` | 普通 observation Models；陈旧度规则进入 Model/Query Use Case |
| Architecture | `Axis`、`EdgeRel`、`NodeKind` | 普通只读 Models；声明/生成图由 Adapter 提供 |
| Goal | `Area`、`Goal`、`Focus` | 普通 Models；Focus 保留单例与 revision/CAS 语义 |
| Infra | `Machine`、`Hand`、`Component`、`Expectation`、`Procedure` | 普通声明 Models；YAML Repository 负责重建 |
| Project | `Project` | 普通 Project Model；跨域字段只保存 ref |
| Project Intent | `ProjectIntent` | 普通图节点 Model；外部 Adapter 保持 authority |
| Team | `Role`、`Resource` | 普通 Team Models；不要与 Contexture Role/Resource 类型混用 |
| WorkItem | `WorkItem` | 普通聚合 Model；ledger/status/binding 不变量保留 |

Desk、Memory、Notebook 当前 catalog 没有 ObjectSurface，不表示没有 Model：它们仍需要 URI/ref、请求值、
内容 metadata 和错误类型；只是不能为了数量对称虚构持久化 Entity。

## 6. 28 个 Resource 的逐项初始账

下表中的“候选”不是自动保留承诺。参数化 URI 若 Contexture 当前不能等价发布，必须保留读能力、记录协议
变化并迁移消费者，不能伪造第二套 Resource router。

| Domain | 旧 URI | 目标候选 |
|---|---|---|
| Desk | `desk://{principal}/{path}` | typed `read_desk_entry` Tool；Resource 能力决策门 |
| Goal | `area://index` | `list_areas` Tool，可选静态 Resource |
| Goal | `area://{area}` | `get_area` Tool；参数化 Resource 决策门 |
| Goal | `goal://index` | `list_goals` Tool，可选静态 Resource |
| Goal | `goal://{goal}` | `get_goal` Tool；参数化 Resource 决策门 |
| Goal | `goal://focus` | `current_focus` 无参只读 Tool + Resource |
| Goal | `goal://{goal}/context` | typed context Tool |
| Goal | `goal://{goal}/session` | typed session Tool；确认是否仍是业务必要面 |
| Memory | `memory://global/{name}` | typed read Tool；founder policy |
| Memory | `memory://project/{project}` | typed read Tool；project scope |
| Notebook | `notebook://{path}` | typed read Tool；参数化 Resource 决策门 |
| Project | `project://index` | list Tool，可选静态 Resource |
| Project | `project://{project}` | get Tool |
| Project | `project://{project}/context` | get context Tool |
| Project | `repo://{project}/{path}` | document read Tool |
| Project | `project://{project}/session` | session Tool；确认 owner/必要性 |
| Project Intent | `project-intent://{project}` | graph Tool |
| Project Intent | `project-intent://{project}/{node}` | node Tool |
| Team | `team://roster` | roster Tool，可选静态 Resource |
| Team | `team://roster/{role}` | role Tool |
| Team | `team://surface/{project}` | surface Tool |
| Team | `team://surface/{project}/{scope}` | scoped surface Tool |
| Team | `team://resources/{project}/{hand}` | resources Tool |
| WorkItem | `workitem://{project}/{workitem}` | get WorkItem Tool；当前 catalog status 仍需核对 |
| WorkItem | `workitem://{project}/{workitem}/context` | context Tool |
| WorkItem | `board://{project}/mine` | board query Tool |
| WorkItem | `work://{project}/{path}` | Work Unit read Tool |
| WorkItem | `artifact://{workitem}/{artifact}` | artifact read Tool |

## 7. 语义重新组织算法

每个旧函数、类、脚本、声明必须逐个执行以下判断；不能以当前目录为单位跳过。

### 7.1 第一步：找 truth 与 owner

回答：

- 它读写的权威事实是什么？
- 哪个业务对象/流程拥有这条事实？
- 它只是投影、缓存、恢复证据还是 authority？
- 它是否其实属于 Runner/Storage/Distribution/View，而不是 `oc_app`？

### 7.2 第二步：拆行为

把一个旧方法内部拆成：

- typed boundary；
- 应用协调；
- 单值/聚合业务规则；
- 跨记录/事务规则；
- persistence mechanics；
- transport/错误呈现；
- policy/audit；
- 生成/投影。

### 7.3 第三步：落目标位置

| 旧代码片段真实责任 | 目标位置 |
|---|---|
| Role summary/instructions | `controllers/role.py` |
| 模型执行步骤与判断方法 | `controllers/skills/` |
| typed deterministic endpoint | `controllers/tools/` |
| 一次业务动作协调 | `use_cases/` |
| 实体、值、不变量、状态机 | `models/` |
| Repository contract | `models/repository.py` |
| SQL/row mapping/CAS implementation | `infrastructure/*repository.py` |
| 外部 API/文件/YAML Adapter | `infrastructure/` |
| DB connection/transaction mechanics | `oc_app/persistence/` |
| approval/audit/scope/visibility | `oc_app/policies/` |
| Prompt/Resource 指针 | `oc_app/publications/` |
| Host/Cockpit rendering | `cockpit/` |
| Runner/cron/process loop | `runner/` 或当前正确 owner |
| backup/path/custody | `storage/` |
| target install/render/apply | `distribution/` |
| legacy name/protocol translation | `oc_app/compat/` |

### 7.4 第四步：明确删除与保留

每个旧文件只能有四种结论：

1. 全部重构进入新边界，旧文件删除；
2. 拆分后部分进入 `oc_app`、部分留在平级系统；
3. 保留为 outside-oc-app component，但调用新业务入口；
4. 证明是重复/死代码后删除。

禁止“先全部复制，之后再整理”。复制会立即产生双真相和双修复点。

## 8. Wave 1：建立 `oc_app` 组合与迁移护栏

### 8.1 内容

- 建最小 package、`app.py`、`channels.py`、`policies/`、`persistence/`、`compat/`；
- 只建立必要目录，不批量生成 11 套空模板；
- 接入 Contexture Application loader；
- 建 import-zero-I/O、build independence、layering tests；
- 建 ledger validator、coverage/count gate、compat expiry gate；
- 建真实 `contexture check/list/call` 与 stdio MCP smoke fixture；
- 此时不切任何生产业务能力。

### 8.2 退出门

- 空业务 Application 可惰性导入和编译；
- Channels check 不 open 外部连接；
- ledger 对当前全部 legacy surface 覆盖为 100%；
- 新旧生产行为未变化；
- 单独提交。

## 9. Wave 2：Goal 生产样本

oc-goal 已证明目标形状，但它位于 Contexture case study，不等于 one-creator 已迁移。生产迁移仍需重新走账。

### 9.1 目标

- 把普通 Area/Goal/Focus Model 放入 `oc_app/domains/goal/models`；
- 把 CAS/active budget/foreign key 放进 Goal Repository；
- 每个写动作建立 Use Case；
- 建 GoalRole、ReviewAttention Skill、读写 Tools；
- 复用现有 Object DB 表，不改 schema；
- 建旧入口→新 Use Case compat；
- MCP 与 bus/Cockpit 所有 Goal 写汇合到新 policy/audit 路径。

### 9.2 不允许

- 复制 case study seed/DDL 后另建生产库；
- 保留 `goal/manager.py` 与新 Repository 同时写；
- 因 oc-goal 当前 Resource 只有两个就静默删除旧 7 个 URI；
- 把 dynamic Area enum 伪装为已解决。

### 9.3 退出门

- Model/Repository/Use Case/Controller 四层测试全绿；
- 对 production-compatible DB snapshot 做旧新 differential；
- CAS 并发、active budget、Focus、ContextConfig、human-owned 字段行为等价；
- 旧所有入口已改为调用新 Use Case；
- 真实 Host discover→open→invoke/read；
- 观察窗完成后才删除 Goal Citizen/Manager/reflector wiring。

## 10. Wave 3：Project family，按三个平级域依次迁移

Project family 是复杂度最高的一组，但不得一次性大爆炸。顺序固定为 Project → Project Intent → WorkItem；
每个域完成独立切换和绿点后才进入下一个。

### 10.1 Project

#### 源码分类

| 当前内容 | 目标 |
|---|---|
| `project/model.py` | 重写为普通 `models/project.py`，保留不变量，不保留 Citizen |
| `project/components.py` | `models/components.py` |
| `project/context.py` | Project context Model/规则；实例级 compile 留应用组合层 |
| `project/manager.py` typed boundary | Tool + Use Cases + Repository rules，按职责拆分 |
| `project/declarations.py` | 判断是 legacy declaration Adapter 还是可删除投影 |
| `project/views/gen_projects.py` | 若仍有消费者，作为 read projection Adapter；不自动搬 |
| `project/governance/*` | 证据生成进 Use Case，模型判断进 Skill，离线治理留域外 |
| `project/documents/*` | document reader Adapter 与文档治理/install 分开；install 留 Distribution/Project docs owner |
| `brain-mcp/app/project_resources_api.py` | 新 Tool/Resource 或 compat protocol adapter |
| `brain-mcp/domains/project/*` | 逐个判 Model/Adapter/Use Case/旧重复，不整体搬 |

#### 必须保住

- area 单值必填；
- goal refs 多值；
- exposure 不可被普通 upsert 修改；
- component 闭集与默认；
- active/paused/archived 状态语义；
- CAS；
- member/visibility；
- context 与 components 不混；
- 5 个读面背后的业务能力。

#### 切换顺序

1. 读 Repository + list/get differential；
2. context/document/session reads；
3. review material + Skill；
4. upsert；
5. components/context updates；
6. pause/resume；
7. archive；
8. 全消费者迁移与旧 Project Manager 删除。

高风险 lifecycle 最后切，且 `hidden` 的历史语义必须先得到产品决定。

### 10.2 Project Intent

#### 源码分类

| 当前内容 | 目标 |
|---|---|
| `project/intent/model.py` | 普通图 Model/values/rules |
| `project/intent/manager.py` | queries/commands/lifecycle Use Cases + Tools |
| `project/intent/governance/dream.py` | 确定性 DreamPacket 生成进入 Use Case；模型方法进入 Skill |
| 当前 store/allocator/project ports | typed Repository/Adapter/Clock/ID ports |
| `brain-mcp/app/project_intent_api.py` | Controller/compat adapter |
| `brain-mcp/domains/project_intent/*` | 外部 graph Adapter 或删除重复 |

#### 必须保住

- 外部 truth authority；
- request-id 派生 ID 与幂等；
- project ref 存在性；
- graph kinds/states/edges/refinement rules；
- CAS；
- set-links 图完整性；
- accepted/rejected/archived/superseded 状态与证据；
- query depth；
- Dream propose-only、绝不自动写；
- ask-context 与 dream 共用的确定性 evidence kernel。

#### 切换顺序

1. read/get/query/validate；
2. ask-context/dream material；
3. evolution Skill；
4. create/patch；
5. set-links；
6. lifecycle transitions；
7. 旧 API/cron/Skill 消费者迁移；
8. 旧 Manager/ports/wiring 删除。

### 10.3 WorkItem

这是最后切的高风险域，因为它连接业务事实、Work Unit、Backlog、lease、Runner、Hand 和多个内部 writer。

#### 源码分类

| 当前内容 | 目标 |
|---|---|
| `project/workitem/model.py` | 普通 WorkItem Model/values/rules |
| `project/workitem/manager.py` | 8 个 Use Case + Tool，事务规则进 Repository |
| `project/workitem/context.py` | WorkItem context Model；compile 留组合层 |
| `project/workitem/api.py` | compat/Adapter 或删除 |
| `project/workitem/compile/` | 若仍决定机器合同，留在正确 compile owner；不塞 Use Case |
| `project/workitem/templates/` | 继续是 Work Unit 文档模板，不是 Controller |
| `brain-mcp/domains/work/workitem_*` | 逐个合并为 Model/Repository/Use Case/Adapter；消除重复 object store/service |
| `brain-mcp/usecases/open_work.py`、`accept_work.py`、`abandon_work.py`、`harvest_work.py` | 分别合并进新 Use Case 或 app-level workflow，不原样搬 |
| Backlog/lease/runner modules | 保持独立 owner，通过 Port 连接 |

#### 必须保住

- create-only + request-id 幂等；
- active/accepted/canceled 状态机；
- accept 状态与证据原子落盘；
- ledger append identity 去重与 no-op 不 bump；
- ack amend 只能改 `acked`；
- planner/internal fields 只能由 trusted scope 写；
- binding_state/root_card_ref/error 一致性；
- project/goal refs；
- Work Unit、artifact、board 读取安全；
- Context 退役/收尾副作用；
- Runner/lease 不被误并进 WorkItem Model。

#### 切换顺序

1. get/context/work-unit/artifact reads；
2. board projection reads；
3. create；
4. update；
5. ledger append/ack；
6. planner/runtime internal writes；
7. cancel；
8. accept + harvest/retire side effects；
9. Runner/Cockpit/bus/CLI 全链回归；
10. 旧 WorkItem 多套 store/service/manager 收敛删除。

## 11. Wave 4：内容家族 Desk、Memory、Notebook

### 11.1 Desk

- 先迁 list/stat/read，再迁 write/mkdir/move/trash/restore；
- principal path、traversal、symlink、ETag、byte budget、trash restore 都要红绿例；
- Storage 继续决定物理位置；
- `brain-mcp/app/desk_api.py` 最终只剩 compat 或删除。

### 11.2 Memory

- 分别建 global/project/work-unit/ledger truth fixture，不能只测一种 URI；
- 先迁 list/read，再迁 append/doc-write/unit-open；
- `ingest-adr`、`learn-deposit` 先判断真正 owner：若跨 Records/Learning，放 app-level Use Case；
- 保持 workitem scope 与 founder global policy；
- 不把 Memory 当 Project 子 Role，也不搬入 Project 目录。

### 11.3 Notebook

- 用 fake federated notebook 跑 Repository contract；
- 用真实临时 Markdown/Git fixture 跑 Adapter；
- list/search/read/capture 全部覆盖；
- 外部失败、冲突、路径和内容预算有稳定错误；
- capture 是 external effect，切换前必须有幂等/失败重试结论。

### 11.4 Wave 退出门

- 三个 v1 `domain.yaml` 的全部能力已进入 typed Tool signature；
- 不再存在 legacy-untyped schema；
- 所有参数化 URI 都有协议结论和消费者迁移；
- 内容权限不是“URI 存在即可读”；
- 旧 v1 manifest/validator/registration 删除条件满足。

## 12. Wave 5：声明家族 Architecture、Infra、Team

### 12.1 Architecture 先行

只读、零写、可用固定 fixtures 验证。迁移 map/locate/impact 后，确认生成 system model 的 owner 和消费者；
旧 `architecture/manager.py` 删除，但 `architecture/core`/view 是否物理迁移由 truth ownership 决定。

### 12.2 Infra

迁移声明 Model/Repository/query Tool；probe/deploy/build/compose 不进入 Domain Controller。`query` 的确定性
图 join 与模型判断拆开：Tool 给 gaps/neighbours/instances，Skill 选择 procedure 或判断新需求。

### 12.3 Team

Team 最后，因为它同时涉及声明写、routing、Agent Profile、Distribution、Skills 资料、usage/eval/governance。

逐目录结论：

- `team/core`：Role/Resource Model truth；
- `team/manager.py`：读写 Use Cases + Tools；
- `team/resolver.py/catalog_api.py/api.py`：Repository/Adapter 或删除重复；
- `team/views`：读取投影，有消费者才保留；
- `team/governance/routing`：可能是 Skill evidence/application service，不机械内收；
- `team/eval`：离线验证，不是运行时 Use Case；
- `team/reference`：参考材料，不是 Model；
- `team/core/skills/*.md`：不能自动等同于 Contexture Skill；逐份判断谁执行、是否属于业务 Controller；
- Agent Profile/Distribution materialization 继续由各自系统拥有。

Team 写切换前必须先修复/取代当前 validator 在缺依赖时 fail-open 的行为。

## 13. Wave 6：Activity 与运行态入口收敛

Activity 放最后是因为它的写入者是 service/probe/runner，不只是人或 MCP。

步骤：

1. 迁 Model/Repository/query；
2. 迁 beat/scan/dismiss Use Cases；
3. 将 probe/service writer 改为调用新入口；
4. 核对 principal fallback，禁止未知身份回退 founder；
5. 验证陈旧 observation 为 unknown；
6. 验证 Activity 不反写 Infra declaration；
7. 切 MCP/cron/service；
8. 删除旧 Manager/wiring。

## 14. Wave 7：全应用 Use Case 和手写 Brain 面收敛

11 域完成不代表 Brain MCP 可以删除。必须逐项处理 `brain-mcp/usecases/` 和所有 hand-written surface。

### 14.1 现有 `brain-mcp/usecases/` 初始分类

| 旧文件 | 候选终态 |
|---|---|
| `open_work.py` | WorkItem create/open Use Case |
| `accept_work.py` | WorkItem accept Use Case |
| `abandon_work.py` | WorkItem cancel + execution cleanup workflow |
| `harvest_work.py` | Work completion/learning cross-domain Use Case |
| `plan_work.py` | app-level planning Use Case + Controller Skill/Tool |
| `pull_next.py` | Runner/dispatch application workflow，未必属于 `oc_app` Domain |
| `report_work.py` | execution/report workflow，拆业务状态与 transport |
| `respond_pending.py` | execution/approval response workflow |
| `deposit_learning.py` | Memory/Learning cross-domain Use Case |
| `declare.py` | legacy protocol adapter 或 Team Use Case |
| `onboard_user.py` | Identity/User Domain 或应用 Use Case；不硬塞现有 11 域 |
| `appliers.py` | bus Adapter + 各领域 Use Case dispatch；禁止继续直调 Manager |

这张表只给 investigation owner，不授权原样移动。每个文件都要拆 transport、process、git/bus、业务协调、
Repository 和 policy。

### 14.2 Brain MCP 退役/收缩门

- Contexture 替代的 discover/open/invoke 不再由 Brain 复制；
- 所有业务工具映射完成；
- bus/Cockpit/HTTP/CLI 不绕过新 Use Case；
- semantic catalog/self resources 等非业务能力有明确新 owner；
- identity/session/records/cron/execution 等未纳入 11 域的能力有保留或后续迁移决定；
- `brain-mcp` 最终剩余责任必须重新命名/文档化，不能只因主体搬走而留下万能壳。

### 14.3 旧 Citizen 反射的终态决定

**决定：删除旧 `domain/*` + `brain-mcp/kernel/boundary/citizen_reflect.py` 的运行时反射；不删除
Contexture 自己基于显式 Role/Tool 类型签名的 schema/manifest 能力。** 两者不能混为一谈。

旧 reflector 的职责是把 `Manager` 的方法、字段和 URI 装饰器自动投影成 MCP Tool/Resource。它在旧架构中
减少了重复声明，但代价是把“领域方法存在”误等同于“应公开为协议能力”：暴露、approval、principal、资源
visibility、Host channel 和 runtime port 的归属被藏在通用反射器与 Manager 元数据之间。这与 Contexture 的
显式 `Role → Tool → Use Case → Repository` 组合原则相冲突，也阻碍删除旧 Manager。

终态替换如下：

| 旧反射职责 | 终态 owner |
|---|---|
| Manager method → MCP Tool | `oc_app/domains/<domain>/controllers/role.py` 的显式 Tool；Host 仅作协议/认证/audit adapter |
| Manager read address → MCP Resource | 领域的显式 Resource adapter 或明确保留的 Host runtime Resource |
| Field/annotation → input schema | Contexture 的 Tool 签名与模型类型；schema snapshot/differential 是测试，不是运行时反射 |
| Manager metadata → discovery catalog | `oc_app/app.py` 的 Application composition 与 Contexture manifest |
| approval/principal/clock/runtime port 注入 | Host composition root 的 Channels/bridge；不得由领域方法反射猜出 |

因此，旧反射不得为新 Domain 新增调用点；新增能力一律写显式 Controller 和 Use Case。现有
`citizen_reflect` 只作为兼容层保留，按 Goal/Project/Project Intent/WorkItem 的切换顺序逐个归零。每个
替换必须先有旧新 wire/schema、成功/失败语义和 Storage 落盘差分证明；最后删除 reflector、旧 Manager
metadata、对应 tests 和 legacy registration。

### 14.4 一级公民目录的终态退役

`activity/`、`architecture/`、`desk/`、`goal/`、`memory/`、`notebook/`、`project/`、`team/` 等旧一级
公民目录不是终态容器。除 `infra/` 外，它们的业务源码最终迁入对应
`oc_app/domains/<domain>/{models,use_cases,controllers,infrastructure}`，旧目录应可删除。

删除目录不等于删除其中当前混放的 truth。迁移时必须把每一项分别安置：版本化声明进入
`oc_app/persistence/declarations/<domain>` 或其受 Storage Catalog 管理的等价位置；Object DB 继续由领域
Repository 管理；Notebook Vault 等外部 authority 由 Adapter 持有 locator；Runner、Backlog、cron、identity、
Cockpit、Provider 等非公民能力仍留在其 owner。任何一个旧一级目录只能在它的代码、truth、消费者和
兼容/reflector 引用全部归零后删除，禁止只迁 Python 文件而遗留 YAML、资源 URI 或运行时配置。

## 15. 单个 capability 的标准 14 步

任何 capability 都按以下顺序落地；不能合并省略：

1. **登记**：补 ledger、owner、truth、消费者、安全、旧源码。
2. **表征**：建立成功与失败 fixtures，跑旧链并冻结。
3. **设计归属**：明确 Controller/Use Case/Model/Repository/Adapter；review 通过。
4. **Model**：实现普通模型与纯不变量，红绿例。
5. **Repository contract**：用 fake/in-memory 和真实 backend 各跑同一契约。
6. **Use Case**：实现业务协调、事务、Policy、Audit；不接 Contexture。
7. **Controller**：实现 Role/Skill/Tool typed boundary；schema 只从签名派生。
8. **Application 验证**：`contexture check/list/inspect/call`，走真实 Channels lifecycle。
9. **协议验证**：stdio/HTTP MCP discover→open→invoke/resource。
10. **差分验证**：同一 fixture/snapshot 上比较旧新业务语义和落盘结果。
11. **消费者改造**：MCP、bus、Cockpit、Runner、cron、CLI 全部改到新 Use Case/协议。
12. **切换与观察**：一个 writer，指标/audit/error/CAS 观察窗。
13. **删除旧链**：删旧 wiring/implementation/tests，更新 active docs/generated outputs。
14. **回归与提交**：全量门绿，ledger 证据齐，独立可回滚提交。

若第 3 步发现职责跨域或产品语义未知，停在 `characterized`，建立决策门；禁止为了进度自行选择。

## 16. Policy 与安全迁移门

### 16.1 Approval

当前审计证明旧 approval 多数只是 schema/audit 标注，不是服务端闸。任何要求
`explicit-human-confirmation` 的写能力，在没有统一 fail-closed verification 之前不得切新 writer。

必须测试：

- 无 approval 回执拒绝；
- 错 principal/过期/错误 draft hash 拒绝；
- 重放语义明确；
- approval 在事务前验证；
- audit 记录审批证据但不泄漏敏感信息；
- bus/Cockpit 与 MCP 一样受闸。

**已实施的过渡协议（2026-08-22，仍须随每个新 writer 复核）**：
`approval_binding_prepare` 为一个规范化 command 与稳定 target refs 生成
principal-scoped、过期且只能消费一次的 binding。对尚未消费的同一确认请求必须幂等返回同一
binding；已消费或过期后再次确认必须产生新的 receipt 与新的 binding，绝不可复活旧 binding。
outstanding-binding 查询、Receipt 追加与 binding 插入必须在同一个 `BEGIN IMMEDIATE` 事务中完成；
两个并发的首次 prepare 也只能得到同一 live binding，而不能各自拿到可消费授权。
Records 和 mutation audit 只保存摘要及安全证据，不保存命令正文。写边界在进入 Use Case 前消费
该 binding；缺失、错 mutation、错 command/target、错 principal、过期与重放全部 fail-closed。
消费函数由应用组装层注入，kernel 不反向依赖 Records 域。Cockpit 生成的 explicit mutation
集合、Tunnel allowlist 与 Panel 的
`approval_binding_prepare → 同一 command + binding 的 mutation` 调用链也必须同步验证；旧
`approval_prepare` 三元组只保留给不采用此 binding 的既有协议，不能作为新 writer 的替代品。

### 16.2 Audit

Audit 包围 Use Case，记录 actor、capability、target refs、request/idempotency、approval、result/error、revision。
失败调用是否记录必须统一。bus applier 不得再绕过。

### 16.3 Principal/scope/visibility

为每个入口画出：认证事实来源 → Principal → Scope → Repository query constraint → result trimming。验证：

- 不可信参数不能覆盖注入 principal；
- 非 founder 不可读取 founder Resource；
- project membership 在 query 前生效；
- not-found 与 forbidden 的外部语义符合泄漏策略；
- unknown identity 不回退 founder；
- WorkItem internal writer 只能在绑定 scope 调用。

## 17. F1–F12 的迁移处置

| 审计项 | 分类 | 本迁移的处理 |
|---|---|---|
| F1 live enum 为空/陈旧 | 框架/组合缺口 | Tool 保留静态形状，Repository 权威验证；动态 enum 另立 Binding 决策，不在领域复制 compiler |
| F2 Team validator fail-open | 必须修复的安全需求 | Team 写 cutover 前改为 fail-closed 并加缺依赖红例 |
| F3 approval 不是闸 | 必须重新落位 | 统一 Policy verification；未完成不得切要求人确认的写 |
| F4 bus 无契约预检/audit | 必须重新落位 | bus 变 Adapter，调用同一 Use Case/Policy/Audit |
| F5 hidden 含义不一致 | 产品决策门 | 逐项决定 Project lifecycle/WorkItem cancel 的可达性；不得继承偶然实现 |
| F6 design 少算领域 | 文档漂移 | 实施终态回写 11 域；本计划以机器 catalog 为准 |
| F7 `domain/core` 死 schema | 迁移后自然消失 | 所有消费者退出后随旧 Domain framework 删除 |
| F8 3 份 v1 manifest 未校验 | 迁移后自然消失 + 过渡风险 | Desk/Memory/Notebook 迁移前冻结验证，迁完删除 legacy manifest path |
| F9 Document 禁 CAS 理由失效 | 真实并发需求 | Focus Repository 明确 CAS/revision，行为测试固定 |
| F10 Team docstring 过时 | 文档漂移 | 不迁过时说明；以实际模型/测试重建目标规则 |
| F11 `addressable` 无读者 | 旧死机制 | 不迁属性；需要地址由 Tool/Resource 实际声明证明 |
| F12 listing 不到客户端/schema 快照 | 框架/产品决策 | 实例发现使用 list Tool；schema 新鲜度显式记录，不复制动态 registry |

## 18. 数据、Repository 与 Storage 迁移

### 18.1 Object DB

先冻结：DDL、索引、trigger、`user_version`、每表 row/document 双表示规则、JSON canonicalization、时间戳、
revision。新 Repository 对相同 DB snapshot 执行：

- read parity；
- write 后 byte/column parity；
- stale CAS；
- concurrent writers；
- transaction rollback；
- lock/retry；
- export/backup compatibility。

共享 `oc_app/persistence/object_db.py` 只接管机械连接/事务。表 mapping 继续归各 Domain Repository。

### 18.2 YAML

验证：注释/排序/未知字段是否要求保留、原子写、文件锁、schema、validator、生成 view drift。若旧写入依赖文本
手术，不能用 `yaml.safe_dump` 粗暴替代。

### 18.3 文件树/Markdown

验证：逻辑 storage ID、路径 traversal/symlink、encoding、byte budget、ETag、原子 rename、trash/restore、
Git history、权限。Domain 不得自己拼 `$OC_STORAGE_ROOT`。

### 18.4 外部系统

Repository contract 必须覆盖 timeout、not-found、conflict、partial failure、retry/idempotency、rate limit、
unavailable。外部 truth 不复制进本地 DB 伪装 authority；允许明确标记的 cache/derived view。

### 18.5 备份与恢复

只要迁移触及数据 schema/物理位或 writer，切换前必须：

1. 生成可验证备份；
2. 在临时根恢复；
3. 用新旧 reader 比对；
4. 记录恢复耗时与缺口；
5. 确认 rollback 不依赖已删除代码。

纯代码重组且复用相同 schema 时也要证明现有 Storage backup/export 继续可读。

## 19. 测试矩阵

每个领域必须填写而不是只引用模板：

| 层 | 必测 |
|---|---|
| Model | 值形状、未知字段、不变量、状态机、ref 语法 |
| Repository contract | get/list/save、not-found、CAS、幂等、事务、错误翻译 |
| Infrastructure | 真 SQLite/YAML/filesystem/external fake、锁与原子性 |
| Use Case | 协调顺序、跨域检查、Policy、Audit、部分失败 |
| Controller | ref、Skill uses、Tool schema、read_only、错误稳定性 |
| Application | import、build、Channels lifecycle、独立构图 |
| MCP stdio | initialize/discover/open/invoke/resource、读写错门 |
| MCP HTTP | auth/principal、并发、错误翻译 |
| Differential | 旧新输入/输出/落盘/错误 |
| Consumers | bus、Cockpit、Runner、cron、CLI、Distribution/profile |
| Security | approval、scope、visibility、path、secret、audit |
| Recovery | backup/restore、rollback reader/writer |

### 19.1 五档证据

```text
L0 static/layering/schema
L1 Model/Repository unit & contract
L2 Use Case + real backend fixture
L3 Contexture compiled Application call
L4 real MCP stdio/HTTP + consumer E2E
L5 production observation/restore/rollback drill
```

写能力至少达到 L4 才可切换，达到 L5 才可删除旧 writer。只读能力至少达到 L4 并完成 shadow compare。

## 20. 提交与发布粒度

每个提交必须保持仓库处于可运行绿点。推荐粒度：

1. baseline/ledger only；
2. foundation/guards only；
3. 一个 capability 的 Model + tests；
4. Repository + contract；
5. Use Case + policy/audit tests；
6. Controller + application tests；
7. compat/consumer route；
8. cutover；
9. observation evidence；
10. legacy deletion + docs/generated updates。

不要：

- 一个提交跨两个 Domain writer cutover；
- 把 schema migration、Controller rename、数据 backfill 混在一起；
- 先删除旧测试再写新测试；
- 用大量 `git mv` 掩盖真实语义重写；
- 为了提交好看压平能够帮助定位回归的阶段。

## 21. 切换与回滚

### 21.1 读能力

```text
legacy authoritative read
  → new shadow read + normalized compare
  → compare 归零
  → new primary read + legacy shadow（短观察窗）
  → new only
```

不得永久保留双读 fallback。新读失败时自动回旧会隐藏新链故障并使观察失真；回滚应是显式路由动作。

### 21.2 写能力

切换前：

- backup/fixture/differential 完成；
- 所有 producer 已能路由到统一 Use Case；
- approval/audit/policy 已 fail-closed；
- rollback 代码与 schema 仍兼容；
- 没有 in-flight job 会继续调用旧 writer。

切换：在一个受控发布中改变 capability route，随后跑写→读→CAS→audit smoke。

回滚触发：

- 数据不一致；
- audit/approval 丢失；
- CAS/幂等异常；
- consumer error 超阈值；
- 无法解释的协议差异；
- restore/rollback path 不可用。

回滚不是删新数据或反向覆盖；先停止 writer、保全现场、根据兼容性将 route 回旧，再进行诊断。

### 21.3 观察窗

每个能力根据调用频率定义最少“时间 + 调用次数”双门。低频高风险能力不能因为一周无调用就视为验证；必须
安排合成或人工受控调用。

## 22. 旧代码删除清单与条件

### 22.1 可最终删除的旧框架面

- `domain/citizen.py`、`field.py`、`manager.py`、`operation.py`、`schema.py` 等通用 Citizen 内核；
- `domain/compiler/`、DomainSurface build/drift 路径；
- Brain `citizen_reflect`、对应 persona/disclosure registration；
- 每域旧 `manager.py` 与重复 store wiring；
- v1 `domain.yaml` 与未使用 schema；
- mutation contract/operation context 中只服务旧框架的部分；
- 已被 Contexture gateway 取代的业务 MCP 注册；
- compat adapters 和 route flags。

### 22.2 删除前逐项条件

1. ledger item 到 `production-observed`；
2. 所有消费者迁移；
3. 全仓无 production import/call；
4. active docs/generated/CI 更新；
5. history/ADR 不改；
6. rollback 不再需要旧代码；
7. 新全量测试已接住旧测试证明的业务语义；
8. 删除后完整 Application、MCP、consumer、Storage gate 通过。

### 22.3 禁止提前删除

特别是 `domain/` 不能在 11 域迁完之前按目录整体删除；Brain reflector 不能在 catalog 外 hand-written 工具
仍依赖时删除；旧 Manager 不能在 bus/Cockpit 仍直调时删除。

## 23. 文档与生成物治理

实施期间：

- 本文和目标设计留在 `docs/briefs/`；
- 每波更新 ledger 与本计划实施记录，但不把尚未完成的目标写进 `docs/design/` 当现状；
- 需要架构裁决时新增 ADR，并按文档治理同步 design refs；
- frozen ADR/handoff/history 不改正文；
- generated outputs 只由 generator 更新，不手改；
- 每个 Domain cutover 后更新对应当前 design 章节中的实现锚点与真实状态；
- 全部完成后，把终态整合进 `docs/design/`，将两篇 brief 标为完成并按生命周期退役。

## 24. 每波统一验收清单

每一波必须逐条回答：

- [ ] 本波 capability 数量与 ledger 对上；
- [ ] 当前行为 fixtures 完整，差异都有批准说明；
- [ ] 没有把旧目录原样复制到新目录；
- [ ] 每段逻辑都落到正确层；
- [ ] Model 没有 Contexture/DB/Storage 物理依赖；
- [ ] Tool 只调用 Use Case；
- [ ] Repository contract 在 fake 与真实 backend 都通过；
- [ ] 所有入口经过统一 Policy/Audit；
- [ ] CAS/幂等/事务/外部失败已测；
- [ ] Contexture check/list/call 走真实 binding；
- [ ] stdio 与 HTTP MCP 真实请求链通过；
- [ ] bus/Cockpit/Runner/cron/CLI 消费者已核对；
- [ ] 数据/Storage/backup/restore 未退化；
- [ ] 只有一个 writer；
- [ ] 回滚动作已演练或可执行；
- [ ] 观察窗与指标达标；
- [ ] 旧代码只删除已满足条件的部分；
- [ ] active docs/generated/CI 同步；
- [ ] 工作区只有本波有意变更。

任一项未满足，本波状态只能是 in-progress/blocked，不能用“主体完成”替代。

## 25. Program 级完成门

最终必须同时满足：

### 架构

- `oc_app` 结构与目标设计一致；
- 11 个平级 Role；
- `controllers/models/use_cases/infrastructure` 边界由静态测试守住；
- Project/Project Intent/WorkItem 只有业务 ref，没有错误 Role composition；
- Storage/Persistence/Repository 分工成立。

### 能力

- 53/53 catalog operation 有终态；
- 28/28 Resource 有保留/变更/退役及消费者证据；
- 18/18 object shape 有 Model/删除结论；
- catalog 外公开面 100% 入账并完成；
- 没有未知 legacy producer/consumer。

### 数据与安全

- 所有 writer 唯一；
- schema/data compatibility 或独立 migration 完成；
- CAS、幂等、事务、backup/restore 通过；
- approval 是真闸；
- audit 覆盖所有入口；
- principal/scope/visibility 无绕行；
- F1–F12 全部关闭或进入明确、获批的后续决策。

### 运行

- `contexture check/list/inspect/call/serve`；
- stdio + HTTP；
- Claude Code/Codex 或当前生产 Host；
- Cockpit、bus、Runner、cron、CLI；
- 全仓离线门与付费/live 门按授权执行；
- production observation 与 rollback/restore drill 有收据。

### 删除

- 旧 Domain framework/reflector/registration 无生产引用；
- legacy Manager/store duplicate/wiring 删除；
- compat 台账归零；
- `brain-mcp` 剩余职责明确或已退役；
- active docs 已成为终态真相，brief 按生命周期退出。

## 26. 实施者开工顺序

```text
P0  重读目标设计、handoff、Contexture 当前 API；记录两仓 SHA
P1  建两本账和 frozen behavior fixtures
P2  建 oc_app 最小组合根、Channels、layering/ledger gates
P3  Goal 生产迁移
P4  Project → Project Intent → WorkItem
P5  Desk → Memory → Notebook
P6  Architecture → Infra → Team
P7  Activity
P8  catalog 外 Brain/usecases/consumer 全收敛
P9  全系统切换、观察、恢复/回滚演练
P10  逐项删除 legacy、回写 design、退役迁移工件
```

不要同时开始多个 writer 域；可以并行做只读调查、fixtures 和消费者盘点，但写 cutover 必须串行、可归因。

## 27. 最终提醒

这次迁移最大的失败方式不是“代码写不出来”，而是新目录看起来整齐、旧语义却在搬运中丢了一部分。
因此每一个步骤都要同时回答四件事：

1. 旧能力究竟做了什么；
2. 在新架构中它为什么属于这里；
3. 如何证明业务、数据和安全语义仍然成立；
4. 出错时如何恢复到上一个单 writer 绿点。

只有四个答案都在 ledger、测试和运行收据里可复核，才允许进入下一步。目录重组是结果，不是迁移本身。
