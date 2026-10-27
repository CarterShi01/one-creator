---
doc: design
title: "运行时架构"
status: current
summary: "Kanboard、Omnigent、Prefect 与 Resident Provider 分别拥有 Task、Session、自动尝试和常驻执行；OC App 统一常驻能力投影而不接管宿主循环。"
canon: runtime
last_reconciled: "2026-10-27"
owns: [runtime]
acceptance_questions:
  - "Kanboard、Prefect、Omnigent 与 OC App 分别拥有哪些运行事实？"
  - "automatic Task 从 Ready 到 Done 经过哪些引用关系？"
  - "Task Context 为什么不进入 Session binding 或 automation attempt 表？"
  - "HITL 怎样阻塞 Task、暂停 Prefect 并由 Workbench 恢复？"
  - "Resident Provider、Resident Hermes 对话与交互式 Omnigent Agent 的责任如何分开？"
---

# 运行时架构

术语索引：[Host](../glossary.md#host)、[Hand](../glossary.md#hand)、
[Runtime Provider](../glossary.md#runtime-provider)、[authority](../glossary.md#authority)、
[Module API](../glossary.md#module-api)、[Object DB](../glossary.md#object-db)、
[Role](../glossary.md#role)、[Task Context](../glossary.md#task-context)、
[principal](../glossary.md#principal)、[Application](../glossary.md#application)、
[Capability](../glossary.md#capability)、[Contexture](../glossary.md#contexture)、
[Domain](../glossary.md#domain)、[Adapter](../glossary.md#adapter)、[canon](../glossary.md#canon)。

## 1. 进程与 authority

| 组件 | 拥有 |
|---|---|
| OC App Service Host | Runtime MCP、Human HTTP、认证入口与 Module API 对象图 |
| Architecture Host | 独立只披露 Role 模型与 Brain prompt |
| Kanboard | Project Task、原生生命周期与唯一依赖 DAG |
| Omnigent | Agent/Host/Harness/Session、Workbench、transcript、terminal、files、usage |
| Prefect | 一个 automatic Task turn 的 Flow Run、retry、concurrency、pause/resume |
| Resident Provider | 自身 Home、记忆、会话、调度、连接与常驻事件循环；Hermes 是当前首个实现 |
| OC Resident Domain | Provider、Automation Definition/Run、Connection 的统一合同、ref 路由和 freshness-qualified 投影 |
| Cockpit | 人类业务页面、经 OC App 进入当前 Resident Hermes 的兼容助理入口，以及浏览器直达 Workbench 的入口 |

## 2. 自动化链路

Automation 扫描 Kanboard 中 `automatic + ready` 的 Task。每个 Flow Run 只处理一个 Task revision；开始时
创建或复用 Omnigent Task Session，并在 Object DB 保存两个引用表：`task_session_binding` 和
`automation_attempt_binding`。Task 完成写回 Kanboard；HITL 将 Task 标成 blocked、Prefect attempt 暂停，
人在 Workbench 处理后 reconciler 恢复。Session 启动消息提供 Task ref 与 Work 按 DAG 身份选择的 execution
ref；正文由 Agent 按需 list/read，不进入 attempt 或 binding 表。binding 只保存 descriptor 快照与稳定 refs，
结果按该 Role 的 Publication 合同写回同一 Memory-owned Task Context。

该链路只有一张业务 DAG，不增加平行生命周期、机器 claim 或执行工作区实体。

Runtime Center、Task Session、Workspace 与 Automation policy 都在 Provider I/O 前检查 Project action；空的
Project 集合保持为空，绝不退化为全量 inventory。未绑定 Session 只对拥有对应 Host link 的 principal 可见。
自动 Worker 的 enabled Project policy 是显式、可撤销的 service delegation；start/retry/continue 会重新读取
policy、workspace、Task/Session binding，不能靠 Session 前缀或启动时快照维持权限。

## 3. Resident Provider 与 Hermes 兼容面

OC App 的 `resident` Domain 只拥有跨 Provider 的稳定业务合同与 Agent Reported 证据账，不拥有任何宿主的
主聊天、云电脑、调度时钟或事件循环。`api-managed` Provider 由窄 Adapter 调用真实控制面；没有供应商 API
的 `agent-reported` Provider 由绑定 principal 经 OC MCP 上报有界事实，并以 TTL 显示 fresh/stale。
Automation Definition/Run 和 Connection 因而可被所有 Agent 用同一棵 Contexture 树查询，但原始状态仍由
各 Provider 解释。Project、Task、Document 和 Information Event 等业务结果继续写入各自 owner。

Hermes native Session、Schedule 与外部事件共享唯一 Resident Provider identity 与 Home。Cockpit「助理」
通过 OC App 的窄 Assistant adapter 创建和继续普通 native Session；Hermes 拥有 transcript、run event、
approval/clarification 与会话恢复。OC App 不复制 Session，Assistant adapter 只负责 principal 授权并传递 opaque
`context_ref`，不预解析 Message 或执行现场。业务处理由 Session 内的 Agent 调用 OC MCP 完成。
Assistant Session binding 同时记录 provider、Tenant 与 principal；list/get/continue/control 都按同一 owner
过滤。SSE 每个事件前重新解析 live AccessContext，Capability/Membership 撤销会关闭现有流。

通用交互式 Agent 仍在 Omnigent Workbench，automatic Task 仍由 Prefect 驱动 Omnigent Session。
Omnigent 能问 OC 问题与 Cockpit 固定进入 Resident Hermes 不冲突：二者共享 OC App 门面，但属于不同的
Session authority 和生命周期。故障时各线路明确返回 unavailable，不扫描 Provider Home、不导入私有包，
也不启动本地替代 Agent。

## 4. 对话远程控制

`hands/execution-control` 是现有 Hands 与 Automation Application 的 Agent 入口，不是新的运行时 owner。
任何获授权 Hand 都可以在处理一条明确消息或一个明确既有现场时打开它；当前 Hermes Assistant 只是 Cockpit 与
Mobile 的常驻入口。Role 卡明确禁止把当前对话本应完成的任务绕道投递给另一个 Session，也禁止用远程控制
弥补当前会话缺失的本地能力。Message 只提供 owner typed refs，Runtime Center 不提供 Message resolver；
Agent 先读 Message，再显式打开相应 owner Role 或 `hands/execution-control`。

Runtime Center 按请求把 Session、TaskSessionBinding、最新 Attempt 与 Task ref 联合成非持久化
`ExecutionSite`。命令只接受 canonical `site_ref`，服务端重新解析关系；automatic 普通指令必须先 takeover，
stop 同时校验 control revision 与 Task revision。最近进展总正文不超过 32 KiB，OC 不保存 transcript。
Harness 没有明确声明 interrupt 能力时不披露该动作。回答 automatic HITL 后，由既有 reconciler 观察 pending
消失并恢复 Prefect/Task；retry 创建新 Attempt，不复用失败 Flow。

## 5. 证据纪律

Kanboard 状态、Omnigent Session、Prefect Flow Run 与 Audit receipt 分别回答不同
问题，不能互相推导。API-managed Provider 状态按需读取；Agent-reported 状态是带 freshness 的追加证据，
不是 live state 镜像，也不能用 stale 或缺失推导对象不存在。

代码锚点：`automation/prefect_flows.py:1`、`automation/application.py:1`、
`hands/task_sessions/application.py:1`、`hands/providers/omnigent/provider.py:1`、
`automation/control/runtime_center.py:1`、`automation/task_execution.py:1`、
`oc_app/modules/work/application/service.py:1`、`oc_app/modules/resident/application/service.py:1`、
`oc_app/modules/resident/adapters/reported.py:1`。
