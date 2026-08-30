---
doc: design
title: "Prefect Task Automation Runtime"
status: current
summary: "Prefect 驱动 Kanboard Task 对应的 Omnigent Session，Agent 按需读取 Task Context。"
canon_ref: runtime
last_reconciled: "2026-08-31"
owns: [task-automation-runtime]
---

# Prefect Task Automation Runtime

术语索引：[Host](../glossary.md#host)。

`oc-work-automation` 注册三项 deployment：ready Task dispatcher、单 Task execute flow、HITL
reconciler。每个 Task revision 形成稳定 idempotency key；重试恢复既有 attempt 和 Session，不重复创建。

Session 的启动消息只携带 Task ref、`work/context` 入口和当次要求，不预灌整棵文件树。Agent 先 open，
再 list 元数据并只 read 当前需要的文档；手动 Session 与 automatic Task 使用同一条 Context 路径。

完成条件是 Omnigent 当前为 idle 且累计模型 usage 已证明发生过回合。failed/cancelled Session 阻塞
Task；elicitation 同时阻塞 Task 并暂停 Prefect，处理后由 reconciler 恢复。

多机器只增加 placement 配置和 Omnigent Host。Prefect 负责并发与 durable flow，Omnigent Host
负责 workspace/Harness，Kanboard 负责 DAG 和业务完成。

代码锚点：`automation/application.py:1`、`automation/prefect_flows.py:1`、
`automation/runtime.py:1`、`hands/task_sessions/application.py:1`、
`oc_app/modules/work/context_storage.py:1`。
