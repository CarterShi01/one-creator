---
doc: design
title: "入站接口总览"
status: current
summary: "MCP、人面 HTTP、Runner Machine API 与 Cockpit 是同一 OC App 的四种接收者接口；它们共享 Module API 和 principal，不共享协议合同。"
canon: interfaces
last_reconciled: "2026-08-29"
acceptance_questions:
  - "四种入站接口分别服务谁，暴露什么形状？"
  - "为什么 MCP、Human HTTP 与 Runner API 不是互相包装的协议？"
  - "四个 Contexture MCP 网关工具怎样实现渐进披露？"
  - "Human HTTP 和 Runner API 的路由闭集在哪里声明？"
  - "Cockpit 怎样组装视图而不成为业务后端或权限边界？"
---

# 入站接口总览

术语索引：[owner Module](../glossary.md#owner-module)、[Application](../glossary.md#application)、[Hand](../glossary.md#hand)、[Runner](../glossary.md#runner)。

OC App 面向三类直接调用者和一个人类产品界面。术语见 [Contexture](../glossary.md#contexture)、
[Module API](../glossary.md#module-api)、[principal](../glossary.md#principal) 与
[projection](../glossary.md#projection)。

| 接口 | 直接调用者 | 合同形状 | 入口 |
|---|---|---|---|
| MCP | Claude Code、Codex、Hermes 等 Hand | Contexture 四个网关工具、Prompt、Resource | `/mcp` |
| Human HTTP | Cockpit Panel 和受控人工客户端 | 显式 `/v1/*` route + JSON DTO | `HttpApiApplication` |
| Runner Machine API | outbound-only Runner | Card 五路由 + managed Runtime 四路由的闭集 | `/v1/runner/*` |
| Cockpit | 浏览器中的人 | 业务页面/action；嵌入 Runtime Workbench | Panel → Human HTTP；Browser → Omnigent |

## 1. 共享什么

三种 OC App 入站 adapter 使用同一个已编译 Contexture application、同一个 `ApplicationServices` 对象
图和同一 principal 语义。最终业务授权、状态转换和持久化均由目标 owner Module 执行。因此相同动作
从 MCP 或 HTTP 进入，业务结果一致。

## 2. 不共享什么

它们不共享路由名、wire DTO、错误码、流式协议和幂等要求。Human HTTP 不提供“任意调用一个 Tool”
的 RPC；Runner 不使用 MCP discover；MCP 不把 HTTP route 列表伪装成工具。协议只针对接收者需要的
稳定合同演进。

## 3. 选择规则

- Agent 需要导航、程序和按需能力时用 MCP；
- 人类产品需要可缓存查询与明确动作时用 Human HTTP；
- 自动执行节点需要最小、强约束的领取/写回协议时用 Runner API；
- 浏览器业务页面只连 Cockpit Gateway/Panel，不直接持 OC App credential；Workbench iframe/独立页用
  Omnigent 自己的 HttpOnly session 直连 Runtime origin，不把 bearer 注入构建、URL 或 localStorage。

代码锚点：`oc_app/hosts/service/application.py:37`、`oc_app/http_api/routes.py:25`、
`oc_app/machine_api/runner.py:22`、`cockpit/gateway/src/server.ts:1`、
`cockpit/panel/src/server.ts:1`。
