---
doc: design
title: "Owner Module 地图"
status: current
summary: "Owner Module 组成按事实权威切分的模块化单体；每类事实只有一个解释者，跨模块协作只经过公开 Module API。"
canon: modules
last_reconciled: "2026-08-29"
acceptance_questions:
  - "什么条件使一类能力值得成为独立 owner Module？"
  - "模块分别拥有哪类事实，可按哪几组理解？"
  - "模块内部四层各自负责什么，依赖应该朝哪个方向？"
  - "跨模块用例怎样协作而不共享 Repository 或 Domain 对象？"
  - "WorkItem、Card、Run、Work Unit 四种工作对象为什么不能合并？"
---

# Owner Module 地图

术语索引：[Role](../glossary.md#role)、[Deployed Unit](../glossary.md#deployed-unit)、[Runtime Provider](../glossary.md#runtime-provider)、[Application](../glossary.md#application)、[Domain](../glossary.md#domain)、[Adapter](../glossary.md#adapter)、[Host](../glossary.md#host)、[principal](../glossary.md#principal)、[authority](../glossary.md#authority)、[Hand](../glossary.md#hand)、[WorkItem](../glossary.md#workitem)、[Work Unit](../glossary.md#work-unit)。

一个 [owner Module](../glossary.md#owner-module) 对一类业务事实拥有命名、状态机、不变量、授权与
持久化端口。它以 [Module API](../glossary.md#module-api) 向应用其他部分公开 Command、Query、DTO
和错误。模块不是按表、页面或团队组织切分，也不会因为多一种入站协议就复制一份。

## 1. 模块地图

| 组 | Module | 拥有的事实 |
|---|---|---|
| 方向 | Goal | Area、Goal、Focus 与注意力预算 |
| 方向 | Project | 持续工作线、成员、可见性、组件、上下文配置 |
| 方向 | Project Adoption | 项目采纳 run、候选游标、分阶段变更计划与绑定收据 |
| 方向 | Project Intent | 项目内部规范节点与有类型的边 |
| 工作 | WorkItem | 一次改变的目标、验收、ledger、runtime binding |
| 工作 | WorkPlan | Kanboard Card 图、依赖与规划批注的业务适配 |
| 工作 | Execution | claim/lease、Card 执行状态、HITL 与完成写回 |
| 工作 | Workspace | principal Desk 和 Work Unit 文件生命周期 |
| 协作 | Account | 账户、会话和 credential 生命周期 |
| 协作 | Team | Profile/Skill/Tool/Hand 投影、Squad、Placement、DraftDecision |
| 协作 | Conversation | 会话与 turn |
| 协作 | Agent Run | 交互 Agent run、消息、批准、澄清、取消 |
| 协作 | Audit | 不可变操作收据 |
| 知识 | Memory | 项目/全局长期记忆与追加政策 |
| 知识 | Notebook | 外部 Notebook 的 metadata/search/read/capture 合同 |
| 知识 | Content Ingress | 输入材料分类、提取与目的地建议 |
| 运营 | Activity | AgentNode presence、scan、dismiss 与可调度投影 |
| 运营 | Operations | 内部 Deployed Unit 投影与诊断读取；不暴露同名 Role |
| 运营 | Schedule | 定时计划、运行查询与 Provider 委托 |
| 运营 | Distribution | release、launcher、artifact、bundle 与安装审计 |

`oc_app/capabilities/hands` 与 Infrastructure capability 是 OC App 面向人和 Agent 的稳定 facade，不是
OC App 内部 owner Module。前者把业务授权和引用翻译给 `hands/control`，由 Hands 拥有 Host、Harness、
Session、placement、binding 与 live control；后者读取 `substrate/machines` 的 Machine authority。

## 2. 模块内部形状

每个目标目录遵循 `api / application / domain / adapters`。API 是跨模块唯一允许依赖的业务入口；
Application 组织用例；Domain 保持无框架、无 I/O；Adapter 实现 outbound Port。并非每个模块都需要
同样数量的实体或 Repository，但依赖方向保持一致。

## 3. 跨模块协作

组合根把目标 API 注入发起方 Application。例如 Project 用 Goal API 校验引用，WorkPlan 用 WorkItem
API 校验工作归属，Execution 同时协调 WorkPlan 与 Activity 事实。跨模块事务采用明确的定序、CAS、
补偿或 ledger，而不是共享数据库 transaction 隐藏耦合。

## 4. 工作对象不可混合

WorkItem 回答“业务改变是否完成”；Card 回答“执行步骤和依赖处于什么状态”；Run 回答“一次执行尝试
发生了什么”；Work Unit 回答“这一期的文件、上下文和证据在哪里”。它们生命周期和 authority 不同，
只能用稳定 ref 关联。

代码锚点：`oc_app/modules/workitem/api/facade.py:8`、
`oc_app/modules/project/application/service.py:22`、`oc_app/modules/execution/application/service.py:18`、
`oc_app/bootstrap/services.py:55`。
