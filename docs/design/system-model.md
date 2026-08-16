---
doc: design
title: "OC 系统模型 — 四层依赖 · 六根功能轴 · 两根工作轴 · 四根执行轴"
status: current
summary: "OC 同时用四层依赖、六根功能轴、两根工作轴和四根执行轴描述系统。Hermes 是常驻 Hand，顶层 Runner 是 hand-neutral 的自动执行 Supervisor，Backlog+oc.db 仍是本地执行 authority，Storage 只统一 custody。"
canon: system-axes
domains: [architecture]
adrs: ["0113", "0112", "0110", "0102", "0009", "0010", "0021", "0033", "0034", "0079", "0080", "0081", "0083", "0097", "0098", "0099", "0100", "0101", "0035"]
last_reconciled: "2026-08-12"
---

# OC 系统模型

> 顶层代码模块的目标层级、`brain-mcp/` 与 `agent-profile/` 的平级关系，以及
> `distribution/` 的两制品输入边界，统一见
> [`top-level-module-architecture.md`](top-level-module-architecture.md)。本章的“四层”继续描述系统运行
> 职责，不再用来推导源码目录归属。

OC 是超级个体的上下文操作系统：在 MCP / AG-UI / 按需 A2A 边界上，把人的意图编译成业务对象与
恰好保真的 Context，再把多只 Hand 的结果压成人可决信息。它组合通用 Agent，不自造第二套执行平台。

本章有四套正交模型：

- §1 四层：代码/运行依赖往哪走；
- §2 六轴：系统按什么职责分解；
- §3 两轴：一件工作怎样流动；
- §4 四轴：一次执行由谁、在哪、通过什么完成。

## 1. 四层依赖

```text
接入与体验层
Cockpit · CLI · Hermes · Claude Code · Codex · Runner
                         │
                         ▼
控制与编排层
Brain MCP：认证 · 策略 · 定序 · 跨域用例 · 补偿
                         │
                         ▼
领域能力层
Goal · Project · WorkItem · Context · Team · Memory · Backlog · …
                         │
                         ▼
数据托管层
Storage：address · medium · isolation · atomicity · backup · restore
```

- 接入层不拥有业务真相，只提供不同接收者分辨率。
- Brain MCP 是控制中心与应用层，不是中央规划模型或数据目录。
- 领域对象拥有 schema、状态机、visibility 与 mutation。
- Storage 是一级基础模块，不是业务一级公民；它统一 custody，不吞并领域语义。

Hermes 与 Claude Code/Codex 在执行地位上平级；它因外部入口与 cron 常驻，所以是 managed resident
provider/Hand。常驻不等于 Brain，也不等于 Card authority。

## 2. 六根功能轴

一句话串起来：**有什么 · 怎么描述 · 怎么操作 · 怎么触达 · 住哪 · 谁管。**

### 2.1 Declaration：系统里有什么

当前十个 Domain owner 通过统一 DomainSurface 协议发布事实与操作面：

```text
architecture · desk · goal · infra · memory · notebook
project · project-intent · team · workitem
```

`domain/` 提供“什么算 Domain”的元规范、ContextProtocol 与生成/校验，不是业务 owner。`storage/` 是
基础 custody，刻意不成为拥有所有业务的母域。

### 2.2 Context：产生了什么、怎样成为上下文

Context 不是独立公民。`domain/context.py` 定义共享协议；Goal/Project/WorkItem 等宿主声明本次工作需要的
Context，Memory/Desk/Notebook/Project/WorkItem 等 owner 提供稳定 Resource 和 mutation，Brain application
确定性编译 ContextPack/SessionEnvelope。Context 只声明如何进入人/Agent 窗口，不复制 authority。

展开见 [`context-layers.md`](context-layers.md)。

### 2.3 Control：怎样操作

`brain-mcp/` 提供认证后的 CRUD、状态机、append、正文写、Card/lease 用例与跨域补偿：

```text
domains/     领域应用适配
usecases/    跨域次序与补偿
kernel/      principal、egress、audit、SQLite 等横切机制
app/         MCP/HTTP 组装与投影
offline/     不在请求主路的任务
```

能力面按 principal×role 收窄，数据面再按 owner/visibility fail closed。展开见
[`control-plane.md`](control-plane.md) 与 [`brain-mcp-architecture.md`](brain-mcp-architecture.md)。

### 2.4 Command：人和 Hand 怎样触达

渐进披露体现在命令设计，不另造业务模块：

- 编译/收敛列：`/ask /do /result /next`；
- 领域前门：`/team /work /project /ocgoal`；
- 横切：`/learn /brain`。

声明在 `distribution/entrypoints/specs/`，由 target renderer 确定性投影到各 Hand。常驻只给路标，
正文按需下钻；Team 不拥有 command。

### 2.5 Storage：真相住哪、怎样恢复

Storage 由四问推导介质：谁写、增长是否有界、归谁、谁怎样读。

| 介质 | 当前 authority |
|---|---|
| 主仓 Git | 代码、协议、设计、需 review 的声明 |
| Storage durable Git | Project runtime、Memory、Work Unit/Backlog、ledger、recovery export |
| principal SQLite | WorkItem、Record、Lease、Session、Run Event、export state |
| Central Desk filesystem | Project 外 principal 任意文件 |
| Provider Home | Hermes 原生 config/cron/session/private-memory/profile |
| cache/derived | 非 authority，可丢弃/重建 |

精确地址由 `storage/core/layout.yaml` 与 Catalog 产生。展开见 [`storage-plane.md`](storage-plane.md)。

### 2.6 Governance：谁来管、用什么管

每个 Domain 公民通过公共 Manager 协议声明 `DomainSurface.operator`。Agent Profile 将 operator
直接编译为 System Profile；Brain 将 operation/resource 直接编译为 MCP wire。它们不再绕道 Team
生成 meta role。各 Domain 仍可拥有自己的 `*-ops/` 校验/生成/体检，生成 diff 继续作为漂移闸。

Storage 的治理者是 system/infra 运维角色，工具在 `storage/storage-ops/`；这不改变它“基础模块而非
公民”的身份。

## 2.7 六轴与四层怎样叠加

六轴是关注点，四层是依赖方向。例如 WorkItem 属于领域层，同时有：

| 问题 | 落点 |
|---|---|
| 声明/契约 | `workitem/model.py` + `workitem/manager.py` + `workitem/core/` |
| Context | `work://` Work Unit 与 Artifact refs |
| Control | Brain `workitem_*` usecases |
| Command | `/do`、`/work`、`/result` |
| Storage | `oc.db.workitem` + `storage://work.unit` |
| Governance | `workitem-manager` + `workitem-ops/` |

因此“领域层”不等于“都放领域目录”，“Storage 层”也不等于“拥有所有数据语义”。

## 3. 两根工作轴

```text
业务轴：Area → Goal → Project → WorkItem → Artifact / Record
执行轴：WorkItem.root_card_ref → Backlog Card DAG → Lease/Run Event → Runner/Worker Lane
```

| 对象 | Authority | 回答 |
|---|---|---|
| Area/Goal | `goal/core/` | 长期维持什么、阶段拿下什么 |
| Project | `project/core/` + Project repo/runtime registration | 代码、成员、意图与边界 |
| WorkItem | principal `oc.db.workitem` | 一次完整业务改变、共享 Context、整体验收 |
| Work Unit | Storage `work.unit` | 该 WorkItem 的 Context、Backlog、报告与产出 |
| Card/DAG | Backlog markdown | 哪个 Role 做哪一步、依赖如何解锁 |
| Lease/Run Event | `oc.db.work_lease/run_event` | 谁在飞、一次尝试发生了什么 |
| Runner Execution | `oc.db.runner_execution` | 外部 live run 的恢复句柄/cursor；不是第二套 Task 状态 |
| Artifact | Work Unit Artifact Index | 被正式接受的逻辑交付物 |
| Record | `oc.db.record` | 发生了什么、证据在哪里 |

本地没有 Brain Task Store，也没有 Hermes Kanban 回滚后端。Workflow 只生成 Card DAG，不复制运行状态。

## 4. 四根执行轴

| 轴 | 例 | 语义 |
|---|---|---|
| Role/Profile | architect、dev、qa | 职责、能力包、Card assignee |
| Engine | hermes、claude-code、codex | 执行平台类型 |
| Hand | hermes-core、cc-core、codex-* | Engine × Machine 的具体席位 |
| A2A boundary | remote Agent server | 远端独立长期 Task authority |

跨 Role、跨 Engine 都不自动等于 A2A。本地 Backlog/lease 持 authority 时，Hermes/CC/Codex 都只是
worker lane；只有远端真正拥有独立 Task authority 才经 agentgateway 映射 A2A。

顶层 `runner/` 不是第五根执行轴：它是在已有 Role/Engine/Hand 三轴上执行确定性
领取、续租、并发、取消和恢复的 Supervisor。Driver 把 Hermes/Claude Code/Codex 的程序化接口
编译成同一 outcome，但不拥有 Card 终态。

## 5. Brain MCP 的位置

Brain MCP 负责：

- principal/role 认证、能力面、owner/visibility 数据闸；
- WorkItem、Context、Memory、Desk、Card/lease 等领域用例；
- 自动 Runner 的`mode-a`/归属/租约 fencing 与 durable execution checkpoint；
- 跨域 mutation 次序、审计与补偿；
- Cockpit read model 与有限动作闭集；
- Provider cron/gateway 的声明式 adapter；
- 通过 Storage port 获取物理位置，不拼根目录。

它不负责：代替 Agent 判断/规划、拥有 provider-native schema、把所有对象塞进一个 Store、让外部 Hand
绕过领域 API 直接写 authority。

## 6. 系统模型可查询

`architecture/core/axes.yaml` 与 DomainSurfaceCatalog、语义卡、Canon frontmatter 一起编成系统图：

```bash
python3 architecture/views/gen_system_model.py
python3 architecture/architecture-ops/validate_model.py
```

查询动词：

- `architecture_map()`：系统由什么组成；
- `architecture_locate(x)`：X 属于哪层/轴、Canon 和 manager 在哪；
- `architecture_impact(x)`：修改 X 的一跳影响。

图只能 join 既有声明，不得成为第四个母域。Storage 在轴上登记为 custody 机制，不登记成业务公民。

## 7. 不变量

1. 四层讲依赖，六轴讲职责，两根工作轴讲流动，四根执行轴讲执行；不能互相顶替。
2. 领域拥有语义，Brain 拥有用例控制，Storage 拥有 custody，Hand 负责执行。
3. Hermes 是 resident Hand/provider，不是 Brain 或 Card authority。
4. Backlog markdown + principal `oc.db` 是本地执行 authority；没有第二后端。
5. Storage 根统一位置，不统一介质/scope，也不成为业务母域。
6. Ref 稳定且不含物理位置；所有地址经 Catalog。
7. Provider 删除后 OC 业务 authority 仍应可用。
8. Runner 崩溃或 Driver 替换不能改变 Card/lease authority；恢复只依赖 Brain checkpoint 与当前 run-id。

## 8. 相邻章节

| 主题 | Canon |
|---|---|
| 声明与公民 | [`declaration-modules.md`](declaration-modules.md) · [`domain-resource-protocol.md`](domain-resource-protocol.md) |
| Context | [`context-layers.md`](context-layers.md) · [`context-plane.md`](context-plane.md) |
| Control/Command | [`control-plane.md`](control-plane.md) · [`command-surface.md`](command-surface.md) |
| Storage | [`storage-plane.md`](storage-plane.md) · [`runtime-storage-plane.md`](runtime-storage-plane.md) |
| WorkItem/Execution | [`workitem-execution.md`](workitem-execution.md) · [`execution-model.md`](execution-model.md) |
| Team/Hand | [`team-meta-model.md`](team-meta-model.md) |
| Infra | [`system-topology.md`](system-topology.md) |
| Runner | [`automation-runner.md`](automation-runner.md) |

---
*维护：顶层层次、轴、authority 或公民集合变化时就地更新本章并刷新 `last_reconciled`。*
