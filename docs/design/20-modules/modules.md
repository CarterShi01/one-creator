---
doc: design
title: "Owner Module 地图"
status: current
summary: "Owner Module 按事实权威切分；Message 拥有 principal 收件事实，Task、Session 与自动化 Attempt 仍由各自 owner 承重。"
canon: modules
last_reconciled: "2026-10-15"
acceptance_questions:
  - "什么条件使一类能力值得成为独立 owner Module？"
  - "当前模块分别拥有哪些事实？"
  - "模块内部四层与跨模块依赖方向是什么？"
  - "Task、Session 与自动化 Attempt 为什么不能合并？"
  - "Task Context 归谁管理，又为什么不构成新的业务实体？"
---

# Owner Module 地图

术语索引：[Role](../glossary.md#role)、[Application](../glossary.md#application)、
[Domain](../glossary.md#domain)、[Adapter](../glossary.md#adapter)、[principal](../glossary.md#principal)、
[authority](../glossary.md#authority)、[Hand](../glossary.md#hand)、
[Host](../glossary.md#host)、[Object DB](../glossary.md#object-db)、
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
| 工作 | Work / Kanboard | Project Task、生命周期与唯一依赖 DAG |
| 工作 | Task Sessions / Omnigent | Task↔Session 引用；Session 实时状态归 Omnigent |
| 工作 | Automation / Prefect | Task revision↔Flow Run↔Session binding 引用；重试和暂停归 Prefect |
| 工作 | Desk | principal Desk 文件生命周期 |
| 协作 | Account | 账户、会话和 credential 生命周期 |
| 协作 | Authorization | Tenant、ResourceScope、Membership/Role、CapabilityAssignment 与 AccessDecision |
| 协作 | Team | Profile/Skill/Tool/Hand 投影与 DraftDecision |
| 协作 | Hands / Omnigent | Agent、Host、Harness、Session 的受限 facade；实时真相归 Omnigent |
| 协作 | Audit | 不可变操作收据 |
| 协作 | Information | 外部信息事件、内部 Ingress/Outgress 阶段、InfoInteractionOfficer 判断与业务/送达引用 |
| 协作 | Message | 面向 principal 的持久收件事实、幂等投递、生命周期与 disposition；源事实只留 ref |
| 知识 | Memory | 项目/全局长期记忆与追加政策 |
| 知识 | Notebook | 外部 Notebook 的 metadata/search/read/capture 合同 |
| 运营 | Operations | 内部 Deployed Unit 投影与诊断读取 |
| 运营 | Schedule | 定时计划、运行查询与 Provider 委托 |
| 运营 | Distribution | release、launcher、artifact、bundle 与安装审计 |

`oc_app/capabilities/hands` 与 Infrastructure capability 是稳定 facade。Hands 的 provider adapter 连接
Omnigent，Infrastructure 读取 `substrate/machines`；它们不复制 Provider 的实时状态。

Project 与物理目录之间的身份、观察和自动化选择边界见
[Project Workspace 生命周期](project-workspace-lifecycle.md)。

## 2. 模块内部形状

OC App 模块遵循 `api / application / domain / adapters`：API 是跨模块入口，Application 组织用例，
Domain 保存纯规则，Adapter 实现 outbound Port。顶层 `hands/` 与 `automation/` 采用相同边界，但独立于
OC App 业务模块目录，以体现运行资源与自动化 provider 的垂直责任。

## 3. 跨模块协作

组合根注入公开 API：Work 用 Project API 授权；Task Sessions 用 Work API 校验 Task 后调用 Omnigent；
Automation 用 Work 与 Task Sessions API 关联一个 Prefect Flow Run。每条边都通过稳定 ref、CAS 与
idempotency key 协作，不共享 Repository 或复制对方状态机。

各 owner 的确定性 Reporter 通过 composition-bound `MessageSink` 向 Message 投递；
Message 不反向读 owner 私表，也不判断任意文本是否重要。跨进程只允许类型固定的 machine command，
Human HTTP 和 Runtime MCP 只暴露收件读取与 disposition，不暴露通用 publish。

## 4. 三个权威不可合并

Kanboard Task 回答“业务工作处于什么状态”；Omnigent Session 回答“哪只 Hand 正在怎样工作”；Prefect
Flow Run 回答“一次自动尝试如何调度、重试或暂停”。OC Object DB 只保存
`task_session_binding` 与 `automation_attempt_binding`，不再保存第四套工作生命周期。

代码锚点：`oc_app/modules/work/application/service.py:1`、`hands/task_sessions/application.py:1`、
`automation/application.py:1`、`oc_app/bootstrap/services.py:1`。
