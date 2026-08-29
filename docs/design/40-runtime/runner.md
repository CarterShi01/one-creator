---
doc: design
title: "自动执行 Runner"
status: current
summary: "Runner 以 Prefect 保持 flow；Omnigent lane 经 Hands 管 Session、经 WorkExecution 管 ordering，并直连运行面观察和 HITL。"
canon_ref: runtime
last_reconciled: "2026-08-29"
owns: [runner]
---

# 自动执行 Runner

术语索引：[Role](../glossary.md#role)、[Host](../glossary.md#host)、[principal](../glossary.md#principal)、[authority](../glossary.md#authority)、[WorkItem](../glossary.md#workitem)。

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
5. 在 Prefect flow 中驱动 ACP compatibility lane 或 Omnigent Session Driver；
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

M8 切流按 Project 决定，不修改整个 Runner 的全局 driver：`session_provider=omnigent` 时只有
`hands.projects` 闭集使用同 executor 的 Omnigent lane，其余 Project 继续走 ACP；
`session_provider=acp-gateway` 强制全部使用 ACP。混合运行时，Runner 的 Activity heartbeat 只声明
ACP Project；canary Project 由 linked Omnigent Host 投影，二者不双写。canary Runtime 故障只阻断自己的
pre-claim，不把稳定 Project 的 ACP capacity 标红。

Omnigent lane 中，Runner 用 Machine credential 调 OC `hands/create-managed-session`、interrupt 和业务
signal；用独立的 Omnigent OAuth credential 直连 snapshot/SSE/items/elicitation。两套 bearer 不互换。
Prefect checkpoint 保存 binding/session ref 与 stable request id，不复制 transcript。官方 OAuth device grant
的 `sessions` scope 是生产首选；静态 token 只作 canary compatibility。

Omnigent Agent 不是绕过 Card tool policy 的理由。默认 `agent_mode=session-bundle`：WorkExecution 编译
ExecutionGrant，Hands 每次从
authoritative WorkItem、Card、Role 与显式 Host↔Machine link 编译一个确定性 Agent bundle。Provider 使用固定
上游公开 multipart API，在同一个 DB transaction 中创建空 Session 与 session-scoped Agent；随后先回读
`/v1/sessions/{id}/agent` 和 `/agent/contents`，逐字节校验 id/version/harness、原始 tar SHA-256、semantic
AgentSpec revision、policy revision 与强 sandbox，才向 Runner 返回 binding。Runner 在 Host launch 和首条消息
前按 binding receipt 再验一次，避免 OC 返回后被篡改。固定版本 native coding Harness 无法真实实现
`shell=false`，compiler 会拒绝这种 WorkItem policy；相应 Card 留在 ACP 或换可证明 Harness。

Runner 随后直连公开 Host launch API 绑定声明的 runtime workspace，并直连 events API 发首条任务消息。因为
固定 event API 没有 client idempotency key，Prefect checkpoint 在发送前写入 message digest 与
`dispatching` fence；恢复时只接受 transcript 中唯一且正文完全相同的 user item。响应丢失可收养已经落库的
item；checkpoint 已落而 transcript 为空则 block，不自动重投。这样保证未知窗口不重复执行，但不冒充
exactly-once。

切 Project 前运行 `oc run canary-preflight --out <receipt.json>`。该命令只读配置和 Omnigent public API，
不 heartbeat、不 claim、不创建 Session；receipt 只保留 Project/driver、Agent/Host/Harness 引用、AgentSpec/
bundle/policy digest、readiness 和固定 `acp-gateway` 回滚值，不写 server URL、credential、workspace 或 policy
正文。

人工 Workbench 的共享 template 使用官方 `omnigent server --agent` 注册；兼容 lane 使用
`agent_mode=registered-agent`。自动生产 Session 的 policy 证明来自 OC 编译并直接上传的 session-scoped
bundle；该路径不改上游源码，也没有共享 Agent version 竞态。OC Provider create credential 和
Runner data-plane grant 必须属于同一个 Omnigent automation principal，或存在显式 ACL grant；“token 不同”
不等于“principal 必须不同”。

## 4. 恢复

Runner 崩溃后由 Prefect/lease 政策决定恢复。已有 binding 复用同一 Provider Session；snapshot 重建现场，
SSE 只作 wake-up，不能当无限 replay。连续多个 elicitation 都执行 block → suspend → request-id 校验 →
resume。未确认结果不得推测完成，应该保持 unknown/running 到期或显式 block。

## 5. 多 Session 编排

可选 `hands.orchestration` 把一张 Card 展开为 developer → reviewer → fixer → reviewer 的独立 Session
序列。每个 attempt 都有自己的 binding 和 Provider Session；Prefect checkpoint 持有活动 cursor、重试状态和
短期 summary，Omnigent 持有 transcript/terminal/files，OC `WorkExecutionOrchestration` 只持有 Role 顺序、
binding parent edge、outcome 与 evidence SHA-256。Session 技术重试不会覆盖既有证据，也不会额外消耗 fixer
business round。

reviewer 必须返回严格 JSON 决策，并使用由 OC App 从 WorkItem policy 重编译、校验 revision 的只读
session-scoped AgentSpec；Runner 只能请求收窄 filesystem ceiling，不能扩大权限。其 `accepted` 只关闭 Card
执行阶段并把 ledger 标为 `review-accepted`，
不等于 WorkItem 验收。WorkItem 进入 `workitem-accepted` 仍要求独立 `record://` acceptance receipt。该能力
默认关闭；停用后单 Session Omnigent lane 不受影响。

成本和 token 归因通过 `work-execution/orchestration-usage` 做 live join：OC 以每个 step 的 binding 读取 Omnigent
usage，再投影到 WorkItem/Project；只返回数值和 coverage，不把 usage 或 raw model id 保存进 ordering ledger。
任何 Session 未定价时必须显示 incomplete pricing，不能把缺失成本当作零。

retention 默认 `keep`；可选 `archive-release` 按 binding archive Provider Session、release OC relationship，
最后 release orchestration。每一步都进入 Prefect checkpoint；恢复只继续未完成控制，不重跑已完成 Session。

代码锚点：`hands/runner/oc_runner/cli.py:1`、`hands/runner/oc_runner/prefect_flow.py:1`、
`hands/runner/oc_runner/driver.py:1`、`hands/runner/oc_runner/workspace.py:1`、
`hands/runner/oc_runner/execution_orchestration.py:1`、`oc_app/machine_api/runner.py:22`。
