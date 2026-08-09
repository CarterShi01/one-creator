---
doc: design
title: "OC 系统模型 — 六根功能轴 · 两根工作轴 · 四根正交轴"
status: current
summary: "系统按六根功能轴分解:声明面(有哪些一级公民)· 上下文面(交互沟通与基本操作)· 控制面(控制动作:CRUD/状态机/append/正文写)· 命令面(渐进披露体现在命令设计)· 存储面(sqlite/文件/markdown)· 治理面(meta role + 各公民自己的 *-ops)。另有两根工作轴(业务/执行)与四根正交轴(Role/Engine/Hand/A2A),三套分解回答不同问题,别混"
canon: system-axes
adrs: ["0102", "0009", "0010", "0021", "0033", "0034", "0079", "0080", "0081", "0083", "0097", "0098", "0099", "0100", "0101", "0035"]
last_reconciled: "2026-08-08"
---

# OC 系统模型

OC 是超级个体的上下文操作系统。它不自造规划脑或执行平台，而是在 MCP / AG-UI / 按需 A2A
协议边界上编译恰好保真的 Context，并把现有开源部件缝成可移植工作流。

> **本章有三套分解，回答的问题不同，别混：**
> §0 **六根功能轴** = 系统**按职责**怎么切(目录长这样的原因) ·
> §1 **两根工作轴** = 一件活**怎么流动** ·
> §3 **四根正交轴** = 一次执行**由谁在哪跑**。

## 0. 六根功能轴(系统分解的 canon)

每根轴回答一个不同的问题。**一句话串起来:有什么 · 怎么描述 · 怎么操作 · 怎么触达 · 住哪 · 谁管。**

### ① 声明面 · Declaration —— 「系统里**有哪些**一级公民，各自是什么」

| | |
|---|---|
| **管什么** | 一级公民的**存在与自我声明**:它的真相在哪、有哪些 ref/resource、能怎么改、谁管、出哪些命令 |
| **落在哪** | **7 个公民**各自的目录:`goal/` `team/` `project/` `infra/` `workitem/` `context/` `architecture/`<br>每个 = `<citizen>/domain.yaml`(声明) + `<citizen>/core/`(as-code 声明源) + `<x>-ops/`(治理) + `manager` |
| **判据(三条都要)** | 有 as-code 声明源 · 有自己的 manager · 有自己的 `*-ops/`。缺一条就不是公民 —— ADR 0101 据此删掉 `capability/`(只占第一条)与 `memory/`·`execution/`(一条都不占) |
| **元规范** | **`domain/`** —— `core/domain-manifest.schema.json`(什么算一个一级公民)+ `ops/validate_domains.py`(跨 8 份校验)+ `ops/gen-domain-capabilities.py`(编成全局名录) |
| **为什么元规范单独一个顶层** | manifest 的 8 项必填**横跨全部六轴**(见 §0.1),它不归任何单一公民。放进任何一个公民目录都会让那个公民变成**母域** —— `resources.yaml` 让 team 成过母域(ADR 0099 拆的就是它),`context/` 也当过一次(ADR 0101 拆的是它) |

### ② 上下文面 · Context —— 「工作过程中**产生了什么**，以及基本操作」

| | |
|---|---|
| **管什么** | **交互沟通**:工作过程中产生、无界积累、可定期精简的东西 + 这一类东西的**基本操作** |
| **落在哪** | `context/`(它**自己也是①的一员**,双重身份) |
| **总层** | `api.py`(唯一读门)· `core/carrier.schema.json`(字段闭集)· `ops/{derive_tier,validate_carriers}.py` · `materialize/compile/carriers.py` |
| **分层(component)** | `documents/` 六文种 · `workitem/` 单期 spec/plan/report · `memory/` 中心化记忆(只有协议) · `session/` 会话(federated) |
| **声明源** | 19 条 carrier:`context/domain.yaml` 15 条 + `workitem/domain.yaml` 4 条。`memory`/`execution` 那 7 条随目录删除迁入 context —— 它们的载体本就归②,truth 归属由 `truth_owner` 如实记 |
| **展开** | [`context-layers.md`](context-layers.md) |

### ③ 控制面 · Control —— 「**怎么操作**」

| | |
|---|---|
| **管什么** | **所有的控制动作**。⚠️ **不是 CRUD** —— CRUD 只是其中一类 |
| **动作四类**(实测 15 个 mutation) | **CRUD**:`area_upsert` `goal_upsert` `project_upsert` `team_upsert` `workitem_create` `workitem_update`<br>**状态机**:`workitem_accept` `workitem_cancel` `workitem_abandon`<br>**append**:`workitem_ledger` `learn_deposit`<br>**正文写**:`memory_write` `memory_doc_write` `memory_ingest_adr` `memory_unit_open` |
| **落在哪** | `brain-mcp/` —— `domains/`(13 域,**与①的 6 个公民是两份清单**,别混)· `usecases/`(11 用例)· `kernel/`(横切边界)· `app/`(组装与聚合)· `offline/`(不在请求路径上) |
| **面的收窄** | `kernel/boundary/persona.py` 按 principal×role 出三个面:hand 42 / cockpit 97 / panel 59 |
| **展开** | [`control-plane.md`](control-plane.md) · [`brain-mcp-architecture.md`](brain-mcp-architecture.md) |

### ④ 命令面 · Command —— 「人与手**怎么触达**」

| | |
|---|---|
| **管什么** | 渐进披露 —— **它体现在命令的设计上**,不是一个独立模块 |
| **落在哪** | `team/core/commands/*.md` —— 编译列/收敛列四条(`/ask` `/do` `/result` `/next`)+ 四条域前门(`/team` `/work` `/project` `/ocgoal`)+ 两条横切(`/learn` `/brain`) |
| **手侧物化** | `team/materialize/compile/{cc,codex}/` —— 同一份 spec 投到各手 |
| **常驻只给路标** | 名录进 payload、正文按需下钻;常驻成本 = O(域数) 不是 O(能力数) |
| **展开** | [`command-surface.md`](command-surface.md) · [`disclosure-plane.md`](disclosure-plane.md) · [`hand-oc-contact-surface.md`](hand-oc-contact-surface.md) |

### ⑤ 存储面 · Storage —— 「真相**住在哪**」

| | |
|---|---|
| **管什么** | 三种介质的支持,形态由四问推导(谁写 · 增长有没有界 · 归谁 · 谁读) |
| **sqlite** | `<home>/oc.db` —— **有界结构**:`workitem` `record` `work_lease` `session` `export_state` 五张表。唯一实现 `brain-mcp/kernel/oc_store.py`,导出 `kernel/oc_export.py` |
| **markdown** | `<home>/memory/` —— **无界正文**:tier1 单期 Context + tier3 长期记忆。布局 `brain-mcp/domains/memory/memory_space.py` |
| **本地文件(git)** | 项目 repo —— 人写的声明(`*/core/`)· 六文种(`docs/`)· 派生物(`*/.gen/`) |
| **展开** | [`storage-plane.md`](storage-plane.md) · [`runtime-storage-plane.md`](runtime-storage-plane.md) · [`memory-plane.md`](memory-plane.md) |

### ⑥ 治理面 · Governance —— 「**谁来管** + **用什么管**」

| | |
|---|---|
| **管什么** | 一级公民资源的管理。**最终体现在 team 的 meta role 上** |
| **谁管(meta role)** | `team/core/roster.yaml` 的 **7 个** manager:`team-builder` · `context-manager` · `goal-manager` · `project-manager` · `infra-manager` · `workitem-manager` · **`system-architect`**(管系统模型本身,ADR 0102)<br>每个公民的 `domain.yaml` 用 `manager` 字段指向它们 |
| **用什么管(治理工具箱)** | **各公民自己的 `*-ops/`**,不是只有 team 的:<br>`goal/goal-ops/` · `team/team-ops/` · `project/project-ops/` · `infra/infra-ops/` · `workitem/workitem-ops/` · `context/ops/` · `architecture/architecture-ops/`<br>**7 个公民 7 套,一一对应** —— 这正是①判据第三条 |
| **判据** | `<x>-ops/` = **带判断**的治理动作(校验 · 体检 · 清扫 · 生成索引);`materialize/` = **确定性**编译器。两者分开,否则派生视图的 diff 不能当 in-sync 闸用 |
| **展开** | [`declaration-modules.md`](declaration-modules.md) · [`team-meta-model.md`](team-meta-model.md) |

### 0.1 为什么 `domain/` 不属于任何单一公民

Domain Manifest 的 8 项必填**每一项都落在不同的轴上** —— 这就是它必须独立的证据:

| manifest 必填 | 属于哪根轴 |
|---|---|
| `truth` | ⑤ 存储面 |
| `refs` · `resources` | ② 上下文面 |
| `mutations` | ③ 控制面 |
| `ops` · `manager` | ⑥ 治理面 |
| `commands` · `disclosure` | ④ 命令面 |

**它是「什么算一个一级公民」的出生控制,是 ① 声明面自己的元规范。**

### 0.2 一张图

```
                          👤 人                    🖐 手(CC / Codex)
                            │                          │
                            └────────────┬─────────────┘
                                         ▼
        ┌────────────────────────────────────────────────────────────┐
        │  ④ 命令面 · Command          「怎么触达」                    │
        │     /ask /do /next /result · /team /work /project /ocgoal   │
        │     渐进披露 = 常驻只给路标,下钻按需                          │
        │     team/core/commands/  ·  team/materialize/compile/{cc,codex}
        └────────────────────────────┬───────────────────────────────┘
                                     ▼
        ┌────────────────────────────────────────────────────────────┐
        │  ③ 控制面 · Control          「怎么操作」                    │
        │     控制动作 = CRUD ∪ 状态机 ∪ append ∪ 正文写               │
        │     brain-mcp/{domains,usecases,kernel,app,offline}         │
        │     三面按 principal×role 收窄  42 / 97 / 59                │
        └────────────────────────────┬───────────────────────────────┘
                                     ▼
   ┌──────────────────────────────────────────────┐   ┌─────────────────────────┐
   │  ① 声明面 · Declaration    「有什么」          │◀──│ ⑥ 治理面 · Governance   │
   │                                               │管理│    「谁管 + 用什么管」    │
   │   goal · team · project · infra               │   │                         │
   │   workitem · context · architecture  (7 个)    │   │ meta role(谁)           │
   │   每个 = <citizen>/domain.yaml + core/        │   │  team/core/roster.yaml  │
   │                                               │   │  7 个 manager           │
   │   元规范:domain/                              │   │                         │
   │     core/domain-manifest.schema.json          │   │ 治理工具箱(用什么)       │
   │     ops/validate_domains.py                   │   │  goal/goal-ops          │
   │     ops/gen-domain-capabilities.py            │   │  team/team-ops          │
   └───────────────────┬──────────────────────────┘   │  project/project-ops    │
                       │ 用什么描述自己 / 产生了什么      │  infra/infra-ops        │
                       ▼                               │  workitem/workitem-ops  │
   ┌──────────────────────────────────────────────┐   │  context/ops            │
   │  ② 上下文面 · Context   「交互沟通 + 基本操作」 │   │  (7 公民 7 套一一对应)  │
   │                                               │   └─────────────────────────┘
   │   总:api.py · core/carrier.schema.json        │
   │       ops/ · materialize/compile/             │
   │   分:documents · workitem · memory · session   │
   │   context/                                    │
   └───────────────────┬──────────────────────────┘
                       ▼
   ┌─────────────────────────────────────────────────────────────────┐
   │  ⑤ 存储面 · Storage            「住哪」                          │
   │     sqlite    <home>/oc.db      有界结构  kernel/oc_store.py     │
   │     markdown  <home>/memory/    无界正文  domains/memory/         │
   │     本地文件   git repo          声明 · 六文种 · 派生物            │
   └─────────────────────────────────────────────────────────────────┘
```

**读法**:④③ 是**动作**,自上而下穿过;①② 是**事实**,②描述①;⑥ 从旁边管①;⑤ 托住全部。

### 0.3 这张图是**可查询的**(ADR 0102)

上面这些不只是散文 —— 它们编成了一张机读的图,住 `architecture/`:

```bash
python3 architecture/materialize/compile/model.py    # 94 节点 · 100 边
```

三个只读查询动词(MCP 面同名工具,**三面都给**):

| 动词 | 回答 |
|---|---|
| `architecture_map()` | 这个系统由什么组成 —— 六轴 + 每轴挂着谁 |
| `architecture_locate(x)` | X 是什么 · 归哪根轴 · canon 在哪 · 谁管 · 声明源在哪 |
| `architecture_impact(x)` | 改 X 要动哪些地方(沿边走一跳) |

**`locate` 是 `/brain` 与座舱行动窗口的第一落点** —— 认出来就直接答并转派,认不出才走原路。

图由**五份已有声明 join** 而来,一条不重抄:`architecture/core/axes.yaml`(唯一新增的手写事实)+
7 份 `domain.yaml` + 29 张语义卡 + 35 篇 canon frontmatter + 落点目录。
大部分边是**推**出来的(`concept→axis` 经卡的 `domain`、`meta-role→citizen` 经 `manager` 字段、
`canon→concept` 经卡自己 `source_refs` 里指的设计章),所以**改声明源图就自动跟着变**。

> ⚠️ **出生控制**:`architecture/` 只声明「轴」与两类边,**不声明任何节点的事实** ——
> 每个非 `axis` 节点必须能追到别处的声明源,追不到的不许存在(闸 `validate_model.py` 规则 1)。
> 没有这条它会变成第四个母域(team / context / capability 已各犯过一次)。

**它上线当天自己报出两个缺口**:10 张语义卡没有 canon 章节 · 33 篇设计章没有 `canon:` 字段。
两条都是**声明侧**的缺口 —— 模型的价值正在于让原本看不见的东西可见。

### 0.4 不在这六轴上的顶层目录

`cockpit/`(座舱 UI)· `external/`(第三方预构建件)· `docs/` · `e2e/` · `tools/` ·
`workflows/` · `founder-ambient/` —— 它们是**部署面与外围**,不参与这套职责分解。

> **2026-08-08(ADR 0101)删掉四个顶层**:`capability/` → 并回 `team/core/catalog.yaml` ·
> `disclosure/` → 编译器与派生物删除、`slot_cost.py` 归 `team/team-ops/` ·
> `memory/` 与 `execution/` → carrier 与 mutation 迁入 `context/`、`board://` 迁入 `workitem/`。
> 顶层从 19 个降到 **15 个**,一级公民从 8 个降到 **6 个**。

## 1. 两根工作轴

```text
业务轴:Area → Goal → Project → WorkItem → Artifact / Record
执行轴:WorkItem.root_card_ref → Hermes Card DAG → Run → Worker Lane
```

| 对象 | authority | 回答 |
|---|---|---|
| Area / Goal | `goal/core/` | 长期维持什么、阶段拿下什么 |
| Project | `project/core/` + 项目 repo | 代码/决策/记忆归属在哪里 |
| WorkItem | `$HERMES_HOME/oc.db`(`workitem` 表,ADR 0097) | 一次完整业务改变、共享 Context、整体验收 |
| Task/Card | Hermes `tasks` | 哪个 Role 现在做哪一项 |
| DAG | Hermes `task_links` | 依赖与解锁关系 |
| Run | Hermes `task_runs` + events | 一次具体执行尝试 |
| Artifact | WorkItem Artifact Index | 被正式接受的逻辑交付物 |
| Record | `oc.db`(`record` 表,带 owner 列) | 发生了什么、证据引用在哪里 |
| Context / 正文 | `<HERMES_HOME>/memory/`(中心 Memory,ADR 0098) | 下一轮拿什么当底;tier1 单期 · tier3 长期 |

本地没有第二套 Brain Task Store。`task/` 协议、`task_*` MCP、Task backend provider 与
TaskProjection 均已删除。

## 2. Brain MCP 的位置

Brain MCP 是薄控制与投影入口，不是中央规划智能。它负责：

- principal / role 能力面与 fail-closed 准入；
- WorkItem 业务操作与 Hermes root binding；
- Context/Artifact 按接收者裁剪读取；
- Hermes 看板薄反腐层、run-id 并发守卫透传；
- Cockpit metadata-only snapshot、按需 Card 正文与有限动作闭集；
- metadata-only Records；
- 中心 Memory 的唯一消费口（引擎自己没有租户模型，owner/visibility 闸在 brain-mcp 业务层）。

它自身按**域**分解（13 个域 + `usecases`/`kernel`/`app`/`offline`），
骨架见 [`brain-mcp-architecture.md`](brain-mcp-architecture.md)。

规划仍由 Hermes/CC/Codex 等 Agent 完成，细粒度执行事实仍写回 Hermes。

## 3. 四根正交轴

| 轴 | 例子 | 语义 |
|---|---|---|
| Role/Profile | pm、architect、dev、qa | 职责与能力包；Card assignee |
| Engine | hermes、claude-code、codex | 执行平台类型 |
| Hand | hermes-core、cc-core、codex-windows-dev | Engine × Machine 的具体席位 |
| A2A boundary | remote Agent server | 独立远端长期 Task authority |

跨 Role、跨 Engine 都不自动等于 A2A。只要 Hermes 持 Card/Run，外部能力就是 worker lane。
真实远端 authority 出现时才经 agentgateway 增加薄 A2A lane adapter，本地不恢复 Task Store。

## 4. 能力栈

| 层 | 内容 | OC 策略 |
|---|---|---|
| L1 | Brain MCP、声明/Context/WorkItem 协议、glue | 自己持有、薄且可移植 |
| L2 | Hermes、Claude Code、Codex 等通用 Agent | 谁强用谁，随时换 |
| L3 | 浏览器、Notion、GitHub、垂直专业工具 | 优先经 MCP/现有协议复用 |

能力从哪来与工作 authority 在哪是两件事。Team 管 Role 与装备，Infra 管 Machine/Hand/Component，
Hermes 管本地执行，WorkItem 管业务边界。

## 5. 关联章节

**按轴查**(§0 六根功能轴各自的展开):

| 轴 | 展开在 |
|---|---|
| ① 声明面 | [`declaration-modules.md`](declaration-modules.md) · [`domain-resource-protocol.md`](domain-resource-protocol.md) |
| ② 上下文面 | [`context-layers.md`](context-layers.md) · [`context-plane.md`](context-plane.md) |
| ③ 控制面 | [`control-plane.md`](control-plane.md) · [`brain-mcp-architecture.md`](brain-mcp-architecture.md) |
| ④ 命令面 | [`command-surface.md`](command-surface.md) · [`disclosure-plane.md`](disclosure-plane.md) · [`hand-oc-contact-surface.md`](hand-oc-contact-surface.md) |
| ⑤ 存储面 | [`storage-plane.md`](storage-plane.md) · [`runtime-storage-plane.md`](runtime-storage-plane.md) · [`memory-plane.md`](memory-plane.md) |
| ⑥ 治理面 | [`team-meta-model.md`](team-meta-model.md) · [`team-layout.md`](team-layout.md) |

**按对象查**:

- [`workitem-execution.md`](workitem-execution.md)：WorkItem / Card / Run / Workflow / A2A current canon。
- [`context-plane.md`](context-plane.md)：Context carrier 与按接收者编译。
- [`team-meta-model.md`](team-meta-model.md)：Role / Engine / Hand 资源模型。
- [`opc-cockpit.md`](opc-cockpit.md)：人的 exception-first 投影。
- [`control-plane.md`](control-plane.md)：Brain 三个能力面与写边界。

决策史见 ADR 0077（已被取代）、0080、0081、0083；历史实现细节留在 git，不回填进 current 章。
