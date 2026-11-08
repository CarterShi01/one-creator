---
doc: design
title: "OC 系统总览"
status: current
summary: "OC 用 Contexture 暴露业务能力，以 Kanboard、Omnigent、Prefect 分别承载 Task、Session 与自动尝试，并通过独立 Architecture MCP 披露全局结构。"
canon: system
last_reconciled: "2026-11-06"
owns: [system-overview]
acceptance_questions:
  - "OC App 与 Contexture 分别负责什么？"
  - "人、交互式 Agent 与自动化怎样访问同一组业务事实？"
  - "Kanboard、Omnigent、Prefect、OC Agent State 与外部 Agent 分别拥有什么？"
  - "Runtime MCP 与 Architecture MCP 为什么独立？"
  - "Task Context 怎样在不复制 Task 或 Session 状态的前提下跨会话提供材料？"
---

# OC 系统总览

术语索引：[Contexture](../glossary.md#contexture)、[Capability](../glossary.md#capability)、
[Role](../glossary.md#role)、[Module API](../glossary.md#module-api)、[Hand](../glossary.md#hand)、
[authority](../glossary.md#authority)、[Application](../glossary.md#application)、
[owner Module](../glossary.md#owner-module)。

OC 把目标、项目、工作、知识和执行现场编译成当前接收者能使用的有限上下文。`oc_app` 是能力型
模块化单体：Contexture 负责 Role/Skill/Tool/Resource 的声明、渐进披露与调用；owner Module 负责授权、
业务规则和持久化端口。

## 1. 四条使用线

| 使用线 | 入口 | 权威边界 |
|---|---|---|
| 交互式 Hand | Runtime MCP `/mcp` | OC Module API 裁决业务；Hand 只调用能力 |
| 人类 Cockpit | 客户端/网页版 → Human HTTP `/v1/*` | 前端视图层组合页面，不复制业务真相；授权只在 OC App |
| Task 自动化 | Prefect worker → Work / Task Sessions | Kanboard=Task/DAG，Omnigent=Session，Prefect=Flow Run |
| 外部 Agent | Agent 发起的 OC MCP/HTTP/stream | Agent 持模型/Session/MCP；OC 持业务授权、状态与稳定 ref |

Architecture MCP 是第五个、只读且独立的结构入口：它有 `one-creator-system` 与
`one-creator-business` 两个根 Role，没有 Runtime Binding，也不提供实时健康或业务对象正文。

## 2. 结构地图

```text
Hands ── Runtime MCP ────────────────┐
Browser ── Cockpit ── Human HTTP ───┼─► OC App Module APIs
Prefect automation ── Module API ───┘          │
                                               ├─► Kanboard Task/DAG
                                               ├─► Omnigent Session
                                               ├─► Prefect Flow Run
                                               └─► Storage / Notebook / Agent State

Architecture client ── Architecture MCP ──► unbound sourced Role model
```

## 3. 规则

1. 每类事实只有一个 authority；OC 只在必要处保存 opaque ref join。
2. Capability 只翻译到同名 Module API，不持有业务状态机。
3. MCP 与 Human HTTP 是并列入站协议；Provider API 留在 outbound adapter。
4. Runtime 与 Architecture 使用独立 Application、Index、进程、凭据和 MCP session。
5. 生成的能力清单与双 MCP Role 图谱必须通过漂移检查。

代码锚点：`oc_app/bootstrap/application.py:1`、`oc_app/bootstrap/services.py:1`、
`oc_app/architecture/application.py:1`、`oc_app/modules/work/application/service.py:1`、
`automation/application.py:1`、`hands/task_sessions/application.py:1`。
