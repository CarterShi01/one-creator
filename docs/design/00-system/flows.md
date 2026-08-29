---
doc: design
title: "三条使用主线路与端到端业务流"
status: current
summary: "交互 Hand、Runner 自动执行和 Resident Hermes 三条使用主线路展示同一逻辑工作空间如何经不同生命周期被使用而不分叉。"
canon_ref: system
last_reconciled: "2026-08-29"
owns: [end-to-end-flows]
---

# 三条使用主线路与端到端业务流

术语索引：[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、[owner Module](../glossary.md#owner-module)、[Module API](../glossary.md#module-api)、[Application](../glossary.md#application)、[Adapter](../glossary.md#adapter)、[Host](../glossary.md#host)、[authority](../glossary.md#authority)、[Hand](../glossary.md#hand)、[Runner](../glossary.md#runner)。

本章用三条终态使用线路连接架构部件。术语见 [Capability](../glossary.md#capability)、
[principal](../glossary.md#principal)、[Hands Plane](../glossary.md#hands-plane)、
[Runtime Provider](../glossary.md#runtime-provider)、[projection](../glossary.md#projection)、
[WorkItem](../glossary.md#workitem) 和 [Work Unit](../glossary.md#work-unit)。

## 1. 交互式 Hand：人在任意机器上同步工作

1. 用户在受管机器上选择 Hermes、Claude Code 或 Codex；该 Agent 是本次交互的 Hand，不是业务
   authority。
2. Agent 对 Goal/Project/WorkItem/Memory/Team 的业务动作连接 OC App MCP，通过 Contexture 网关逐层发现；
   用户在 Cockpit Workbench 对 Session、terminal、chat、files 的操作则由浏览器直连 Omnigent。
3. Host 绑定 principal；Module 按 subject scope 授权，并从逻辑工作空间按需提供上下文。
4. Goal、Project、WorkItem、Memory 或 Workspace 的 owner Module 执行读写；Hand 只收到稳定 ref 和
   收据，不保留第二份业务真相。

代码链路：`oc_app/bootstrap/application.py:46` → `oc_app/capabilities/workitem/role.py:1` →
`oc_app/modules/workitem/api/facade.py:8` → `oc_app/modules/workitem/application/service.py:26`。

## 2. Runner 自动执行：机器消化任务

1. Runner 用 credential-bound 身份领取工作；linked Machine 的 Host/Harness/live capacity 来自 Omnigent
   Provider projection，旧 Activity heartbeat 只服务未纳管机器。
2. `claims` 原子领取可运行 Card，再读取由 OC App 编译的任务 context 和执行政策。
3. Omnigent lane 通过 OC Hands facade 以稳定 idempotency intent 创建 managed Session；Omnigent Host 建立
   workspace/sandbox 并驱动所选 Hermes、Claude Code 或 Codex Harness。Runner 是业务协调器。
4. 创建/interrupt/reconcile 经 OC App；之后的 snapshot、SSE、items 和 elicitation resolve 由 Runner 直连
   Omnigent。一个 Session 可以多次 HITL，每次都由 Prefect durable suspend/resume。
5. 成功调用 `complete`；需要人或外部条件时调用 `block`。所有业务写回都经过 Machine API 的幂等与授权门。
6. Prefect 保留 flow 状态，Kanboard 保留 Card 图，Omnigent 保留 Session 现场，WorkItem 保留业务改变 ledger；Runner 本地 runlog
   只是执行证据。

代码链路：`hands/runner/oc_runner/prefect_flow.py:1` → `hands/runner/oc_runner/oc_app_client.py:1` →
`oc_app/machine_api/runner.py:22` → `oc_app/modules/execution/application/service.py:18`。

## 3. Resident Hermes：持续响应而不成为第二控制面

Resident Hermes 有三种唤醒来源，但共享一个边界：

- **定时任务**：Hermes 原生 cron clock 触发。用户 schedule 由 OC Schedule 经内网 Provider API
  管理；核心机必须存在的系统任务由 `hermes/scheduling/system_jobs/jobs.json` 声明并在部署时 reconcile。
  两者都不让 cron body 解释 OC 业务事实。
- **外部交互**：飞书/IM/webhook 唤醒信息交互官；它负责甄别和回原线程，业务动作调用 OC App，
  出站平台工具走批准的 gateway。
- **手机 Cockpit**：Action Chat 经 Human HTTP 创建 AgentRun，由唯一 Resident Hermes 及时响应；
  它与 WebUI 共用 shell、文件、委派、cron 和 OC App 等完整工具面，业务写仍回到 owner Module。

Gateway 不再为 Cockpit 拆分独立 Agent/profile。Schedule 和 metadata API 可以是隔离的窄合同
sidecar；它们不产生新 Agent 身份或业务 authority。

代码链路：`cockpit/panel/src/agent-runs.ts:1` → `oc_app/http_api/agent_run.py:1` →
`oc_app/modules/agent_run/adapters/hermes_gateway.py:1`；Schedule 链路：
`oc_app/modules/schedule/adapters/hermes.py:1` → `hermes/api/schedule_client.py:1` →
`hermes/schedule_service.py:1`。

## 4. 三条线路共同形成业务与知识闭环

任何线路都可以提出目标、创建工作或提交材料。Goal、Project 和 WorkItem Application 校验归属、
可见性、revision 与状态转换；Workspace 建立 Work Unit，WorkPlan 在 Kanboard 建 Card 图。外部内容
先由 ContentIngress 提取和路由，再按用途进入 Memory、Notebook 或 Work Unit。工作后的学习材料通过
显式回流形成 Memory append、Notebook capture 或 Team draft，自动总结不能直接提升为 Team 声明。

代码链路：`oc_app/modules/content_ingress/application/service.py:1` →
`oc_app/modules/memory/application/service.py:1` → `oc_app/modules/notebook/application/service.py:9`；
Team 沉淀入口为 `oc_app/capabilities/commands/bodies/learn.md:1`，治理周报为
`oc_app/modules/team/adapters/learning_report.py:1`；系统不设第二套周期自动提炼入口。

## 5. 共通不变量

三条线路都满足：业务认证/授权发生在 OC Host 与 owner Module，Runtime ACL 发生在 Omnigent；跨模块引用
通过公开 API 校验；外部 authority 只经 Adapter/公开协议访问；响应、Snapshot、日志和生成物不成为第二份
业务事实。Resident Hermes 的常驻身份、cron、IM/webhook 和 Home 不因统一 Workbench 而迁移。
