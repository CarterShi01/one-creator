---
doc: design
title: "身份、授权与安全边界"
status: current
summary: "Host 认证凭据并绑定请求 principal，owner Module 执行资源授权；高影响写操作再叠加审批、幂等、CAS 与审计。"
canon_ref: application
last_reconciled: "2026-08-29"
owns: [security-boundary]
---

# 身份、授权与安全边界

术语索引：[Contexture](../glossary.md#contexture)、[ExecutionAPI](../glossary.md#executionapi)、[Module API](../glossary.md#module-api)、[Application](../glossary.md#application)、[Adapter](../glossary.md#adapter)、[Host](../glossary.md#host)、[Runner](../glossary.md#runner)。

认证回答“调用者是谁”，授权回答“这个身份能对这个业务对象做什么”。前者在 Host 收口，后者必须由
[owner Module](../glossary.md#owner-module) 执行。一次已认证调用的身份称为
[principal](../glossary.md#principal)。

## 1. 认证

`BearerAuthenticator` 调用配置的 token verifier，得到 subject、scope、claims 与 credential kind。
Service Host 先执行 DNS rebinding / host 安全检查，再让协议适配器认证。MCP bootstrap credential 只
能完成安装引导，不能进入业务 MCP；Runner 路由只接受带 `runner:claim`、`runner:write` 的机器凭据。

Runtime 与 Architecture 使用独立准入合同。`/mcp` 只接受 hand + `oc:mcp`；独立进程的
`/architecture/mcp` 只接受 architecture + `oc:architecture`。kind 与 scope 双重匹配，客户端的 surface
参数不构成安全边界。Architecture 进程没有 ExecutionAPI、Binding 或 Resource；即使通过认证也只能使用
discover/open。宿主自身的 shell/filesystem 权限仍由 Agent sandbox/profile 管理。

## 2. 身份绑定

Contexture MCP 在请求范围绑定 principal；HTTP 和 Runner adapter 在调用 Module API 时显式使用
`contexture.bound(principal)`。长生命周期 `ApplicationServices` 只保存 resolver，不保存某次请求的
身份值，避免跨请求串租户。

## 3. 资源授权

Module Application 根据 `allowed_projects`、founder 标志、对象成员关系和业务政策校验访问。Adapter
不可仅靠目录路径隔离，Cockpit 也不能用隐藏按钮代替后端授权。跨模块引用由目标 API 校验，例如
Project 写入前通过 Goal API 校验 Area/Goal。

## 4. 写操作防线

- revision/CAS 防止无感覆盖并发修改；
- idempotency key 防止 Runner 重试重复完成或阻塞；
- machine identity 绑定 credential label，调用者不能冒充其他 node；
- 高影响操作要求可信 approval receipt，客户端布尔字段不是审批；
- Audit Module 记录可追踪收据，日志不替代业务 ledger。

代码锚点：`oc_app/platform/http/authentication.py:1`、`oc_app/platform/invocation/principal.py:1`、
`oc_app/hosts/service/application.py:37`、`oc_app/machine_api/runner.py:47`、
`oc_app/modules/account/application/service.py:16`。
