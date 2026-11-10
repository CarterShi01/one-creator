---
doc: design
title: "运行时架构"
status: current
summary: "OC App 拥有 Task、租约与业务事实；外部 Agent 拥有自己的模型、会话与自动化，经 MCP 领取 Task 并持租约执行。"
canon: runtime
last_reconciled: "2026-11-10"
owns: [runtime]
acceptance_questions:
  - "OC App 与外部 Agent 分别拥有哪些运行事实？"
  - "automatic Task 从 Ready 到 Done 经过哪些调用？"
  - "Task Context 为什么不进入租约记录？"
  - "Agent 需要人决定时，Task 与租约怎样等待和恢复？"
  - "OC Agent State 与外部 Agent 的执行内环如何分开？"
---

# 运行时架构

术语索引：[Hand](../glossary.md#hand)、[authority](../glossary.md#authority)、
[Module API](../glossary.md#module-api)、[Object DB](../glossary.md#object-db)、
[Role](../glossary.md#role)、[Task Context](../glossary.md#task-context)、
[principal](../glossary.md#principal)、[Application](../glossary.md#application)、
[Capability](../glossary.md#capability)、[Contexture](../glossary.md#contexture)、
[Domain](../glossary.md#domain)、[Adapter](../glossary.md#adapter)、[canon](../glossary.md#canon)、[Host](../glossary.md#host)。

## 1. 进程与 authority

| 组件 | 拥有 |
|---|---|
| OC App Service Host | Runtime MCP、Human HTTP、认证入口与 Module API 对象图；进程内的派发清扫线程 |
| Architecture Host | 独立只披露 Role 模型与 Brain prompt |
| Work（Object DB） | Project Task、生命周期、依赖 DAG、执行租约与进展时间线 |
| External Agent | 自身模型、Home、记忆、会话、定时任务、MCP、连接与执行内环 |
| OC Resident Domain | Agent 上报的 Provider、Automation Definition/Run、Connection 记录与新鲜度 |
| Cockpit | 人类业务页面、派发总览、Task 进展与问答、Agent 卡片 |

原生运行时只运行 `oc-app` 一个进程；私有云放置再加 HTTPS `edge`。见
[实例部署](../50-delivery/instance-deployment.md)。

## 2. 自动执行链路

依赖已满足、执行材料已提交的 automatic Task 进入可领队列，OC 发出 `work.dispatch.available` Message。
Agent 经 MCP Role `work/claim` 调用 `next-task` 领取，得到一次性租约令牌和执行描述；领取后 Work 重算
`inherited.md`。Agent 按执行描述里的 execution ref 进入执行 Role，按需 list/read 文档，结果经该 Role 的
Publication 写回同一 Task Context。之后 `report-progress` 续租并取回人的指令，`submit-task` 通过证据判定后完成 Task。

租约记录只保存执行描述快照、持有者、状态、指令与时间线，不保存 Task Context 正文；正文始终由 Agent 按需读取。
该链路只有一张业务 DAG，不增加平行生命周期或执行工作区实体。细节见
[自动 Task 的领取、租约与唤醒](task-automation-runtime.md)。

所有租约操作在读写前检查 Project 权限；调用者必须是租约所属用户。Agent 服务哪些 Project 由
`register-agent` 声明，且只在调用者可写的 Project 中生效；空的 Project 集合不会退化为全量。

## 3. 等待人与人工干预

Agent 用 `ask-human` 提问后，租约进入 `waiting_human`，OC 发出 `work.lease.waiting` Message；
人经 `answer-task-question` 回答后租约回到 `active`，答案在 Agent 下一次汇报时返回。
人用 `control-task` 停止、暂停、恢复或改方向；停止立即关闭租约并阻塞 Task，其余指令在持有者下一次调用 OC 时送达。
OC 不保存 Agent 的对话或终端，也无法中途打断 Agent；执行现场由 Agent 自己的界面提供。

## 4. Agent State 与外部执行内环

OC App 的 `resident` Domain 只拥有跨 Provider 的稳定记录合同与 Agent 上报证据账，不拥有任何宿主的
主聊天、云电脑、调度时钟或事件循环。绑定的 principal 经 OC MCP 上报 Provider、Automation Definition、
Automation Run 与 Connection 的有界事实，并以 TTL 显示 fresh/stale。OC 只记录这些自动化，不运行、不触发、不重试。
Project、Task、Document 和 Information Event 等业务结果继续写入各自 owner。

外部 Agent 的会话、定时任务与事件循环归其自身软件包。OC 不提供 Assistant relay，不创建或继续供应商会话，
不扫描 Provider Home，也不启动 Agent。Agent 使用普通 principal 主动调用 OC MCP/HTTP；Cockpit 只展示 OC
拥有的业务事实和带新鲜度的上报记录。

OC 进程内的后台工作只有两件：回收到期租约，以及为待领 Task 发「有任务可领」或「待领过久」的 Message。
它们是 Work 与 Message 的数据维护，不启动任何 Agent。

## 5. 证据纪律

Task 状态、租约状态、Message 与 Audit receipt 分别回答不同问题，不能互相推导：Message 送达不等于完成，
租约到期不等于失败。Agent 上报的状态是带新鲜度的追加证据，不是 live state 镜像，也不能用 stale 或缺失推导对象不存在。

代码锚点：`oc_app/modules/work/application/leases.py:1`、`oc_app/modules/work/application/service.py:1`、
`oc_app/hosts/service/dispatch_sweeper.py:1`、`oc_app/modules/resident/application/service.py:1`、
`oc_app/modules/resident/adapters/reported.py:1`。
