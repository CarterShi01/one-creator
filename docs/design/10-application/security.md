---
doc: design
title: "身份、授权与安全边界"
status: current
summary: "Host 认证凭据并绑定请求 principal，owner Module 执行资源授权；高影响写操作再叠加审批、幂等、CAS 与审计。"
canon_ref: application
last_reconciled: "2026-10-15"
owns: [security-boundary]
---

# 身份、授权与安全边界

术语索引：[Contexture](../glossary.md#contexture)、[ExecutionAPI](../glossary.md#executionapi)、[Module API](../glossary.md#module-api)、[Application](../glossary.md#application)、[Adapter](../glossary.md#adapter)、[Host](../glossary.md#host)、[Hand](../glossary.md#hand)、[Role](../glossary.md#role)、[Capability](../glossary.md#capability)。

认证回答“调用者是谁”，授权回答“这个身份能对这个业务对象做什么”。前者在 Host 收口，后者必须由
[owner Module](../glossary.md#owner-module) 执行。一次已认证调用的身份称为
[principal](../glossary.md#principal)。

## 1. 认证

`BearerAuthenticator` 调用配置的 token verifier，得到 subject 与 credential kind。Account 签发的 Browser、
Hand、Client 与 Architecture credential 只证明身份、kind、epoch、撤销和过期；Tenant role、Capability、
Project membership 不写进 token，必须逐请求从 Authorization 解析。
Service Host 先执行 DNS rebinding / host 安全检查，再让协议适配器认证。MCP bootstrap credential 只
能完成安装引导，不能进入业务 MCP。

Runtime 与 Architecture 使用独立准入合同。`/mcp` 只接受 hand + `oc:mcp`；独立进程的
`/architecture/mcp` 只接受 architecture + `oc:architecture`。kind 与 scope 双重匹配，客户端的 surface
参数不构成安全边界。Architecture 进程没有 ExecutionAPI、Binding 或 Resource；即使通过认证也只能使用
discover/open。宿主自身的 shell/filesystem 权限仍由 Agent sandbox/profile 管理。

## 2. 身份绑定

Contexture MCP 在请求范围绑定 principal；HTTP adapter 在调用 Module API 时显式使用
`contexture.bound(principal)`。长生命周期 `ApplicationServices` 只保存 resolver，不保存某次请求的
身份值，避免跨请求串租户。

## 3. 实时授权与资源隔离

唯一 `Authorization` owner Module 拥有 Tenant、ResourceScope、Membership、Role、CapabilityAssignment 与
access revision。组合根把 Account 的 active/epoch 事实与 Authorization 的实时 `AccessContext` 合成
`Caller`；客户端 claims 中的 founder、projects、permissions 即使存在也不参与生产裁决。Authority 不可用、
主体未加入 Tenant、Membership 非 active 或角色不支持动作时全部 fail closed。

Owner Module 仍拥有业务状态机，并以 principal/project/tenant Scope 调用 `AccessDecision`。个人数据必须
精确匹配当前 principal；Project 数据必须具备同一 Project Membership；组织数据取 Tenant Role 与
Capability 的交集。Tenant owner/admin 不隐式读取他人的 Desk、Assistant、Schedule、Message 或 Notification
正文。List/search/count 必须在 owner/provider 边界过滤，不能先返回全量再由 Cockpit 隐藏。

## 4. 写操作防线

- revision/CAS 防止无感覆盖并发修改；
- idempotency key 防止 HTTP、Prefect 或 Provider 重试产生重复副作用；
- machine identity 绑定 credential label，调用者不能冒充其他 node；
- 高影响操作要求可信 approval receipt，客户端布尔字段不是审批；
- Audit Module 记录可追踪收据，日志不替代业务 ledger。

代码锚点：`oc_app/platform/http/authentication.py:1`、`oc_app/platform/invocation/principal.py:1`、
`oc_app/bootstrap/live_access.py:1`、`oc_app/modules/authorization/application/service.py:1`、
`oc_app/hosts/service/application.py:37`、`oc_app/http_api/routes.py:1`、
`oc_app/modules/account/application/service.py:16`。
