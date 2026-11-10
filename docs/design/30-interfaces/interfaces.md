---
doc: design
title: "入站接口总览"
status: current
summary: "Runtime MCP、Architecture MCP、Human HTTP 与 Cockpit 分别服务 Agent、架构决策和人类界面；它们共享概念但不共享执行面。"
canon: interfaces
last_reconciled: "2026-11-10"
acceptance_questions:
  - "Runtime MCP 与 Architecture MCP 分别向谁披露什么？"
  - "Human HTTP 为什么使用显式路由而不暴露通用 Tool RPC？"
  - "Cockpit 业务页经哪条路径读写 OC App，浏览器能直连哪些服务？"
  - "Agent 怎样经 Runtime MCP 领取、汇报和提交 Task，人又经哪些接口查看和控制？"
  - "认证、渐进披露与最终资源授权分别在哪一层执行？"
---

# 入站接口总览

官网、官方 Console 与私有 Cockpit 的产品级视觉合同见
[ContextOctopus Visual System](contextoctopus-visual-system.md)。

术语索引：[Application](../glossary.md#application)、[Capability](../glossary.md#capability)、
[Contexture](../glossary.md#contexture)、[Hand](../glossary.md#hand)、
[Module API](../glossary.md#module-api)、[Role](../glossary.md#role)、
[principal](../glossary.md#principal)、[canon](../glossary.md#canon)。

| 接口 | 调用者 | 合同 | 边界 |
|---|---|---|---|
| Runtime MCP | 任意已授权外部 Agent | Contexture gateway tools、Prompts、Resources | 可按 principal 调用 Runtime Capability |
| Architecture MCP | 架构决策 Agent | discover/open + Brain prompt | 只披露、无 Binding、不可执行 |
| Human HTTP | 网页版（`oc_session` cookie）、客户端（设备 `app_session` 凭证） | 显式 `/v1/*` JSON routes，含 `/v1/me`、`/v1/auth/*`、`/v1/server-info` | 直接映射 Module API，不提供任意 Tool RPC；是唯一面向人的 API |
| Cockpit | 客户端与浏览器中的人 | 页面、闭集动作、Role 图谱 | 业务直接调用 `/v1`，页面组合在前端视图层 |

Runtime MCP 与 Human HTTP 共用 `ApplicationServices` 和 principal 语义。Message 更进一步共用同一
`MessageApplication` 及 canonical DTO，HTTP 和 MCP 只做协议翻译。Architecture MCP 使用另一套 Contexture
Application 和准入凭据，不接触 Runtime Index。

Agent 经 Runtime MCP 的 `work/claim` 领取 Task 并持租约执行，再通过 Work execution descriptor 选择的
ordinary/root Role 渐进读取 Task 专属上下文，并遵循其 Publication 合同；人经 `/v1/work/lease` 与
`/v1/work/dispatch` 查看和控制。合同见 [Task 领取与派发接口](task-automation-api.md)。

代码锚点：`oc_app/hosts/service/application.py:1`、`oc_app/http_api/routes.py:1`、
`oc_app/architecture/application.py:1`、`oc_app/http_api/session/application.py:1`、
`frontend/workspace/src/query/views/routes.ts:1`。
