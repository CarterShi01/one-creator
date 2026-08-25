---
doc: design
title: "Runner — outbound-only 自动执行 Worker"
status: current
canon_ref: surfaces
owns: [runner]
summary: "Runner 用 Account machine credential 通过 OC App 的五条机器路由 heartbeat、claim、读 context、block、complete；Prefect 持流程状态，Kanboard 持 Card，业务授权在 Module API。"
last_reconciled: "2026-08-25"
---

# Runner

术语：[Hand](../glossary.md#hand) · [Module](../glossary.md#module) ·
[Project](../glossary.md#project) · [Runner](../glossary.md#runner)

Runner 支持自动、多节点执行，但不是第二控制面。它只配置 OC App base URL、machine credential 与本地
Project workspace；`runner/` 不导入 `oc_app` 包，不访问 Object DB/Kanboard，也不发布入站服务。

```text
Runner ── authenticated REST ─► OC App :8932/v1/runner/*
                                 ├─ Activity API     heartbeat
                                 ├─ Execution API    claim / block / complete
                                 └─ WorkPlan API     card context
```

`runner/oc_runner/oc_app_client.py:14` 固定五条路由。OC App 的
`oc_app/machine_api/runner.py:32` 校验 credential kind、runner scopes、allowed projects 与 credential
label 对应的稳定 machine identity。Heartbeat 是 server-timestamped last-writer-wins 观测；其余 mutation
要求 `Idempotency-Key`，durable replay fence 在 `oc_app/machine_api/idempotency.py:31`。

Prefect flow 在 `runner/oc_runner/prefect_flow.py:29` 持 claim/ACP/HITL/signal 的可恢复执行状态；
workspace manager 为每次运行隔离目录，tool policy 限制卡片可用工具，Driver 适配具体 Hand。Card 与依赖
由 WorkPlan 的 Kanboard adapter 持有；OC App Execution Module 持业务 claim/lease/HITL/收敛规则。

Runner 在启动、claim 前、执行中和停止时上报 presence。Driver 或 workdir 不健康时不领取卡；领取后的
异常必须写回 block。无法确认外部副作用是否发生时不能自动重跑，必须先由 Prefect/Execution 对账并
收敛为可恢复状态。

Hermes 交互式会话属于 AgentRun Module，不走 Runner 协议。

实现锚点：`runner/oc_runner/oc_app_client.py:14`、
`runner/oc_runner/prefect_flow.py:29`、`oc_app/machine_api/runner.py:32`、
`oc_app/machine_api/idempotency.py:31`。
