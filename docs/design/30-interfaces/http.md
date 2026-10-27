---
doc: design
title: "Human HTTP 合同"
status: current
summary: "Human HTTP 用显式路由把 Cockpit 查询和动作映射到 Module API；没有通用 Tool RPC。"
canon_ref: interfaces
last_reconciled: "2026-10-27"
owns: [human-http]
---

# Human HTTP 合同

术语索引：[Application](../glossary.md#application)、[Hand](../glossary.md#hand)、
[principal](../glossary.md#principal)、[Capability](../glossary.md#capability)。

`HUMAN_ROUTES` 为每个 route 声明 method、path、目标 channel、operation、成功状态和参数 adapter。

| 组 | 主要能力 |
|---|---|
| Work | Project Task create/update/move/archive/comment、dependency、attempt query |
| Hands | Task Session list/get/start/attach/release |
| Goal / Project / Intent | 方向、项目、绑定与规范图 |
| Memory / Notebook / Desk | 按 owner scope 的知识和文件操作 |
| Team / Resident / Schedule | 人类治理；Resident Provider/Automation/Run/Connection；Schedule 作为 Hermes 兼容面保留 |
| Operations / Storage / Audit | 声明诊断、健康与收据 |
| Message | principal-scoped list/detail/read/snooze/acknowledge；不提供通用 publish |
| Account / Authorization | `/self`、`/access`、成员邀请/状态、Tenant role、Capability 与 Project Membership 管理 |

GET 必须只读；POST 的成功状态由路由声明。客户端不能指定 Python channel 或任意 operation。认证失败、
授权失败、输入错误和业务冲突分别映射为稳定 HTTP 状态；最终资源授权仍在 Module Application。

Account endpoint 先验证 credential 与 live account epoch，再由 Authorization 解析服务端选定 Tenant。`/self`
返回实时 role/capability/project/access revision，不回显 token 静态权限。成员管理要求 `account.manage`；
Tenant role 变更要求 owner；Project members 写入要求该 Project 的 `administer` 动作。不可见 Project 与不存在
资源采用同一拒绝语义，Capability/Membership CAS 冲突不被前端覆盖。

Cockpit 只使用显式 `/v1/resident/*` Human HTTP：列表组合 Provider 与 Automation/Connection，详情按稳定 ref
读取，动作按对象的 `control_mode` 和 `supported_actions` 收窄。宿主的四类 Report 写入只通过 Runtime MCP
typed Tool 暴露，不增加通用 HTTP report 或任意树更新接口。`/v1/schedule/*` 与 Information Connection
接口承担兼容调用；Cockpit 自动化与信息集成页的读取合同统一为 Resident。

隔离的 Idea Factory 定时进程使用独立 `credential_kind=producer` 凭据调用唯一的
`POST /internal/v1/message-commands/idea-top3`。服务端固定 producer、message type、priority、summary 与 refs；
请求只能提交 date/count/source version/occurred_at。该路径不属于 `HUMAN_ROUTES`，也不是通用 Message POST。

代码锚点：`oc_app/http_api/routes.py:1`、`oc_app/http_api/application.py:1`、
`oc_app/http_api/message.py:1`、`oc_app/http_api/message_commands.py:1`。
