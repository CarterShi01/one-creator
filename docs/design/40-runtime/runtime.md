---
doc: design
title: "运行时架构"
status: current
summary: "Kanboard、Omnigent、Prefect 与外部 Agent 分别拥有 Task、Session、自动尝试和执行内环；OC App 拥有业务事实与自动化外环。"
canon: runtime
last_reconciled: "2026-11-06"
owns: [runtime]
acceptance_questions:
  - "Kanboard、Prefect、Omnigent 与 OC App 分别拥有哪些运行事实？"
  - "automatic Task 从 Ready 到 Done 经过哪些引用关系？"
  - "Task Context 为什么不进入 Session binding 或 automation attempt 表？"
  - "HITL 怎样阻塞 Task、暂停 Prefect 并由 Workbench 恢复？"
  - "OC Agent State、外部 Agent 内环与交互式 Omnigent Agent 的责任如何分开？"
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
| External Agent | 自身模型、Home、记忆、会话、MCP、连接与执行内环 |
| OC Resident Domain | Provider、Automation Definition/Run、Connection 的统一合同、ref 路由和 freshness-qualified 投影 |
| Cockpit | 人类业务页面、Agent 状态与自动化控制，以及浏览器直达 Workbench 的入口 |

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

2026-11-07 bounded managed 候选：Work 的 approved allocation 与 material descriptor 保留同代
Profile/Graph 坐标，并在新执行前重新核对 Team 与 Project action。现有 `RuntimeAgentView`
只有 Provider/Agent identity、harness、availability 和 observation，实际
`OmnigentProvider.list_agents()` 没有 installed per-worker Graph/version/manifest/Host 证据。
因此 `TaskAutomationApplication.plan/begin/resume/return_control/retry/complete` 与
TaskSession start/activate/continue 在
Runner reservation、Task move、Session lookup/create/send 和 context prepare 前拒绝 managed
execution 为 `unsupported`；stale/missing approved pin 由 Work 报 `upgrade_required`。
旧 SQL Attempt/Session 文档不补写推测版本，也不把当前 Hand 变成旧 execution 的证据。
已有静态自动化保持现有合同。这个明确 capability/schema 缺口尚未关闭：没有虚构 upstream wire
或将作者 JSON 当 worker capability，亦没有声称 managed worker 成功采纳/续跑/升级。
Parent-only native runner：
`docs/verification/devbox-oc-work-version-20261107-run1/runner.py`；早先 HTTP proof 不覆盖此项。
Operator stop/takeover 仍保留既有安全控制能力，不因缺失 graph capability 而阻止终止旧现场。

2026-11-07 **显式 worker 能力接缝增量**：保留上述未配置证明来源时的安全拒绝；新增 trusted
`WorkerCapabilitySource.verify/hold` 公开适配合同，仅由 composition root 显式注入，不从
`RuntimeAgentView`、harness/name、作者 JSON 或旧记录推断能力。`build_service_host` 的
`worker_capabilities` 要求明确 managed mode 与 accepted Team catalog。适配者必须证明选定
Provider/Agent/Host 实际支持精确 allocation、Profile Graph/manifest/generation 与 execution route，
并在完整同步操作及嵌套调用期间保持安装/撤权 fence；业务执行权限仍由 Work/Project 校验。

新 Session、manual attach/activate、automatic Attempt plan/begin、续跑、resume、return、retry 与
completion 都接同一核验边界。`oc.worker-execution-admission/1` 包含 worker identity、
exact execution digest、capability/artifact digest 与 authority revision；它是持久化证据，不是权限。
利用既有 `collaboration_policy`/`execution_policy` JSON 公开字段冻结 descriptor 与 admission，
不复制 Graph/Session authority，不改旧 SQL schema 或自动回填旧记录；static wire 与默认行为不变。
续跑要求旧版本/worker/artifact 一致；新 allocation 或 artifact 需要新 reviewed execution。
普通 Task 生命周期 revision 可前进，不因此悄悄更新 Profile。pending activation 保留创建证据，
另记当前 activation admission；response-loss recovery 用既有意图标记恢复原 Session。
Agent bootstrap 显式携带 accepted Profile refs，不能按显示名字替代。

本地 adapter/SQL fixture 验证不证明真实部署 worker 已安装：现有 Omnigent API 仍没有这些证明字段，
本机不伪造上游 wire 或默认启用 capability；部署时须接独立可信 Host/Brain MCP 证明来源并验收。
上文“未支持”的边界因此变为未配置/不能证明的默认路径，而不是候选代码永远只有拒绝路径。

## 3. Agent State 与外部执行内环

OC App 的 `resident` Domain 只拥有跨 Provider 的稳定业务合同与 Agent Reported 证据账，不拥有任何宿主的
主聊天、云电脑、调度时钟或事件循环。`api-managed` Provider 由窄 Adapter 调用真实控制面；没有供应商 API
的 `agent-reported` Provider 由绑定 principal 经 OC MCP 上报有界事实，并以 TTL 显示 fresh/stale。
Automation Definition/Run 和 Connection 因而可被所有 Agent 用同一棵 Contexture 树查询，但原始状态仍由
各 Provider 解释。Project、Task、Document 和 Information Event 等业务结果继续写入各自 owner。

外部 Agent 的 native Session、Schedule 与事件循环归其自身软件包。OC 不提供 Assistant relay，不创建或
继续供应商 Session，不扫描 Provider Home，也不启动本地替代 Agent。Agent 使用普通 principal 主动调用
OC MCP/HTTP，报告有界状态与结果；Cockpit 只展示 OC 拥有的业务事实和 freshness-qualified observation。

通用交互式 Agent 仍可在 Omnigent Workbench 工作，automatic Task 仍可由 Prefect 驱动 Omnigent Session。
这两者是当前 Execution Adapter，不改变 OC 与任意外部 Agent 的公共边界。

## 4. 对话远程控制

`hands/execution-control` 是现有 Hands 与 Automation Application 的 Agent 入口，不是新的运行时 owner。
任何获授权 Hand 都可以在处理一条明确消息或一个明确既有现场时打开它。Role 卡明确禁止把当前对话本应完成
的任务绕道投递给另一个 Session，也禁止用远程控制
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
