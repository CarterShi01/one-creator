---
doc: design
title: "端到端业务流"
status: current
summary: "创建、交互执行、自动执行和知识回流四条主链路展示同一业务事实如何经过不同接口而不分叉。"
canon_ref: system
last_reconciled: "2026-08-26"
owns: [end-to-end-flows]
---

# 端到端业务流

术语索引：[Contexture](../glossary.md#contexture)、[owner Module](../glossary.md#owner-module)、[Module API](../glossary.md#module-api)、[Application](../glossary.md#application)、[Adapter](../glossary.md#adapter)、[Host](../glossary.md#host)、[authority](../glossary.md#authority)、[Hand](../glossary.md#hand)、[Runner](../glossary.md#runner)。

本章用四条旅程连接架构部件。术语见 [Capability](../glossary.md#capability)、
[principal](../glossary.md#principal)、[WorkItem](../glossary.md#workitem) 和
[Work Unit](../glossary.md#work-unit)。

## 1. 从意图到可执行工作

1. 人通过 Cockpit 或 Agent 提交目标、项目或工作请求。
2. 入站适配器验证协议并把已认证 principal 绑定到当前调用。
3. Goal、Project 和 WorkItem Application 校验归属、可见性、revision 与状态转换。
4. Workspace 为 WorkItem 建立 Work Unit；WorkPlan 在 Kanboard 建根 Card 与依赖图。
5. 返回稳定 ref 和当前状态，UI 或 Agent 只保留投影。

代码链路：`cockpit/panel/src/project-create.ts:1` → `oc_app/http_api/workitem.py:1` →
`oc_app/modules/workitem/application/service.py:26` → `oc_app/modules/work_plan/application/service.py:22`。

## 2. 交互式 Agent 执行

1. Hand 只有一个 OC App MCP endpoint。
2. Contexture 的四个网关工具先发现 Role，再打开 Skill/Tool/Resource，最后调用具体 Capability。
3. Capability 把 schema 参数翻译成同名 Module API 调用。
4. Module 根据 principal 与 subject scope 授权；需要长程材料时进入 Context child Role，先列目录再按需读写 Storage 正文。
5. 写结果进入 owner Module 的 authority；MCP 响应只是收据。

代码链路：`oc_app/bootstrap/application.py:46` → `oc_app/capabilities/workitem/role.py:1` →
`oc_app/modules/workitem/api/facade.py:8` → `oc_app/modules/workitem/application/service.py:26`。

## 3. Runner 自动执行

1. Runner 用 credential-bound 身份发送 heartbeat，只有 fresh、healthy 且有容量的席位可被调度。
2. `claims` 原子领取可运行 Card；变更请求使用幂等键。
3. Runner 读取 card context，在隔离 workspace 中通过选定 Driver 驱动 Hand。
4. 成功调用 `complete`；需要人或外部条件时调用 `block`。
5. Prefect 保留 flow 状态，Kanboard 保留 Card 状态，WorkItem 保留业务 ledger；三者不可互相替代。

代码链路：`runner/oc_runner/prefect_flow.py:1` → `runner/oc_runner/oc_app_client.py:1` →
`oc_app/machine_api/runner.py:22` → `oc_app/modules/execution/application/service.py:18`。

## 4. 知识进入与回流

外部内容先由 ContentIngress 做材料提取和路由，不直接写任意目标；Memory、Notebook 或 Work Unit
各自按用途接收。工作结束后的学习材料通过显式回流程序形成 Memory append、Notebook capture 或
Team draft，任何自动总结都不能直接提升为 Team 能力声明。

代码链路：`oc_app/modules/content_ingress/application/service.py:1` →
`oc_app/modules/memory/application/service.py:1` → `oc_app/modules/notebook/application/service.py:9` →
`oc_app/hosts/workers/reflux_reflect.py:1`。

## 5. 共通不变量

四条链路都满足：认证发生在 Host；授权发生在 owner Module；跨模块引用通过公开 API 校验；外部
authority 只经 Adapter 访问；响应、Snapshot、日志和生成物不成为第二份业务事实。
