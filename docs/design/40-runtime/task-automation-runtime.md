---
doc: design
title: "Prefect Task Automation Runtime"
status: current
summary: "中心 Automation Worker 按 Project policy 与 Lane 驱动 Kanboard Task 对应的 Omnigent Session。"
canon_ref: runtime
last_reconciled: "2026-08-31"
owns: [task-automation-runtime]
---

# Prefect Task Automation Runtime

术语索引：[Host](../glossary.md#host)。

`oc-work-automation` 注册三项 deployment：ready Task dispatcher、单 Task execute flow、HITL
reconciler。每个 Task revision 形成稳定 idempotency key；重试恢复既有 attempt 和 Session，不重复创建。

该进程是唯一长期驻留的 Task consumer，不按 Project、Agent 或 Host 启动额外 Runner。
`ProjectAutomationPolicy` 决定 Project 是否进入扫描集合；`AutomationLane` 把 registered Agent 与部署侧
logical placement 组成稳定路由。Lane 只保存 selector，绝对 workspace 仍只在
`OC_AUTOMATION_PLACEMENTS_JSON`。`OC_AUTOMATION_PROJECTS` 已退出 resident runtime，只能通过一次性
migration dry-run 比对旧配置。

automatic Session 的启动消息只携带 Task ref、`work/context` 入口和当次要求，不预灌整棵文件树。Agent 先 open，
再 list 元数据并只 read 当前需要的文档；手动 Session 与 automatic Task 使用同一条 Context 路径。

manual Task 可以创建空 Omnigent Session、显式用 Task 内容开始、关联已有 Session、打开和 release binding。
默认创建空 Session 不发送消息；release 只关闭 OC 引用关系，不删除、归档或中断 Session。manual Session
idle 不会自动完成 Task。

完成条件是 Omnigent 当前为 idle 且累计模型 usage 已证明发生过回合。failed/cancelled Session 阻塞
Task；elicitation 同时阻塞 Task 并暂停 Prefect，处理后由 reconciler 恢复。

多机器只增加 placement 配置和 Omnigent Host。Prefect 负责并发与 durable flow，Omnigent Host
负责 workspace/Harness，Kanboard 负责 DAG 和业务完成。

Cockpit「运行中心」按请求联合读取 Policy/Lane、Prefect 和 Omnigent 的有界状态；一个来源断开只令该部分
unavailable。完整 chat、HITL、terminal、files 与 diff 仍由浏览器直连 Omnigent「工作台」。automatic
Session 的自由人工操作必须先完成 `automation_control → takeover_requested → human_control`，交还反向
经过 `return_requested`；状态使用 CAS，Prefect 暂停失败时不得宣称接管成功。

代码锚点：`automation/application.py:1`、`automation/control/runtime_center.py:1`、
`automation/prefect_flows.py:1`、
`automation/runtime.py:1`、`hands/task_sessions/application.py:1`、
`oc_app/modules/work/context_storage.py:1`。
