---
doc: design
title: "Human HTTP 合同"
status: current
summary: "Human HTTP 用显式路由把 Cockpit 所需查询和动作映射到 Module API；没有通用 Tool RPC，也不泄漏 Application 或 Repository 类型。"
canon_ref: interfaces
last_reconciled: "2026-08-26"
owns: [human-http]
---

# Human HTTP 合同

术语索引：[Capability](../glossary.md#capability)、[Application](../glossary.md#application)、[WorkItem](../glossary.md#workitem)。

Human HTTP 是人类产品的明确协议，不是 MCP 的 JSON 包装。每个 route 声明 method、path、目标 channel、
operation、成功状态和参数 adapter；闭集定义在 `HUMAN_ROUTES`。术语见
[Module API](../glossary.md#module-api) 与 [principal](../glossary.md#principal)。

## 1. 当前路由组

| 组 | 主要能力 |
|---|---|
| Board | complete、block、cancel、unblock、reassign、respond |
| WorkItem | create、capture、详情与运行投影 |
| Memory | read、append |
| Team | draft create/list/get/decision |
| Conversation | list/create/get/append/delete |
| Schedule | CRUD、pause/resume、run、runs/output |
| Desk | list/stat/read/write/mkdir/move/trash/restore |
| Notebook / Intent / Activity | read、intent node、dismiss |

路由表是协议声明；`HttpApiApplication` 负责认证、解析 query/body、把 principal 绑定到当前调用、统一
序列化和错误映射。领域专用 adapter 处理 Desk 文件、账户 session 等需要不同 wire shape 的情况。

## 2. 合同纪律

GET 必须只读；POST 的成功状态由路由声明。客户端只能发送 wire DTO，不能指定 Python channel 名或任意
operation。新增 Capability 不自动获得 HTTP route；只有人类产品需要稳定调用时才扩充显式闭集。

## 3. 错误与安全

认证失败返回 401，授权失败返回 403，输入不合法返回 4xx，业务冲突返回 409，内部错误不回传堆栈。
真正的 project/object 授权仍在 Module Application。HTTP 响应带 `no-store` 的敏感路径不应被中间层
当作共享缓存。

代码锚点：`oc_app/http_api/routes.py:25`、`oc_app/http_api/application.py:1`、
`oc_app/http_api/routing.py:1`、`oc_app/http_api/workitem.py:1`、
`oc_app/tests/check_http_api.py:1`。
