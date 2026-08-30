# Cockpit 运行中心与统一 Task Session：详细执行计划

> 状态：实施中。本文冻结产品目标、架构边界、阶段、合同与验收门，不授权在同一次提交中直接扩大
> 生产 Project 自动扫描范围。
>
> 基线：OC `master@d616abb6`；Omnigent source lock
> `8ad8c7bd7a81beff577d4a42c6d7d197155a9a7e`；日期 `2026-08-31`。
>
> 上位决策：[`ADR 0126`](../adr/0126-kanboard-task-omnigent-hand-prefect-attempt.md)、
> [`ADR 0128`](../adr/0128-cockpit-runtime-center-automation-lanes.md)；当前自动链
> 运维边界见 [`omnigent-runtime-authority.md`](../runbooks/omnigent-runtime-authority.md)。

> **架构更新（2026-08-31）**：本文的 Automation Lane、Task 选择 Lane、Team selector routing、
> logical placement 与 Project allowed/default Lane 部分已被
> [`ADR 0129`](../adr/0129-project-workspace-hand-runner-routing.md) 取代。当前详细施工以
> [`project-workspace-runner-implementation-plan.md`](project-workspace-runner-implementation-plan.md)
> 为准；本文关于统一 Task Session、运行中心、人工接管与 Workbench 的章节继续有效。

实施进度（代码态）：M0–M6 已完成并通过领域、HTTP、TypeScript build/lint 与目标浏览器回归；M7 的
CAS/Prefect suspend-resume 协调已实现，等待真实 active Attempt 故障注入；M8 仅允许当前 isolated canary，
尚未扩大任何生产 Project。真实部署与放量结果必须回填后才能把本文改为“已完成”。

---

## 0. 最终交付

本项目交付 Cockpit 一级产品页面「运行中心」，并把 Project Task、Prefect Attempt 与 Omnigent Session
连成一条可理解、可管理、可进入现场的链路。

最终用户应当能够：

1. 看见长期驻留的 Automation Worker、Prefect、在线 Host、可用 Agent/Harness 和最近观测时间。
2. 管理哪些 Project 允许自动执行，但不为每个 Project 启动独立 Runner。
3. 管理可供自动 Task 使用的 `Automation Lane`（Agent × logical placement）。
4. 从 Task 详情查看自动 Attempt、实时 Session、Host、usage、耗时与等待人工状态。
5. 从 Task 一键打开相关 Omnigent Session，进入完整 chat/HITL/terminal/files/diff 现场。
6. 对人工 Task 完整支持：
   - 新建工作 Session；
   - 关联已有 Session；
   - 打开相关 Session；
   - 解除关联。
7. 在运行中心查看 running、waiting-human、failed 与最近完成的 Session；完整历史仍由 Omnigent
   Workbench 管理。
8. 在后续 Gate 中安全支持自动 Session 的查看、HITL、人工接管与交还自动运行。

人工 Task 的工作 Session 与本地打开 Codex/Claude 会话的产品心智一致：用户主动打开一个长期保留的
Agent 现场，继续对话、使用终端并查看文件。区别仅在于该 Session 由 Omnigent 统一托管，可以跨设备继续，
并通过一条薄 binding 与 Project Task 关联。

---

## 1. 不可改变的架构边界

### 1.1 唯一权威

| 事实 | 唯一 authority | Cockpit 怎样使用 |
|---|---|---|
| Project Task、状态、评论、dependency DAG | Kanboard | 业务看板与 Task 详情 |
| Agent、Host、Harness、Session、transcript、terminal、files、usage | Omnigent | 有界 inventory + 浏览器直连 Workbench |
| Deployment、Flow Run、retry、pause/resume | Prefect | Attempt 状态与自动化健康 |
| Lane、Project 自动化准入、路由政策 | Automation | 新增小型政策 authority |
| Task↔Session、Task revision↔Attempt | OC Object DB | 只保存 opaque refs 与协调关系 |

运行中心是按请求组合的联合读模型，不建立 Activity snapshot、Session 副本或第四套运行生命周期。

### 1.2 长驻进程与临时实例

长期驻留：

```text
oc-prefect             Prefect Server / durable orchestration
oc-work-automation     唯一中心 Automation Worker / deployment serve
oc-omnigent-server     Agent、Host、Session authority
Omnigent Host daemons  每个受管 OS account 一份
```

按 Task 临时产生：

```text
Prefect Flow Run
  └─ Omnigent Session
       └─ Session 内部 runner
```

因此禁止引入：

- 每个 Project 一个 Runner；
- 每个 Agent 一个 Task consumer；
- 每台机器一个 Kanboard claim daemon；
- 旧 `/v1/runner/*`、lease、claim 或 heartbeat 协议。

### 1.3 Workbench 仍然浏览器直连

```text
Cockpit business pages → Panel → OC App
Cockpit Workbench iframe → studio.enjoyapier.cloud → Omnigent Server
```

Panel 可以查询和展示 sanitized Session metadata，也可以发起低频的 Task↔Session binding 用例；不得代理
chat stream、terminal bytes、file body、diff、SSE 或 WebSocket。

---

## 2. 当前基线与缺口

### 2.1 已经存在

- `oc-work-automation` 常驻运行，默认每 15 秒扫描允许范围内的 automatic Ready Task。
- `oc-work-task/execute-task`、`oc-work-dispatch/scan-ready`、
  `oc-work-hitl-reconciler/resume-human-waits` 三项 Prefect deployment。
- `OC_AUTOMATION_PROJECTS` 负责 Project allow-list；当前只允许隔离 canary Project。
- `OC_AUTOMATION_PLACEMENTS_JSON` 把逻辑 selector 解析为 Omnigent Host 与绝对 workspace。
- `TaskSessionApplication` 已支持 start、attach、list、get 与 release。
- `TaskAutomationApplication` 已支持 exactly-once attempt、Session binding、usage 完成判据与 HITL。
- Cockpit Project Task contract 支持 `manual|automatic`、依赖、状态和 `hand_ref/host_selector`；当前表单
  直接要求填写裸 Agent ID，尚无 Lane 选择器。
- Cockpit Workbench 已支持 `?session=<opaque-id>` 并映射为 Omnigent `/c/<id>`。
- Omnigent Provider 已支持有界 Agent/Host/Harness/Session inventory 与 usage。

### 2.2 产品缺口

- Cockpit 看不到 Automation Worker 与三项 deployment 的当前健康。
- 没有 Project 自动化政策管理面。
- 没有 `Automation Lane`，Task 仍暴露裸 Agent ID。
- Project Task 详情没有 Attempt/Session 卡，也没有 Workbench 深链按钮。
- 人工 Task 的 start/attach/release 后端用例没有进入 Cockpit。
- 自动 Session 只有内部 `oc.managed`/`oc.intent` 标签，没有产品可见的来源、Task、Lane 标识。
- 没有 running/waiting-human/failed Session 的全局异常视图。
- 没有人工接管的显式控制状态，任意人工消息可能与 Prefect 形成双控制者。
- 自动化 workload 与浏览器 Omnigent Account 的 ownership/delegation 尚未产品化。

### 2.3 不复用的旧面

- `Activity` observed-twin、activity probe、sighting 数据库和 relay 已于 `ef4d22ac` 退役，只保留历史 brief。
- Cockpit「我的手」管理的是客户端安装/admission credential，不是 Omnigent Host 或 Automation Lane。
- 两者均不能作为运行中心的数据 authority；可复用视觉模式，不能复用状态模型。

---

## 3. 产品对象与术语

### 3.1 Automation Worker

系统级长期驻留消费者。当前实现为一个 `oc-work-automation` 实例；它可以并发运行多个 Flow Run，但不按
Project 拆进程。

### 3.2 Project Automation Policy

回答“这个 Project 是否允许进入自动链路、默认/允许哪些 Lane、并发上限是什么”。它是准入政策，
不是 Runner 实例。

### 3.3 Automation Lane

一个稳定逻辑执行通道：

```text
lane = registered Agent + placement selector + admission/concurrency policy
```

Lane 不保存绝对 workspace；物理路径继续由部署侧 placement registry 解析。Agent 是 Omnigent 中心注册定义，
不是永久安装在某台 Host 上的进程。

### 3.4 Attempt

一条 automatic Task revision 的 Prefect Flow Run。Attempt 可 retry、pause、resume，但不成为第二张业务 Task。

### 3.5 Session

Agent 实际工作现场。manual 与 automatic 使用完全相同的 Omnigent Session 类型；来源只是 metadata 与业务
关系，不是新的 Session class。

### 3.6 Session 内部 runner

Omnigent 为一条 Session 启动的临时 live controller。它只能作为 Session connectivity/status 展示，不进入
Lane 管理，也不能被误写成 Automation Worker。

---

## 4. 目标信息架构

Cockpit 一级导航保持三个不同问题：

```text
自动化    定时规则、计划和触发
运行中心  自动消费能力、资源、Attempt 与活跃现场
工作台    具体 Omnigent Session 的完整操作面
```

### 4.1 运行中心首页

顶部 summary：

```text
Automation Worker  在线
Prefect             正常
最近扫描            8 秒前
自动化 Project      2
可用 Lane           2 / 3
在线 Host           3
运行中 Session      1
等待人工            2
失败                1
```

summary 每个数字都带 `observed_at` 和 source；上游不可达显示 `unknown/unavailable`，不读取旧快照冒充在线。

### 4.2 Project 自动化范围

| Project | 自动化 | 默认 Lane | 允许 Lane | Project 并发 | 最近扫描 |
|---|---|---|---|---:|---|
| one-creator | enabled | beijing-pi | 2 | 2 | 8s |
| research | enabled | singapore-research | 1 | 1 | 8s |
| private-notes | disabled | — | 0 | 0 | — |

第一版只有 founder/operations 可以修改；Project member 只读。

### 4.3 Automation Lane

| Lane | Agent | Placement | 状态 | 并发 | 活跃 | 可用性 |
|---|---|---|---|---:|---:|---|
| 北京 Pi | oc_pi_hy3_operator | beijing | enabled | 2 | 1 | ready |
| 新加坡研究 | research_agent | singapore | draining | 1 | 0 | ready |
| Mac Codex | codex_agent | mac | disabled | 1 | 0 | disabled |

操作：enable、drain、disable、probe、查看相关 Task、查看活跃 Session。立即 cancel 不包含在普通 disable 中。

### 4.4 运行资源

按 Host 展示在线状态、Harness、关联 Lane、活跃 Session 与等待人工数量。Agent 列表分别标注：

- registered：定义存在；
- routable：至少一个 enabled Lane 指向它；
- active：至少一条 running/waiting Session 正在使用它。

禁止把“registered”展示成“正在运行”。

### 4.5 活跃现场

首版只聚合：

- running；
- waiting human；
- failed；
- 最近完成（有上限）。

每行展示 origin、Project/Task binding、Attempt、Agent、Host、状态、耗时、usage 摘要与“打开现场”。完整历史、
全文搜索、transcript、files 继续在 Workbench。

---

## 5. 人工 Task Session：本次必做

### 5.1 产品语义

人工 Task 不创建 Prefect Attempt，也不由 Automation Worker 判断完成。用户像在本地 Codex/Claude 中一样
主动打开并控制 Session；Task 状态仍由用户在 Kanboard/Cockpit 人工推进。

```text
manual Task
  └─ TaskSessionBinding
       └─ Omnigent Session
```

一个 Task 可关联多条 Session，UI 按 active binding 列表展示；不虚构“唯一主 Session”。后续若产品确实需要
primary，再以显式关系增加，不能按最新时间猜测。

### 5.2 新建工作 Session

Task 详情点击“新建工作 Session”后：

1. 选择 registered Agent。
2. 选择 Host/逻辑 placement；只展示用户有权使用且当前可观测的选项。
3. 选择或确认 workspace；浏览器和 Task 不接触绝对路径时，使用部署侧逻辑 placement。
4. 默认动作是“创建并打开”：创建空 Session、写 binding、进入 Workbench，不自动产生模型调用。
5. 可选“用 Task 内容开始”：清楚展示将发送的首条消息，确认后才把 Task 标题、ref、说明和已完成依赖发送
   给 Session。

当前 `TaskSessionApplication.start()` 在没有显式消息时会自动生成 Task message；实施时必须拆出人工创建
语义，避免用户只是打开现场就产生模型费用。automatic path 继续自动发送 Task message。

幂等要求：浏览器生成 request id；重复提交、刷新或超时重试必须采用同一 Session/binding，不得重复创建。

### 5.3 关联已有 Session

Task 详情点击“关联已有 Session”后：

1. 读取当前 principal 有权看见的 Omnigent Session 候选；不得用 founder 全局 token 给普通成员列全库。
2. 候选仅显示 title、Agent、Host、status、updated_at 和是否已有 Task binding。
3. 已被另一 Task active binding 占用的 Session 默认不可选；跨 Task 转移必须先显式 release。
4. 选择后写 `TaskSessionBinding(origin=manual_attached)`；不修改 Session 内容、title、status 或 history。
5. 成功后直接提供“打开现场”。

存量 `attach()` 目前仅允许 founder。实施必须先完成 delegated ownership proof；若第一阶段只能安全支持
founder，UI 必须明确标注，不得通过放宽 Session ACL 赶进度。

### 5.4 打开相关 Session

Task 详情的每条 binding 均提供：

```text
打开现场 → /?v=runtime&session=<opaque-session-id>
```

Cockpit RuntimeWorkbench 再导航到 `studio.enjoyapier.cloud/c/<id>`。URL 只带受限 opaque id，不带 bearer、
prompt、workspace 或 Task 正文。打开操作不改变 Task、Attempt 或 Session 状态。

### 5.5 解除关联

“解除关联”只设置 binding `released_at`：

- 不 archive/delete/interrupt Omnigent Session；
- 不删除 transcript、terminal 或文件；
- 不修改 Task 状态；
- 历史 binding 仍可审计，但默认列表隐藏 released；
- UI 在确认框中明确“Session 会继续保留在 Omnigent”。

automatic Attempt 正在运行时不允许普通 release。必须先让 Attempt 到终态，或走后续显式 cancel/takeover 状态机。

### 5.6 人工 Session 完成

人工 Session 回到 idle 不代表 Task done。用户查看结果后在 Task 页面手动标 done；Cockpit 可以提示 Session
状态与 usage，但不能自动替用户宣布业务完成。

---

## 6. Automatic Task Session

### 6.1 派发条件

只有同时满足以下条件才创建 Attempt：

1. Automation Worker healthy；
2. Project policy enabled；
3. Task 为 derived-ready + automatic；
4. Task 指向有效 Lane，或使用 Project default Lane；
5. Lane enabled；
6. Lane 的 Agent、placement、Host、Harness 与 credential ready；
7. Project/Lane/global concurrency 均有容量；
8. 同一 Task revision 没有既有 active/terminal idempotent Attempt。

任何未知均 fail closed，不自动换 Lane。未来若支持 fallback，需要独立政策和审计，不能按“哪个在线就派哪个”
猜测。

### 6.2 Lane 状态

- `enabled`：允许新 Attempt。
- `draining`：拒绝新 Attempt；已有 Attempt 继续，归零后显式或自动转 disabled。
- `disabled`：拒绝新 Attempt；不会自动取消已有 Attempt。
- `unavailable`：computed state，政策允许但实时依赖不可用。

“立即停止”单独实现为高风险操作：取消 Prefect Attempt、按 provider 能力 interrupt Session、把 Task block，
并写 Audit；不作为首版 Lane 管理的默认按钮。

### 6.3 自动 Session 标识

创建时添加无敏感内容的标签：

```text
oc.managed=1
oc.origin=automation
oc.intent=<sha256>
oc.project=<opaque project ref>
oc.task=<opaque task ref>
oc.attempt=<opaque attempt ref>
oc.lane=<lane ref>
```

Session title 使用 Task title；来源徽标由 binding/labels 联合得出，不能靠标题前缀猜。

### 6.4 完成与 HITL

- Session idle 且有非零模型 usage，才允许 Attempt done、Task done。
- pending elicitation → Task blocked + Prefect paused。
- Workbench 处理完 elicitation → reconciler resume 原 Attempt，不创建第二条 Session。
- failed/cancelled/error → Task blocked，保留 Attempt 与 Session 现场。

---

## 7. 人工接管：后置但纳入总计划

首版“打开现场”只读语义上不改变控制者；native HITL 回复是已支持的窄动作。任意人工消息与自动 Flow 同时
写入会造成双控制者，因此人工接管必须是显式状态机：

```text
automation_control
  → takeover_requested
  → human_control
  → return_requested
  → automation_control
```

要求：

- takeover 先 suspend Prefect，再允许自由消息；
- suspend 失败则不宣称接管成功；
- return 前确认没有 pending human turn；
- reconciler 只恢复同一 Attempt/Session；
- 每次转换使用 CAS revision 和 Audit receipt；
- interrupt/cancel 与 takeover 分开。

该阶段不得阻塞人工 Task Session 的四项本次交付；人工 Task 从一开始就是 human control，不需要 takeover。

---

## 8. 新增持久化合同

### 8.1 AutomationLane

建议新增 `automation_lane`：

```text
lane_ref              stable logical id
name                  human label
agent_ref             Omnigent registered Agent opaque ref
placement_selector    logical selector, no absolute path
status                enabled|draining|disabled
max_concurrency       positive bounded integer
allowed_projects      optional closed set; empty is not implicit global allow
revision              CAS token
created_by/updated_by principal refs
created_at/updated_at
```

实时 `availability`、Host online、Harness、active count 不落表，每次从 Provider/Prefect 投影。

### 8.2 ProjectAutomationPolicy

建议新增 `project_automation_policy`：

```text
project_ref
enabled
default_lane_ref?
allowed_lane_refs[]
max_concurrency
revision
created_by/updated_by
created_at/updated_at
```

Project 的身份、成员和生命周期仍由 Project authority；该表只拥有自动化准入。

### 8.3 TaskSessionBinding v2

在现有引用关系上增加稳定来源，不增加 live state：

```text
origin       manual_created|manual_attached|automation|legacy_unknown
lane_ref?    automatic only
lane_revision?
```

保留现有 `provider_session_ref`、`provider_agent_ref`、`idempotency_key`、`created_by`、`released_at`。不得加入
transcript、terminal、workspace path、Session status 或 usage 列。

迁移时，与 `automation_attempt_binding` 可证明关联的存量行标为 `automation`；其余存量行不能从结果倒推是
start 还是 attach，统一标为 `legacy_unknown`。不得按 idempotency key 文本、title 或创建时间猜来源。

### 8.4 AutomationAttemptBinding

保留当前 Attempt 表，并补足调度审计所需的稳定引用：

```text
lane_ref
lane_revision
resolved_agent_ref
resolved_host_ref?     opaque only
control_mode           automation|human_control
control_revision
```

Prefect state 仍实时读 Prefect；不要复制 state history。

### 8.5 存储 owner

新增 `automation/control/` 作为 Lane/Policy application owner：

```text
automation/control/domain.py
automation/control/repository.py
automation/control/application.py
automation/control/api.py
```

可以继续使用同一 OC Object DB 物理文件，但表、repository 和生命周期 owner 明确属于 Automation。
`oc_app` 只装配并通过 Human HTTP 投影；Prefect worker 通过同一 application/repository 读取，不另写 YAML/JSON
副本。

---

## 9. Placement 与配置迁移

### 9.1 保留物理 placement registry

`OC_AUTOMATION_PLACEMENTS_JSON` 当前包含 Host ref 与绝对 workspace。第一轮保留它作为部署侧物理解析表；
Lane 只引用 logical selector，Cockpit 不读写绝对路径。

后续可把 registry 移入 owner-local deployment descriptor，但不能与 Lane DB 双写真相。

### 9.2 退役 Project 环境名单

`OC_AUTOMATION_PROJECTS` 迁移步骤：

1. dry-run 输出当前 slugs；
2. 只为当前 canary 写 enabled Project policy；
3. 对比两次 dispatcher 选择集合；
4. worker 切到 policy repository；
5. 删除运行时对 `OC_AUTOMATION_PROJECTS` 的读取；
6. 环境变量最多保留为显式一次性 migration input，不得成为 fallback。

生产 Project 不因迁移自动启用。

### 9.3 Task metadata 迁移

新增 `execution.lane_ref`。过渡期：

- 新 Cockpit UI 只写 `lane_ref`；
- dispatcher 优先解析 `lane_ref`；
- 存量 canary 的 `hand_ref + host_selector` 只读兼容一个 release；
- 提供 dry-run 映射报告；
- 所有生产 Task 可解析后，单独删除 legacy 写入口。

---

## 10. Application 与 HTTP 合同

### 10.1 Automation Control 用例

```text
runtime_center(actor)
list_lanes(actor)
create_lane(actor, request)
update_lane(actor, lane_ref, expected_revision, changes)
drain_lane(actor, lane_ref, expected_revision)
project_policy(actor, project_ref)
set_project_policy(actor, project_ref, expected_revision, policy)
probe_lane(actor, lane_ref)
```

所有 mutation 需要 founder/operations、CAS 与 Audit。`probe_lane` 只检查有界 readiness，不创建 Session、不消耗
模型 token。

### 10.2 Task Execution 用例

```text
task_execution(actor, project, task_id)
create_manual_task_session(actor, project, task_id, request_id, target, dispatch_initial=false)
attach_task_session(actor, project, task_id, provider_session_ref, request_id)
release_task_session(actor, binding_id, expected_revision)
```

`task_execution` 联合 Task、bindings、Attempts 和 sanitized live Session；任何 source unavailable 分项返回，
不能让一个上游故障把整个 Task 详情伪装成 404。

### 10.3 Panel routes

建议新增：

```text
GET    /api/runtime-center
GET    /api/runtime/lanes
POST   /api/runtime/lanes
PATCH  /api/runtime/lanes/:lane
POST   /api/runtime/lanes/:lane/drain
GET    /api/projects/:project/automation
PUT    /api/projects/:project/automation

GET    /api/projects/:project/tasks/:task/execution
POST   /api/projects/:project/tasks/:task/sessions
POST   /api/projects/:project/tasks/:task/sessions/attach
DELETE /api/task-session-bindings/:binding
```

这些是 metadata/control routes，不是 runtime relay。Panel 继续做输入收窄、principal credential 转发、错误翻译；
最终授权在 Application。

### 10.4 Bounded read

- Agent/Host/Harness bounded inventory；
- Session 默认只取 active exceptions，分页上限 200；
- Attempt 默认最近 100；
- 每一 source 独立 timeout；
- response 携带 `observed_at`、`availability`、`partial`；
- 不返回 workspace path、tokens、transcript、prompt、terminal 内容或 Provider private metadata。

---

## 11. Cockpit 前端改造

### 11.1 新合同

```text
cockpit/contract/runtime-center.ts
cockpit/contract/task-execution.ts
```

类型包含：WorkerHealth、ProjectAutomationPolicy、AutomationLaneView、RuntimeHostView、
ActiveSessionView、TaskExecutionView 和 mutation request。不得直接 import Omnigent DTO。

### 11.2 新页面

```text
cockpit/web/src/components/runtime/RuntimeCenter.tsx
cockpit/web/src/components/runtime/RuntimeSummary.tsx
cockpit/web/src/components/runtime/ProjectAutomationTable.tsx
cockpit/web/src/components/runtime/LaneTable.tsx
cockpit/web/src/components/runtime/RuntimeResources.tsx
cockpit/web/src/components/runtime/ActiveSessions.tsx
```

新增 `runtime-center` nav key；现有 `runtime` 继续叫“工作台”，两者不能合并成一个巨大 iframe 页面。

### 11.3 Task 执行卡

在 `ProjectTasksTab` 的 TaskDetail 中新增独立 `TaskExecutionPanel`：

- manual：显示 related Sessions、新建、关联、打开、解除；
- automatic：显示 Lane、Attempt、Session、usage、HITL 与打开现场；
- unavailable/partial：逐 source 说明，不吞掉 Kanboard Task 本身；
- 移动端按钮最小触控尺寸、Session id 不作为主标签。

### 11.4 Workbench 外壳

保留现有跨 origin iframe。通过 `?session=` 打开时，Cockpit 外层可显示一条轻量 context strip：

```text
Project one-creator · Task #30 · 自动 · 北京 Pi · [返回 Task]
```

context 数据来自 binding；iframe 内仍完全由 Omnigent 渲染。禁止用 `postMessage` 抽取 transcript 或修改上游
DOM。

---

## 12. Identity、ACL 与多用户 Gate

### 12.1 当前风险

automatic Session 由 workload OAuth subject 创建；浏览器必须以有权 principal 登录 Omnigent，才能通过深链
访问。Cockpit Project membership 本身不能推出 Omnigent Session ownership。

manual“新建 Session”若仍使用共享 workload credential，会把用户发起的现场错误归属给 workload account，
不能在多用户场景静默上线。

### 12.2 首版安全方案

1. 建立 OC principal ↔ Omnigent principal 显式映射或 delegated grant；不按用户名猜。
2. server-side 保存官方 OAuth auth file，浏览器不持 bearer。
3. create/attach 前证明 caller 对目标 Project 和 Omnigent Session 均有权。
4. 自动 Session 使用 project-scoped workload principal，或显式授予项目成员可见权。
5. 未完成映射时：
   - founder/same-subject 可以新建和关联；
   - 其他用户按钮隐藏并返回 typed unsupported；
   - 仍可在自己 Workbench 创建 Session，等 delegated attach Gate 完成后关联。

### 12.3 ACL 验收

- owner Session 200；
- non-owner 与未知同貌 404；
- Project member 只能看到授权 Project bindings；
- founder global inventory 是显式权限，不是默认 fallback；
- Session candidate search 不成为存在性 oracle；
- release 不授权 archive/delete；
- Cockpit URL、localStorage、日志和 Audit 均无 bearer。

---

## 13. 实施阶段与提交边界

### M0：ADR、术语与合同冻结

交付：

- 修订/新增 ADR：Automation Worker、Lane、Project policy、manual Session 语义。
- 本文状态从待实施改为实施中。
- domain schema、权限矩阵、状态机和 HTTP contract fixtures。

Gate：

- 没有“每 Project Runner”“Activity revival”或 Session 副本；
- manual create 默认不 dispatch；
- release 明确不删除 Session。

### M1：Automation Policy 核心

交付：

- `AutomationLane`、`ProjectAutomationPolicy` domain/repository/application。
- Object DB migration、CAS、Audit。
- placement validation 与 readiness probe。
- `OC_AUTOMATION_PROJECTS` migration dry-run。

Gate：

- disabled/draining Lane 不产生新 dispatch；
- existing Attempt 不因 disable 被暗自 cancel；
- invalid Agent/placement/project fail closed；
- 并发边界确定性测试。

### M2：只读运行中心

交付：

- `GET /api/runtime-center` 联合投影。
- Worker/Prefect、Project policy、Lane、Agent/Host/Harness、active Session UI。
- partial/unavailable/observed-at 状态。

Gate：

- Provider/Prefect 任一断开时页面部分可用；
- 不读取 DB 或 Provider Home 作为 fallback；
- 200 Session inventory 性能不回归；
- member/founder scope 测试。

### M3：Lane 管理与 dispatcher 切换

交付：

- Cockpit enable/drain/disable 和 Project policy mutation。
- dispatcher 改读 policy repository。
- Task `lane_ref` 解析、Project default Lane。
- canary legacy metadata migration。

Gate：

- 同一 revision exactly-once；
- Lane 改 revision 后已有 Attempt 继续使用已解析版本；
- canary 行为与当前 AUTO-01 等价；
- 生产 Project 仍 disabled。

### M4：Task 执行卡与 Automatic 深链

交付：

- TaskExecution read model。
- Automatic Attempt/Session/usage/HITL 卡。
- “打开执行现场”与 Workbench context strip。
- 自动 Session 来源标签。

Gate：

- Task→Attempt→Session 和返回导航稳定；
- Workbench 网络请求不经过 Panel；
- owner/non-owner ACL；
- desktop/390px E2E。

### M5：人工 Task Session 四项能力

交付：

- 新建空 Session 并打开；
- 显式“用 Task 内容开始”；
- scoped Session candidate + attach；
- related Session 列表与 deep link；
- release binding 且保留 Session。

Gate：

- create request retry 不重复；
- 默认 create 的模型 usage 保持零，直到用户发送消息；
- attach 他人/未知 Session 同貌拒绝；
- release 后 Session 仍可从 Omnigent Workbench 访问；
- manual Session idle 不自动完成 Task；
- 一个 Task 多 Session、一个 Session 唯一 active Task binding 约束通过。

### M6：需要人工与异常闭环

交付：

- 运行中心“需要我”。
- waiting/failed/recent completed 过滤。
- 从 Task/运行中心进入 native HITL。
- reconciler 结果刷新。

Gate：

- HITL 仍复用同一 Attempt/Session；
- resolve 后自动恢复；
- 跨用户 pending request 不泄漏。

### M7：人工接管与交还

交付：

- takeover/return CAS 状态机。
- Prefect suspend/resume 协调。
- 高风险 cancel 独立确认与 Audit。

Gate：

- 任一时刻只有一个控制者；
- kill/restart 后控制状态可恢复；
- timeout/unknown 不自动重发消息或创建 Session。

### M8：生产放量

顺序：

1. 现有 isolated canary；
2. 一个真实低风险 Project；
3. 两台 Host、两条 Lane 并发；
4. 三台 Host、多 Agent 路由；
5. founder 审阅后逐 Project enable。

每一步独立回滚为 Project policy disabled/Lane drain；不删除 Session、Attempt 或 binding 数据。

---

## 14. 测试矩阵

### 14.1 Domain/Repository

- Lane/Policy schema、CAS、invalid refs、并发、drain transition。
- binding origin 与 release。
- Attempt lane revision snapshot。
- migration idempotency 与 rollback export。

### 14.2 Dispatcher

- Project disabled；Lane disabled/draining/unavailable；无 default；不允许 Lane；并发耗尽。
- Task revision 重复扫描只产生一个 Flow Run/Session。
- Lane 配置改变不劫持正在运行的 Attempt。
- Host 离线不静默 fallback。

### 14.3 Manual Session

- create-empty、create-and-send、double-submit、timeout recovery。
- attach existing、already-bound、released-then-attach、cross-owner、unknown。
- deep-link、return-to-task、release-does-not-delete。
- manual idle/failed 不自动修改 Task。

### 14.4 Read model

- Prefect down、Omnigent down、Kanboard down、部分 timeout。
- Agent registered/routable/active 三种状态不混淆。
- Session running/waiting/failed/recent 分类。
- pagination、200+ inventory、mobile payload size。

### 14.5 Browser E2E

- founder desktop 完整运行中心。
- 390×820 Lane/Task/Session 深链无横向溢出。
- manual Task 新建空 Session → Workbench → 发消息 → 返回 Task。
- attach existing → open → release → Session 仍存在。
- automatic Task → running → waiting HITL → resolve → done。
- non-owner Session 404。

### 14.6 实机故障

- Automation Worker restart。
- Prefect restart。
- Omnigent Server restart。
- 北京/新加坡 Host disconnect/reconnect。
- Lane drain during active Session。
- OAuth refresh/revoke/re-enroll。
- DB/artifact restore 后 binding/Attempt/Session ref 一致。

---

## 15. 可观测性与运行收据

运行中心健康投影至少包含：

```text
source
availability
observed_at
latency_ms
error_code?       typed, redacted
```

关键 metrics：

- scan duration / last success；
- ready/dispatched/deduped counts；
- active/paused/failed Flow Runs；
- enabled/available Lane；
- online Host；
- running/waiting/failed Session；
- dispatch-to-first-usage latency；
- HITL wait duration；
- per-Lane concurrency；
- Session create/recovery/dedup counts。

日志和 Audit 只记录 refs、revision、actor、action、result；不记录 token、prompt、transcript、workspace path 或
permission hook body。

---

## 16. 回滚与数据纪律

- 运行中心前端可独立回滚，不影响 Automation Worker。
- Lane mutation 切换可回滚为 read-only；dispatcher policy 切换以 canary shadow compare 证明后再删旧读取。
- Project policy disabled 是默认业务回滚；Lane drain 是资源回滚。
- rollback 不删除 Omnigent Session、Prefect history、Task comment 或 binding。
- manual release 不是数据删除。
- migration 前导出 Lane/Policy/Task metadata；restore 校验 source lock 与 schema。
- `external/`、`oc-runner-home/` 和 Provider private auth 不进入 Git。

---

## 17. 明确不做

- 不重建 Activity domain、probe 或 observed twin。
- 不恢复旧 WorkItem/Execution/Runner API。
- 不为每个 Project、Agent 或 Host 启动独立 Task consumer。
- 不复制或改造 Omnigent Workbench 的 chat/terminal/files 实现。
- 不让 Cockpit Panel 成为 Runtime proxy。
- 不从 Session idle 自动完成 manual Task。
- 不把 Lane disabled 解释为 cancel active Session。
- 不在 Task 中保存 Host 绝对路径或 secret。
- 不在本项目第一轮改 Resident Hermes 的常驻身份、cron 或 IM/webhook authority。

---

## 18. 最终验收清单

- [ ] Cockpit 有独立「运行中心」和现有「工作台」。
- [ ] 唯一 Automation Worker 长期驻留并显示健康、最近扫描与并发。
- [ ] Project automation 是准入政策，不创建 per-Project Runner。
- [ ] Task 选择 logical Lane，不暴露裸 Host path。
- [ ] enabled/draining/disabled/unavailable 语义及 Audit 完整。
- [ ] Task 详情可查看 Attempt、Session、Host、usage、HITL。
- [ ] automatic Session 有来源/Project/Task/Attempt/Lane 可见标识。
- [ ] 人工 Task 可新建空 Session，且默认不产生模型调用。
- [ ] 人工 Task 可显式用 Task 内容开始 Session。
- [ ] 人工 Task 可关联有权访问的已有 Session。
- [ ] 所有关联 Session 可从 Task 深链打开。
- [ ] release binding 不 archive/delete Session。
- [ ] manual Session 状态不自动推进 Task。
- [ ] 活跃 Session 只做 bounded/sanitized projection，完整历史留在 Workbench。
- [ ] HITL、takeover、return 任一时刻只有一个控制者。
- [ ] owner/non-owner、Project scope 与 workload delegation 通过真实浏览器测试。
- [ ] 不出现 Activity、旧 Runner 或 runtime relay 回归。
- [ ] canary、单 Project、多 Project、多 Host、多 Agent 分阶段实机放量。
- [ ] founder/reviewer 明确授权后才扩大生产 Project 自动扫描范围。
