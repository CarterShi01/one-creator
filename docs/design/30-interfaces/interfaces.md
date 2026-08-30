---
doc: design
title: "入站接口总览"
status: current
summary: "Runtime MCP、Architecture MCP、Human HTTP 与 Cockpit 分别服务 Agent、架构决策和人类界面；它们共享概念但不共享执行面。"
canon: interfaces
last_reconciled: "2026-08-30"
---

# 入站接口总览

| 接口 | 调用者 | 合同 | 边界 |
|---|---|---|---|
| Runtime MCP | Claude Code、Codex、Hermes 等 Hand | Contexture gateway tools、Prompts、Resources | 可按 principal 调用 Runtime Capability |
| Architecture MCP | 架构决策 Agent | discover/open + Brain prompt | 只披露、无 Binding、不可执行 |
| Human HTTP | Cockpit Panel、受控人工客户端 | 显式 `/v1/*` JSON routes | 直接映射 Module API，不提供任意 Tool RPC |
| Cockpit | 浏览器中的人 | 页面、闭集动作、Workbench 入口、Role 图谱 | 业务经 Panel；Workbench 直连 Omnigent origin |

Runtime MCP 与 Human HTTP 共用 `ApplicationServices` 和 principal 语义，但 wire DTO、错误、幂等和路由
分别演进。Architecture MCP 使用另一套 Contexture Application 和准入凭据，不接触 Runtime Index。

自动化不再拥有 OC Runner 入站协议：Prefect worker 调用 Kanboard、Omnigent 和 OC 的稳定应用合同。

代码锚点：`oc_app/hosts/service/application.py:1`、`oc_app/http_api/routes.py:1`、
`oc_app/architecture/application.py:1`、`cockpit/panel/src/server.ts:1`。
