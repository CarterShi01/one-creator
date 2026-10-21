---
doc: plan
title: "对话优先的统一执行控制面：消息、Resident Hermes 与执行现场详细设计"
status: implemented
owner: architect
created: "2026-09-17"
source_commit: "d6f2ad38af6ce10804932556bc1073da5c2ef0d9"
summary: "在不修改上游源码且不新增 OC owner Module 的前提下，让任何获授权 Hand 处理明确消息和既有执行现场；Resident Hermes 作为桌面与手机的常驻入口。"
related:
  - ../adr/0120-three-usage-lines-and-resident-hermes-terminal-position.md
  - ../adr/0122-omnigent-runtime-plane-direct-workbench-and-managed-session-role.md
  - ../adr/0126-kanboard-task-omnigent-hand-prefect-attempt.md
  - ../adr/0129-project-workspace-hand-runner-routing.md
  - ../adr/0131-cockpit-next-web-and-installable-mobile-web-release-scope.md
  - ../adr/0134-founder-communication-bus-v1.md
  - cockpit-resident-hermes-assistant-detailed-design.md
  - cockpit-mobile-next-terminal-spec-and-plan.md
---

# 对话优先的统一执行控制面

> 本文现为实施完成记录。稳定合同已回写 `docs/design/30-interfaces/`、`40-runtime/` 和 `60-data/` 的既有
> canon；代码实现基于上述 `origin/master`。`implemented` 表示代码与本地自动化验收完成，不表示已经替目标生产
> 环境执行部署，也不把当前 founder-only Resident credential 宣称为多用户 delegation。
>
> 本文不授权新增顶层包、`oc_app/modules/*` owner Module、数据库 authority 或开源 Provider patch。
> 若实施发现现有边界无法承载，必须停止并向 Founder 单独申请架构变更，不能以“先写一个新模块”为默认解法。

## 0. 最终设计结论

OC 的最终控制模式是**对话优先、现场可穿透、消息负责唤醒**：

1. 用户在桌面或手机与同一个 Resident Hermes 对话；两个端使用同一 Assistant API、同一 Session、同一 OC MCP
   能力和同一权限，不建立 Mobile Assistant 或 PC Assistant 两套后端。
2. Resident Hermes 通过 OC Runtime MCP 读取和执行闭集命令。自然语言只负责理解意图；实际业务写入仍由 owner
   Application 执行权限、不变量、幂等、CAS、审批和审计。
3. Omnigent Session 是执行现场；Kanboard Task 是业务工作权威；Prefect Flow Run 是自动尝试权威；OC 只持有
   Task↔Session、Task revision↔Flow Run↔Session 等引用和控制协调状态。
4. 「消息」只展示已被确定性 Producer 接纳的 FounderSignal。它不是第二个执行系统，也不保存现场正文。
5. 桌面执行消息提供“去聊天”和在真实现场存在时的“去现场”；手机只提供“去聊天”。手机没有 Workbench
   按钮不表示能力缩水：所有受支持的远程控制仍可在聊天中完成。
6. 不修改 Kanboard、Prefect、Omnigent 或 Hermes 上游源码。只使用它们已有的公开 API、官方 Client、固定版本行为
   和 OC 自有 Adapter；不读写 Provider 数据库，不 import 私有实现，不用 shell/tmux 旁路控制。
7. 不新增 OC owner Module。现有 `hands/control`、`hands/task_sessions`、`automation`、`work`、`assistant`、
   `founder_communication` 各自扩展自己的合同；`HandsRole` 只是面向 Agent 的组合能力入口，不成为三方状态 owner。

### 0.1 实施结果（2026-09-17）

- `hands/control` 已提供有界 progress、pending elicitation、message、answer、interrupt、stop 和 archive Port，输入限制、
  Provider capability downgrade 与 metadata-only Audit 均在 owner Application 内执行；
- `automation/control` 已提供非持久化 `oc.execution-site/1` 联合投影与 message/Task/Attempt/Session context resolver，
  不新增 ExecutionSite 表或 transcript 副本；
- `ExecutionControlRole` 已组合四个只读与八个写入 Tool；协调命令由 `automation/task_execution.py` 执行 CAS、幂等
  command receipt、automatic takeover/return/stop/retry，并由 reconciler 修复 partial stop 与控制权过渡；
- `assistant` 已在 start/queue/steer 路径服务端解析并附着 `oc.assistant-context/1`，浏览器不能自行拼装关联；
- Desktop Message 已区分“去现场”与“去任务/检查配置”，Mobile Message 只进入对话且不携带 Workbench 入口；
- `HandsRole` 与子 `ExecutionControlRole` 已明确：任何获授权 Hand 都可处理消息和既有现场，Resident 只是常驻入口；
  当前对话负责的工作不得借远程控制递归委派、绕开正常 Tool 或规避缺失能力；
- capability/dependency contracts、Role map、release artifacts、架构门禁、Provider/Prefect contract tests、前端测试与
  Desktop/Mobile system journeys 已同步验证；未新增顶层目录、owner Module、权限 ID 或上游 patch。

目标拓扑：

```text
Desktop / Mobile Cockpit
        │ account session
        ▼
OC App Assistant facade ──► Resident Hermes native Session
                                  │ scoped OC Runtime MCP
                                  ▼
                         Contexture Hands / Work tools
                                  │
                    ┌─────────────┼─────────────┐
                    ▼             ▼             ▼
               Kanboard       Prefect       Omnigent
              Task / DAG     Flow Run       Agent Session
                    ▲             ▲             ▲
                    └─────────────┼─────────────┘
                                  │
                    OC references + CAS + audit
```

## 1. 要满足的产品诉求

### 1.1 用户旅程

本设计必须同时覆盖：

- 自动执行产生的“等待回答、执行阻塞、无法派发”等上浮消息；
- 用户手动打开的 Agent 现场，包括未绑定 Task 的 Project Session；
- 用户不进入运行中心，直接在聊天里询问每个现场当前状态；
- 用户在聊天里继续发令、回答现场问题、停止、归档、接管或交还自动执行；
- 用户可从聊天追溯到 Task、Attempt、Session、证据和原始现场；
- 桌面和手机的 Assistant 业务能力相同，只在信息密度与直接 Workbench 入口上不同；
- 桌面消息可以直接去现场，也可以带上下文去聊天；手机默认只带上下文去聊天。

### 1.2 “对话内处理一切”的准确含义

“一切”指 OC 已授权、已建模且有稳定 owner 的业务能力都能由 Resident Hermes 通过正式 Tool 调用。它不意味着：

- 模型可以通过自由文本直接改状态；
- 对话绕过审批、权限、CAS 或 owner Application；
- 手机获得任意 shell、文件系统或 Provider bearer；
- OC 复制完整 Omnigent transcript、terminal 或 workspace；
- 把 Workbench 的所有像素和实时流重做成聊天 UI；
- Provider 不支持的能力由 OC 猜测、模拟或修改上游源码补齐。

对话是最终的**控制入口**，不是新的状态权威。

### 1.3 谁可以控制，以及远程控制不得做什么

远程控制能力不专属于 Resident Hermes。任何拥有对应 OC 权限的 Hand 都可以从一条明确消息或一个明确工作现场
进入同一个 `hands/execution-control` Role。Resident 的特殊性只有常驻，以及为 Mobile/Cockpit 提供稳定入口；它不
拥有更高一层的业务 authority，也不是唯一 controller。

这个能力按**用途**收口，而不是按调用者种类收口：

- 允许处理 actionable message，查询、监督、纠正或停止一个已经存在的远程执行现场；
- 允许用户明确要求一个 Hand 操作另一个 Hand 的现场；
- 当前对话本身负责完成任务时，必须继续使用当前对话的正常 Tool 与执行合同；
- 禁止为了省事、递归委派、规避缺失本地能力或绕开当前执行合同，把当前任务转发给另一个 Session；
- 必须先解析明确 context、读取 owner truth，再执行控制命令；不得由模型拼装 Task、Attempt、Session 关系；
- automatic execution 的人工普通指令必须显式 takeover；回答当前 pending elicitation 是恢复自动流程的一部分。

首阶段由 Role instructions、每个 Tool description 和行为门禁测试共同约束这个语义。当前不要求识别调用方 Hand 的
Provider Session，也不增加“controller Session 不得等于 target Session”的协议字段；只有真实误用证据证明提示面
不足时，才另行设计更强的调用上下文约束。

## 2. 实施前基线与缺口（历史）

以下内容保留为本次设计的输入基线；其中 1–6 已由本次实现关闭，第 7 仍是如实保留的 founder-only 发布边界，
不属于通过代码假装解决的缺口。

当前系统已经具备以下可复用基座：

- `hands/control` 已投影 Omnigent Agent、Host、Harness、Session 和 archive 能力；
- `hands/task_sessions` 已拥有 Task↔Session 引用、创建、关联、激活和 release；
- `automation/application.py` 已协调 Kanboard、Prefect 与 Omnigent，并实现 takeover/return；
- `automation/control/runtime_center.py` 已提供 Prefect、Omnigent、Runner、Workspace、Attempt 的联合读模型；
- `automation/task_execution.py` 已提供单 Task 的 Task、Attempt、Session 联合投影；
- `founder_communication` 已持久接纳自动化 HITL、blocked、unroutable 等消息；
- `assistant` 已把 Cockpit 对话映射到 Resident Hermes native Session，并支持 run、SSE、stop、approval、
  clarification、queue/steer；
- Assistant 首轮已经可携带 `action_target_ref`，Mobile Next 设计已确定演进为类型化 `context_ref`。

当时缺口是：

1. Hands Provider Port 尚未正式暴露最近进展、普通命令、elicitation 读取/回答、interrupt/stop 等窄控制；
2. Resident Hermes 的 Contexture 能力面没有完整的 execution-site 查询和控制 Tools；
3. 普通 Session 命令与 automatic Attempt 控制还没有统一的 target resolver 和命令政策；
4. 自动执行 stop 尚未形成 Prefect、Omnigent、Kanboard 一致的补偿流程；
5. 消息投影只有一个 `action_ref`，桌面“去现场/去聊天”和手机“只去聊天”的呈现还未完成；
6. active run 的 follow-up context 尚未作为正式服务端上下文合同贯通；
7. 当前 Resident MCP credential 仍适合 founder-only，尚不能据此宣称多用户 end-to-end delegation 已完成。

## 3. 权威与分层不变量

### 3.1 四方责任

| 边界 | 唯一负责 | 明确不负责 |
|---|---|---|
| Work / Kanboard | Task、DAG、业务状态、评论、完成证据入口 | Session 生命周期、Flow retry |
| Automation / Prefect | 自动 Attempt、调度、并发、pause/resume/cancel/retry | Task DAG、Session transcript |
| Hands / Omnigent | Agent、Host、Harness、Session、items、elicitation、interrupt、stop、archive | Task 业务完成、Prefect retry |
| OC App | 身份、授权、owner 用例、引用 join、控制 CAS、幂等、审计、FounderSignal | 复制前三者的原始状态机 |

### 3.2 依赖方向

必须继续遵守现有合同：

```text
Capability / HTTP inbound adapter
        ▼
Application API
        ▼
Domain policy + outbound Port
        ▼
Provider Adapter
```

- Capability 不写业务判断，只调用 Application channel；
- HTTP 与 Contexture Tool 是同一 Application API 的两个平级入口，不能互相代理；
- 一个 owner 跨边界只能依赖另一个 owner 的 `api`/Port，不能读其 Repository；
- 查询可以联合多个 authority，但响应必须标注每个来源的 availability/observed_at；
- 跨 authority 写操作使用 Saga、CAS 和补偿，不宣称分布式事务。

### 3.3 不创建 ExecutionSite 表

`ExecutionSite` 是联合投影，不是新领域实体：

```text
site_ref = session://omnigent/{provider_session_ref}
```

它按已有事实分成三类：

| 类型 | 已有事实 | 参与系统 |
|---|---|---|
| `project_manual` | Omnigent Session + Project/Workspace label | Omnigent + Project/OC |
| `task_manual` | TaskSessionBinding(origin=manual_*) | Kanboard + Omnigent + OC binding |
| `task_automatic` | AutomationAttemptBinding + TaskSessionBinding | Kanboard + Prefect + Omnigent + OC binding |

OC 不持久化额外 `execution_site`、`conversation`、`progress` 或 transcript 表。

## 4. 现有目录中的实现落点

本设计不增加新目录或 owner Module。目标修改面如下：

| 现有位置 | 只扩展什么 | 不得放入什么 |
|---|---|---|
| `hands/control/domain` | Provider-neutral command、progress、elicitation DTO 和 capability 枚举 | Task、Attempt、Prefect 状态机 |
| `hands/control/application/ports.py` | items/message/elicitation/interrupt/stop/archive Provider Port | Omnigent HTTP 细节 |
| `hands/control/application/service.py` | 单 Session 授权、输入约束、Provider 调用 | 自动 Task 跨系统 Saga |
| `hands/providers/omnigent/provider.py` | 将现有 Port 映射到固定上游 API/SDK | fork、私有 import、DB 访问 |
| `hands/task_sessions` | Task↔Session 授权查询和 binding 解析 | Session 原始状态复制 |
| `automation/application.py` | automatic Attempt takeover/return/stop/retry 的三方编排 | 手动无 Task Session 的生命周期 |
| `automation/control/runtime_center.py` | ExecutionSite 联合查询、target 解析、命令前置判断 | 新 authority、transcript 存储 |
| `automation/task_execution.py` | 单 Task 的进展、历史、证据联合投影 | 第二份 Task 状态 |
| `oc_app/capabilities/hands/role.py` | 下文十二个 execution-site Agent Tools | 业务逻辑和 Provider token |
| `oc_app/http_api/routes.py` | 需要给 Human UI 的显式闭集路由 | 通用 Tool RPC |
| `oc_app/modules/assistant` | 类型化 context、run ownership、server-side envelope | 执行状态、Task 状态、Provider credential |
| `oc_app/modules/founder_communication` | 保持 Signal 与 source-resolution；不必复制新正文 | command 执行和现场详情 |
| `cockpit/panel` | 有界 DTO、principal 转发、消息/上下文映射 | 业务授权、Session journal |
| `cockpit/web-next` | 桌面/手机不同 renderer，共享 conversation controller | 第二套 Assistant API |

允许在上述现有文件中增加类、Protocol、方法和测试。若实现确实需要新增**文件**，也只能位于上述已有包并保持其
现有职责；若需要新增**目录、顶层包或 owner Module**，必须先获得 Founder 批准并单独做 ADR。

## 5. 稳定引用与上下文合同

### 5.1 引用闭集

| 引用 | 解析 owner | 用途 |
|---|---|---|
| `message://founder-signal/{id}` | Founder Communication | 消息进入聊天的首选上下文 |
| `session://omnigent/{id}` | Hands | 具体执行现场 |
| `automation://attempt/{id}` | Automation | 自动尝试与控制 revision |
| `kanban://{project}/_work/{task_id}` | Work | 业务 Task |
| `task://{project}/{root_task_id}` | Work | Mobile Root WorkItem |
| `project://{slug}` | Project | Project 范围和 Workspace |
| `information://event/{id}` | Information | 外部消息上下文 |

浏览器传入的 ref 只表示“想处理谁”，不携带权限。OC App 每次调用都必须：

1. 校验 scheme 与长度；
2. 通过对应 owner 重新读取；
3. 以当前 principal 重新授权；
4. 得到当前 Task/Attempt/Session revision；
5. 生成有界的服务端上下文 envelope。

### 5.2 对话上下文 envelope

不要求修改 Hermes 上游。Assistant Adapter 在服务端生成只含稳定引用的 envelope，再通过现有 start/queue/steer
消息合同交给 Resident：

```json
{
  "schema": "oc.assistant-context/1",
  "context_ref": "message://founder-signal/fs_123",
  "resolved_refs": [
    "project://one-creator",
    "kanban://one-creator/_work/42",
    "automation://attempt/pat_abc",
    "session://omnigent/conv_xyz"
  ],
  "principal_ref": "principal://founder",
  "resolved_at": "2026-09-17T10:00:00Z"
}
```

该 envelope 可以作为 Provider metadata；若当前 follow-up API 不支持 metadata，则由服务端以固定、有界、不可由浏览器
伪造的上下文块随消息投递。只包含 ref，不内嵌 Task 正文、Signal payload、transcript 或 credential。

### 5.3 消息进入聊天

消息“去聊天”始终传 `message://founder-signal/{signal_id}`，而不是让浏览器自己挑一个 Task 或 Session ref。Resident
需要详情时通过 OC MCP 读取 Signal，再沿 `subject_refs` 查询最新 owner truth。这样即使 Session 已重试或 Attempt
已经更新，也不会拿页面缓存继续操作旧对象。

## 6. ExecutionSite 联合读模型

### 6.1 最小规范形状

```json
{
  "schema": "oc.execution-site/1",
  "site_ref": "session://omnigent/conv_xyz",
  "kind": "task_automatic",
  "title": "Task #42",
  "category": "waiting_human",
  "control": {
    "mode": "automation_control",
    "revision": 3,
    "supported_actions": ["inspect", "answer", "takeover", "stop"]
  },
  "context": {
    "project_ref": "project://one-creator",
    "task_ref": "kanban://one-creator/_work/42",
    "attempt_ref": "automation://attempt/pat_abc",
    "binding_ref": "task-session://tsb_def"
  },
  "task": {"status": "blocked", "revision": "18"},
  "attempt": {"outcome": "waiting_human", "flow_state": "paused"},
  "session": {
    "status": "running",
    "pending_elicitations": 1,
    "agent_ref": "agent://codex",
    "host_ref": "host_1"
  },
  "sources": {
    "kanboard": {"availability": "available", "observed_at": "..."},
    "prefect": {"availability": "available", "observed_at": "..."},
    "omnigent": {"availability": "available", "observed_at": "..."}
  },
  "observed_at": "...",
  "partial": false
}
```

### 6.2 Category 只能由规则推导

按优先级：

1. 有 pending elicitation 或 Attempt `waiting_human` → `waiting_human`；
2. Session failed/cancelled 或 Attempt blocked → `blocked`；
3. 当前 automatic Attempt control 为 `human_control` → `human_control`；
4. Session 正运行 → `running`；
5. Session idle 且 Task/Attempt 未完成 → `resumable`；
6. Attempt succeeded 或对应 Task done → `completed`；
7. 来源不可达且无法证明上述状态 → `unknown`。

禁止把 Omnigent `idle` 直接解释为 Task 完成。Task 完成仍要求 Work 的 findings/acceptance 证据合同。

### 6.3 Progress 不是复制 transcript

`get-execution-progress` 实时组合：

- Kanboard Task 状态、revision、依赖 readiness；
- Task Context 中 findings/acceptance/notes 的存在性和有界摘要；
- Prefect Flow state、Attempt outcome、control mode；
- Omnigent Session state、usage、pending elicitation；
- 由 Provider 实时读取的**有界最近进展 items**。

最近 items 只在请求期读取、过滤并返回，OC 不落盘、不建索引、不写日志。默认最多 20 项、总正文最多 32 KiB，
只保留 user/assistant message、tool lifecycle、todo/progress 和 elicitation 的安全展示字段；reasoning、credential、
完整 tool payload、terminal、文件正文默认不返回。需要完整现场时仍进入 Workbench。

## 7. 面向 Resident 的 Hands Tools

沿用现有 `HandsRole`，增加以下 Tool；它们是 Agent 表面，不表示 Hands 单独拥有所有实现。

| Tool | 类型 | Application 落点 | 参与 authority |
|---|---|---|---|
| `list-execution-sites` | query | RuntimeCenter 联合读 | OC refs + Prefect + Omnigent；按需 Kanboard |
| `get-execution-site` | query | RuntimeCenter target resolver | Kanboard + Prefect + Omnigent |
| `get-execution-progress` | query | TaskExecution/RuntimeCenter | Kanboard + Prefect + Omnigent + Task Context |
| `send-execution-command` | command | Hands 单 Session 命令；RuntimeCenter 校验控制模式 | Omnigent；automatic 时读 Attempt |
| `answer-execution-question` | command | Hands resolve elicitation；Automation reconciler 后续恢复 | Omnigent + Prefect + Kanboard |
| `stop-execution` | command | manual→Hands；automatic→TaskAutomation Saga | Omnigent；automatic 再含 Prefect/Kanboard |
| `archive-execution` | command | RuntimeCenter 前置校验后 Hands archive | Omnigent；只读 binding/Attempt |
| `take-over-automation` | command | TaskAutomationApplication | OC CAS + Prefect；保留 Omnigent Session |
| `return-to-automation` | command | TaskAutomationApplication | Omnigent pending check + OC CAS + Prefect |

Task 的创建、更新、移动、评论、依赖、归档和完成继续使用现有 `work/*` Tools，不在 Hands 复制一套。Project、Team、
Schedule、Notebook 等也继续调用各自 Role。Resident Hermes 可以在一段对话中组合这些 Tool，因此无需建立一个
“万能业务模块”。

### 7.1 Query 合同

`list-execution-sites`：

- 输入：可选 `project_ref`、`category`、`cursor`、`limit<=100`；
- 普通成员只能列已授权 Project；全局 Provider inventory 继续要求 `runtime.workbench`；
- 返回 opaque cursor 和 source availability；
- 不因为 Prefect 不可达就隐藏 manual Session；不因为 Omnigent 不可达就隐藏已知 active Attempt。

`get-execution-site`：

- 输入唯一 `site_ref`；
- 服务端解析 Session→Binding→Attempt→Task，不信任调用方同时提交的 project/task；
- 返回支持动作闭集及每个动作不可用的 reason code。

`get-execution-progress`：

- 输入 `site_ref`、可选 `after_item_ref`、`limit`；
- 返回联合状态和有界新进展；
- 用于“它现在做到哪了”和命令投递后的轮询；不是实时 SSE/terminal 替代品。

### 7.2 Command 通用合同

所有写命令接收：

```json
{
  "site_ref": "session://omnigent/conv_xyz",
  "idempotency_key": "assistant-run-123:tool-call-456",
  "expected": {
    "control_revision": 3,
    "task_revision": "18"
  }
}
```

不适用的 expected 字段可以省略。automatic control mutation 必须带 `control_revision`；Kanboard mutation 必须在
owner 写入点带 Task revision。服务端重新解析 site，不接受浏览器/模型上传 `attempt_id + session_id + task_id`
拼装关系。

命令专用字段：

| 命令 | 额外输入 | 约束 |
|---|---|---|
| `send-execution-command` | `message`、`mode=queue|interrupt_then_send` | message 1–65,536 字节；默认 queue；后一模式必须由 Harness capability 明确支持 |
| `answer-execution-question` | `elicitation_ref`、`action=accept|decline|cancel`、可选 `content` | ref 必须仍属于该 Session 的 pending 集合；content 为有界结构化答案，不接受任意 Provider event |
| `stop-execution` | `reason` | reason 1–500 字符；automatic 必须有 control/task revision |
| `archive-execution` | `archived=true|false` | active automatic 拒绝；running manual 必须先 stop |
| `take-over-automation` | `expected.control_revision` | site 必须解析到当前 latest Attempt |
| `return-to-automation` | `expected.control_revision` | 无 pending、Flow 可恢复、Task 非终态 |

调用方不能提交 Provider URL、token、workspace、runner、flow id 或任意 event type；这些全部由服务端沿绑定解析。

统一回执：

```json
{
  "schema_version": "oc.execution-command-receipt/1",
  "command_id": "ecmd_...",
  "action": "answer_execution_question",
  "site_ref": "session://omnigent/conv_xyz",
  "state": "applied",
  "source_results": {
    "omnigent": {"state": "accepted", "ref": "elicit_123"},
    "prefect": {"state": "pending_reconcile", "ref": "flow_123"},
    "kanboard": {"state": "unchanged", "revision": "18"}
  },
  "next": "等待 reconciler 恢复 Flow；可稍后重新读取进展",
  "occurred_at": "..."
}
```

`state` 闭集为 `applied|accepted|pending|partial|conflict|rejected|unsupported`。回执必须如实反映各来源结果，不能把
“Omnigent 已接收回答”表述为“整个自动流程已恢复”。

## 8. 命令政策矩阵

| 现场类型/控制态 | 发消息 | 回答 elicitation | interrupt 当前 turn | stop Session | archive | takeover | return |
|---|---:|---:|---:|---:|---:|---:|---:|
| project manual | 是 | 是 | 是，能力允许时 | 是 | 仅非运行态，或先 stop | 不适用 | 不适用 |
| task manual | 是 | 是 | 是，能力允许时 | 是 | 仅非运行态，或先 stop | 不适用 | 不适用 |
| automatic + automation_control + running | 否，先 takeover | 仅回答当前 pending | 否，先 takeover | 是，走自动 stop Saga | 否 | 是 | 不适用 |
| automatic + automation_control + waiting | 否，普通指令先 takeover | 是 | 否 | 是，走自动 stop Saga | 否 | 是 | 不适用 |
| automatic + human_control | 是 | 是 | 是，能力允许时 | 是，走自动 stop Saga | 否 | 不适用 | 是 |
| automatic terminal | 否 | 否 | 否 | 幂等返回 terminal | 是 | 否 | 否 |

核心不变量：

- automatic Session 在 `automation_control` 下不能接受普通人工指令，否则 Prefect 与人可能同时驱动同一个 Agent；
- 回答当前 pending elicitation 是恢复自动流程的一部分，不要求先 takeover；
- `takeover` 暂停的是 Prefect 控制，不创建新 Session；
- `return` 必须确认无 pending elicitation、Task 非终态、Session 可继续；
- archive 只归档 Session，不归档 Task；
- release TaskSession binding 只断开引用，不 archive、stop 或 delete Session。

## 9. Provider Adapter：不修改开源源码

### 9.1 Omnigent

固定版本继续由 `hands/providers/omnigent/source.lock.yaml` 管理，`patches` 必须保持空数组。本设计只使用上游已经
提供的 API/官方 Python Client：

| OC Port | 上游能力 |
|---|---|
| Session list/get | `GET /v1/sessions`、`GET /v1/sessions/{id}` |
| 最近进展 | `GET /v1/sessions/{id}/items` |
| 发普通命令 | `POST /v1/sessions/{id}/events`，`type=message` |
| interrupt turn | 同一 event endpoint，`type=interrupt` |
| stop Session | 同一 event endpoint，`type=stop_session` |
| 回答问题 | `POST /v1/sessions/{id}/elicitations/{eid}/resolve` |
| archive/unarchive | `PATCH /v1/sessions/{id}` 的 `archived` |
| 状态流（需要时） | `GET /v1/sessions/{id}/stream` |

`events` 在当前上游文档/SDK中是正式运行路径，即使某些路由未进入 OpenAPI schema，也不得在 OC 里复制其内部逻辑。
升级 Gate 必须在 pinned commit 上对上述请求/响应做 contract test；上游删除或改变能力时，OC 返回
`unsupported/provider_contract_drift`，不能退回 tmux、shell 或数据库旁路。

Harness 的 queue/interrupt 能力不同。Adapter 必须从 Provider capability/harness projection 返回
`supported_actions`；缺能力就 fail closed。首版 `send-execution-command` 保证普通队列消息，不承诺所有 Harness
都能在任意工具执行中即时 steer。

### 9.2 Prefect

只使用官方 orchestration client：

- takeover：将 Flow Run 置为 Paused；
- return：`resume_flow_run`；
- automatic stop：请求 Cancelled/取消 Flow Run，并读取最终 state；
- dispatcher/reconciler 继续使用现有 deployment/flow API。

不修改 Prefect server/worker，不读 Prefect DB，不让 Prefect 保存第二份 Task DAG。

### 9.3 Kanboard

继续只通过现有 Work Adapter 的 JSON-RPC/API：

- 读取 Task、revision、依赖、ready；
- `move_task` 执行 `todo/running/blocked/done` 状态迁移；
- `add_comment` 写入操作原因与三方 ref；
- `archive_task` 仍是独立 Work 命令。

不修改 Kanboard 源码或 schema，不把 Attempt/Session 状态塞进 Task 自定义生命周期。

### 9.4 Resident Hermes

继续使用现有 native Session、run、queue/steer、approval/clarification 和 OC MCP。新增 execution Tools 是 OC
Contexture 能力变化，不要求 Hermes 改源码。结构化 context 通过 OC App 服务端 envelope 兼容现有 message 合同。

## 10. 关键端到端流程

### 10.1 在聊天中询问人工现场

```text
用户：“设计现场现在做到哪了？”
→ Resident 根据当前 context_ref 调用 get-execution-site
→ RuntimeCenter 从 Omnigent 实时读 Session，并关联 Project/Task（若有）
→ Resident 调用 get-execution-progress(after_item_ref=...)
→ OC 返回结构化状态和有界最近进展
→ Resident 用自然语言总结，并附 Task/Session/Workbench ref
```

没有 Task 的 Project manual Session 不伪造 Kanboard/Prefect 字段；相关 source 显示 `not_applicable`。

### 10.2 在聊天中向人工现场继续发令

```text
用户：“让它先补 API 的失败测试，然后再汇报”
→ Resident 读取 site，展示目标现场和影响
→ 用户明确提交
→ send-execution-command(site_ref, message, idempotency_key)
→ RuntimeCenter 验证它不是 automation_control
→ Hands Adapter POST message event
→ 返回 accepted + item/cursor
→ Resident 后续用 get-execution-progress 观察回复
```

OC 不把命令写入另一个 conversation；内容只进入 Omnigent authority。

### 10.3 自动执行等待回答

```text
Omnigent pending elicitation
→ Automation 发布 automation.hitl.waiting FounderSignal
→ Kanboard Task → blocked
→ Prefect Flow → paused
→ 消息“去聊天”附 message://founder-signal/{id}
→ Resident 读取 Signal、Attempt、Task、Session 和实时 elicitation
→ 向用户呈现原问题、选项、影响和目标现场
→ 用户明确回答
→ answer-execution-question(session + elicitation id)
→ Omnigent 接纳答案
→ reconciler 看到 pending 清零
→ Prefect resume 成功
→ Task blocked → todo/ready → running
→ Automation resolve 原 Signal
```

回答成功与流程恢复是两个阶段。聊天先显示“答案已提交，等待自动流程恢复”，直到重新读取证明 Prefect/Task 已恢复。

### 10.4 接管自动执行

```text
读取最新 Attempt + control_revision
→ CAS automation_control → takeover_requested
→ 运行中的 Flow 观察请求并 CAS takeover_requested → human_control
→ Flow 内调用 Prefect suspend，保存可重新调度的 PAUSED 后退出进程
→ 控制 API 读到 Prefect PAUSED 后才返回 accepted
→ Flow 尚未确认且等待失败：CAS 回滚 automation_control，返回 rejected
→ Flow 已确认但回执读取失败：保持 human_control，失败关闭并回读
→ 保留原 Omnigent Session
→ 审计 takeover receipt
→ 用户可 send/interrupt/answer
```

Kanboard Task 默认继续保持 running 或 blocked 的真实业务状态，不为了显示“人工接管”增加新 Kanboard 列。接管状态
显示来自 Attempt control mode。

### 10.5 交还自动执行

```text
验证 control_mode=human_control + expected revision
→ 实时确认无 pending elicitation
→ 确认 Task 非 done/archived，Session 可继续
→ CAS human_control → return_requested
→ Prefect resume
→ 失败：回滚 human_control
→ 成功：CAS return_requested → automation_control
→ Worker 从同一 Attempt/Session 继续观察
```

交还不会自动宣称 Task 成功，也不会创建新 Session。

### 10.6 停止人工现场

```text
验证 runtime.workbench + site ownership
→ 重读 Session，若已 terminal 则幂等返回
→ POST stop_session
→ 重读确认 stopped/cancelled/runner disconnected
→ 写 metadata-only audit receipt
```

若它绑定 manual Task，Task 状态不被隐式修改。Resident 应询问用户是否还要把 Task 标为 blocked、添加评论或 release
binding，并分别调用 Work/TaskSession 命令。

### 10.7 停止自动执行

automatic stop 是 Saga，不能只 stop Omnigent：

```text
读取 Task + Attempt + Session，校验 revisions
→ CAS automation_control → takeover_requested（已 human_control 则跳过）
→ Prefect cancel/pause，使自动循环不再推进
→ CAS takeover_requested → human_control
→ Omnigent stop_session
→ Kanboard Task 非终态时移到 blocked
→ 添加含 actor、原因、Flow ref、Session binding 的 Task comment
→ Attempt outcome → blocked(reason=user_stopped)
→ control_mode 终态保持 human_control，禁止 return 到已取消 Flow
→ 发布/复用 automation.attempt.blocked Signal
→ 写统一回执
```

失败补偿：

- Prefect 未停：不调用 Omnigent stop，回滚 control mode；
- Prefect 已停、Omnigent stop 失败：保持 human_control/blocked，回执 `partial`，不得恢复自动流程；
- Session 已停、Kanboard 写失败：Attempt 保持可对账的 blocked reason，reconciler 重试 Task/comment；
- 任一重试使用同一 idempotency key，不重复 stop/comment/Signal。

不新增 `cancelled` Kanboard 列；“用户停止”在 Attempt reason 和 Task comment 中表达，Task 使用现有 `blocked`。

### 10.8 归档现场

- manual terminal/idle Session：可直接 archive；
- 正在运行的 manual Session：要求先 stop，不能 archive 冒充停止；
- active automatic Session：拒绝，要求先 stop 或等待 Attempt terminal；
- historical automatic Session：可 archive；
- archive 不 release binding、不 archive Task，历史仍可由 Task detail 追溯；
- unarchive 是同一能力的显式逆操作，仍需授权和审计。

### 10.9 自动执行阻塞后的重试

重试不是 resume 旧失败 Flow：

```text
读取 blocked Task、最新 Attempt 和修复后的配置
→ 用户确认重试
→ Work 执行 blocked → todo
→ 依赖满足后读取为 ready
→ dispatcher 以新 Task revision 创建新 Prefect Attempt
→ 创建/恢复对应的新 Omnigent Session
→ 旧 Attempt/Session 留在历史
→ 新 Attempt 启动后 resolve 旧 blocked/unroutable Signal
```

若只是 HITL paused 且 Session/Flow 仍可恢复，则走 answer/reconciler，不创建新 Attempt。

### 10.10 Task 无法自动派发

该状态发生在 Session 创建前，通常没有 execution site：

```text
Kanboard ready automatic Task
→ dispatcher 路由 ProjectWorkspace × Runner × Host × Agent 失败
→ 发布 automation.dispatch.unroutable
→ 用户“去聊天”让 Resident 检查 Task、Project policy、Workspace、Runner、Host
→ Resident 调用各 owner 查询并提出修复命令
→ 用户确认后调用对应 owner Tool
→ 下一轮 dispatcher 成功后创建 Attempt/Session 并 resolve Signal
```

因为现场尚不存在，桌面不能伪造“去现场”。该类消息的直接按钮显示“去任务/检查配置”，同时保留“去聊天”；手机
仍只显示“去聊天”。这是由源事实决定的唯一例外。

## 11. 消息、桌面和手机体验

### 11.1 FounderSignal 不扩成命令总线

保持现有 Signal 模型：

- `summary/guide` 只说明为什么现在提醒；
- `subject_refs` 指回 Task/Attempt/Session；
- `action_ref` 保留 owner truth 或 Workbench 的直接入口；
- Signal 的 resolved 只能按其既有 `source|acknowledge` 规则推进；
- “打开消息”“去聊天”“去现场”都不等于处理完成。

“去聊天”由 Cockpit 统一生成 `message://founder-signal/{signal_id}`，无需向 Signal 增加第二个 UI URL 字段。

### 11.2 桌面消息卡

执行类消息：

```text
[去聊天]  主按钮：进入当前 Resident Session，附着 message context
[去现场]  次按钮：仅 subject_refs 能解析到真实 Session 时显示
[去任务/检查配置]  无 Session 时替代直接入口
```

“去现场”继续打开 Omnigent 官方 Workbench origin；浏览器直连 Provider，不经过 OC App/Panel 转发完整
chat/terminal/file 流。

### 11.3 手机消息卡

Mobile Next 只显示“去聊天”。它：

1. 保存 principal-scoped pending context；
2. 进入 `/m/chat`；
3. 不自动发送 prompt；
4. 不创建新 Resident Session；
5. 用户发送文字/语音后才将 `context_ref` 交给 Assistant API。

手机不显示“去现场”，也不把 Provider Workbench bearer、URL credential 或任意 return URL带到外部 origin。

### 11.4 能力拉平的定义

桌面与手机共享：

- 同一 Resident Session 和 transcript；
- 同一 Context resolver；
- 同一 Hands/Work/Automation Tools；
- 同一 approval/clarification ownership；
- 同一 command receipt；
- 同一权限、幂等和 CAS。

差异只在 renderer：桌面能直接穿透完整 Workbench 和复杂 Task 页面；手机把这些低频深交互优先交给对话。禁止在
Mobile API 里实现一套简化业务命令，也禁止让桌面调用更高权限的隐藏 Assistant 工具。

## 12. 权限与审批

### 12.1 权限复用

不新增权限 ID，复用现有目录：

| 行为 | 必需权限 |
|---|---|
| 使用 Resident 对话 | `assistant.use` |
| 查看/控制执行现场 | `runtime.workbench` + Project 可见性/Session ownership |
| takeover/return/automatic stop/retry | `automation.manage` + Project 可见性 |
| 管理 Host/Runner/Workspace | `runtime.infrastructure` / `automation.manage` |
| Task mutation | Work owner 的现有授权和 Task CAS |

拥有 `assistant.use` 不自动获得 `runtime.workbench` 或 `automation.manage`。Resident 能发现 Tool 不等于当前 principal
能执行 Tool。

### 12.2 高影响动作

下列动作必须由 Resident 先展示目标、当前状态、影响和不可逆部分，再使用现有 approval 机制获得明确确认：

- stop running Session；
- stop/cancel automatic Attempt；
- archive/unarchive Session；
- takeover/return；
- Task done/archive；
- 修改 Runner、Project automation policy 或 Workspace。

含糊的“处理一下”“看着办”不能映射为 stop/archive/done。回答 elicitation 时，选择必须绑定当前
`site_ref + elicitation_id`；approval 必须绑定当前 `run_id + approval_id`。

### 12.3 Principal delegation Gate

当前 Resident 使用进程级 `OC_COCKPIT_TOKEN`。在它仍是全局 founder credential 时：

- execution control 对话只可宣称 founder-only；
- token 只在服务端，绝不进入浏览器、prompt、transcript 或 Signal；
- PC 与手机 founder 能力可以完全一致；
- 不得据此向 partner/member 开放执行控制。

多成员开放的硬 Gate 是：Provider 通过已有公开配置/API支持 per-session scoped MCP credential，或 OC 现有 Gateway
能够把每个 MCP invocation 绑定回 Assistant run principal。若两者都做不到，必须保持 founder-only；本文不授权为此
修改 Hermes/Omnigent 上游源码或新增一个绕过 owner 授权的代理模块。

## 13. 幂等、CAS、审计与持久化

### 13.1 幂等

- Assistant 每次 tool call 生成稳定 `idempotency_key = run_id + tool_call_id`；
- Omnigent message 使用 marker/item 查重，重试不重复投递；
- elicitation resolve 前后都重读 pending，已解决返回幂等成功；
- takeover/return 使用 Attempt `control_revision`；
- Kanboard 写使用 Task revision；
- FounderSignal 使用既有 `(producer_id, source_event_id)`；
- Task comment 带 command id marker，补偿重试不重复追加。

不把 Project Binding 专用的 `request_digest` 泛化成所有 execution 命令字段。这里的确认由 Assistant approval ownership、
idempotency key 和 owner CAS 共同保证。

### 13.2 OC 可以持久化什么

允许：

- 现有 TaskSessionBinding；
- 现有 AutomationAttemptBinding 及 control/outcome/reason/revision；
- FounderSignal 投递/解决轨迹；
- metadata-only Audit receipt；
- 为补偿所需、且属于 Attempt 协调状态的最小 marker。

禁止：

- Omnigent transcript/items 副本；
- terminal 输出、文件正文、reasoning、tool payload；
- Prefect Flow state 副本；
- Kanboard Task 状态副本；
- 浏览器/Panel command journal；
- 新的 ExecutionSite inventory 表。

### 13.3 对账

现有 Automation reconciler 扩展以下确定性修复：

- `takeover_requested` 恢复：已 paused 则推进 human_control；active Flow 由自身协作式挂起，不从外部强改 PAUSED；终态 Flow 回滚；
- automatic stop partial：确保 Flow 不再运行、Session 已停、Task blocked/comment 存在；
- answer accepted 但 Flow 未恢复：保持 HITL Signal open 并重试 resume；
- source 已恢复：先验证 owner truth，再 resolve Signal；
- historical Attempt 不重新进入待处理列表。

## 14. 错误与降级语义

| 故障 | 正确表现 | 禁止行为 |
|---|---|---|
| Omnigent 不可达 | Task/Attempt 仍可见，Session 部分 unavailable；命令失败 | 把 unavailable 显示成 idle/completed |
| Prefect 不可达 | manual Session 仍可控；automatic control fail closed | 只改 Omnigent 后宣称 takeover/stop 成功 |
| Kanboard 不可达 | 可读取 Provider 现场，但 automatic 业务写暂停 | 绕过 Work 直接改本地副本 |
| command timeout | 重新读取 authority，按 idempotency key 对账 | 盲目重复发消息/stop |
| stale control revision | 返回 conflict 和最新 revision | last-write-wins |
| stale elicitation | 返回已解决/不存在并刷新进展 | 把回答投到另一个问题 |
| unsupported harness action | 返回 supported_actions 和原因 | shell/tmux fallback |
| Assistant SSE 断开 | 重连 Resident run；业务命令按 owner 回执对账 | 把 transport 断开当命令回滚 |
| Signal 已 resolved | 聊天仍可读历史，但重新解析当前 owner truth | 使用旧 action 缓存继续写 |

## 15. Human HTTP 与 MCP 表面

### 15.1 MCP 是对话主路径

十二个 execution Tools 进入现有 `HandsRole`，由 Resident Hermes 和其他获授权 Hand 使用。工具描述必须明确：

- 先 query 再 command；
- automatic 普通指令需要 takeover；
- owner revision 是必填时不得猜；
- 返回 receipt 后要重新读取确认；
- 不把 Provider status 当 Task success。

### 15.2 Human HTTP 只保留确定性 UI 所需操作

现有显式路由继续保留：Runtime Center、Task execution、Session start/archive、takeover/return。若桌面后续需要
直接 stop/answer，只在 `HUMAN_ROUTES` 增加对应闭集路由，并调用与 MCP 相同的 Application 方法。禁止新增：

- `/v1/tools/invoke`；
- 接受任意 tool name/arguments 的 HTTP RPC；
- Panel 直连 Prefect/Kanboard；
- OC App 代理完整 Omnigent WebSocket/terminal/files。

### 15.3 Workbench 仍是现场主界面

聊天控制新增的是“有界远程命令与进展读取”，不是完整 Workbench proxy。需要连续看日志、终端、diff、文件树或
复杂批准时，桌面仍通过“去现场”进入官方 Workbench；手机执行消息只通过对话发令，不提供 Workbench 快捷入口。

## 16. 实施波次

### M0：合同冻结与 Provider Gate

- 为 Omnigent pinned commit 写 list/get/items/message/interrupt/stop/elicitation/archive contract test；
- 为 Prefect pause/resume/cancel 写 client contract test；
- 固定 ExecutionSite、CommandReceipt、error code 和 supported_actions；
- 更新 architecture dependency/capability contracts，但不改 owner matrix。

退出条件：`source.lock.yaml` 仍 `patches: []`；无 shell/DB fallback；所有上游能力可在固定版本验证。

### M1：只读 ExecutionSite 与 Context resolver

- 扩展 Hands Provider-neutral read DTO；
- 在 RuntimeCenter/TaskExecution 上实现 list/get/progress；
- 实现 message/session/attempt/task context resolver；
- 在 `HandsRole` 增加三个 query Tool；
- 支持 partial source 和 project-scoped authorization。

退出条件：Resident 能回答 manual/automatic 现场状态；OC 数据库没有新增 runtime truth 表。

### M2：人工现场控制

- 实现 message、elicitation resolve、interrupt、stop、archive Ports/Adapters；
- 增加 send/answer/stop/archive Tools；
- 加 input bounds、idempotency marker、Audit receipt；
- 完成 manual project/task Session 的真实 Provider 测试。

退出条件：用户能在 Resident 对话中持续推进人工 Agent，刷新/重试不重复命令。

### M3：自动执行协调

- 保持并强化 takeover/return CAS；
- 增加 automatic stop Saga 与 Prefect cancel；
- 扩展 reconciler 处理 transitional/partial 状态；
- 打通 answer→resume→Task running→Signal resolve；
- 打通 blocked retry 新 Attempt 流程。

退出条件：不会出现 Flow 仍运行但 Session 被人静默控制，或 Session 已停但 dispatcher 立即重启的分裂状态。

### M4：Resident 上下文与审批

- 将 `action_target_ref` 演进为逐类型授权的 `context_ref`；
- start/queue/steer 都支持服务端 context envelope；
- 高影响 execution Tool 接入 approval；
- 将 CommandReceipt 作为 Assistant tool result 展示；
- 保持同一 Resident Session，不为每条 Signal 新建对话。

退出条件：PC/Mobile 从同一消息进入同一 Session，伪造/失权 ref fail closed。

### M5：消息与两端 UI

- Panel 将 Signal 投影为 chat context 和可选 direct action；
- 桌面实现“去聊天 + 去现场/去任务”；
- Mobile Next 只实现“去聊天”；
- 两端共享 conversation controller、run reducer 和 API client；
- receipt 后重新读取 Message/ExecutionSite，不用模型文字标记完成。

退出条件：业务能力 parity；仅 Workbench/复杂 Surface 的直接入口不同。

### M6：生产 Gate

- 单元、contract、架构门禁、真实 Provider integration、浏览器 E2E、真实 Resident journey 全部通过；
- worker/Prefect/Omnigent/Resident 在目标部署健康；
- founder-only credential 边界明确验证；
- 回滚可单独关闭新增 Tools/UI，不影响现有 Workbench、Runtime Center、Task automation；
- 实施事实回写 `docs/design`，本文状态改为 implemented 或保留为实施记录。

## 17. 测试矩阵

### 17.1 纯规则

- ref parser、context resolver、permission matrix；
- category 和 supported_actions 推导；
- message/body/item bounds；
- stale revision、terminal/idempotent behavior；
- CommandReceipt 与错误 code。

### 17.2 Adapter contract

- Omnigent list/get/items/message/interrupt/stop/answer/archive；
- 每种 harness 的 capability downgrade；
- Prefect pause/resume/cancel accepted/rejected；
- Kanboard move/comment revision conflict；
- 上游未知字段兼容和 schema drift fail closed。

### 17.3 跨系统集成

至少覆盖：

1. manual Project Session：询问→发令→观察→stop→archive；
2. manual Task Session：发令不隐式改变 Task；
3. automatic running：直接 send 被拒绝→takeover→send→return；
4. automatic waiting：answer→Prefect resume→Task running→Signal resolved；
5. automatic stop：Flow 不再运行、Session 停止、Task blocked、Attempt blocked、Signal open；
6. blocked retry：旧历史保留，新 Attempt/Session 唯一；
7. unroutable：无 Session 时不展示虚假 Workbench；
8. Provider partial failure：联合读模型保留其他 authority；
9. timeout 后同 key 重试：无重复消息、评论、Signal；
10. concurrent takeover/complete：CAS 保证只有一个推进成功。

### 17.4 Assistant 与 UI E2E

- 桌面 Message→Chat、Message→Workbench；
- 手机 Message→同一 Chat Session，且无 Workbench 主按钮；
- active run queue/steer 携带受控 context；
- approval/clarification 绑定正确 run/question；
- PC/Mobile 对同一命令得到相同 receipt；
- logout/principal change 清除 pending context；
- 浏览器、Panel、OC App 日志不出现 token、完整 prompt、transcript 或 tool payload。

## 18. 完成定义

只有以下全部成立，才能宣称“手机端和 PC 端可以通过对话遥控一切”：

1. Resident 能列出并读取当前 principal 有权访问的人工和自动执行现场；
2. 能在对话中持续向人工现场发令并读取后续进展；
3. automatic Session 在未 takeover 时拒绝普通人工命令；
4. HITL 问题可在对话中安全回答，并真实恢复 Prefect 与 Kanboard；
5. takeover/return/stop/archive/retry 的状态与三方 authority 一致；
6. Task 完成仍经过 Work evidence contract，不能由 Session idle 或模型口头声明替代；
7. Message 的 source-resolution、chat context 和 direct Workbench 三者不混淆；
8. 桌面与手机共用同一 Assistant 后端、Session、Tools、权限和 receipt；
9. 手机不提供 Workbench 主入口但拥有全部安全远程命令；
10. OC 不保存 Provider transcript、terminal、文件或第二套 Task/Flow/Session 状态；
11. Kanboard、Prefect、Omnigent、Hermes 上游源码均无本需求新增 patch；
12. 架构门禁证明没有新增 owner Module、反向依赖、通用 RPC 或 Provider 私有耦合；
13. founder-only 与多用户 delegation 的能力声明真实，不把全局 token 冒充逐用户授权；
14. 真实桌面、390px Mobile PWA、Resident Hermes、Prefect Worker 和 Omnigent Journey 全部留下验收收据。

## 19. 代码证据基线

- `automation/application.py:36`：Automation 只协调引用，三套外部 authority 保留原始状态。
- `automation/application.py:394`：现有 takeover 已使用 control revision、Prefect pause 和回滚。
- `automation/application.py:419`：现有 return 已检查 pending elicitation 并恢复 Prefect。
- `automation/control/runtime_center.py:109`：现有联合 Runtime Center 是有界 federated read model。
- `automation/control/runtime_center.py:532`：现有 Session archive 已通过 Provider Adapter。
- `automation/task_execution.py:1`：单 Task 投影已经联合 Kanboard、Prefect、Omnigent。
- `automation/prefect_control.py:11`：Prefect 控制通过官方 orchestration client。
- `hands/control/application/service.py:28`：Hands Application 明确是薄控制面，Omnigent 保持 runtime authority。
- `hands/control/application/ports.py:8`：现有 Provider Port 是本设计扩展位置。
- `hands/providers/omnigent/provider.py:612`：现有 Adapter 已通过 Session event 投递消息并做 marker 对账。
- `hands/providers/omnigent/source.lock.yaml:1`：Omnigent 固定 commit/image，当前没有 patch。
- `hands/task_sessions/domain.py:7`：TaskSessionBinding 只保存引用，不复制 live Session。
- `automation/domain.py:7`：AutomationAttemptBinding 只保存跨系统身份、控制协调与 outcome。
- `oc_app/capabilities/hands/role.py:152`：现有 HandsRole 是 execution-site Tools 的 Agent 表面落点。
- `oc_app/modules/assistant/application/service.py:55`：现有 Assistant 首轮已支持 action target metadata。
- `oc_app/modules/founder_communication/domain/catalog.py:15`：自动化消息类型为确定性闭集。
- `cockpit/panel/src/founder-signals.ts:40`：Panel 已把 FounderSignal 投影为 MessageItem。
- `tools/architecture/contracts/oc_app/dependencies.yaml:1`：跨边界只能依赖 API/Port，命令由写 owner 执行。
- `tools/architecture/check_oc_app_architecture.py:24`：模块四层、依赖方向和外层访问已有机械门禁。

## 20. 需要 Founder 批准的范围

本文方案本身**不要求**新增模块或目录。实现批准后可以直接按 M0–M6 在现有边界内推进。

出现以下任一情况时必须暂停并另行征得 Founder 同意：

1. 需要新增 `oc_app/modules/*` owner Module、顶层包或新数据库 authority；
2. 需要修改/fork Kanboard、Prefect、Omnigent 或 Hermes 源码；
3. 需要让 OC App/Panel 代理完整 Workbench chat、terminal、file 流；
4. 需要新增权限 ID 或改变当前共享业务数据访问模型；
5. 需要把当前 founder-only Resident execution control 开放给多成员，但公开 Provider seam 无法传递逐 Session 身份；
6. 需要改变 Kanboard Task、Prefect Attempt、Omnigent Session 的既有 authority 分工。

在这些条件以外，实施不得借“通用性”扩大范围，也不得预埋另一套 Workflow、Execution、Conversation 或 Message
业务模型。
