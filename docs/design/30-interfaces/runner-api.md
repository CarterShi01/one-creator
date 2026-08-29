---
doc: design
title: "Runner Machine API"
status: current
summary: "Runner Machine API 是两个闭集：五条 Card 业务路由，以及九条受 runtime:session scope 约束的 Runtime 路由；它不提供通用 Tool RPC。"
canon_ref: interfaces
last_reconciled: "2026-08-29"
owns: [runner-machine-api]
---

# Runner Machine API

术语索引：[Role](../glossary.md#role)、[Runner](../glossary.md#runner)、[Runtime Role](../glossary.md#runtime-role)。

[Runner](../glossary.md#runner) 通过两个用途分离的出站 HTTP 路由闭集访问 OC App。Card 业务面是：

| Method / path | Module operation | 幂等策略 |
|---|---|---|
| `POST /v1/runner/heartbeat` | Activity `beat` | last-writer-wins，不缓存重放 |
| `POST /v1/runner/claims` | Execution `next_work` | 要求 idempotency key |
| `GET /v1/runner/context` | WorkPlan `card_context` | 只读 |
| `POST /v1/runner/block` | Execution `block_card` | 要求 idempotency key |
| `POST /v1/runner/complete` | Execution `complete_card` | 要求 idempotency key |

Omnigent 自动 lane 另有九条 [Runtime Role](../glossary.md#runtime-role) 投影：

| Method / path | Runtime operation | 幂等策略 |
|---|---|---|
| `POST /v1/runner/runtime/sessions` | create managed Session intent/binding | 要求 idempotency key；durable send fence |
| `GET /v1/runner/runtime/session` | 读 binding + live sanitized snapshot | 只读 |
| `POST /v1/runner/runtime/interrupt` | interrupt managed Session | 要求 idempotency key + binding revision |
| `POST /v1/runner/runtime/archive` | archive managed Session | 要求 idempotency key + binding revision |
| `POST /v1/runner/runtime/release` | release OC binding（不删除 Provider Session） | 要求 idempotency key + binding revision |
| `POST /v1/runner/runtime/orchestrations` | 创建多 Session 编排账本 | 要求业务 idempotency key |
| `GET /v1/runner/runtime/orchestration` | 读 content-free 编排账本 | 只读 |
| `POST /v1/runner/runtime/orchestration/steps` | 追加 developer/reviewer/fixer 步骤收据 | 要求 step key + ledger revision |
| `POST /v1/runner/runtime/orchestration/close` | 关闭或释放编排关系 | 要求 ledger revision |

它们只服务 OC 自动 Session 管理。snapshot/SSE/items/elicitation 的高频现场流量由 Runner 直连 Runtime
Provider，不经过这些路由；人工 Workbench 也不使用它们。

## 1. 机器身份

路由只接受 `credential_kind=runner` 且含 `runner:claim`、`runner:write` scope 的 credential。
heartbeat 的 `node_id` 和写操作的 `runner_id` 必须与 credential 中的 hand label 一致；调用者不能通过
body 冒充另一执行席位。project/board 必须位于 claims.projects 闭集。
Runtime 路由还要求 `runtime:session` scope，并继续执行相同 runner identity 与 Project 闭集检查。

## 2. 幂等与重放

claims、block、complete 以及 Runtime 写操作使用 `Idempotency-Key`。相同
owner、key、path 和 body digest 返回原收据；
同 key 不同请求拒绝。heartbeat 必须刷新 last_seen，因此刻意绕开业务写重放缓存。

## 3. 错误语义

缺路由 404，未认证 401，credential/scope/project/identity 不符 403，JSON 或字段不合法 400/422，
状态冲突 409。500 只返回失败类型，不把内部实现暴露给 Runner。

代码锚点：`oc_app/machine_api/runner.py:22`、`oc_app/machine_api/idempotency.py:1`、
`runner/oc_runner/oc_app_client.py:1`、`oc_app/tests/check_runner_http.py:1`、
`runner/tests/selftest_oc_app_client.py:1`。
