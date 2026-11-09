---
doc: design
title: "工作系统：原生 Task DAG、Omnigent Hands、Prefect Automation"
status: current
summary: "完整事项直接落成 OC Work 的原生 Task DAG，Root 是唯一汇点；Session 与自动尝试分别由 Omnigent、Prefect 承重。"
canon_ref: modules
last_reconciled: "2026-11-09"
owns: [work, hands, automation, workspace]
---

# 工作系统

术语索引：[Root Task](../glossary.md#root-task)、[Task DAG](../glossary.md#task-dag)、
[Task Context](../glossary.md#task-context)、
[Hand](../glossary.md#hand)、[Host](../glossary.md#host)、[authority](../glossary.md#authority)、
[Role](../glossary.md#role)、[Contexture](../glossary.md#contexture)、[canon](../glossary.md#canon)。

当前主链路是：

```text
Project
  └─ OC Work <project>/_work（Object DB）
       └─ Task + dependency DAG + lifecycle
            ├─ context ──> Project-owned Task Resource documents
            ├─ task_session_binding ──> Omnigent Agent/Host/Session
            └─ automation_attempt_binding ──> Prefect Flow Run
```

本页是当前 Task / Work 设计的唯一规范说明。Task 权威自 ADR 0150 起是 OC Object DB 的
`sql.work-tasks` 数据集（`ObjectDbWorkStore`），不再有外部看板服务；引用格式 `kanban://…` 保持不变。接口、运行时和 Cockpit 章节只投影这里的合同；ADR
只说明决策依据，不能作为另一套现行模型。

## Work

`oc_app/modules/work` 是 OC Work 的薄用例层。Task 状态只有 todo、派生 ready、running、
blocked、done、archived。它校验 Project 权限、依赖存在性、DAG 无环和 CAS revision；不创建
本地 Task 表、平行状态机或租约。

### 完整事项与 Root Task

一次完整事项不是另一个业务对象，而是 `<project>/_work` 内的一张原生 Task DAG：

```text
调研 ─┐
      ├─> 实现 ─┐
设计 ─┘         ├─> Root Task（最终集成与整体验收）
验证 ───────────┘
```

依赖边的方向为“前置 Task blocks 后续 Task”。没有下游 Task 的唯一汇点是 Root Task；Root 的
传递上游闭包就是这件事的全部 Task。单 Task 事项以自身为 Root。Root 是最后的交付与整体验收节点，
不是最早的规划节点，也不是额外容器。

Root 与成员关系在每次读取时从 OC Work 的 `blocks / is blocked by` 链接推导。系统不保存
`root_task_id`，不写 `child-of` 归属边，不创建事项级 Board、Swimlane、Subtask 或 WorkItem。
人工编辑形成多出口时，一个前置 Task 可能通向多个 Root；读面会明确报告 `shared`，从该 Task
打开完整 DAG 时拒绝猜测，选择具体 Root 后仍可读取该 Root 的上游闭包。

结构身份是读取投影，不是新实体。每个 Task 对外带有：

| 字段 | 含义 |
|---|---|
| `dag.role` | `root`、`task`、`shared` 或无法判定时的 `unknown` |
| `dag.root_id` | 唯一可判定时的 Root；`shared` 时为空 |
| `dag.root_ids` | 当前 Task 能到达的全部 Root，用于揭示人工链接造成的多出口 |
| `dag.size` | 唯一 DAG 可判定时，该 Root 上游闭包的节点数 |

Project、Task、依赖边和生命周期仍全部由 OC Work 拥有。所谓“事项”只是人对一张闭合 Task DAG 的称呼，
不获得 id、表、状态、成员数组或单独写接口；Team、Agent、Machine、Workspace、Session 也都不是 DAG
成员关系的组成部分。

### 规划与提交

Planning 是 Contexture Role workflow，不是独立 Provider 或运行时。它先根据 Profile description
初选候选，再通过 `contexture_inspect` 查看候选及其直接成员的纯 routing cards；规划期间不 open、
不 invoke 候选 Role。`validate-plan(project, root_key, tasks, advisors?, spec?)` 要求计划
只有一个最终汇点且等于 `root_key`，所有 Task 都通过真实依赖链汇入它；同时校验无环、依赖完整、
验收标准、执行方式和 `assigned | unresolved | no_team_required` allocation。assigned 可包含零到多个
lead/contributor/reviewer；automatic assigned 必须恰好一个 lead，unresolved automatic 不可派发，
no_team_required automatic 可使用 Project 的默认 Automation slot。L1 的唯一 Task 同时就是 Root；L2/L3 必须显式加入最终
集成与整体验收 Task。

`spec` 描述整件事的 objective、desired outcomes、success criteria、scope、constraints、assumptions 与
source refs；它写入 Root 的 `spec.md`，不复制成新的 WorkItem 对象。

`commit-plan` 只把已确认预览写成 OC Work Task、原生依赖链接和 Task Context spec/brief。Digest 与
每个计划 key 构成幂等键；重试复用已创建 Task，不保存可执行 Plan 表。成功提交另存不可变
`PlanCommitReceipt`，记录 canonical Plan、Task 映射和提交时边，作为历史证据而不参与 ready/lifecycle。
后续 dependency、allocation 与 archive 修改追加 compact change evidence，不复制或重放 DAG。OC Work 没有跨 Task 事务，因此
提交先完整建立全部节点、依赖和 brief，再从 Root 向上游发布 automatic Task；源 Task 最后开放，
避免 dispatcher 消费半张 DAG。

2026-11-07 候选 managed 接缝：approved allocation 从真实 request-pinned Team 派生可选
`graph_version`，纳入 Plan digest 与 OC Work allocation JSON；旧 pin 的材料发布和 execution
descriptor 读取先复核当前 Team，版本变更报告 `upgrade_required`，不重写旧事实。
显式升级既有 allocation 必须携带新精确版本与当前 Task CAS revision，或另行 review/commit
新 Plan。managed execution descriptor `/2` 只新增 allocation digest、Profile typed versions 与
既有 Resource/Role refs；正文仍归 Project/Memory，不进入 Attempt/Session 表。
当前 Provider 没有可信 installed graph capability，managed 自动执行在副作用前明确
`unsupported`；Attempt `/6`、TaskSessionBinding `/4` 不增造已成功冻结/采纳的新版本字段。
该链路 native Journal/SQL 验证待 parent 跑，不能继承既有 HTTP qualification。

### 看板、详情与 DAG 读面

- 用户看到两层 Kanban 语义，但底层只有一个 OC Work authority。上层是“完整任务看板”：每张卡只投影
  一个 Root Task，对用户代表一件完整的事；下层是这个 Root 上游闭包形成的“执行 DAG”，其中每个节点
  才是可独立推进、协作和运行的执行 Task。OC 不为这两层复制 Board、状态或成员关系。
- 全系统“任务 → 任务看板”只展示 Root Task；可先按 Project 搜索/筛选，todo、ready、running、blocked、
  done 五列各自分页。筛选 Root 必须发生在分页之前，不能先截取执行 Task 再由前端隐藏。
- 五列首次并发读取可在 Work 用例层合并为一个短时 OC Work 读取窗口；任何 Task 或依赖写入立即失效，
  下一窗口仍从原生依赖边重新推导。它是负载整形，不是缓存权威或第二份看板状态。
- Project 详情的“任务”页固定 Project 范围，但复用同一 Root-only 五列与独立分页，用来判断整个项目正在
  推进哪些完整事项；它不展开每件事内部的 Task 或 DAG。
- 上层卡片详情以完整事项为中心，只解释目标、Project、整件事状态、执行规模和进入执行 DAG 的动作，
  不读取或编辑节点级依赖、Context、Session、Attempt。DAG 节点详情以具体执行为中心，承载依赖、推进方式、
  Context、Session 与 Attempt；两种详情不得复用成同一个信息面。
- “任务 → 执行 DAG”只在用户进入一件完整任务后按需读取该 Root 的完整上游闭包；超过 100 个节点明确
  报错，不返回会误导人的截断图。从 DAG 返回必须恢复真实入口：从全局看板进入就回全局看板并保留筛选，
  从 Project 任务页进入就回该 Project 的 Root 看板并保留搜索与当前 Root，不能统一跳往 Project 概览。
- Project 概览只读取各状态的有界计数，不为显示几个数字加载整块 Board。

工作看板默认不累积 archived Task；归档是 OC Work 生命周期出口，需要历史查询时显式请求。Project Resource
中的任务记录使用按 Project 分页的 Root 历史投影，包含 archived，但仍不建立历史任务库。前端筛选、
分页游标和选中状态都只是 URL/Query 状态，不反写业务对象。

OC Work 的 `ready` 只表示依赖已满足。automatic Task 创建时先保存不可派发元数据，`brief.md` 成功写入后
再发布 `materials_committed`；dispatcher 的 `ready_tasks` 只返回材料完整的 automatic Task。automatic Task
的 done 只允许中心 Automation Worker 在 Context 证据检查后写入，普通看板动作不能绕过该检查。

Work 根据 OC Work DAG 身份返回唯一 execution descriptor：普通 Task 进入 `work/task-execution`，唯一汇点
进入 `work/root-task-execution`，`shared/unknown` 失败关闭。正文位于 Project Resource，并由 Task ref 推导
`project://<project>/work/tasks/<task>/context`。Execution Role 只开放 list/read 与 `notes.md` 续做；其
Publication 才开放 `findings.md`、`acceptance.md` 结果发布。Root Publication 先聚合整件事结果，再可进入
`project-knowledge` 提交长期候选；它不代替 Founder 审核。open 只披露合同，list 只返回元数据，read 才读取
选定正文。该结构不复制 Task 字段，也不产生第二生命周期。
Root 独有的 `spec.md` 固定整件事目标；`brief.md` 固定节点契约；`inherited.md` 在 Session 创建前由直接依赖的 `findings.md` 确定性重算；
`notes.md`、`findings.md` 与 `acceptance.md` 分别承担续做、跨 Task 发现和验收证据。这个编译动作只沿
OC Work 现有依赖边读取现有 Context，不建立第二张图或新的 mailbox authority。

上下文协作因此遵守一个固定顺序：上游 Task 写 `findings.md` → 直接下游在开 Session 前确定性重算
`inherited.md` → Agent 按需读取 → 当前 Task 写自己的 findings/acceptance。它不依赖人工 `/learn` 回流，
也不通过 Root 汇总后再广播给所有成员。

## Hands

Omnigent 是 Hand 运行面的权威：Agent 是稳定的 Hand 定义，Host/Harness 表示多机器执行
能力，Session 表示一次对话式工作。`hands/task_sessions` 只存 Task↔Session 引用，所有实时
状态都查询 Omnigent。
Session 创建与首条消息投递通过稳定 intent 与 delivery marker 分别恢复；TaskSession binding 只在投递已确认后建立。
automatic Session 和选择“带任务内容启动”的人工 Session 在创建时即为 `collaboration_state=active`；空白创建、
关联已有 Session 则为 `pending`，仍可作为普通开发现场使用。用户在 Task 详情显式“进入 Task 协作”后，Hands
在原 Session 中幂等投递 Task Context 合同并记录带版本的 activation receipt，不新建 Session。release 只解除
Task 引用，不能删除 Omnigent 现场；terminal Task 与已 release binding 不能再激活。

## Automation

`automation/prefect_flows.py` 的 dispatcher 只扫描 automatic Ready Task。一个 Prefect Flow
Run 只负责一个 Task turn；Prefect 的 retry/pause/concurrency 不上卷成 Task 状态。Task 完成
直接回写 OC Work；人工请求在 Omnigent Workbench 解决，reconciler 恢复 Prefect。
Attempt binding 另外记录本次业务 outcome 与原因，使 blocked/succeeded 不依赖 Prefect 引擎状态解释。
每个新 Attempt 还固化 dispatch 与 execution policy receipt：前者证明当时 Machine、Workspace 摘要、Host 在线
和 harness readiness 均通过，后者标记 Session 信号与恢复规则版本。策略代码分别位于 `automation/policies/`，
不与 Prefect plumbing 混写。

## 多机器 placement

Task 不保存 Machine、Host、Runner、Agent 或路径，也不要求 Team Profile。Project 的唯一已确认
`ProjectWorkspace` 决定 Machine；`ProjectAutomationPolicy` 的默认 `AutomationRunner` 决定 registered
Agent；Machine 的 HostLink 决定 Omnigent Host。Task 的显式 assignee/Hand 快照只作为兼容输入，
自动执行准入不依赖它。任一运行环节未确认或不可用都失败关闭。跨机器并发由中心 Prefect Worker、
Runner concurrency 与 Omnigent Host 能力共同承担。
派发时会实时重查 Host online 与 harness readiness；运行中心的展示缓存不参与准入。

## Workspace

Workspace 是远端 Project 目录；中央 Project Resource 与原生 Project Git 是两种文件边界。Task 可以
独立存在，自己的 Context 由 Project Resource adapter 存储并由 Task 子 Role 按需提供。
需要仓库目录时由 ProjectWorkspace 指向 Host 上已验证的 workspace；产物真相留在工作目录或外部
系统，Task 只放链接和摘要评论。

## 单一模型约束

运行面只包含 OC Work Task/DAG、Task Context、Omnigent Session、Prefect Attempt 和两张引用绑定表。
Task Context 是 Task 的内部子能力，不拥有业务状态或调度权。运行代码不得增加平行 Task 表、第二 DAG、
Session 镜像或机器 claim 协议。

代码锚点：`oc_app/modules/work/application/service.py`、`oc_app/modules/project/adapters/task_context_storage.py`、
`hands/task_sessions/application.py`、`automation/application.py`、`automation/prefect_flows.py`。
