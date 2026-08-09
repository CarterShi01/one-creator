---
doc: design
title: "WorkItem 与执行模型 — 业务 Context · Hermes Task DAG · Worker Lane · 按需 A2A"
status: current
summary: "WorkItem 是一次完整业务改变及其共享 Context/整体验收；本地 Task/DAG/Run 唯一 authority 是 Hermes Kanban，Workflow 只生成 Card DAG，Role/Profile 经 worker lane 落到不同 Hand/Engine，A2A 只在真实远端 Task authority 出现时经 agentgateway 按需接入"
canon: workitem-execution
adrs: ["0081", "0010", "0019", "0044", "0061", "0080", "0084", "0089", "0095", "0096", "0097", "0098", "0099", "0100"]
last_reconciled: "2026-08-08"
---

# WorkItem 与执行模型

> **本章是 WorkItem/Task/Workflow/Run 边界的 current canon。** ADR 0081 已取代 ADR 0077 的本地
> A2A Task Plane；W0-W7 代码迁移已完成。Brain Task Store、`task_*` MCP、TaskProjection、Task backend
> provider 与伪 Agent capability 已物理删除，生产与代码都只以 Hermes Card/Run 为本地执行 authority。

## 0. 一句话

**WorkItem 管“为什么做、整体怎么算完成、共享什么 Context”；Hermes Task 管“谁现在做哪一项、依赖
谁、跑到哪”；Run 管“一次具体尝试”；Worker Lane 把 Task 交给某个 Engine/Hand。**

## 1. 四层对象

```text
Project
└─ WorkItem                         业务对象 + 最小持久 Context 单元
   └─ Hermes root Task/Card         执行图锚点
      ├─ Task/Card @pm
      ├─ Task/Card @architect
      ├─ Task/Card @dev
      └─ Task/Card @qa
           └─ Run                   一次执行尝试
                └─ Worker Lane      Hermes / CC / Codex / remote
```

| 对象 | 回答 | authority | 不是什么 |
|---|---|---|---|
| WorkItem | 这次完整改变是什么、整体怎么算过 | WorkItem manifest（`oc.db`）+ 中心 Memory 单元 | 不是一张 Card，不分配给唯一 Agent |
| Task/Card | 一个 Role 可独立执行和交接的工作 | Hermes `tasks` | 不是 WorkItem，不另存 Brain Task |
| Task DAG | 哪些 Task 并行、依赖、解锁 | Hermes `task_links` | 不在 `tasks.md` 或 Workflow runtime 复制 |
| Run | 某 Task 的一次 claim/执行/结果 | Hermes `task_runs` | 不是 Task，也不是 WorkItem |
| Worker Lane | assignee 对应的执行通道 | Hermes dispatcher + lane adapter | 不拥有 Task 状态 |
| Artifact | WorkItem 正式接受的逻辑交付物 | WorkItem Artifact Index 指针 | 不等于任意附件或一个文件 |

## 2. WorkItem

### 2.1 粒度

一个 WorkItem 有一个业务目标和一个整体验收边界，可以跨多个 Role、Hand、Card 和 session。典型例子：

```text
WorkItem:发布 Context Reader
├─ PM Card:澄清需求与验收
├─ Architect Card:确定接口和约束
├─ Dev Card:实现代码
└─ QA Card:验证并提交接受证据
```

### 2.2 两层落点

| 层 | 位置 | 内容 |
|---|---|---|
| 业务索引/运行绑定 | `$HERMES_HOME/oc.db`(`workitem` 表;ADR 0097 起真相源,`.../workitems/<id>.yaml` 降级为写时导出的备份格式) | 身份、业务状态、执行约束、Context/Artifact/root Card refs |
| Context/产出正文 | **中心 Memory 空间** `<center>/memory/<project>/<wi_id>-<slug>/`（ADR 0098） | spec、plan、acceptance、角色输出、reports、artifact-index |

索引不复制正文，项目目录不保存 Task 状态。二者通过 `workitem://`(索引身份)与 **`work://`**
(正文单元与单元内文件)稳定引用连接 —— `artifact_index_ref` 自 ADR 0098 起已从 `repo://` 改为
`work://`,存量 `repo://` 仍是合法 scheme。
存储机制详见 [`docs/design/runtime-storage-plane.md`](runtime-storage-plane.md)，决策见
[ADR 0097](../adr/0097-runtime-truth-in-sqlite-storage-and-backup-formats-split.md)。

### 2.3 不保存反向运行列表

WorkItem 不保存 `tasks[]`、`roles[]`、`hands[]` 或进度计数。它只保存 root Card ref；成员 Task、实际
Role/Hand 和状态由 Brain/Cockpit 按 Hermes root graph 派生。这样 Task 高频变化不会造成 manifest
回写竞争。

Hermes 原生 decomposition 把执行 Card 作为 root 的依赖：`task_links` 沿执行流最终汇入 root，全部
依赖完成后 root 才醒给 coordinator 收口。因此成员图读取从 root 沿 `child_id → parent_id` 回溯依赖
闭包；返回的边仍保持真实 `parent_id → child_id` 方向。固定 Workflow 与 root 动态拆解都遵守这一形状。

### 2.4 `planner_ref`：谁拆的（ADR 0089）

manifest 带 `planner_ref`，记录**这件活的执行图是哪个规划器拆出来的**。
它是**可选增量字段、非 identity**（`workitem_store.py` 的 `IDENTITY_FIELDS` 是冻结集），
老代码忽略它照跑。

**为什么必须与 `created_by_ref` 分开、不得合并：**

| 字段 | 语义 | 性质 |
|---|---|---|
| `created_by_ref` | **归属** —— 这件活是谁的 | 租户不变式：一个资源恰好一个 owner，所有权永不共享 |
| `planner_ref` | **谁拆的** —— 用哪个规划器编译成 Card DAG | 能力绑定，可变 |

合并两者就无法表达「A 帮 B 拆 B 的活」。而且 `work_next` 的派发闸是按 **owner** 过滤的
（`created_by_ref` 经 board → WorkItem 回溯），把规划者混进去会直接改变派发语义。

这条字段现在就是刚需而非未来需求：**两个规划器已在生产并行跑**
（原生 aux LLM 与 CC/Opus，见 [`execution-model.md`](execution-model.md) §规划者可插拔），
没有它就分不出哪张图是谁拆的。

### 2.4b 共享 Context 的地址（ADR 0096 身份那半 · ADR 0098 位置那半退役）

`context.root_ref` 是 **`work://<project>/<wi_id>-<slug>`**，指向**中心 Memory 空间**
`<center>/memory/<project>/<unit>/`。存量 `repo://` 仍合法。

**ref 是身份 —— 这条保留**：机器与手一律不进 ref。一个单元的地址不该因为它换了地方而失效。

**位置不再是状态 —— 这条已退役（[ADR 0098](../adr/0098-memory-centralization-position-is-a-constant.md)）**：

| 曾经的字段 | 现状 |
|---|---|
| `context.origin_hand_ref` · `locations[]` · `shared_at` · `shared_revision` | ❌ **schema 里已删除** |
| 派生读 `sharing_required()` · `staleness()` | ❌ **方法已删除**，`view()` 不再出这两个键 |

实测确认(2026-08-08):`context` 今天只剩两个字段且都必填 —— `root_ref` + `revision`。

理由一句话：那套复杂度存在的唯一理由是**位置是变量**；Memory 中心化之后只有一个位置，
它是**常量**。手侧只有可丢弃 cache（`~/.oc/cache`），不是真相。

顺带解掉一处错名：`execution_policy` 此前兼职跨机判据，给一件活多加一只备选手会**静默**
把「一个字节都不出本地」翻成「必须推总线」。现在它只管路由。

完整设计见 [`memory-plane.md`](memory-plane.md)。

### 2.5 `ask` 与 `ledger`：编译列的两个落点（ADR 0095）

两个**可选**增量字段，老代码与存量记录忽略它们照跑（契约 `contractSha256` 不变，
`validate_workitems.py --selftest` 里有一条专门证明这一点的绿例）。

| 字段 | 谁写 | 是什么 |
|---|---|---|
| `ask{verbatim, premises, not_this}` | `/do` 落卡时（内容来自 `/ask`） | 人的**原话**（一字不改）、这件事成立所依赖的**前提**、验收的**反例** |
| `ledger[]` | `/result`，经 `workitem_ledger` | 每张卡做完时对上述关注点的四态判定 `met/shifted/broken/new` |

**为什么两者必须住在一起**：`ledger` 的每一条都用 `ref` 锚定 `ask` / `success_criteria` /
`constraints` 里的既有条目（`success:<i>` / `constraint:<i>` / `premise:<i>` / `not_this:<i>`，
或字面量 `new`）。**孤儿条目会被校验拒掉** —— 那正是这张台账要消灭的东西：
一段讲 agent 干了什么、而不是讲人在意什么的摘要。

**为什么 `ledger` 不在 `UPDATE_FIELDS`**：与 `planner_ref` 同一条判据。`update()` 收的是
**业务可编辑**字段（范围/验收/策略），台账是**运行期报告**；让它走 patch 等于允许一次
patch 覆盖整段历史，而"它是怎么一步步变坏的"正是人补上理解的那部分。
它只能经 `append_ledger`（只追加）与 `ack_ledger`（只对 `broken` 生效）写。

**派生读**：`concern_table()` 把四个来源展平成「关注点 × 最新判定」，
`open_concerns()` 只回未 ack 的 `broken`（`/next` 第 5 类）。两者都**派生、不存储**，
与 `execution()` / `context_state()` 同构 —— 表是视图，台账是真相。

## 3. Role、Hand、Engine 与 A2A 是正交轴

| 轴 | 例子 | 语义 |
|---|---|---|
| Role/Profile | pm、architect、dev、qa | 职责和能力包；Hermes Card `assignee` |
| Engine | hermes、claude-code、codex | 执行平台类型 |
| Hand | hermes-core、cc-core、codex-windows-dev | Engine × Machine 的具体席位 |
| A2A boundary | remote Agent server | 独立 Agent authority 的网络边界 |

跨 Role 不自动跨 Engine，跨 Engine 也不自动进入 A2A。只要 Hermes dispatcher 仍持有 Card/Run，外部
CC/Codex/remote MCP 都只是 worker lane。

## 4. Context 交接

### 4.1 WorkItem Context

持久 Context 最小粒度是 Project × WorkItem：业务目标、成功判据、方案、关键约束、正式产物和接受
证据在 WorkItem 目录积累。它面向多个 Task，不因某个 Role 或 Hand 更换而复制。

**人的原话与关注点判定不落这个目录，落 manifest**（§2.5）。判据是「哪一份会被抄第二遍」：
目录里的是**产物**（方案、报告、证据），manifest 里的是**锚**（原话、前提、反例、四态判定），
而锚必须与 `success_criteria` 逐条对齐才能校验孤儿 —— 分两处存就必然漂。

### 4.2 Task brief

Card body 是从 WorkItem Context 裁出的执行快照，至少包含 WorkItem ref、当前目标、Role、相关成功
判据、约束、Context refs、期望输出和测试标准。它不是新的持久 Context authority。

### 4.3 原生 handoff

Hermes `build_worker_context` 自动组合当前 Card body、prior runs、done parent handoff、Role history、
comments 和 attachments。原生 worker 与外部 Hand 的 `work_context` 读取同一结果。因此：

- Role A → Role B 不需要另写“交接文档”；
- Hermes → CC/Codex 不需要另写“换手文档”；
- 需要长期成立的决定/方案/验收才落 WorkItem 目录；
- 纯执行过程和重试历史留 Hermes Run。

## 5. Workflow

Workflow Definition 是**可复用的 Hermes Task DAG 模板**：节点映射 Card，`role` 映射 assignee，
`parents` 映射 `task_links`。每次触发先创建 WorkItem/root Card，再经 Hermes 原生
`decompose_triage_task` 一次性实例化实际图；skills/gate/追溯列只是 Card 元数据。

Workflow 不拥有第二套状态机、checkpoint 或 Agent runtime。动态工作由 Hermes decomposer 现场生成同一种
Card DAG；固定与动态两条路最终共享一个执行 kernel 和 WebUI。

## 6. Artifact

Artifact 是 WorkItem 正式接受的逻辑交付物，由 `artifact-index.yaml` 记录 producer Card/Role、refs、
摘要和验证证据。源码仍留原路径，Index 只引用。Hermes attachment/run result 只有被明确收进 Index
后才升为正式 Artifact。

## 7. MCP、agentgateway 与 A2A

当前远端能力默认作为 agentgateway 后的 MCP leaf：本地 Hermes Card/Run 持 authority，远端只执行并
返回结果。agentgateway 负责聚合、路由、RBAC、凭证、跨机桥和观测。

真实远端 Agent 若自己持有长期 Task ID、状态、取消、订阅、补充输入和流式 Artifact，则新增薄
A2A worker-lane adapter，经 agentgateway A2A route 调用；本地只保存 Card ↔ remote Task ref。
在真实 peer 出现前，不维护本地 A2A proto/store/extension。

## 8. Cockpit 与 Hermes WebUI

Cockpit 展示 WorkItem 业务目标、Context/Artifact、整体接受状态，以及 root graph 派生的进度、当前
Role/Hand 和异常摘要。Hermes WebUI 展示和操作 Card、DAG、Run、reassign、retry、comments、attachments。

公网 Cockpit 到私域 WebUI 的低摩擦访问另题设计；当前只给语义 surface ref，不伪造所有终端都可达的
浏览器链接，也不在 Cockpit 复制 Hermes Task 编辑器。

## 9. 迁移状态

| 阶段 | 状态 |
|---|---|
| W0 决策/canon | dev-complete；部署前确认旧 Task Store 从未产生生产数据 |
| W1 WorkItem contract/store | dev-complete |
| W2 WorkItem MCP/root Card | dev-complete；core deploy preflight 待跑真实 Hermes runtime |
| W3 Context/Artifact | dev-complete；core deploy preflight 待读真实 workspace/Artifact |
| W4 Workflow | dev-complete；core deploy preflight 待跑真实 Hermes decomposition |
| W5 Cockpit | dev-complete；Core/Cockpit 已切 WorkItem 业务投影并删除 `tasks` 兼容字段 |
| W6 删除本地 A2A Task Plane | dev-complete；协议/Store/MCP/adapter/receipt 已物理删除 |
| W7 canon/semantic/infra 收尾 | dev-complete；current canon、Semantic Catalog、Infra/Team 声明已对齐 |

逐阶段文件清单、发布顺序与验收矩阵见
[`workitem-hermes-execution-context-realignment-plan.md`](../briefs/workitem-hermes-execution-context-realignment-plan.md)。

## 关键不变量

- WorkItem 不等于 Task；本地 Task 的物理形态就是 Hermes Card。
- 本地 Task/DAG/Run 只有 Hermes 一份 authority。
- WorkItem 只存 root Card ref，不回写成员 Task/Role/Hand 列表。
- Context 最小持久粒度是 WorkItem；Card body 是执行快照。
- 人的原话（`ask.verbatim`）永不参与控制，只作为文本进定界块。
- `context.root_ref` 是身份、恒定；机器/手一律不进 ref。
- **位置是常量不是状态**（ADR 0098）—— `locations`/`shared_at`/`shared_revision` 已删除；
  任何"这份在哪台机上"的字段都不该复活。
- 台账只追加、必须锚定；`ledger` 不进业务 patch 面。
- Workflow 只生成 Hermes DAG，不持运行状态。
- 跨 Role、跨 Engine、跨 A2A 是三根正交轴。
- A2A 只在真实远端 authority 出现时经 agentgateway adapter 使用。
- Cockpit 管业务 WorkItem，Hermes WebUI 管执行 Task。
