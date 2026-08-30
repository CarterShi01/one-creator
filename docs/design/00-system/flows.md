---
doc: design
title: "交互、自动执行与 Resident Hermes"
status: current
summary: "三条入口共享 OC 业务边界，自动链路由 Kanboard、Prefect、Omnigent 分段负责。"
canon_ref: system
last_reconciled: "2026-08-31"
owns: [end-to-end-flows]
---

# 三条主线路

术语索引：[Hand](../glossary.md#hand)、[Host](../glossary.md#host)、
[authority](../glossary.md#authority)。

## 交互式 Hand

人在 Omnigent Workbench 或本地 Claude Code/Codex/Hermes 中工作；同一 Agent 可打开多个独立 Session，
也可把多个 Session 关联到同一 Task。Goal、Project、Team、Memory
等业务操作调用 OC App；Session、terminal、files 和 transcript 归 Omnigent。Hand 不是业务
authority。关联 Task 后，Agent 通过 `work/context` 先 list、再按需 read 专属上下文。

## automatic Task

1. 人在 Project 的 Kanboard board 创建 Task、依赖和 automatic execution metadata。
2. Prefect dispatcher 只扫描依赖完成、状态为 ready 的 automatic Task。
3. 一个 Prefect flow reserve 一条 Task/flow 引用，创建或恢复一条 Task/Session binding。
4. Omnigent Host 在选定 workspace 调用 Agent；Agent 按需读取 Task Context；Prefect 轮询 sanitized Session 状态和 usage。
5. elicitation 暂停 flow；失败把 Task 标 blocked；Session 回到 idle 且已有模型用量后才标 done。

## Resident Hermes

Hermes 可由 IM/webhook、原生 cron 或 Cockpit Action 唤醒。它保持常驻交互身份，但 Task 真相仍在
Kanboard，自动调度仍在 Prefect，Session 现场仍在 Omnigent；进程常驻不产生第二控制面。

共同不变量：跨系统只保存 opaque ref，失败关闭，cache/snapshot/日志不冒充 authority。

代码锚点：`oc_app/modules/work/application/service.py:1`、
`oc_app/modules/work/context_storage.py:1`、`hands/task_sessions/application.py:1`、
`automation/application.py:1`、`oc_app/modules/schedule/application/service.py:1`。
