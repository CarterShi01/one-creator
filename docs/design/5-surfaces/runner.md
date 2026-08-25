---
doc: design
title: "Runner — OC App 驱动的自动化 Worker"
status: current
canon_ref: surfaces
owns: [runner]
summary: "Runner 是 outbound-only Worker：用 Account machine credential 调 OC App REST 领取与写回工作；Prefect 持执行状态，Kanboard 持卡片事实，OC App 持全部业务语义和授权。"
last_reconciled: "2026-08-25"
---

# Runner

[Runner](../glossary.md#runner) 支持自动化、多节点执行，但不是第二控制面。它只配置 `OC_APP_BASE_URL` 与 Account 签发的
Runner credential，通过 `runner/oc_runner/oc_app_client.py` 调 OC App REST：领取工作、读取上下文、
block 或 complete。`runner/` 不导入 `oc_app` 领域或持久层，也不发布被外界调用的服务。

```text
Runner node ── authenticated REST ──► OC App :8932
                                      ├─ WorkExecution adapter ─► Kanboard
                                      └─ execution policy ──────► Prefect
```

`runner/oc_runner/prefect_flow.py` 负责可恢复的执行流程，
`runner/oc_runner/workspace.py` 隔离每次运行的工作区，`runner/oc_runner/tool_policy.py` 按卡限制工具，
`runner/oc_runner/drivers/acp.py` 适配具体执行[Hand](../glossary.md#hand)。Hermes 的交互式 Agent Run 不属于 Runner，
由 OC App Hermes integration 直接授权和驱动。

所有 mutation 要求 `Idempotency-Key`。OC App 的 `oc_app/hosts/machine/idempotency.py:26` 持久保存
完成响应、拒绝同 key 异参，并允许超时 pending 在进程崩溃后恢复。Runner credential 只能访问
Account 声明可见的项目，撤销后下一次鉴权请求立即失败。Activity heartbeat 是唯一例外：它是
服务端计时的 last-writer-wins 遥测，若重放缓存响应反而会让 freshness 失真。

Runner credential label 与 `runner_id` 必须一致。Worker 在启动、领卡前、执行中及停止时经
`POST /v1/runner/heartbeat` 上报 health/capacity/active；默认 30 秒一次，低于 Activity 的 90 秒
freshness 窗口。每次 claim 前还会检查 Driver health 与项目 workdir，失败时只上报 blocked，绝不领卡。
已经领取后若 Driver 异常，Prefect flow 必须走 block sink；进程死亡留下的 running Card 只在 Prefect
权威确认原 flow 已不再存活后转为 blocked，不能自动重跑可能已有外部副作用的工作。
