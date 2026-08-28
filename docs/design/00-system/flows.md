---
doc: design
title: "三条使用主线路与端到端业务流"
status: current
summary: "交互 Hand、Runner 自动执行和 Resident Hermes 三条使用主线路展示同一逻辑工作空间如何经不同生命周期被使用而不分叉。"
canon_ref: system
last_reconciled: "2026-08-27"
owns: [end-to-end-flows]
---

# 三条使用主线路与端到端业务流

术语索引：[Contexture](../glossary.md#contexture)、[owner Module](../glossary.md#owner-module)、[Module API](../glossary.md#module-api)、[Application](../glossary.md#application)、[Adapter](../glossary.md#adapter)、[Host](../glossary.md#host)、[authority](../glossary.md#authority)、[Hand](../glossary.md#hand)、[Runner](../glossary.md#runner)。

本章用三条终态使用线路连接架构部件。术语见 [Capability](../glossary.md#capability)、
[principal](../glossary.md#principal)、[WorkItem](../glossary.md#workitem) 和
[Work Unit](../glossary.md#work-unit)。

## 1. 交互式 Hand：人在任意机器上同步工作

1. 用户在受管机器上选择 Hermes、Claude Code 或 Codex；该 Agent 是本次交互的 Hand，不是业务
   authority。
2. Hand 只连接一个 OC App MCP endpoint，通过 Contexture 四个网关工具逐层发现和调用 capability。
3. Host 绑定 principal；Module 按 subject scope 授权，并从逻辑工作空间按需提供上下文。
4. Goal、Project、WorkItem、Memory 或 Workspace 的 owner Module 执行读写；Hand 只收到稳定 ref 和
   收据，不保留第二份业务真相。

代码链路：`oc_app/bootstrap/application.py:46` → `oc_app/capabilities/workitem/role.py:1` →
`oc_app/modules/workitem/api/facade.py:8` → `oc_app/modules/workitem/application/service.py:26`。

## 2. Runner 自动执行：机器消化任务

1. Runner 用 credential-bound 身份发送 heartbeat，只有 fresh、healthy 且有容量的席位可被调度。
2. `claims` 原子领取可运行 Card，再读取由 OC App 编译的任务 context 和执行政策。
3. Runner 为本次执行建立隔离 workspace，通过配置选择 Hermes 或其他 Hand Driver；Runner 是监督器，
   被驱动 Hand 是执行者。
4. 成功调用 `complete`；需要人或外部条件时调用 `block`。所有写回都经过 Machine API 的幂等与授权门。
5. Prefect 保留 flow 状态，Kanboard 保留 Card 图，WorkItem 保留业务改变 ledger；Runner 本地 runlog
   只是执行证据。

代码链路：`runner/oc_runner/prefect_flow.py:1` → `runner/oc_runner/oc_app_client.py:1` →
`oc_app/machine_api/runner.py:22` → `oc_app/modules/execution/application/service.py:18`。

## 3. Resident Hermes：持续响应而不成为第二控制面

Resident Hermes 有三种唤醒来源，但共享一个边界：

- **定时任务**：Hermes 原生 cron clock 触发。用户 schedule 由 OC Schedule 经内网 Provider API
  管理；核心机必须存在的系统任务由 `ops/schedules/hermes/jobs.json` 声明并在部署时 reconcile。
  两者都不让 cron body 解释 OC 业务事实。
- **外部交互**：飞书/IM/webhook 唤醒信息交互官；它负责甄别和回原线程，业务动作调用 OC App，
  出站平台工具走批准的 gateway。
- **手机 Cockpit**：Action Chat 经 Human HTTP 创建 AgentRun，由唯一 Resident Hermes 及时响应；
  它与 WebUI 共用 shell、文件、委派、cron 和 OC App 等完整工具面，业务写仍回到 owner Module。

Gateway 不再为 Cockpit 拆分独立 Agent/profile。Schedule 和 metadata API 可以是隔离的窄合同
sidecar；它们不产生新 Agent 身份或业务 authority。

代码链路：`cockpit/panel/src/agent-runs.ts:1` → `oc_app/http_api/agent_run.py:1` →
`oc_app/modules/agent_run/adapters/hermes_gateway.py:1`；Schedule 链路：
`oc_app/modules/schedule/adapters/hermes.py:1` → `oc_app/platform/connectors/hermes_schedule.py:1` →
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

三条线路都满足：认证发生在 Host；授权发生在 owner Module；跨模块引用通过公开 API 校验；外部
authority 只经 Adapter 访问；响应、Snapshot、日志和生成物不成为第二份业务事实。
