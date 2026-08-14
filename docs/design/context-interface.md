---
doc: design
title: "Context Protocol — 业务对象必备的上下文成员 · 中心 Object DB · 按执行现场编译"
status: draft
summary: "Context 的对象成员、中心 Object DB、ContextEnvironment/Pack 与 Authority ownership separation 已落地；生产 P13 fresh cut 尚待 manifest digest 人工确认，因此顶层 Context 兼容公民与 context_read/index 仍保留，不能提前宣称 P14 终态。"
canon: context-interface
adrs: ["0115"]
last_reconciled: "2026-08-14"
---

> **状态：P0–P12 主体已实施，P13–P15 尚未完成。** WorkItem 生产读写已切到中央 Object DB，
> ContextConfig/ContextEnvironment/ContextPack、Project documents 和 Runner/Gateway Session 接线已经存在；
> Memory/Desk/Notebook 的 mutation 与 Resources ownership 也已归各自 Authority。
>
> 但生产 legacy runtime 的 P13 fresh cut 尚未获得绑定 deletion-manifest SHA-256 的人工确认。
> 因此顶层 `context/`、`ContextManager`、`context_read`、`context://index` 与 carrier validator 仍是受保护
> 兼容面；当前 ownership separation 不等于 P14 完成，更不得提前删除。完成事实以代码、P13 core report
> 及 [`storage-plane.md`](storage-plane.md) 为准。

## 0. 一句话

> **Context 是业务对象的 required member 和统一接口。**
>
> `model.py` 定义对象事实，`manager.py` 定义对象操作，`context.py` 定义围绕这类对象工作时：
> **去哪里查资料、过程与结论写到哪里、跨节点/跨 Agent 怎样沟通、结束后怎样沉淀，以及执行 Hand
> 必须遵守什么纪律。**

Context 不再拥有独立 `context_id`、`open/close` 状态机、通用 Context CRUD 或第二份正文。
它复用宿主业务对象的身份、owner、visibility、revision 和生命周期。

```text
Goal / Project / WorkItem
├── model       对象是什么、当前事实是什么
├── manager     对象能怎样读、写、转换
└── context     围绕对象工作时，资料、沉淀、协作与纪律是什么
```

## 1. 为什么重构

当前顶层 `context/` 同时承担了多种不同身份：

- carrier/source 全局登记；
- ref syntax 与 MCP Resource read template；
- `exposure`；
- Project 六类文档的 schema/template/validator；
- WorkItem `spec/plan/report` 文种；
- Memory、Desk mutation declaration façade；
- Hand session、WorkItem 和长期知识的生命周期说明；
- Context budget 与 harvest vocabulary。

这些概念都与“上下文”有关，但不属于同一个 owner：

| 现有概念 | 真正 owner |
| --- | --- |
| Goal/Project/WorkItem 事实 | 各业务域的 Model |
| 业务对象的读写与状态机 | 各业务域的 Manager |
| Project 多文种 | Project Context |
| WorkItem spec/plan/report/acceptance | WorkItem Context |
| Memory 正文与写入 | Memory |
| Desk 文件与写入 | Desk |
| Notebook 正文、同步与编辑 | Notebook |
| Session transcript | Hand/Provider/Execution |
| MCP Resource 协议 | Brain runtime / Resource boundary |
| 默认列不列、何时进窗口 | Disclosure |
| 物理路径、介质、备份 | Storage |

把它们集中到一个独立 Context 公民，会产生四类成本：

1. **身份重复**：业务对象已有 ID，再增加 Context ID，只会引入同步问题。
2. **生命周期重复**：WorkItem、Project、Goal 已有生命周期，再显式 open/close Context 是第二套状态机。
3. **owner 模糊**：Context 看起来拥有 Memory/Desk/Project 文档，实际正文却在别处。
4. **Harness 变重**：为了管理 Context 而新增 binding、record、handoff ledger 和 session 状态，超过薄 glue 边界。

本设计改为：

> **Context 像 `domain` 一样是元协议，不再是一个平级业务母域。具体 Context 属于具体业务对象。**

## 2. 不变量

### 2.1 没有独立 Context 身份

```text
GoalContext     identity = goal://<goal>
ProjectContext  identity = project://<project>
WorkItemContext identity = workitem://<project>/<workitem>
```

禁止新增：

- `context_id`；
- `context://ctx_*` 业务对象；
- `open_context()` / `close_context()`；
- 通用 Context 表与独立生命周期；
- Context 与宿主之间的同步状态。

### 2.2 Context 跟随宿主生命周期

```text
宿主创建      → required ContextConfig 同事务创建
宿主更新      → ContextConfig 使用同一 revision/CAS 更新
宿主终结      → Context 按该域规则结算并随宿主终结
宿主归档      → Context 绑定随宿主归档
宿主不存在    → 不存在悬空 Context
```

### 2.3 ContextConfig 必须持久化，但只保存实例差异

每个会被 Hand/LLM 作为工作主体处理的业务对象，必须是 `ContextEnabledCitizen`，必须有非空
`context: ContextConfig`。

ContextConfig 保存：

- 这个**具体实例**额外绑定了哪些 Source；
- 这个实例启用了哪些非默认沉淀落点或覆盖；
- 这个实例绑定了哪些协作通道；
- 这个实例对 Environment 的收窄或显式引用；
- ContextConfig 自身的 schema version；并发只使用宿主对象的 revision/CAS，不产生第二个 OCC token。

ContextConfig 不保存：

- 所有 Project 都相同的文种定义；
- 所有 WorkItem 都相同的 Card mailbox 纪律；
- 固定 guide 和 instructions 文本；
- 可由宿主 ref 推导的默认地址；
- 文档正文；
- 当前 Session ID、连接、token、handle 或绝对路径；
- 最终给 LLM 的 ContextPack。

判据：

> **Project A 与 Project B 不同的实例元信息进 DB；所有 Project 都相同的规则进代码。**

### 2.4 统一逻辑协议，不统一正文介质

结构化业务对象统一进入中心 Object DB；Context 引用的正文继续留在最适合它的 authority：

| 内容 | Authority / 介质 |
| --- | --- |
| Goal、Project、WorkItem 等结构化对象及 ContextConfig | 中心 SQLite Object DB |
| Project Design/ADR/Product/Research/Runbook/Reference 正文 | Project Git |
| WorkItem reports/outputs/Artifact Index | Storage Work Unit 文件树 |
| Card/DAG | Backlog Markdown |
| Memory 正文 | 中心 Markdown authority |
| Desk | principal filesystem |
| Notebook | 独立 Markdown/Git authority |
| Session transcript | Hand/Provider native state |

“统一进 SQLite”只针对结构化业务对象及其必要元信息，不表示把开放正文、任意文件或 Provider 原生状态
压成数据库 blob。

### 2.5 Context 不绕过目标域写入

Context 只声明和编译“应该写到哪里”；真实写入必须调用目标域公开 operation：

```text
沉淀为 Design   → Project document operation
沉淀为 ADR      → Project ADR operation
沉淀为 Memory   → Memory deposit operation
沉淀为 Notebook → Notebook capture/promote operation
写 Desk         → Desk operation
完成 Card       → Work signal / Backlog adapter
```

Context Protocol 不拥有通用文件写口。

## 3. 三接口与两个运行时产物

### 3.1 `ContextProtocol`

基础接口位于 `domain/context.py`。它是与 `Citizen`、`Manager` 并列的第三个元协议：

```text
domain/
├── citizen.py      数据元协议
├── manager.py      操作元协议
├── context.py      上下文元协议
├── operation.py
├── field.py
├── schema.py
└── store.py
```

具体业务域分别新增自己的 Context 模块并实现：

```text
Goal domain       GoalContext
Project domain    ProjectContext
WorkItem domain   WorkItemContext
```

接口保留三个独立方法，`compile()` 只做公共拼装：

```python
from typing import Protocol

class ContextProtocol(Protocol):
    def guide(self) -> ContextGuide: ...
    def inventory(self, subject, environment) -> ContextInventory: ...
    def instructions(self, subject, environment) -> ContextInstructions: ...

    def compile(self, subject, environment) -> ContextPack:
        return assemble(
            subject_ref=subject.ref,
            guide=self.guide(),
            inventory=self.inventory(subject, environment),
            instructions=self.instructions(subject, environment),
        )
```

三个接口分开是承重设计：

| 接口 | 是否含实例事实 | 回答 |
| --- | ---: | --- |
| `guide()` | 否 | 这个层级有哪些 Context 构件，各是什么，Environment 在这里扮演什么角色 |
| `inventory()` | 是，动态派生 | 对这个具体对象去哪查、写去哪、通过什么通道协作 |
| `instructions()` | 可按实例/现场收窄 | 当前 Hand 使用这些 Context 必须遵守什么纪律 |
| `compile()` | 派生结果 | 把前三者裁剪、排序、去重后交给 Session boundary |

### 3.2 `guide()` 不复述 Model

`guide()` 是类型级静态文本，位于代码，不进入 DB。它不得包含：

- 具体 Project 标题或状态；
- 具体 Goal 的成功标准；
- 具体 WorkItem objective；
- 当前 Session ID；
- 任何正文内容。

它必须说明：

1. 这个层级有哪些 Context；
2. 去哪里查资料这一面的分类；
3. 过程记录与长期沉淀的分类；
4. 跨节点/跨 Agent 协作由什么通道承担；
5. `ContextEnvironmentConfig` 与运行时 `ContextEnvironment` 的区别；
6. 哪些 Source 是外部 authority，不会被 Context 吞并；
7. 哪些内容绝不自动注入。

Project 的 guide 示例语义：

> Project Context 组织项目长期文档、项目记忆、Project Intent、相关 Goal、活跃 WorkItem 以及显式
> 绑定的外部材料。Project 文档和 Memory 各自保有 authority；Desk 与 Notebook 只通过显式引用进入。
> Session 是临时执行窗口，不成为 Project truth。具体 Project 的标题、状态、目标、成员和 visibility
> 由 Project Model 提供。

WorkItem 的 guide 示例语义：

> WorkItem Context 组织完成一次业务改变所需的输入、spec、plan、过程报告、Card 协作信息、验收材料、
> Artifact Index 与沉淀出口。它从所属 Project/Goal 取得必要约束；Session transcript 不自动成为长期
> 知识。具体 WorkItem 的 objective、success criteria 和状态由 WorkItem Model 提供。

### 3.3 `inventory()` 是读源、写落点与协作通道地图

```text
ContextInventory
├── sources[]     去哪里查
├── sinks[]       过程与结论写到哪里
└── channels[]    跨节点、跨 Agent 怎样沟通
```

#### Source

```text
ContextSource
├── id                稳定类型 id
├── ref               具体稳定 ref 或可解析 template
├── purpose           为什么读
├── when_to_read      什么时候读
├── required          是否必须在开工前读取
├── access            local-file | mcp-resource | query-tool
├── audience
└── freshness/version 可选
```

#### Sink

```text
ContextSink
├── id
├── purpose
├── target_ref/template
├── operation         必须调用的目标域 operation
├── when_to_write
├── approval
└── lifecycle
```

#### Channel

```text
ContextChannel
├── id
├── protocol          A2A | card-mailbox | MCP | handoff-file | provider-native
├── read_via
├── write_via
├── audience
├── durability
└── lifecycle
```

Inventory 只输出索引和操作协议，不复制 Source 正文。

### 3.4 `instructions()` 管执行纪律

Instructions 可以分成：

- 类型级固定纪律：所有该类对象都相同，代码中声明；
- 实例级收窄：根据 ContextConfig、对象状态、principal/role 运行时生成；
- 安全底线：更具体对象可以收窄，不可放宽上游安全规则。

它不负责描述对象事实，也不拥有权限；权限仍由认证、scope 和目标域 enforcement 决定。

### 3.5 `ContextPack` 是最终派生结果

```text
ContextPack
├── subject_ref
├── guide
├── inventory
│   ├── sources
│   ├── sinks
│   └── channels
├── instructions
├── omitted[]
├── truncated
└── compiled_at
```

`ContextPack`：

- 不持久化；
- 可按相同输入重建；
- 不成为第二 truth；
- 明确披露裁剪和遗漏；
- 给人和 Agent 可有不同 projection；
- 由 Runner、Command 或 Gateway 显式消费，反射本身不会自动把它送入模型。

## 4. 持久对象模型

### 4.1 `ContextEnabledCitizen`

`ContextEnabledCitizen` 是结构类别，不要求首版引入真实 Python 子类。满足以下条件即属于该类别：

```text
Citizen
+ required context: ContextConfig field
+ owning Manager 声明 context=<ContextProtocol implementation>
+ domain/DB 结构闸通过
= ContextEnabledCitizen
```

采用结构闸而不是 mixin/多重继承，避免改变 `Citizen.__init_subclass__()` 的字段收集、声明顺序和
既有继承语义。若未来出现不能由 Citizen 字段表达的第二类宿主，再单独重判是否需要真实基类。

仅“会作为 Hand/LLM 工作主体被执行、管理或推理”的业务对象需要实现它。首批闭集：

- `Goal`；
- `Project`；
- `WorkItem`。

`Area`、词表、Axis、EdgeRel 等不因对称性被强制加入。未来新增对象必须证明它确实是独立工作主体。

结构闸：

1. 必须声明 `ContextProtocol` 实现；
2. `context` 必填且不可为 `null`；
3. `ContextConfig` 必须通过统一 schema；
4. 宿主创建与 ContextConfig 同事务；
5. ContextConfig 使用宿主 revision/CAS；
6. 宿主终结后不得留下可写 Context；
7. 所有 ref 都是稳定业务 ref，不得保存物理路径。

### 4.2 `ContextConfig`

推荐目标形状：

```text
ContextConfig
├── version
├── environment: ContextEnvironmentConfig
├── sources[]     仅实例特有/覆盖的 binding
├── sinks[]       仅实例特有/覆盖的 binding
└── channels[]    仅实例特有/覆盖的 binding
```

数组字段必须存在，可为空；“空”表示使用类型级默认规则且没有额外实例绑定，不表示没有 Context。

#### 为什么不把全部默认值逐行存 DB

Project 多文种、WorkItem mailbox、默认 Memory scope 等类型规则若复制进每行：

- 改一条规范要迁所有行；
- 新旧对象产生不同版本的散文副本；
- DB 被静态说明污染；
- 代码与数据库形成两份规则 truth。

所以运行时合并顺序固定：

```text
ContextProtocol 类型默认
+ ContextConfig 实例 binding / override
+ ContextEnvironment 当前现场收窄
= ContextInventory + ContextInstructions
```

实例 binding 不得放宽类型安全规则，只能补充或收窄。

### 4.3 `ContextEnvironmentConfig`：持久化的环境元信息

它是 ContextConfig 内的 required member，说明这个对象允许 Context 编译器使用哪些环境能力：

```text
ContextEnvironmentConfig
├── session_policy
├── memory_scopes[]
├── desk_policy
├── notebook_policy
├── inheritance[]
└── explicit_refs[] / bindings[]
```

首版建议闭集：

```text
session_policy   current | none
memory_scopes    principal | project
Desk policy      none | explicit-refs
Notebook policy  none | explicit-refs
inheritance[]    project | goals | workitem（由对象类型约束合法组合）
```

`inheritance` 是有序去重数组：Goal 不允许 `workitem`；Project 可引用 `goals`；WorkItem 可引用
`project` 与 `goals`。它只产生必要切片或 ref，不递归内联完整上游 ContextPack。

只保存实例差异元信息。例如某 Project 绑定了两篇 Notebook 和一个 Desk 文件，这些 ref 进入它的
EnvironmentConfig；不会保存 Notebook 索引、Desk 目录清单或正文。

### 4.4 ContextConfig 合并规则

首版只开放三种实例差异：

1. 增加显式 Source/Sink/Channel binding；
2. 禁用类型默认中标为 optional 的 Source；
3. 收窄 audience、budget、scope 或 inheritance。

每条 binding 的 `id` 在其类型内稳定且唯一。实例配置不得：

- 删除或替换 required 默认 Source；
- 改写默认 binding 的 authority 或 operation；
- 放宽 visibility、audience、approval、scope 或 tool policy；
- 把 query/search 结果正文写入 ContextConfig；
- 通过自报 owner/principal 获得额外能力。

合并顺序固定为：类型默认 → 实例 add/disable/narrow → 已认证 Environment 再收窄。任何冲突、未知 id、
放宽请求或 required-default disable 均 fail closed，不做 last-write-wins。

### 4.5 `ContextEnvironment`：运行时解析值

```text
ContextEnvironment
├── principal_ref
├── hand_ref
├── role_ref
├── receiver
├── session_handle
├── visibility
├── budget
├── memory_handle
├── desk_handle
├── notebook_handle
└── resource_reader
```

它由以下输入在一次请求/Run 中解析：

```text
ContextEnvironmentConfig
+ 当前认证 principal
+ 当前 Hand/Role/receiver
+ 当前 Session
+ 当前 visibility/permission
+ Brain 已注入的资源端口
→ ContextEnvironment
```

它不持久化，因为 Session、Hand、role、visibility、连接和 handle 会随每次执行变化。DB 只保存
EnvironmentConfig，不保存本次运行值。

`guide()` 必须解释 Environment 在该层级的定位，但不得展开本次运行值。

## 5. 中心 Object DB：方案 A

### 5.1 Authority

采用中心逻辑隔离：

```text
$OC_STORAGE_ROOT/state/oc.db
```

它取代“同一业务 truth 按 principal 复制到多个 DB”的形状。结构化对象只有一份 authority，隔离由：

- `owner_ref`；
- Project membership；
- `visibility` / exposure；
- authenticated principal；
- scope query；
- fail-closed read/write guard；

共同落实。

### 5.2 首批进入 Object DB 的结构化对象

```text
Area
Goal
Focus
Project
Project Intent nodes / links
WorkItem
ContextConfig（作为 ContextEnabledCitizen required member）
Lease
Run Event
Record / approval metadata
```

Team、Infra、Architecture 等是否迁入 Object DB 不由本设计顺手决定；它们当前的声明、分发、审阅语义
不同，必须按各自 authority 单独裁决。禁止为了“全都对称”扩大本轮范围。

### 5.3 表而不是万能 JSON 母表

不建：

```text
objects(id, type, body_json)
```

保留各域 typed tables 和约束：

```text
area
goal
focus
project
project_member
project_intent_node
project_intent_link
workitem
work_lease
run_event
record
```

对 ContextEnabledCitizen 使用非空 JSON 列保存同一逻辑 schema：

```text
goal.context_json       NOT NULL CHECK(json_valid(context_json))
project.context_json    NOT NULL CHECK(json_valid(context_json))
workitem.context_json   NOT NULL CHECK(json_valid(context_json))
```

应用层继续执行完整 `ContextConfig` 类型校验；SQLite `json_valid` 只保证语法，不冒充业务校验。

### 5.4 共同字段

结构化对象至少具有：

```text
id/ref
owner_ref
status
revision
created_at
updated_at
context_json（仅 ContextEnabledCitizen）
```

Project 共享可见性通过 `project_member` 或等价关系表达，不复制 Project row。所有读写以认证上下文注入
principal，调用者不得自报 owner。

### 5.5 事务

宿主与 ContextConfig 同一行/同一事务：

```text
create host + required ContextConfig    一次事务
update host/context with expected rev   一次 CAS
transition host + context settlement    同事务写结构状态，外部正文写走 use case 次序
```

跨外部 authority 的正文写入不假装成 SQLite 原子事务；Brain use case 明确次序、幂等和补偿。

### 5.6 备份与恢复

中心 Object DB：

- 使用 SQLite WAL；
- 备份用 SQLite backup API；
- 产生一致 recovery export；
- export 只出不进，不供在线正常读取；
- 恢复后跑 schema、integrity、引用与语义 validator；
- 不进入普通 Git 工作树直接协作。

开放正文继续用各自的 Git/snapshot/provider policy，不因 Object DB 统一而改变。

## 6. Goal Context

### 6.1 类型级组成

```text
GoalContext
├── Goal Model
├── owning Area
├── success / horizon
├── related Projects
├── active WorkItems
├── selected Memory
└── explicit Desk/Notebook refs（仅显式绑定）
```

Goal Model 提供具体 Goal 事实；GoalContext 不复制标题、why、success 或 status。

### 6.2 默认 Sources

- `goal://<goal>`；
- owning Area；
- 服务该 Goal 的 Project refs；
- 与 Goal 相关的活跃 WorkItem refs；
- ContextConfig 显式绑定的 Memory/Desk/Notebook refs。

### 6.3 默认 Sinks

- Goal 状态/成功标准变化：Goal Manager typed operation；
- 项目化结论：目标 Project Context sink；
- 长期事实：Memory deposit；
- 个人知识：仅显式允许时走 Notebook operation。

### 6.4 Instructions

- Goal 是有终点的业务方向，不是当前 Thread goal；
- 不把执行结果直接写回 Goal 成功标准；
- 新 Project/WorkItem 必须显式引用 Goal；
- 事实沉淀到 Project/Memory，Goal 只保留结构化方向与验收；
- 不自动扫描 Desk 或 Notebook。

## 7. Project Context 与多文种

### 7.1 Project 持有的 Context

```text
ProjectContext
├── Project Model
├── Project Intent
├── Product
├── Design
├── ADR
├── Research
├── Runbook
├── Reference
├── Project Memory
├── related Goals
├── active WorkItems
└── explicit Desk/Notebook refs
```

多文种的**类型规则**由 ProjectContext 持有；具体正文仍在 Project Git。

### 7.2 六文种语义

| 文种 | 语义 | 默认读取时机 | 默认写入纪律 |
| --- | --- | --- | --- |
| Product | 产品真相根：为谁解决什么问题 | 判断需求/范围 | 经 Project document operation |
| Design | 当前系统怎么设计，current integral | 推理当前状态第一入口 | 架构现状变化就地更新 |
| ADR | 一次审慎决策的 append-only diff | 明确问“当年为什么” | 新写/supersede，不回改历史 |
| Research | 调研快照/设计深挖，无 current authority | 需要证据或调研背景 | 必须带去锚定标记 |
| Runbook | 会再次执行的操作程序 | 执行部署/恢复/运维 | 与一次性调查分开 |
| Reference | 仍在使用的活参考 | 查稳定机制/词表 | 不承载 current design 真相 |

### 7.3 默认 Source 模板留在代码

ProjectContext 以宿主 ref 生成：

```text
repo://<project>/docs/product/
repo://<project>/docs/design/
repo://<project>/docs/adr/
repo://<project>/docs/research/
repo://<project>/docs/                 # runbook/reference 由 schema/索引区分
memory://project/<project>
project-intent://<project>/...
```

这些模板对所有 Project 相同，放在代码；DB 不逐 Project 重复存储。只有额外 ref、禁用/收窄、外部材料
绑定等实例差异进入 ContextConfig。

### 7.4 多文种如何进入 Hand Session

当前 `CLAUDE.md` 用一张静态表告诉 Agent 有哪些目录。目标流程改为：

```text
ProjectContext.guide/instructions（代码）
+ 具体 Project ContextConfig（DB）
+ 当前 ContextEnvironment
→ project://<project>/context ContextPack
→ Session boundary 注入短说明 + Source 索引
→ Agent 按需读本地文件或 MCP Resource
```

正文不自动注入。若 Hand 本地已 checkout 当前项目，优先直接读文件；跨项目、座舱或无本地副本时走
MCP Resource。

### 7.5 Project Instructions

至少包含：

- 现状先读 Design，不从 ADR 堆推导；
- ADR 只在追问历史决策时读取；
- Research 无权威，不可冒充 current Canon；
- Product 是产品边界；
- Runbook 是可重复操作程序，一次性调查归 Research；
- 架构决策进入 ADR，并同步更新对应 Design；
- 影响未来 Agent 的长期事实进入 Project Memory；
- 跨机消息走 handoff 协议，已发送文件不回改；
- 业务修改经目标 Manager，不直接旁路 authority。

### 7.6 文档组件归位

目标代码布局：

```text
project/
├── model.py
├── manager.py
├── context.py
├── documents/
│   ├── schemas/
│   ├── templates/
│   └── ops/
└── ...
```

现顶层 `context/documents/` 的 Project 文种 schema/template/validator 迁入 `project/documents/`。
文档记录标准若被多个域共用，可由 `domain` 提供纯机制基类，但 Project 文种定义与生命周期不再由一个
全局 Context 公民拥有。

## 8. WorkItem Context

### 8.1 类型级组成

```text
WorkItemContext
├── WorkItem Model
├── Ask / objective / success criteria / constraints
├── Work Unit
│   ├── spec
│   ├── plan
│   ├── acceptance
│   ├── reports
│   ├── outputs
│   └── artifact-index
├── Backlog Card/DAG
├── Card mailbox
├── lease / run events
├── selected Project/Goal constraints
└── explicit Memory/Desk/Notebook refs
```

### 8.2 默认 Sources

- WorkItem Model projection；
- 当前 Card DESCRIPTION；
- `INHERITED`；
- `NOTES`；
- dependency completion summaries；
- Work Unit spec/plan/acceptance；
- 所属 Project Context 的必要切片/ref；
- 相关 Goal Context refs；
- ContextConfig 显式绑定的外部 Source。

### 8.3 默认 Sinks

- Card 内过程信息：Backlog Card sections；
- 给下一执行者：`NOTES` / completion summary；
- 新发现：`FINDING`；
- 完整过程分析：Work Unit `reports/`；
- 正式交付：Artifact Index；
- 长期项目现状：Project Design；
- 审慎决策：Project ADR；
- 可复用长期事实：Project/Global Memory；
- 个人知识：显式允许时 Notebook operation。

### 8.4 默认 Channels

| Channel | 用途 | Authority |
| --- | --- | --- |
| Card DESCRIPTION | 本卡执行边界 | Backlog Markdown |
| INHERITED | 上游依赖投影 | Backlog 派生/投影 |
| NOTES | 当前 Hand 给下一只 Hand 的续命信息 | Backlog Markdown |
| FINDING | 给人和下游的发现 | Backlog Markdown |
| completion summary | 跨 Card 交接 | Run event/outbox + downstream projection |
| pending/approval | 需要人输入/批准 | Gateway/Brain runtime pending |
| report | 跨卡、跨节点完整分析 | Work Unit |
| handoff file | 跨机器异步交接 | Project Git handoff protocol |

不新增 ContextRecord、ContextHandoff 或 Context Ledger；复用以上 authority。

### 8.5 Instructions

- 当前 Card 是执行 scope；
- 下游不得依赖完整 transcript，只依赖显式 handoff/summary/ref；
- FINDING/ACCEPTANCE 属人侧投影，不自动塞进 worker prompt；
- 跨 Card 的完整分析写 report，不把 Card body 膨胀为知识库；
- 正式产物进入 Artifact Index；
- 关单时判断哪些结论在 WorkItem 外仍成立，再经目标域 operation 沉淀；
- Session transcript 默认不进入长期层；
- Desk/Notebook 只接收显式绑定 ref，不全库扫描。

### 8.6 删除旧 `context.root_ref`

旧 WorkItem：

```text
context:
  root_ref
  revision
```

目标不保留该兼容形状。Work Unit binding 进入新 ContextConfig 的实例元信息，例如：

```json
{
  "version": 1,
  "environment": {
    "session_policy": "current",
    "memory_scopes": ["project"],
    "desk_policy": "explicit-refs",
    "notebook_policy": "explicit-refs",
    "inheritance": ["project", "goals"]
  },
  "sources": [
    {"kind": "work-unit", "ref": "work://one-creator/wi_x-title"}
  ],
  "sinks": [],
  "channels": []
}
```

WorkItemContext 根据 `work-unit` ref 和类型默认规则派生 spec/plan/report/artifact-index 具体地址，不在 DB
重复存每个默认子路径。

### 8.7 Fresh cut，不迁旧 WorkItem

本设计接受旧 WorkItem/Context 数据可删除，不做 dual-read 或字段迁移：

1. 停止旧写者；
2. 导出一次仅供审计的删除清单；
3. 删除旧 WorkItem rows、lease/run state；
4. 同步清理或归档对应 Work Unit/Backlog，避免孤儿；
5. 上线新 Object DB schema 与 required ContextConfig；
6. 新建 WorkItem 全部走新模型；
7. 删除 `context.root_ref` fallback、旧 carrier 依赖和兼容读路径。

这是不可逆 fresh cut，实施计划必须单列人工确认门和恢复方案；不得把“可以不迁”实现成只删 DB 字段、
却留下无法寻址的 Work Unit/Board。

## 9. Memory、Desk、Notebook 与 Session

### 9.1 Memory

Memory 是独立长期正文 authority。Context Protocol 只声明：

- 哪些 Memory scope 可读；
- 何时读取；
- 哪类结论可作为沉淀候选；
- 写入必须调用哪个 Memory operation。

Hand private memory、OC global/project memory 不双写。

### 9.2 Desk

Desk 是 principal scope 的未归类输入池与通用文件 authority：

- Environment 提供已认证 Desk handle；
- ContextConfig 只保存显式 `desk://` refs；
- Inventory 将显式 ref 标成 input/evidence；
- 不扫描整个 Desk；
- move/trash/restore 由 Desk operation 执行；
- 被某 Context 引用不改变 Desk authority。

### 9.3 Notebook

Notebook 保持独立个人知识 authority：

- Environment 可提供 Notebook handle；
- ContextConfig 只保存显式 `notebook://` refs 或显式 sink policy；
- 不全库扫描、不吞并进 Object DB；
- Notebook 正文、链接、编辑、Git 同步与恢复由 Notebook 管；
- Context 可把 Notebook 内容作为 Source，也可经 Notebook operation 沉淀；
- Notebook 是否升为一级公民不影响本接口关系。

### 9.4 Session

Session 是当前 Hand/Provider 的执行窗口：

- `ContextEnvironmentConfig.session_policy=current` 表示编译时可使用当前 Session 能力；
- 真实 session handle/ID 只在 `ContextEnvironment`；
- transcript 属 Provider/Hand authority；
- 不把 transcript 全量复制进 ContextConfig/Object DB；
- 只有显式 NOTES、summary、report、Memory deposit 等上浮结果进入长期 authority。

## 10. 反射

### 10.1 Manager 注册 Context Protocol

```python
class ProjectManager(
    Manager,
    owns=[Project],
    context=ProjectContext,
):
    ...
```

`Manager` 在类创建时验证：

- `context` 实现 `ContextProtocol`；
- `owns` 中的 ContextEnabledCitizen 具备 required ContextConfig；
- Context resource address 与宿主 scheme 同域；
- 类型默认的 source/sink/channel id 全局稳定；
- Context operation 不绕过目标域。

### 10.2 反射输出

自动生成宿主 scheme 下的 Context Resource：

```text
goal://<goal>/context
project://<project>/context
workitem://<project>/<workitem>/context
```

不新建 `context://` 总前缀。Resource payload 是 `ContextPack` 或其 receiver-specific projection。

同时反射：

- ContextConfig JSON schema；
- required member 约束；
- Source/Sink/Channel 类型目录；
- Context validators；
- disclosure 元数据；
- 允许的宿主 Context mutation。

### 10.3 Operation 闭集不增加第四种 kind

Context read 是有地址的派生 `read`；ContextConfig 更新仍是宿主 `write/append/amend`。不新增 `@context`
operation kind。

标准宿主操作可由通用 Manager 机械复用生成，但 wire 名保留域前缀：

```text
goal_context_bind / goal_context_unbind
project_context_bind / project_context_unbind
workitem_context_bind / workitem_context_unbind
```

这些操作：

- target 是宿主对象；
- 使用宿主 revision/CAS；
- 只能改 ContextConfig 白名单；
- 不能删除 required ContextConfig；
- 不能写外部正文；
- 是否进入 Hand L3 由 Disclosure 决定，默认管理写面不常驻列出。

### 10.4 现有 domain 反射链

Context Protocol 加入前，domain 已经有两条反射输出和一条目录投影：

```text
Citizen 字段/类型/Field
  → JSON Schema
  → Manager tool 参数约束

Manager 方法/OperationSpec/docstring
  ├─ 无稳定地址的 read/compile + write family
  │    → MCP Tool(name + description + inputSchema)
  └─ 带稳定地址的 read
       → MCP Resource(uriTemplate + title + mime + annotations)

DomainManifest
  → CapabilityCatalog
  → Disclosure 的 domain/command/profile/tool/resource 目录
```

三者职责不同：

| 输出 | 回答 | 是否自动进入 LLM |
| --- | --- | --- |
| MCP Tool | 模型可调用什么动作或查询 | 由 Hand 的工具披露策略决定；注册不等于全量常驻 |
| MCP Resource | 哪个稳定 URI 可读取什么内容 | 否；只有读取后正文才进入当前 Session |
| CapabilityCatalog | 系统有哪些域、能力、命令和资源 | 否；它是 Disclosure 和运行时查目录的派生索引 |

Tool 的 `description` 来自 Manager 方法 docstring，用于 discovery/选择；Resource 的 title、mime、audience
来自 `@read` 元数据。它们都不是最终 Session Context。

### 10.5 新 Context 复用同一套反射，不增加第四条协议面

Context Protocol 不是另起一套“给 LLM 的 API”，而是接入现有三条输出：

```text
ContextConfig
  → Citizen nested field schema
  → Object DB context_json 校验
  → 宿主 context bind/unbind/update Tool schema

ContextProtocol.guide/inventory/instructions
  → compile(subject, environment)
  → ContextPack
  → 宿主 scheme 的 MCP Resource
     goal://.../context
     project://.../context
     workitem://.../context

Context Source/Sink/Channel declarations
  → DomainManifest / CapabilityCatalog / Disclosure 派生目录
```

因此新 Context 使用的仍是 MCP 的两个既有原语：

- **Tools**：修改宿主及其 ContextConfig，或执行没有稳定地址的查询；
- **Resources**：读取有稳定宿主地址的 ContextPack 及其 Source 正文。

不新增：

- `@context` operation kind；
- MCP 第三种私有接口；
- 通用 `context_compile` Tool；
- `context://` 总路由；
- Context Resource 与 Tool 两套等价读面。

`goal://.../context` 等地址已经稳定，按“有地址用 Resource、要搜索才用 Tool”的既有判据，不应再为
同一个读取动作注册 Tool。

### 10.6 一个 compiler，两个 adapter，不是两份实现

ContextPack 有两类消费者：

1. Agent/Cockpit 按需读取宿主 Context Resource；
2. Runner、Command、Gateway 在建立 Session 前主动取得 ContextPack。

两类消费者必须调用同一个纯编译入口：

```text
ContextProtocol.compile(subject, environment)  # 唯一语义实现
          │
          ├─ MCP Resource adapter              # 跨进程/按需读取
          └─ Session boundary adapter          # 创建 run 前主动投递
```

Session boundary 与 Brain 同进程时可直接调用 application service；在远端时通过 MCP
`resources/read` 获取。无论传输路径如何，都不得各自重写 guide/inventory/instructions 的拼装逻辑。

MCP Resource 是 transport/access，Session boundary 是 injection。二者共用 compiler，所以没有第二份
Context truth；它们也不能互相代替：Resource 注册只让内容可取，Session boundary 才决定本次实际投递。

### 10.7 退役当前 Context 的双读面

当前 Context 同一类正文同时存在：

- `context_read` Tool；
- `repo://`、`work://`、`memory://`、`desk://` 等 MCP Resources；
- 手写 `context://index` 聚合入口。

这是迁移兼容形状，不是目标架构。新设计完成后：

- 有稳定地址的正文只保留 Resource；
- Panel/Runner 等消费者迁到 Resource 或统一 application service 后删除 `context_read` Tool；
- 各域反射自己的 Resources，删除手写聚合注册和 `context://index` 母路由；
- 搜索、过滤、诊断等没有单一稳定地址的动作才继续使用 Tool；
- CapabilityCatalog 负责全局发现，不再由 Context 维护第二份 resource registry。

## 11. Context 如何真正进入一次 Agent Session

### 11.1 反射不是注入

```text
ContextProtocol → MCP Resource / CapabilityCatalog
```

只表示“可发现、可读取”，不会自动进入模型。必须由 Session boundary 显式消费。

### 11.2 三个 Session boundary

| 入口 | 已知主体 | 消费方式 |
| --- | --- | --- |
| Runner | Card → WorkItem | 编译 WorkItemContext 后创建 Claude/Codex/Hermes run |
| Command | `/ocgoal`、`/project`、`/work` 参数/当前对象 | 命令阶段加载对应 ContextPack |
| Gateway/Cockpit Action | 页面对象/Action target ref | relay 前编译对应 ContextPack |

普通临时聊天没有 Goal/Project/WorkItem 主体时，不伪造 ContextEnabledCitizen；只使用 Hand Session 与必要
全局入口。

### 11.3 Session Envelope

真正进入 LLM 的内容分四段：

```text
1. Hand Environment
   role、tool policy、session continuity、runtime safety

2. Subject
   来自 Model 的当前对象最小事实

3. Context
  guide + instructions + inventory 短索引

4. On-demand Sources
   Agent 真需要时才读的本地文件/MCP Resource
```

`guide()` 不装具体事情信息；Subject 段负责具体对象事实。

### 11.4 组合与优先级

WorkItem 执行可关联 Project 和多个 Goal，但不递归内联全部上游 Brief：

```text
Environment safety
→ Project 固定纪律/必要 Source
→ Goal 必要约束
→ WorkItem 纪律与 Source
→ Card/Run 当前执行边界
```

规则：

- 上游 Context 默认以 ref 出现；
- 只有标为 required 的小块可内联；
- 去重后再进预算；
- 更具体层可以收窄，不得放宽安全与 authority 边界；
- Card scope 不得被 Project 长期材料淹没；
- 所有截断与遗漏必须披露。

### 11.5 当前 Runner 样板的扩展

当前 `work_context` 已将 Card DESCRIPTION、INHERITED、NOTES 与 dependency summaries 编译进 worker
prompt。目标不是推翻它，而是让它成为 WorkItemContext inventory/brief 的 Card 子投影：

```text
WorkItem ContextPack
├── Subject（WorkItem 最小事实）
├── WorkItem guide/instructions
├── Work Unit / Project / Goal ref index
└── Card projection
    ├── DESCRIPTION
    ├── INHERITED
    ├── NOTES
    └── dependency summaries
```

FINDING/ACCEPTANCE 继续属于人侧投影，不自动进入 worker prompt。

## 12. 顶层 `context/` 的解体与归位

目标状态下不再有独立 Context 一级公民、ContextManager 或 Context domain manifest。

| 当前内容 | 目标归属 |
| --- | --- |
| `Carrier` / `ContextSlot` / `HarvestSpecial` | 由 ContextProtocol 的 Source/Sink/Channel typed declarations 取代 |
| Context `model.py/manager.py/domain.yaml` | 删除 |
| ref syntax / MCP Resource read | Brain Resource boundary + 各域反射 |
| `exposure` | Disclosure |
| Project 六文种 | ProjectContext + Project 文档组件 |
| WorkItem 文种 | `workitem/context.py` + Work Unit 组件 |
| Memory 声明/写面 | Memory domain |
| Desk 声明/写面 | Desk domain |
| Notebook 声明/写面 | Notebook authority/domain |
| Session transcript | Hand/Provider/Execution |
| budget/trim | ContextPack compiler + Disclosure |
| harvest destinations | 各 DomainContext 的 Sink declarations |
| 全局 carrier catalog | 由每域 Context Protocol 反射出的 Context catalog 取代 |

若仍需要一张全局可观测目录，它只能是从各 `ContextProtocol` 反射生成的派生 catalog，不得重新成为
手写第二 truth。

## 13. 验证与完成门

### 13.1 结构闸

- 每个 ContextEnabledCitizen 的 `context_json` 非空、schema 合法；
- 静态 guide/instructions 不出现在 DB；
- ContextConfig 不含绝对路径、正文、session id、token 或 handle；
- Source/Sink/Channel id 在域内唯一；
- Sink operation 必须存在于 Capability Catalog；
- ref scheme 必须可解析且 owner 明确；
- Context resource 使用宿主 scheme，无独立 context id。

### 13.2 Authority 闸

- Goal/Project/WorkItem 结构化 truth 只在 Object DB；
- Project YAML 不再是可写第二 authority；
- Project 文档仍只在 Project Git；
- Work Unit、Backlog、Memory、Desk、Notebook 不被复制进 Object DB；
- projection/cache/recovery 不能回写。

### 13.3 Session 闸

- 每个 Runner/Command/Gateway 入口明确消费哪个 ContextPack；
- 无消费者的 Context Resource 不算“已接入 Session”；
- ContextPack 中 Subject 与 Context Guide 分栏，不混写；
- 默认不注入正文；
- truncation/omission 有 disclosure；
- partner/非 founder 的不可见资源与 not-found 同貌。

### 13.4 跨 Agent 闸

- 下游 Agent 不依赖完整上游 transcript；
- Card NOTES/summary/report 等既有 channel 能完成冷启动接手；
- 不新增 Context ledger；
- handoff 写入失败必须可见；
- 每个长期沉淀都有目标域 operation 和 provenance ref。

### 13.5 Fresh cut 闸

- 旧写者全部停止；
- 旧 WorkItem 删除清单经人工确认；
- DB、Work Unit、Backlog 清理范围一致；
- 没有 dual-read、dual-write 或 legacy fallback；
- 空根恢复演练能重建 Object DB、Project documents、Memory、Desk、Notebook 各自 authority；
- 业务 smoke 证明 Goal→Project→WorkItem→Card→ContextPack→Agent Session 主链成立。

## 14. 非目标

本设计不做：

- 通用 Content Resource Profile；
- 万能 Context CRUD；
- Context ID 与 Context 状态机；
- 把所有正文放进 SQLite；
- 把 Notebook 吞并为 Context 子目录；
- 把 Session transcript 全量持久化到 Object DB；
- 重新发明 A2A、MCP、Backlog mailbox 或 Provider session；
- 为了目录对称把所有 Citizen 都变成 ContextEnabledCitizen；
- 在 Context 重构中顺手迁 Team/Infra/Architecture authority；
- 依赖某一只 Hand 的私有自动注入机制。

## 15. 实施计划必须回答的问题

后续实施计划至少拆清：

1. 中心 `state/oc.db` schema、owner/visibility/member 查询与 principal DB cutover；
2. `domain/context.py` 的最小类型、schema 与反射 API；
3. Goal/Project/WorkItem 的 ContextConfig 默认值和实例 binding；
4. Goal/Project YAML 到 Object DB 的一次性导入、冻结与退役；
5. WorkItem old-data fresh cut 的人工确认、删除与恢复；
6. Project 文种从顶层 Context 归位 Project 的文件移动和 validator 更新；
7. WorkItem `context.root_ref` 消失后的 Work Unit、Board、Artifact 寻址；
8. Runner、Command、Gateway 三个 Session boundary 的 ContextPack 接线；
9. Context mutation、approval、audit、CAS 与 post-validation；
10. Capability Catalog、MCP Resources、Disclosure 和 generated catalog 的更新；
11. Storage Catalog、backup/recovery export、doctor 与 restore drill；
12. 删除旧 ContextManager、carrier registry、Context façade 和全部 fallback 的顺序。

## 16. 最终目标形状

```text
                    domain/context.py
                   ContextProtocol
                          │
          ┌───────────────┼────────────────┐
          ▼               ▼                ▼
    GoalContext      ProjectContext    WorkItemContext
          │               │                │
          ▼               ▼                ▼
       Goal row        Project row       WorkItem row
       context_json    context_json      context_json
          └───────────────┴────────────────┘
                          │
                 中心 state/oc.db
                 owner/visibility 隔离
                          │
          ContextEnvironmentConfig + 执行现场
                          │
                          ▼
                 ContextEnvironment
                          │
         guide + inventory + instructions
                          │
                          ▼
                     ContextPack
                          │
              Runner / Command / Gateway
                          │
                          ▼
                    Hand / LLM Session
                          │
              按需读取稳定 Resource refs
                          │
      ┌───────────┬──────────┬───────┬──────────┐
      ▼           ▼          ▼       ▼          ▼
 Project Git   Work Unit   Memory    Desk     Notebook
```

核心裁决浓缩为八条：

1. **Context 是 domain 元协议，不是独立一级公民。**
2. **每个 ContextEnabledCitizen 都有 required ContextConfig，但没有 Context ID。**
3. **静态 guide、默认资料地图、操作规范和纪律在代码中；DB 只存实例差异元信息。**
4. **ContextEnvironmentConfig 持久化，ContextEnvironment 按每次执行解析。**
5. **guide / inventory / instructions 分开，compile 只负责最终拼装。**
6. **Goal、Project、WorkItem 等结构化对象统一进入中心 Object DB，按 owner/visibility 逻辑隔离。**
7. **Project 文档、Work Unit、Memory、Desk、Notebook 正文保持各自 authority，以稳定 ref 接入。**
8. **Context 通过 Runner、Command、Gateway 的 Session boundary 真正进入 Hand；反射和 Resource 只负责可发现，不冒充已注入。**

---

*维护：本章实施前保持 `draft`；ADR 接受且代码完成 fresh cut 后，更新/接替现有 Context Canon，并刷新 `last_reconciled`。*
