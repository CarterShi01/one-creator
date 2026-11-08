---
doc: design
title: "Prefect Task Automation Runtime"
status: current
summary: "中心 Automation Worker 按 Project Workspace 与默认 Agent 执行位驱动 Omnigent Session。"
canon_ref: runtime
last_reconciled: "2026-09-08"
owns: [task-automation-runtime]
---

# Prefect Task Automation Runtime

术语索引：[Root Task](../glossary.md#root-task)、[Task DAG](../glossary.md#task-dag)、
[Task Context](../glossary.md#task-context)、
[Host](../glossary.md#host)、[Hand](../glossary.md#hand)、[Application](../glossary.md#application)、
[Storage Catalog](../glossary.md#storage-catalog)、[Role](../glossary.md#role)。

`oc-work-automation` 注册三项 deployment：dispatchable Task dispatcher、单 Task execute flow、HITL
reconciler。每个 Task revision 形成稳定 idempotency key；重试恢复既有 attempt 和 Session，不重复创建。
Worker 重启时只回收超过五分钟仍处于 active 的 dispatcher/reconciler 僵尸运行；这两项维护 flow 自身
限时 120 秒，业务 `execute-task` 不带维护 tag，永远不进入该回收范围。
Kanboard 的派生 `ready` 只表示依赖已满足；automatic Task 还必须带有
`oc_materials_committed=1` 才会进入 dispatcher。创建流程先写 `brief.md`，成功后才打开这个发布闩。
规划创建一张完整 DAG 时，发布闩按整批延后：全部原生 Task、依赖边和 brief 建立成功后，才从
Root Task 向上游依次发布，最先可运行的源 Task 最后开放。Root/成员关系只从 Kanboard 依赖边推导，
不会成为 Prefect 的第二份编排状态。

该进程是唯一长期驻留的 Task consumer，不按 Project、Agent 或 Host 启动额外 Runner。
`ProjectAutomationPolicy` 决定 Project 是否进入扫描集合、并发上限和默认执行位；已确认
`ProjectWorkspace` 决定 Machine，默认 `AutomationRunner` 决定 registered Agent，Machine HostLink
决定 Omnigent Host。Task 不依赖 Team；带有旧 assignee/Hand 快照的 Task 仍走兼容校验。没有 selector 语言，也没有运行时环境
placement 表。`OC_AUTOMATION_PROJECTS` 与 `OC_AUTOMATION_PLACEMENTS_JSON` 都只供一次性迁移读取。
dispatcher 每次派发前还会实时读取 Omnigent Host，要求 Host 在线且所选 Agent 的 harness 当前可运行；
历史 Runner/HostLink 记录不能代替实时准入。
准入、Session 观察/恢复与 Task 完成判定分别由 `automation/policies/dispatch.py`、
`automation/policies/execution.py` 和 Work 的 `policies/task_collaboration.py` 承担。它们是 OC 可演进的协作政策，
不属于 Prefect 接口 plumbing。新 Attempt 保存 dispatch/execution policy id、version 及不含 workspace 明文的
准入回执；旧 Attempt 可继续读取，但重试不得伪造一份当时并不存在的回执。

automatic Session 的启动消息只携带 Task ref、服务端按 DAG 身份选择的 execution ref 和当次要求，不预灌整棵
文件树。普通 Task 使用 `work/task-execution`，唯一 Root 使用 `work/root-task-execution`。Agent 先 open，
再 list 元数据并只 read 当前需要的文档；Session 创建前 Work Application 会从直接依赖的 `findings.md`
重算本 Task 的 `inherited.md`。Agent 完成前把可复核结果写入 `findings.md`、把逐项证据写入
`acceptance.md`；这些结果写能力只由所声明的 Publication 提供，需要续做时由 Execution Role 追加 `notes.md`。
手动 Session 与 automatic Task 使用同一条 Context 路径。

manual Task 可以创建空 Omnigent Session、显式用 Task 内容开始、关联已有 Session、打开和 release binding。
默认创建空 Session 不发送消息；release 只关闭 OC 引用关系，不删除、归档或中断 Session。manual Session
idle 不会自动完成 Task。空白创建和关联现场默认不强绑协作合同；用户在 Task 详情选择“进入 Task 协作”后，
服务端重算 inherited、幂等投递合同并记录 activation receipt，此后人工与自动 Session 使用同一 Context 规则。

Session identity 与首条消息是两个上游写入。OC 先用稳定 intent 恢复/创建 Session，再用只读、不落盘的
delivery marker 检查首条消息是否已存在，必要时补投；确认后才持久化 TaskSession binding。因此创建后崩溃、
投递后崩溃都复用同一 Session，既不静默留下空现场，也不盲目重复投递。

Omnigent idle 与累计 usage 只产生 `turn_complete`，不代表业务成功。完成条件还要求 Task Context 已有非空的
`findings.md`，并且 `acceptance.md` 含有独立的 `OC-ACCEPTANCE: PASS` 结论行。部分证据、workspace
外的替代验证或 blocker 可以照常写进这套既有 Context，但不能触发完成。缺少协作交付物、failed/cancelled
Session 不会误报成功。若第一个 Agent turn 只口头说明下一步便提前结束，Worker 会在同一个 Session
幂等补发一次继续执行要求；该消息通过 Omnigent 内部的有界 marker 检查恢复，OC 只得到
`posted/pending/responded` 状态，不读取或保存 transcript。补发后的 turn 仍无完成证据才阻塞 Task，避免瞬时
模型收尾直接打扰用户，也避免无限自循环。failed/cancelled Session 会直接阻塞 Task；elicitation
必须先把只含 opaque elicitation id 与 owner refs 的 `automation.hitl.waiting` 持久写入 Message，随后才
阻塞 Task 并暂停 Prefect；发布失败则不暂停。处理后 reconciler 先成功恢复 Flow，再由同一 Producer resolve
Message。prompt、回答和 transcript 始终留在 Omnigent。Message 不唤醒或向任何 Session 注入内容。
自动执行的首个 turn 必须持续工作到产生可验收交付物或真正需要人决策，不能只陈述下一步便结束。
如果模型、网络或工具故障使 Task 阻塞，用户把它“重新执行”时仍使用 Kanboard 的原生状态迁移：
blocked → todo（依赖满足时读取为 ready）。新的 Task revision 生成新的 Prefect Attempt 与 Omnigent
Session；旧 Attempt、Session 和失败原因保留为历史，Task Context 则作为同一 Task 的续做邮箱继续使用。
Attempt 的 `outcome` 独立记录 active/blocked/succeeded 和原因，不能用 Prefect Flow 自身是否正常返回推断
业务成败。完成写入前再次核对 `automation_control`；人工接管后，complete、block 与 reconciler 都不得推进 Task。
普通用户也不能把 automatic Task 直接移到 done 来绕过证据检查。

多机器只增加稳定 Machine、HostLink 和该机可用的 Runner；Project 必须先在该机完成 Binding 并确认
Workspace。Prefect 负责并发与 durable flow，Omnigent Host 负责 Harness，Kanboard 负责 DAG 和业务完成。
自动 Worker 与 OC App 通过相同 `OC_STORAGE_ROOT` 和 Storage Catalog 读取同一 Task Context，不复制材料。

Cockpit「运行中心」按请求联合读取 Policy/ProjectWorkspace/Runner、Prefect 和 Omnigent 的有界状态；一个来源断开只令该部分
unavailable。完整 chat、HITL、terminal、files 与 diff 仍由浏览器直连 Omnigent「工作台」。automatic
Session 的自由人工操作必须先完成 `automation_control → takeover_requested → human_control`，交还反向
经过 `return_requested`；状态使用 CAS。运行中的 Flow 观察 `takeover_requested` 后先确认
`human_control`，再从 Flow 内执行可重新调度的 suspend 并退出进程；控制 API 只有回读到 Prefect
`PAUSED` 才确认接管。不得从外部强改运行中的 Flow 为 PAUSED，也不得在暂停失败时宣称接管成功。

同一 Task 只有最新 Attempt 能进入运行中心的“运行中与需处理”；重试留下的旧 Attempt/Session 进入“自动执行历史”，
仍保留原始 blocked/succeeded outcome 和失败原因。旧 Session 未 release 只表示关系可追溯，不表示它仍是当前执行，
也不能计入 failed 摘要或再次生成待处理项。新 Attempt 恢复或完成同一 Task 时，会按 Task ref 关闭旧 Attempt
留下的待处理信号；定时 reconciler 也只维护每个 Task 的最新 Attempt，不逐条重放历史。信号与 Attempt
历史仍可追溯。Task 详情继续展示完整 Attempt/Session 历史。

代码锚点：`automation/application.py:1`、`automation/control/runtime_center.py:1`、
`automation/prefect_flows.py:1`、
`automation/runtime.py:1`、`hands/task_sessions/application.py:1`、
`oc_app/modules/project/adapters/task_context_storage.py:1`。
