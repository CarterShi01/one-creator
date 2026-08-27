---
doc: design
title: "自动执行 Runner"
status: current
summary: "Runner 以 Prefect flow 驱动可插拔 Hand Driver，通过五条 OC App 机器路由领取和写回工作，并在隔离 workspace 中执行。"
canon_ref: runtime
last_reconciled: "2026-08-27"
owns: [runner]
---

# 自动执行 Runner

术语索引：[authority](../glossary.md#authority)、[WorkItem](../glossary.md#workitem)。

[Runner](../glossary.md#runner) 是 outbound-only 自动执行 Worker。它不暴露业务入站端口，而是带机器
credential 主动访问 OC App；每个任务在隔离 [Work Unit](../glossary.md#work-unit) / workspace 中通过
Driver 启动 [Hand](../glossary.md#hand)。这是终态三条使用主线路中的自动执行线：Runner 是监督器，
Hermes、Claude Code 或 Codex 是可选择的执行 Hand；即使当前部署单元名为 `oc-runner-hermes`，也不把
Hermes resident session 当 Worker，且不改变 Driver 可替换边界。

## 1. 主循环

1. 读取 runner config 和 driver registry；
2. 检查 Driver readiness，并向 Activity 上报 credential-bound heartbeat；
3. 通过 `claims` 原子领取可运行 Card；
4. 读取 `context`，校验 tool policy 和 workspace；
5. 在 Prefect flow 中驱动 ACP/Codex 等 Driver；
6. 成功 `complete`，需要输入或失败策略命中时 `block`；
7. 记录 runlog，继续轮询。

## 2. authority 分工

Prefect 拥有 flow attempt、调度与重试；Kanboard 拥有 Card 图；Execution 拥有 claim/lease 和 Card 控制；
WorkItem 拥有业务改变 ledger；Runner 本地 runlog 是执行证据。Runner 不能仅凭进程退出码直接写
WorkItem 完成。

## 3. Driver 与安全

Driver Protocol 封装不同 Agent runtime 的 health、启动、消息和终止。选择由声明和 placement 决定，
不是模型自由指定。workspace 路径必须经过解析与边界检查；tool policy 限制可执行能力；机器身份绑定
credential label；重试写使用幂等键。

## 4. 恢复

Runner 崩溃后由 Prefect/lease 政策决定重试或重新领取。新的 attempt 使用稳定 runner identity 加 attempt
后缀，机器协议归一化后仍能验证 credential。未确认结果不得推测完成，应该保持 running 到期或显式
block。

代码锚点：`runner/oc_runner/cli.py:1`、`runner/oc_runner/prefect_flow.py:1`、
`runner/oc_runner/driver.py:1`、`runner/oc_runner/workspace.py:1`、
`oc_app/machine_api/runner.py:22`。
