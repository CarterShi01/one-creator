---
doc: design
title: "身份、授权与写入边界"
status: current
summary: "Host 验证凭据并绑定请求身份，Authorization 提供实时资源裁决；披露选择、动作指令与服务端授权相互独立。"
canon_ref: application
last_reconciled: "2026-11-12"
owns: [security-boundary]
---

# 身份、授权与写入边界

术语索引：[Team](../glossary.md#team)。

[Host](../glossary.md#host) 处理入站准入，
[principal](../glossary.md#principal) 是请求身份，
[owner Module](../glossary.md#owner-module) 在用例中执行资源规则。
本页描述已实现的边界，不把声明或测试名称当成安全审计认证。

## 1. 凭据不能互换

Runtime `/mcp` 检查 `credential_kind` 为 `hand` 或 `oauth_mcp` 且含 `oc:mcp`。
独立 Architecture 需要 `architecture` 凭据及 `oc:architecture`；
无认证配置时是否准许匿名由显式选项决定。
Human Session、Client Device、[Hand](../glossary.md#hand) 与 Autopilot 注册分别走 Account 的专用入口，
不是共享一个可任意使用的“内部 token”。

Agent 只经 MCP OAuth 接入（`oauth_mcp`），页面不再签发 `hand`；`hand` 只用于托管电脑和更早签发、仍有效的旧凭据。
一个 OAuth Agent 可以单独断开：作废该 client 在本人名下的访问与刷新令牌，没有其他人持有时把 client 置为 `revoked`，
并删除它的在场记录；改名写 client 的显示名。没有匿名可读的凭据列表。
退出登录把这次会话令牌的 id 记入 `oc_account_session_revocation`（到期清理），校验时拒绝；不改账号代数，所以 Agent 不受影响。
凭据按哈希单行校验，成功后最多每 5 分钟写一次 `last_seen`。

Host 还有传输 Host/Origin 检查、浏览器跨站写入限制和可选的登录速率限制。
公开机器入口由 allowlist 声明；公开路径可到达，不表示匿名拥有其业务权限。

## 2. 请求身份与实时授权

`caller_from_current_principal` 把协议身份转成业务 actor，不以环境变量补出 founder。
HTTP 的 `execute_operation` 和 MCP 的请求绑定把身份限定在一次操作内。
Authorization 负责 Tenant、Membership、Scope、授权 Role 和 capability 裁决；
此处的授权角色与能力树 [Role](../glossary.md#role) 是不同概念。
Account 负责账号、身份链接、凭据和 Session 生命周期。

资源 owner 必须再次检查可见性与写权限：项目范围、无项目 Task、个人 Inbox
分别按自己的合同裁决。Tenant 管理权不自动等于所有项目正文或他人 Inbox 的读取权。
客户端隐藏按钮不是授权，传入资源 ref 也不是授权。

## 3. 各道写入防线

- schema、路径规范化、正文预算和 secret 字段拒绝约束输入。
- revision / ETag / digest 检查防止用过时预览覆盖现场。
- 幂等键约束可重试操作；不同模块各自定义其键和冲突语义。
- Team draft、Knowledge Promotion 具有各自审核或应用门。
- 审计收据保留操作证据，但不替目标 owner 执行操作。

动作入口要求 Agent 写前列出内容并取得同意，这只是过程要求，不能冒充已持久化审批。
[Contexture](../glossary.md#contexture) 的 `Contexture-Select` 及凭据 ceiling
只收窄可见能力，不能扩大资源权限。
部署必须实际验证认证配置、凭据范围和可选连接，才能判断现场可用性。

## 代码证据

- `oc_app/hosts/service/application.py:1`：Runtime 凭据与跨站防线。
- `oc_app/hosts/architecture/service.py:1`：Architecture 独立准入。
- `oc_app/platform/invocation/principal.py:1`：无环境回退的身份解析。
- `oc_app/modules/authorization/application/service.py:1`：授权用例。
- `oc_app/http_api/public_surface.py:1`：公开路径闭集。
- `oc_app/modules/automation/reports/application/service.py:1`：上报闭集与敏感字段拒绝。
