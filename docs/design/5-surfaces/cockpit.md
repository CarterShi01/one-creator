---
doc: design
title: "触达面 — 人、交互式 Hand 与自动 Runner"
status: current
canon: surfaces
owns: [cockpit]
summary: "人经 Cockpit Panel 调显式 OC App HTTP，交互式 Hand 经 MCP 渐进披露，Runner 经专用机器协议；三面共享 Module API 与 authority，各自只持接收者投影。"
acceptance_questions:
  - "人、交互式 Agent 和 Runner 分别走哪条协议？"
  - "Cockpit Snapshot 在哪里组装，为什么不是第二份真相？"
  - "一个下游源失败时 Cockpit 怎样表达 unknown？"
  - "公网 Gateway 为什么只能转发？"
  - "三个触达面怎样共享业务规则而保持协议合同独立？"
last_reconciled: "2026-08-25"
---

# 触达面

术语：[Cockpit](../glossary.md#cockpit) · [Goal](../glossary.md#goal) ·
[Hand](../glossary.md#hand) · [Module](../glossary.md#module) ·
[Module API](../glossary.md#module-api) · [OC App MCP](../glossary.md#oc-app-mcp) ·
[Project](../glossary.md#project) · [Project Intent](../glossary.md#project-intent) ·
[Runner](../glossary.md#runner) · [Storage](../glossary.md#storage) · [Team](../glossary.md#team) ·
[Work Unit](../glossary.md#work-unit) · [WorkItem](../glossary.md#workitem) ·
[principal](../glossary.md#principal)

## 这一枝解决什么问题

人需要一眼能决策的摘要，交互式 Agent 需要按当前任务逐步展开能力，自动 Worker 需要严格、可重放的
机器合同。三个接收者共享事实和业务规则，但不能共享同一种展示与协议。

```text
Human browser ─► Cockpit Panel ─► OC App explicit HTTP ─┐
Interactive Hand ───────────────► OC App MCP            ├─► Module API
Runner node ────────────────────► OC App machine API    ┘
```

## Cockpit 是接收者投影

`cockpit/panel/src/snapshot/assemble.ts:74` 并行调用 `/v1/projects`、Goal、WorkItem、WorkPlan、Execution、
Team 等公开 HTTP query，在 Panel 内组装页面 Snapshot。Board 和 Team 的页面形状分别由
`snapshot/boards.ts` 与 `snapshot/team.ts` 投影；它们不访问 Repository，也不定义业务规则。

Snapshot 按 principal 分桶短时缓存（`cockpit/panel/src/server.ts:102`）。每个 source 带 ok/error 与
fetched_at；单个源失败只让该分区变成 unknown，其余分区继续返回。没有读到和权威确认空集合是两种
状态，UI 不用 `[]` 或 `0` 掩盖不可达。

Project 页面把概览、意图、记忆、工作项分开。索引/metadata 可以进入 Snapshot；Project Intent、Memory、
Notebook、Conversation 与 Work Unit 正文按需从专用 HTTP endpoint pull，避免每次刷新广播全文。

人的动作先在 Panel 做交互形状校验，再 POST 到 OC App 显式 route；最终授权、revision、状态机、审批、
幂等与事实写入仍由 owner Module 决定。Cockpit 自己只拥有 UI/session/cache 状态。

## 四个仓内部分

| 目录 | 责任 |
|---|---|
| `cockpit/contract/` | Panel/Web 共享的传输合同与生成合同 |
| `cockpit/panel/` | 私域人面服务、Snapshot 与 action adapter |
| `cockpit/web/` | 静态前端应用 |
| `cockpit/gateway/` | 公网/跨机纯转发入口 |

Gateway 只做准入、身份透传和隧道转发：不解析业务载荷、不做投影、不缓存正文、不持业务数据库。
这样公网机被攻陷时不会顺带得到一份长期私域副本。

交互式 Hand 见 [`hand-agent.md`](hand-agent.md) 与
[`progressive-disclosure.md`](progressive-disclosure.md)；自动执行见 [`runner.md`](runner.md)。

实现锚点：`cockpit/panel/src/snapshot/assemble.ts:74`、
`cockpit/panel/src/server.ts:102`、`cockpit/panel/src/tunnel.ts:28`、
`oc_app/http_api/routes.py:27`。
