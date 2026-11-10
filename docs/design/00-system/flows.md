---
doc: design
title: "交互、自动执行与外部 Agent"
status: current
summary: "三条入口共享 OC 业务边界；自动 Task 由 Agent 经 MCP 领取并持租约执行，OC 用 Message 唤醒 Agent。"
canon_ref: system
last_reconciled: "2026-11-10"
owns: [end-to-end-flows]
---

# 三条主线路

术语索引：[Root Task](../glossary.md#root-task)、[Task DAG](../glossary.md#task-dag)、
[Task Context](../glossary.md#task-context)、[Task Lease](../glossary.md#task-lease)、
[Hand](../glossary.md#hand)、[Role](../glossary.md#role)、
[authority](../glossary.md#authority)、[principal](../glossary.md#principal)。

## 交互式 Hand

人在自己的 Agent（Claude Code、Codex 等）里工作，Agent 经 OC MCP 调用业务能力。Project/Resource、
Team/Role 等业务操作调用 OC App；Goal、Area 与长期 Memory 只是 Project 的 tag/content，不拥有另一条调用链。
会话、终端、文件和对话记录都留在 Agent 自己那里，OC 不保存。人要让 Agent 做某个 Task 时，在 Agent 里说
「去做 Task #N」，Agent 用 `work/claim` 的 `claim-task` 按名领取；之后与自动 Task 走同一条执行路径：
打开 Work 按 DAG 身份选择的 ordinary/root execution Role，先 list、再按需 read 专属上下文，并在完成前
遵循该 Role 声明的 Publication。

## automatic Task

1. 人或 Agent 先预览 `root_key + tasks`，再把一件完整工作提交为 Work 中的 Task DAG；Root 是最终
   集成与整体验收的唯一汇点，OC 不另存事项或成员关系。
2. OC 完整创建全部 Task、依赖和 brief 后才整批发布。依赖完成、状态为 ready、材料已发布的 automatic Task
   进入可领队列；Work 提交一条 `work.dispatch.available` Message，经通知适配器送到能接收唤醒的 Agent。
3. Agent 在 `work/claim` 里调用 `next-task`，Work 选出一条它可执行的 Task 并发放租约：一次性令牌、
   执行描述、Holder 指令，以及刚按直接依赖重算的 `inherited.md`。每个 Task 同时至多一份未结束的租约。
4. Agent 按执行描述读取 Task Context、维护 `notes.md`，至少每个 `report_every_seconds` 调一次
   `report-progress` 续租，并从返回值得到人的当前指令（continue / pause / wait / stop）。需要人决定时调
   `ask-human`，租约进入等待，人回答前不会因超时被回收。
5. Agent 经 Publication 写 `findings.md` 与 `acceptance.md` 后调用 `submit-task`；只有持有效租约且证据
   通过（非空 findings、`OC-ACCEPTANCE: PASS`）才能把自动 Task 标 done。做不下去时 `release-task`。
6. 租约到期未续，Task 回到可领队列；连续 3 次过期后 Task 阻塞并通知人。上游 `findings.md` 沿直接依赖
   编译到下游 `inherited.md`。

OC 进程内只有一个后台循环（`dispatch_sweeper`）：回收过期租约，并在 Task 长时间无人领取时提醒人。
它不启动任何 Agent。完整合同见 [`../20-modules/work.md`](../20-modules/work.md)。

## 外部 Agent

常驻或按需 Agent 都从自身运行环境主动连接 OC。模型、会话、对话记录、Workspace、MCP、Connector
与凭据归 Agent；OC 只认证 principal，披露被授权的 Role，保存业务事实、租约、进展时间线与结果证据。
Agent 用 `register-agent` 声明自己服务哪些项目和唤醒方式（events、provider、channel、session、
heartbeat、human）；heartbeat 是 Agent 自己的定时任务定期调用 `next-task`。Agent 上的定时任务与触发器
由 Agent 运行，OC 只登记它们上报的定义与运行记录，不运行、不触发。

共同不变量：跨系统只保存 opaque ref，失败关闭，cache/snapshot/日志不冒充 authority。

代码锚点：`oc_app/modules/work/application/service.py:1`、
`oc_app/modules/work/application/leases.py:1`、`oc_app/modules/work/policies/task_lease.py:1`、
`oc_app/modules/project/adapters/task_context_storage.py:1`、
`oc_app/hosts/service/dispatch_sweeper.py:1`、`oc_app/modules/resident/application/service.py:1`。
