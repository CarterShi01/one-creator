---
doc: design
title: "渐进披露 — endpoint 常驻，能力按请求身份展开"
status: current
canon_ref: surfaces
summary: "客户端常驻的只有一个 OC App MCP endpoint；工具、资源、项目上下文和 Team 能力由 OC App 按当前 principal 与项目作用域即时披露。"
last_reconciled: "2026-08-24"
---

# 渐进披露

安装阶段不把全套能力正文复制进每只[Hand](../glossary.md#hand)。`distribution/render/renderer.py` 只登记 OC App endpoint
和很薄的 lifecycle hook；`.gen/oc-app-capability-manifest.v2.json` 用来验证这个 endpoint 的契约，
不是客户端本地的业务真相。

请求到达后，`oc_app/hosts/authentication.py` 把 bearer/session 映射成 [principal](../glossary.md#principal)，
`oc_app/platform/invocation/principal.py` 提取项目作用域，Contexture 再按 application tree 披露 Tool/Resource。
[Project](../glossary.md#project)、[Team](../glossary.md#team)、[WorkItem](../glossary.md#workitem)
context 都在这一刻从 owner domain 编译，避免客户端缓存长期漂移的副本。

给人的 [Cockpit](../glossary.md#cockpit) read model 走显式 REST；给 agent 的能力走 MCP。二者共享业务运行时，但各自只呈现
接收者需要的形状。
