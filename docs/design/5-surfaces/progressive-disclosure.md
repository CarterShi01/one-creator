---
doc: design
title: "渐进披露 — endpoint 常驻，能力与正文按需展开"
status: current
canon_ref: surfaces
summary: "客户端常驻一个经 Account 鉴权的 OC App MCP endpoint；Contexture 按 Role/Tool/Resource 导航逐层披露，owner Module 再按 principal 与 project scope 编译上下文和读取正文。"
last_reconciled: "2026-08-25"
---

# 渐进披露

术语：[Application](../glossary.md#application) · [Cockpit](../glossary.md#cockpit) ·
[Distribution](../glossary.md#distribution) · [Goal](../glossary.md#goal) ·
[Hand](../glossary.md#hand) · [Module](../glossary.md#module) ·
[OC App MCP](../glossary.md#oc-app-mcp) · [Project](../glossary.md#project) ·
[Team](../glossary.md#team) · [WorkItem](../glossary.md#workitem) ·
[principal](../glossary.md#principal) · [Module API](../glossary.md#module-api)

安装阶段只登记 `${OC_APP_BASE_URL}/mcp` 和很薄的 lifecycle/project-anchor adapter，不把全套 Profile、
Skill 正文、工具 schema、项目现场或内部拓扑复制进每只 Hand。

请求进入后，`oc_app/bootstrap/authentication.py:48` 验证 bearer/session/credential，
`oc_app/platform/invocation/principal.py:41` 形成 request-scoped Caller。Contexture 从
`oc_app/bootstrap/application.py:56` 的 Role tree 披露可发现能力；真正读取 Project、Goal、WorkItem、
Team、Memory 或 Notebook 时，对应 Module Application 再执行 scope 规则。

披露分三层：

1. endpoint 常驻；
2. Role/Tool/Resource 的导航与 schema 按需要打开；
3. ContextPack 只 push 有界 inventory，正文按稳定 URI pull。

`.gen/oc-app-capability-manifest.v2.json` 是编译合同与 Distribution 输入，不是客户端业务真相。
给人的 Cockpit 走显式 HTTP 页面投影；给 Agent 的能力走 MCP。两面共享 Module API 和 principal，
不共享协议 DTO 或本地缓存。

实现锚点：`distribution/render/renderer.py:1`、
`oc_app/bootstrap/application.py:56`、`oc_app/platform/invocation/principal.py:41`、
`oc_app/platform/invocation/context_pack.py:1`。
