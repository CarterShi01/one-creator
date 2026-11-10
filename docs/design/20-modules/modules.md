---
doc: design
title: "Owner Module 地图"
status: current
summary: "Owner Module 按事实权威切分；Message 拥有 principal 收件事实，Work 同时拥有 Task 与执行租约，Resident 只记录 Agent 上报的自动化。"
canon: modules
last_reconciled: "2026-11-10"
acceptance_questions:
  - "什么条件使一类能力值得成为独立 owner Module？"
  - "当前模块分别拥有哪些事实？"
  - "模块内部四层与跨模块依赖方向是什么？"
  - "Task 状态、执行租约与 Agent 自己的会话分别归谁？"
  - "Task Context 归谁管理，又为什么不构成新的业务实体？"
---

# Owner Module 地图

术语索引：[Role](../glossary.md#role)、[Application](../glossary.md#application)、
[Domain](../glossary.md#domain)、[Adapter](../glossary.md#adapter)、[principal](../glossary.md#principal)、
[authority](../glossary.md#authority)、[Hand](../glossary.md#hand)、
[Object DB](../glossary.md#object-db)、
[Capability](../glossary.md#capability)、
[Deployed Unit](../glossary.md#deployed-unit)。

一个 [owner Module](../glossary.md#owner-module) 对一类业务事实拥有命名、不变量、授权与持久化端口，
通过 [Module API](../glossary.md#module-api) 公开 Command、Query、DTO 和错误。模块不按页面或协议复制。

## 1. 模块地图

| 组 | Module / authority | 拥有的事实 |
|---|---|---|
| 方向 | Goal | Area、Goal、Focus 与注意力预算 |
| 方向 | Project | 持续工作线、业务状态、组件与项目上下文；成员 DTO 投影自 Authorization |
| 方向 | Project Adoption | 受控采纳 saga、阶段回执与最终 checkpoint |
| 方向 | Project Intent | 项目内部规范节点与有类型的边 |
| 工作 | Work | Project Task、生命周期、唯一依赖 DAG，以及 Task 执行租约、进展时间线、派发开关与 Agent 可达性 |
| 工作 | Desk | principal Desk 文件生命周期 |
| 协作 | Account | 账户、会话和 credential 生命周期 |
| 协作 | Authorization | Tenant、ResourceScope、Membership/Role、CapabilityAssignment 与 AccessDecision |
| 协作 | Team | Profile/Skill/Tool/Hand 投影与 DraftDecision |
| 协作 | Hands（`hands/adapters`） | Agent 种类的身份目录与各种类支持的接入、唤醒方式；不是业务模块，不保存运行状态 |
| 协作 | Audit | 不可变操作收据 |
| 协作 | Information | 外部信息事件、内部 Ingress/Outgress 阶段、InfoInteractionOfficer 判断与业务/送达引用 |
| 协作 | Message | 面向 principal 的持久收件事实、幂等投递、生命周期与 disposition；源事实只留 ref |
| 知识 | Memory | 项目/全局长期记忆与追加政策 |
| 知识 | Notebook | 外部 Notebook 的 metadata/search/read/capture 合同 |
| 运营 | Operations | 内部 Deployed Unit 投影与诊断读取 |
| 运营 | Resident | 常驻 Provider、连接，以及 Agent 上报的自动化定义与运行记录；只记录，不运行、不触发 |
| 知识 | Reconciliation | Agent 主动上传的来源绑定与跨来源覆盖 |
| 运营 | Distribution | release、launcher、artifact、bundle 与安装审计 |

Infrastructure capability 读取 `substrate/machines`，不复制运行时状态。OC 没有自己的日程功能；
Agent 的定时任务由 Agent 自己运行，OC 只经 Resident 记录它们。

Project 与物理目录之间的身份与观察边界见
[Project Workspace 生命周期](project-workspace-lifecycle.md)。

## 2. 模块内部形状

OC App 模块遵循 `api / application / domain / adapters`：API 是跨模块入口，Application 组织用例，
Domain 保存纯规则，Adapter 实现 outbound Port。顶层 `hands/` 只保留 Agent 种类目录（`hands/adapters`）
与远程访问辅助，不含业务状态。

## 3. 跨模块协作

组合根注入公开 API：Work 用 Project API 授权；Work 的租约用例经 `MessageSink` 发出派发与租约 Message，
并用 Agent 种类目录判断 Task 的 `execution.hand` 是否匹配。每条边都通过稳定 ref、CAS 与
idempotency key 协作，不共享 Repository 或复制对方状态机。

各 owner 的确定性 Reporter 通过 composition-bound `MessageSink` 向 Message 投递；
Message 不反向读 owner 私表，也不判断任意文本是否重要。跨进程只允许类型固定的 machine command，
Human HTTP 和 Runtime MCP 只暴露收件读取与 disposition，不暴露通用 publish。

## 4. Task、租约与 Agent 会话

Work Task 回答“业务工作处于什么状态”；Task 租约回答“哪个 Agent 正在做、做到哪里、人要它怎样”，
同样归 Work，见 [工作系统](work.md#领任务与租约)。Agent 自己的会话、终端与对话不进入 OC。
旧的 `task_session_binding`、`automation_attempt_binding` 等表仍留在库里，没有代码读写，见
[数据权威](../60-data/authorities.md)。

代码锚点：`oc_app/modules/work/application/service.py:1`、`oc_app/modules/work/application/leases.py:1`、
`hands/adapters/catalog.py:1`、`oc_app/bootstrap/services.py:1`。
