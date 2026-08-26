---
doc: design
title: "Runner Machine API"
status: current
summary: "Runner API 只有 heartbeat、claims、context、block、complete 五条机器路由，以 credential identity、project scope 和幂等键约束自动执行。"
canon_ref: interfaces
last_reconciled: "2026-08-26"
owns: [runner-machine-api]
---

# Runner Machine API

[Runner](../glossary.md#runner) 只通过五条出站 HTTP 路由访问 OC App：

| Method / path | Module operation | 幂等策略 |
|---|---|---|
| `POST /v1/runner/heartbeat` | Activity `beat` | last-writer-wins，不缓存重放 |
| `POST /v1/runner/claims` | Execution `next_work` | 要求 idempotency key |
| `GET /v1/runner/context` | WorkPlan `card_context` | 只读 |
| `POST /v1/runner/block` | Execution `block_card` | 要求 idempotency key |
| `POST /v1/runner/complete` | Execution `complete_card` | 要求 idempotency key |

## 1. 机器身份

路由只接受 `credential_kind=runner` 且含 `runner:claim`、`runner:write` scope 的 credential。
heartbeat 的 `node_id` 和写操作的 `runner_id` 必须与 credential 中的 hand label 一致；调用者不能通过
body 冒充另一执行席位。project/board 必须位于 claims.projects 闭集。

## 2. 幂等与重放

claims、block、complete 使用 `Idempotency-Key`。相同 owner、key、path 和 body digest 返回原收据；
同 key 不同请求拒绝。heartbeat 必须刷新 last_seen，因此刻意绕开业务写重放缓存。

## 3. 错误语义

缺路由 404，未认证 401，credential/scope/project/identity 不符 403，JSON 或字段不合法 400/422，
状态冲突 409。500 只返回失败类型，不把内部实现暴露给 Runner。

代码锚点：`oc_app/machine_api/runner.py:22`、`oc_app/machine_api/idempotency.py:1`、
`runner/oc_runner/oc_app_client.py:1`、`oc_app/tests/check_runner_http.py:1`、
`runner/tests/selftest_oc_app_client.py:1`。
