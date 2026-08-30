---
doc: design
title: "Prefect Task Automation Runtime"
status: current
summary: "Prefect 替代自研 Runner，驱动 Kanboard Task 对应的 Omnigent Session。"
canon_ref: runtime
last_reconciled: "2026-08-30"
owns: [task-automation-runtime]
---

# Prefect Task Automation Runtime

`oc-work-automation` 注册三项 deployment：ready Task dispatcher、单 Task execute flow、HITL
reconciler。每个 Task revision 形成稳定 idempotency key；重试恢复既有 attempt 和 Session，不重复创建。

完成条件不是“Session 曾出现 idle”，而是 Omnigent 当前为 idle 且累计模型 usage 已证明发生过回合。
这消除了 event 刚排队时的 idle 竞态。failed/cancelled Session 阻塞 Task；elicitation 同时阻塞 Task 并
暂停 Prefect，处理后由 reconciler 恢复。

多机器只增加 placement 配置和 Omnigent Host，不增加 OC 节点协议。Prefect 负责并发与 durable
flow，Omnigent Host 负责 workspace/Harness，Kanboard 负责 DAG 和业务完成。

代码锚点：`automation/application.py`、`automation/prefect_flows.py`、
`automation/runtime.py`、`automation/runtime/compose.yaml`。
