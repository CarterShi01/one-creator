---
doc: design
title: "工作系统：原生 Task DAG 与 Agent 领任务租约"
status: current
summary: "完整事项直接落成 OC Work 的原生 Task DAG，Root 是唯一汇点；Agent 经 MCP 领取 Task，持租约汇报、提问、提交，OC 只做租约到期回收与「有任务可领」提醒。"
canon_ref: modules
last_reconciled: "2026-11-10"
owns: [work, hands, workspace]
---

# 工作系统

术语索引：[Root Task](../glossary.md#root-task)、[Task DAG](../glossary.md#task-dag)、
[Task Context](../glossary.md#task-context)、
[Hand](../glossary.md#hand)、[authority](../glossary.md#authority)、
[Role](../glossary.md#role)、[Contexture](../glossary.md#contexture)、[canon](../glossary.md#canon)。

当前主链路是：

```text
OC Work（Object DB）
  └─ Task work://task/<id>（可选关联一个 Project）+ dependency DAG + lifecycle
       ├─ context ──> work://task/<id>/context（content/work/<id>/context）
       └─ work_task_lease ──> 持有该 Task 的 Agent（令牌、到期时间、人的指令、进展时间线）
```

本页是当前 Task / Work 设计的唯一规范说明。Task 权威自 ADR 0150 起是 OC Object DB 的
`sql.work-tasks` 数据集（`ObjectDbWorkStore`），不再有外部看板服务。自 ADR 0156 起 Work 是一级概念：
Task 的 Project 可空，Task 引用统一为 `work://task/<id>`（id 全局唯一）。有 Project 的 Task 按该 Project
授权，无 Project 的 Task 按租户授权；`project` 参数在列表中是筛选（`none` 只选无 Project 的 Task），
在 Task 操作中可省略，给出时必须与 Task 一致。接口、运行时和 Cockpit 章节只投影这里的合同；ADR
只说明决策依据，不能作为另一套现行模型。领任务与唤醒的决策依据见
[ADR 0154](../../adr/0154-agents-pull-work-under-a-lease-and-omnigent-exits.md)。

## Work

`oc_app/modules/work` 是 OC Work 的薄用例层。Task 状态只有 todo、派生 ready、running、
blocked、done、archived。它校验 Task 所在范围（Project 或租户）的权限、依赖存在性、DAG 无环和 CAS revision；不创建
平行 Task 表或平行状态机。执行权由同一模块里的 Task 租约表达，见下文「领任务与租约」。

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
不获得 id、表、状态、成员数组或单独写接口；Team、Agent、Machine、Workspace、租约也都不是 DAG
成员关系的组成部分。

### 规划与提交

Planning 是 Contexture Role workflow，不是独立 Provider 或运行时。它先根据 Profile description
初选候选，再通过 `contexture_inspect` 查看候选及其直接成员的纯 routing cards；规划期间不 open、
不 invoke 候选 Role。`validate-plan(project, root_key, tasks, advisors?, spec?)` 要求计划
只有一个最终汇点且等于 `root_key`，所有 Task 都通过真实依赖链汇入它；同时校验无环、依赖完整、
验收标准、执行方式和 `assigned | unresolved | no_team_required` allocation。assigned 可包含零到多个
lead/contributor/reviewer；automatic assigned 必须恰好一个 lead，unresolved automatic 不可派发，
no_team_required automatic 不指定 Agent 种类，服务该 Project 的任何 Agent 都可领取。L1 的唯一 Task 同时就是 Root；L2/L3 必须显式加入最终
集成与整体验收 Task。

`spec` 描述整件事的 objective、desired outcomes、success criteria、scope、constraints、assumptions 与
source refs；它写入 Root 的 `spec.md`，不复制成新的 WorkItem 对象。

`commit-plan` 只把已确认预览写成 OC Work Task、原生依赖链接和 Task Context spec/brief。Digest 与
每个计划 key 构成幂等键；重试复用已创建 Task，不保存可执行 Plan 表。成功提交另存不可变
`PlanCommitReceipt`，记录 canonical Plan、Task 映射和提交时边，作为历史证据而不参与 ready/lifecycle。
后续 dependency、allocation 与 archive 修改追加 compact change evidence，不复制或重放 DAG。OC Work 没有跨 Task 事务，因此
提交先完整建立全部节点、依赖和 brief，再从 Root 向上游发布 automatic Task；源 Task 最后开放，
避免 Agent 领到半张 DAG。

2026-11-07 候选 managed 接缝：approved allocation 从真实 request-pinned Team 派生可选
`graph_version`，纳入 Plan digest 与 OC Work allocation JSON；旧 pin 的材料发布和 execution
descriptor 读取先复核当前 Team，版本变更报告 `upgrade_required`，没有托管版本的 Profile 报告
`unsupported`，不重写旧事实。显式升级既有 allocation 必须携带新精确版本与当前 Task CAS revision，
或另行 review/commit 新 Plan。execution descriptor `oc.task-execution-descriptor/2` 只新增 allocation
digest、Profile typed versions 与既有 Resource/Role refs；正文仍归 Project/Memory，不进入租约。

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
  不读取或编辑节点级依赖、Context 或租约。DAG 节点详情以具体执行为中心，承载依赖、推进方式、
  Context、当前租约、进展时间线与问答；两种详情不得复用成同一个信息面。
- “任务 → 执行 DAG”只在用户进入一件完整任务后按需读取该 Root 的完整上游闭包；超过 100 个节点明确
  报错，不返回会误导人的截断图。从 DAG 返回必须恢复真实入口：从全局看板进入就回全局看板并保留筛选，
  从 Project 任务页进入就回该 Project 的 Root 看板并保留搜索与当前 Root，不能统一跳往 Project 概览。
- Project 概览只读取各状态的有界计数，不为显示几个数字加载整块 Board。

工作看板默认不累积 archived Task；归档是 OC Work 生命周期出口，需要历史查询时显式请求。Project Resource
中的任务记录使用按 Project 分页的 Root 历史投影，包含 archived，但仍不建立历史任务库。前端筛选、
分页游标和选中状态都只是 URL/Query 状态，不反写业务对象。

OC Work 的 `ready` 只表示依赖已满足。automatic Task 创建时先保存不可派发元数据，`brief.md` 成功写入后
再发布 `materials_committed`；只有材料完整、且 allocation 可派发（`execution.dispatchable` 或
`no_team_required`）的 automatic Task 才会被提供给 Agent。automatic Task 的 done 只能由持有有效租约的
Agent 经 `submit-task` 写入，并且要先通过 Context 证据检查；普通看板动作把 automatic Task 移到 done
会被拒绝。

Work 根据 OC Work DAG 身份返回唯一 execution descriptor：普通 Task 进入 `work/task-execution`，唯一汇点
进入 `work/root-task-execution`，`shared/unknown` 失败关闭。正文位于空间根下的 `content/work/<task>/context`，
由 Task ref 推导 `work://task/<task>/context`。Execution Role 只开放 list/read 与 `notes.md` 续做；其
Publication 才开放 `findings.md`、`acceptance.md` 结果发布。Root Publication 先聚合整件事结果，属于某个 Project 的 Root 再可进入
`project-knowledge` 提交长期候选；它不代替 Founder 审核。open 只披露合同，list 只返回元数据，read 才读取
选定正文。该结构不复制 Task 字段，也不产生第二生命周期。
Root 独有的 `spec.md` 固定整件事目标；`brief.md` 固定节点契约；`inherited.md` 在 Agent 领取成功后由直接依赖的
`findings.md` 确定性重算；`notes.md`、`findings.md` 与 `acceptance.md` 分别承担续做、跨 Task 发现和验收证据。
这个编译动作只沿 OC Work 现有依赖边读取现有 Context，不建立第二张图或新的 mailbox authority。

上下文协作因此遵守一个固定顺序：上游 Task 写 `findings.md` → 直接下游被领取时确定性重算
`inherited.md` → Agent 按需读取 → 当前 Task 写自己的 findings/acceptance。它不依赖人工 `/learn` 回流，
也不通过 Root 汇总后再广播给所有成员。

## 领任务与租约

Agent 通过已连接的 OC MCP 进入 `work/claim` Role 领取 Task。领取后 Agent 持有该 Task 的一份租约，
之后的汇报、提问、提交与交还都凭领取时拿到的令牌进行。代码：
`oc_app/modules/work/application/leases.py`（用例）、`oc_app/modules/work/policies/task_lease.py`（纯规则）、
`oc_app/modules/work/adapters/objectdb_leases.py`（存储）、`oc_app/capabilities/work/claim.py`（MCP 工具）。

### Agent 侧工具（`work/claim`）

| 工具 | 作用 |
|---|---|
| `register-agent` | 声明 Agent 种类、唤醒方式（`wake`）、心跳间隔与服务的 Project 列表（至多 64 个）；同时发起一次可达性探测 |
| `next-task` | 领取下一个可领的 automatic Task；没有时返回原因 `paused`、`busy` 或 `none` 以及建议的重试间隔 |
| `claim-task` | 按名领取一个 ready Task，automatic 与人工 Task 都可以；用于人在自己的 Agent 里说「去做 Task #N」 |
| `report-progress` | 汇报一句进展并续租，返回人的当前指令 `control` 与尚未送达的回答 |
| `ask-human` | 向人提问或请求批准，租约进入 `waiting_human` |
| `submit-task` | 证据检查通过后完成 Task；缺证据时返回缺什么，租约保持有效 |
| `release-task` | 交还 Task 并写明原因；`blocked=true` 时 Task 进入 blocked，不再被提供 |

### 规则

- **可领条件。** Task 为 ready；automatic Task 还须材料已提交且 allocation 可派发。`next-task` 只提供
  automatic Task，按 Task id 从小到大；`claim-task` 也接受人工 Task。Task 的 `execution.hand` 指定 Agent 种类时，
  只有该种类（或其别名）的 Agent 能领；未指定时任何 Agent 都可以。Agent 登记过 Project 列表时，
  `next-task` 只在这些 Project 中找；否则在它有写权限的全部 Project 中找。
- **排他。** 每个 Task 至多一份未结束的租约，由 `work_task_lease` 上的唯一约束 `(task_id, is_open)` 保证。
  每个 Agent 同时持有的租约数默认 1（`OC_WORK_LEASE_PER_AGENT`，上限 16）。
- **令牌。** 领取时生成一次性令牌，只在领取结果里返回一次；库里只存哈希。领取成功后 Task 移到 running，
  并返回 execution descriptor、固定的持有者指令和重算后的 `inherited.md`。
- **续租。** 租约默认 15 分钟（`OC_WORK_LEASE_TTL_SECONDS`）；每次 `report-progress` 顺延到期时间。
  建议汇报间隔为租约时长的三分之一（默认 5 分钟），随结果返回为 `report_every_seconds`。
- **人的指令。** 每次返回都带 `control.desired`：`continue`、`pause`、`stop`，租约在等人回答时为 `wait`。
  `control.note` 是人给的方向，一直有效直到下一次修改。Agent 在汇报时回传 `control.revision`，
  OC 据此记录「指令已送达」。派发被暂停时，持有者收到的 `continue` 会改为 `pause`。
- **等人回答。** `ask-human` 后租约进入 `waiting_human`，到期时间放宽到 7 天（`OC_WORK_LEASE_WAIT_SECONDS`）；
  人回答后租约回到 `active` 并重新按 15 分钟计时，回答随下一次汇报交给 Agent。
- **到期回收。** 到期未续租的租约关闭为 `expired`，Task 从 running 回到 todo，重新可领。从上次人工解除阻塞起
  连续 3 次过期（`OC_WORK_LEASE_MAX_EXPIRIES`）时，Task 改为 blocked 并通知人。
- **完成。** `submit-task` 调用与看板相同的完成判定：`findings.md` 存在，`acceptance.md` 含
  `OC-ACCEPTANCE: PASS` 行。通过后 Task 移到 done，租约关闭为 `succeeded`，返回因此解除依赖的下游 Task。
- **交还与重做。** `release-task` 关闭为 `released`；Task 仍在 running 时移回 todo，`blocked=true` 时移到 blocked。
  人把 blocked Task 移回 todo 后它重新可领。每份租约有 `attempt_no`，同一 Task 的新租约编号递增，
  旧租约与时间线保留。
- **人先动过 Task。** 租约结束时，如果 Task 已不在 running（人已经把它移走），或已有新的持有者，
  OC 不再改动 Task 状态。

租约状态：`active`、`waiting_human`（未结束）；`succeeded`、`released`、`expired`、`revoked`（已结束，
原因写在 `close.reason`）。时间线事件存于 `work_task_lease_event`，种类为 claimed、progress、asked、
answered、control、control_acked、rejected、submitted、released、expired、revoked。

### 人侧工具与 HTTP

| MCP 工具（`work` Role） | HTTP | 作用 |
|---|---|---|
| `task-lease` | `GET /v1/work/lease` | 当前租约、历次租约与进展时间线 |
| `control-task` | `POST /v1/work/lease/control` | `stop`、`pause`、`resume`、`steer`（改方向，需带说明） |
| `answer-task-question` | `POST /v1/work/lease/answer` | 回答持有者的问题 |
| `dispatch-status` | `GET /v1/work/dispatch` | 派发暂停状态、各 Project 等待领取的数量、被持有的租约、Agent 可达性 |
| `set-dispatch-pause` | `POST /v1/work/dispatch/pause` | 暂停或恢复全部或单个 Project 的派发 |
| `ping-agent` | `POST /v1/work/agents/ping` | 对一个 Agent 重新发起可达性探测 |

`POST /v1/work/dispatch/sweep` 让所有者立即执行一次回收与提醒。停止（`stop`）立即关闭租约为 `revoked` 并把
Task 移到 blocked；持有者在下一次调用 OC 时收到 `stop`。换人做的方式是先停止，再把 Task 移回 todo
或由另一个 Agent 用 `claim-task` 领取；没有单独的转派操作。

### 派发提醒与唤醒

OC 不启动 Agent。它在有任务可领时提交持久 Message（producer `work.dispatch`），由现有通知适配器送达：

| Message 类型 | 何时出现 | 何时消失 |
|---|---|---|
| `work.dispatch.available` | 某 Project 有可领的 automatic Task；每个 Project 至多一条 | 没有可领 Task 时 |
| `work.dispatch.unclaimed` | 某 Task 被提供超过 30 分钟（`OC_WORK_UNCLAIMED_ESCALATION_SECONDS`）仍无人领 | 被领取或不再可领时 |
| `work.lease.waiting` | 持有者提问 | 人回答或租约结束时 |
| `work.lease.blocked` | 连续过期、Agent 交还为 blocked 或人停止 | Task 被再次领取或完成时 |
| `work.lease.completed` | Task 经租约完成 | 人确认后 |

Message 不含任务内容、问题正文或令牌；`available` 的正文只是一条固定指令：进入 `work/claim` 并调用
`next-task`。Agent 在 `register-agent` 里声明自己的唤醒方式，强到弱依次为 `events`、`provider`、`channel`、
`session`、`heartbeat`、`human`；`heartbeat` 是 Agent 自己的定时任务定期调用 `next-task`，`human` 是提醒人本人。
OC 按探测到的响应时间向人显示三种可达性之一：`on_call`（随叫随到）、`periodic`（按心跳间隔查看）、
`needs_reminder`（需要提醒）。各 Agent 种类支持的唤醒方式见 `hands/adapters/entrypoints.json`。

每个租约操作进入时都会先回收已到期的租约。服务进程里另有一个后台线程
（`oc_app/hosts/service/dispatch_sweeper.py`）定期执行同样的回收并检查长时间无人领的 Task，周期为
无人领阈值的四分之一，介于 30 秒与 5 分钟之间。这是 OC 进程内仅有的后台工作，只维护 Work 与 Message 的数据。

### 自动化只记录

OC 不运行、不触发、不重试任何自动化。Agent 自己的定时任务、触发器与钩子由 Agent 运行；OC 只经 Resident
保存 Agent 上报的自动化定义与运行记录供人查看。OC 没有自己的日程功能。

## 多机器

Task 不保存 Machine、Agent 实例或路径，也不要求 Team Profile。Agent 在 `register-agent` 时声明自己服务的
Project，通常就是它所在机器上已绑定目录的 Project；Task 的 `execution.hand` 只约束 Agent 种类。同一 Project
在多台机器上有目录时，各机器上的 Agent 各自声明；谁先领到谁持有，排他由租约保证。

## Workspace

Workspace 是某台 Machine 上的 Project 目录；中央 Project Resource 与原生 Project Git 是两种文件边界。Task 可以
独立存在，自己的 Context 由 Project Resource adapter 存储并由 Task 子 Role 按需提供。
目录身份由 Project 模块的 `WorkspaceInstance` 与 Project Binding 证明；产物真相留在工作目录或外部
系统，Task 只放链接和摘要评论。

## 单一模型约束

运行面只包含 OC Work Task/DAG、Task Context 与 Task 租约（含时间线、提供记录、派发开关与 Agent 可达性）。
Task Context 是 Task 的内部子能力，不拥有业务状态或调度权。OC 不保存 Agent 的会话。运行代码不得增加
平行 Task 表、第二 DAG 或第二种领取协议。

代码锚点：`oc_app/modules/work/application/service.py`、`oc_app/modules/work/application/leases.py`、
`oc_app/modules/work/application/lease_messages.py`、`oc_app/modules/work/policies/task_lease.py`、
`oc_app/modules/project/adapters/task_context_storage.py`、`oc_app/hosts/service/dispatch_sweeper.py`。
