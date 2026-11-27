---
doc: design
title: "当前系统结构与责任"
status: current
summary: "OC 是共享上下文空间的 Contexture 模块化应用：Project 管主题材料，Team 管职责方法，Work 管稳定事项与租约，访问面共用 owner API。"
canon: system
last_reconciled: "2026-11-27"
owns: [system-overview]
acceptance_questions:
  - "OC 与外部 Agent 的状态和执行责任怎样划分？"
  - "人的页面与 Agent MCP 怎样到达同一业务 owner？"
  - "Project、Task DAG、Task Context 和执行租约是什么关系？"
  - "Runtime MCP 与 Architecture MCP 的数据和执行面怎样隔离？"
  - "源码实现、打包和用户可用性为什么必须分别判断？"
---

# 当前系统结构与责任

术语索引：[Project](../glossary.md#project)、[Team](../glossary.md#team)。

术语索引：[Contexture](../glossary.md#contexture)、[Capability](../glossary.md#capability)、
[Role](../glossary.md#role)、[owner Module](../glossary.md#owner-module)、
[Module API](../glossary.md#module-api)、[Hand](../glossary.md#hand)、
[Task DAG](../glossary.md#task-dag)、[Task Context](../glossary.md#task-context)、
[Task Lease](../glossary.md#task-lease)、[authority](../glossary.md#authority)、
[Application](../glossary.md#application)、[Host](../glossary.md#host)、
[Skill](../glossary.md#skill)。

本章解释 [Product 当前能力](../../product/P-0001-current-system.md) 在系统内部的共同结构。
OC 面向超级个体管理跨人、Agent 与机器的上下文和业务事实；OC App 是控制与协作边界，不是另一个 Agent
执行环境。人看可决策的投影，Agent 按授权逐步取得当前工作需要的材料。

## 1. 三种访问面，一个业务裁决处

| 入口 | 目的 | 执行责任 |
|---|---|---|
| Human HTTP `/v1` | 浏览器与桌面客户端读取、操作用户资源 | Host 认证；对应 owner Module 授权并执行 |
| Runtime MCP `/mcp` | Agent 发现业务能力、领取工作并提交结果 | Contexture 披露与翻译；对应 owner Module 裁决 |
| Architecture MCP `/architecture/mcp` | 开发者或 Agent 阅读系统结构 | 独立只读结构索引，不绑定业务执行 |

前端、HTTP handler 和 Capability 都不是第二套业务实现。动作在拥有资源的模块里解释；跨模块协作经过
公开 API，不通过一个全局命令层重新拥有 Project、Work 或 Agent 的状态。

## 2. 业务事实与执行现场

```text
人 ── Web / 桌面共享界面 ── /v1 ─────┐
                                     ├─ OC App ─ owner Module APIs ─ OC 数据 / 授权外部源
外部 Agent ── Runtime MCP /mcp ──────┘
     │
     └─ 自己的模型、会话、Workspace、MCP、Connector、工具凭据与实际执行

结构阅读者 ── 独立 Architecture MCP ── 有源码依据、无业务执行绑定的结构模型
```

Project 拥有主题目录、通用材料、分类来源与认可；Team 拥有职责、Role/Skill 方法和执行 Profile 子集；
Work 拥有稳定事项、Task 成员归属、前置、所选依据、Task Context 和租约。
一个事项的 Root 身份不因拆分或新增依赖改变，共享前置不改变归属；完成与最终集成由 Work 裁决，不由页面或 Agent
自己声称。三者可以单用，组合时按授权、版本与预算精选，不建立另一个万能 Context 权威。
材料及知识的细分责任见[模块总述](../20-modules/modules.md)与[数据权威](../60-data/authorities.md)。

Agent 的注册、观测和回执供 OC 协作判断，但不把供应商运行现场变成 OC 私有状态。Task Context 是工作证据，
不等于 Agent transcript，也不自动变成可信的长期 Project 知识。

## 3. 外环不是托管执行

Agent 主动连接 OC、领取 Task、持租约汇报、向人提问并带证据提交。OC App 回收过期租约，保存人的控制意图和
Message 投递意图；不能因为保存 stop 就宣称外部进程已被强杀。Agent 自己的 cron、触发器与自动化可被上报，
不由 OC App 运行。独立可选 Autopilot 可以在 Agent 所在机器驱动会话与 schedules，不是服务端或默认安装
附送的 Agent Runtime，详见[运行时合同](../40-runtime/runtime.md)。

这条执行链见[端到端流程](flows.md)与[Work 合同](../20-modules/work.md)。运输通道、外部 Agent 是否在线、
资格与授权都是可用性前提，不是“有 API 就自动可用”。

## 4. 当前状态的约束

- 每类事实只有一个 owner；数据库共享、页面组合和观测缓存不改变 authority。
- Runtime MCP 与 Architecture MCP 的 Application、索引、会话和执行面独立。
- 安装物是否包含代码、发行通道是否开放、用户现场是否满足条件分别由
  [交付合同](../50-delivery/delivery.md)说明。
- [Handbook](../../handbook/README.md)只描述当前可操作旅程；测试清单不能冒充已完成用户验收。
- 跨层同步规则与事实证据等级见[文档维护合同](../80-verification/documentation.md)。

代码锚点：`oc_app/bootstrap/application.py:1`、`oc_app/bootstrap/services.py:1`、
`oc_app/architecture/application.py:1`、`oc_app/modules/work/application/service.py:1`、
`oc_app/modules/work/application/leases.py:1`。
