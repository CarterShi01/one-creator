---
doc: design
title: "边界闸 — 身份、入口、作用域、审批、幂等与审计"
status: current
canon_ref: control
summary: "认证在 Host 收口，请求身份绑定到当前调用；HTTP/MCP/Machine 只做协议校验，资源授权与状态不变量由 owner Module 执行，高风险写另有审批、幂等和审计合同。"
last_reconciled: "2026-08-25"
---

# 边界闸

术语：[Host](../glossary.md#host) · [Capability](../glossary.md#capability) ·
[Module](../glossary.md#module) · [Module API](../glossary.md#module-api) ·
[Application](../glossary.md#application) · [Domain](../glossary.md#domain) ·
[Adapter](../glossary.md#adapter) · [principal](../glossary.md#principal) ·
[approval](../glossary.md#approval) · [Hand](../glossary.md#hand) ·
[Provider](../glossary.md#provider) · [Project](../glossary.md#project) ·
[Runner](../glossary.md#runner)

## 它解决什么问题

一个请求必须依次回答：凭据是真的吗、以谁的身份调用、入口允许这个动作吗、能否碰这个项目或对象、
状态是否允许改变、重放会不会重复产生副作用、结果是否留痕。答案若散在每个客户端，任一遗漏都会
造成越权或重复写入；因此边界按职责收口在 Host、入站 Adapter、Application 与 Domain。

## 请求链

```text
credential verification
  → request-scoped Principal
  → protocol contract / schema
  → Module Application authorization + resource scope
  → Domain invariant
  → idempotency / persistence / external Port
  → audit receipt / response projection
```

`oc_app/bootstrap/authentication.py:48` 组合环境 verifier、Account session token 与 Account credential；
无 verifier 时 REST 不会匿名放行。`oc_app/platform/http/authentication.py:13` 让 HTTP 与 MCP 使用同一个
token verifier；`oc_app/platform/invocation/principal.py:41` 把 Contexture Principal 转成
`Caller(principal_id, allowed_projects, founder, memory_project)`，没有环境变量 founder fallback。

HTTP 与 Runner 调用 Module API 前都用 `contexture.bound(principal)` 绑定当前请求。Module Application
再把请求身份投影成自己的 Actor，并执行资源规则；例如 Runner 在
`oc_app/machine_api/runner.py:44` 同时校验项目、credential kind 和稳定 machine identity。

## 四类规则不可互相代替

| 规则 | owner | 例子 |
|---|---|---|
| 认证 | Host / Account verifier | bearer 是否对应有效 Principal |
| 协议闭集 | Capability、`http_api`、`machine_api` | ref/route 是否公开，输入能否翻译 |
| 资源授权 | Module Application | principal 是否属于 Project、是否是 founder/owner |
| 状态不变量 | Domain | revision、状态迁移、图约束是否成立 |

一只 [Hand](../glossary.md#hand) 或 Provider 本身不授予权限；换执行运行时不改变 principal 和 project
scope。存储物理分区见 [`../1-storage/storage.md`](../1-storage/storage.md)。

## 审批、幂等与审计

Contexture 的 `read_only` 只区分读写门，不等于业务授权。工具政策词汇集中在
`oc_app/platform/invocation/policy.py:15`：每个 Tool ref 声明 principal、approval、audit 与
idempotency 要求；Module 仍负责对象级权限和领域不变量。

Runner 的 claim/block/complete 要求 `Idempotency-Key`。`oc_app/machine_api/idempotency.py:31` 以
owner + request id + route + body hash 建 durable replay fence：同请求返回原结果，同 key 不同内容拒绝，
进行中的重复请求冲突。Heartbeat 是 last-writer-wins 观测，刻意不缓存旧响应。

业务审批不能用客户端参数 `approved=true` 代替可信 receipt。Audit 模块只追加 receipt；秘密、raw token
和不必要正文不得进入审计。对外 DTO 由各 HTTP/Capability adapter 构造，Repository row 和 Provider DTO
不能直接泄漏。

实现锚点：`oc_app/bootstrap/authentication.py:48`、`oc_app/platform/invocation/principal.py:41`、
`oc_app/http_api/routing.py:89`、`oc_app/machine_api/runner.py:138`、
`oc_app/platform/invocation/policy.py:21`。
