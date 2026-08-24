---
doc: design
title: "系统导航 — OC App 的只读 Architecture/Infra 能力"
status: current
summary: "系统导航不再是 Distribution 安装的特殊命令；Hand 经同一个 OC App MCP 调用 Architecture、Infra、Project 与 Team 的只读能力。"
canon_ref: surfaces
last_reconciled: "2026-08-24"
---

# 系统导航

关于“系统里有什么、某能力在哪、改动会影响谁”的问题由 OC App 内部只读域回答，而不是由客户端
携带一份系统说明。`oc_app/domains/architecture/controllers/role.py` 提供 locate/map/impact，
`oc_app/domains/infra/controllers/role.py` 提供运行声明查询，
`oc_app/domains/team/ops.py` 与 `oc_app/domains/project/controllers/role.py` 提供身份和项目事实。

[Hand](../glossary.md#hand) 仍只连接 `${OC_APP_BASE_URL}/mcp`。自然语言入口由具体客户端负责，能力地址和授权由 OC App
决定；导航层不写业务数据，不生成第二份拓扑 registry，也不把内部端口泄露给客户端。
