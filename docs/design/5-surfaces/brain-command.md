---
doc: design
title: "系统导航 — OC App 的只读 Architecture/Infra 能力"
status: current
summary: "系统导航由 OC App 的 Architecture、Infra、Project 与 Team 只读能力提供；Hand 经同一个 MCP endpoint 按需查询。"
canon_ref: surfaces
last_reconciled: "2026-08-25"
---

# 系统导航

关于“系统里有什么、某能力在哪、改动会影响谁”的问题由 OC App 内部只读域回答，而不是由客户端
携带一份系统说明。`oc_app/capabilities/architecture/role.py:4` 提供 locate/map/impact，
`oc_app/capabilities/infra/role.py:1` 提供运行声明查询，
`oc_app/modules/team/api/facade.py:1` 与 `oc_app/modules/project/api/facade.py:1` 提供身份和项目事实。

[Hand](../glossary.md#hand) 仍只连接 `${OC_APP_BASE_URL}/mcp`。自然语言入口由具体客户端负责，能力地址和授权由 OC App
决定；导航层不写业务数据，不生成第二份拓扑 registry，也不把内部端口泄露给客户端。
