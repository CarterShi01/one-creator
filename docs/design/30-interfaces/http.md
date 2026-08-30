---
doc: design
title: "Human HTTP 合同"
status: current
summary: "Human HTTP 用显式路由把 Cockpit 查询和动作映射到 Module API；没有通用 Tool RPC。"
canon_ref: interfaces
last_reconciled: "2026-08-30"
owns: [human-http]
---

# Human HTTP 合同

术语索引：[Application](../glossary.md#application)、[Hand](../glossary.md#hand)。

`HUMAN_ROUTES` 为每个 route 声明 method、path、目标 channel、operation、成功状态和参数 adapter。

| 组 | 主要能力 |
|---|---|
| Work | Project Task create/update/move/archive/comment、dependency、attempt query |
| Hands | Task Session list/get/start/attach/release |
| Goal / Project / Intent | 方向、项目、绑定与规范图 |
| Memory / Notebook / Desk | 按 owner scope 的知识和文件操作 |
| Team / Schedule | 人类治理与计划任务；Omnigent Session 不经过该 HTTP 面 |
| Operations / Storage / Audit | 声明诊断、健康与收据 |

GET 必须只读；POST 的成功状态由路由声明。客户端不能指定 Python channel 或任意 operation。认证失败、
授权失败、输入错误和业务冲突分别映射为稳定 HTTP 状态；最终资源授权仍在 Module Application。

代码锚点：`oc_app/http_api/routes.py:1`、`oc_app/http_api/application.py:1`、
`oc_app/tests/check_http_api.py:1`。
