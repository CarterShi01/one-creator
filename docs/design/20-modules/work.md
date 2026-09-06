---
doc: design
title: "工作系统：Kanboard Task、Omnigent Hands、Prefect Automation"
status: current
summary: "一个业务 DAG、一个运行资源权威、一个自动化尝试权威；OC 只保留薄关联。"
canon_ref: modules
last_reconciled: "2026-09-05"
owns: [work, hands, automation, workspace]
---

# 工作系统

术语索引：[Hand](../glossary.md#hand)、[Host](../glossary.md#host)、
[authority](../glossary.md#authority)、[Role](../glossary.md#role)。

当前主链路是：

```text
Project
  └─ Kanboard <project>/_work
       └─ Task + dependency DAG + lifecycle
            ├─ context ──> Storage-backed private Task documents
            ├─ task_session_binding ──> Omnigent Agent/Host/Session
            └─ automation_attempt_binding ──> Prefect Flow Run
```

## Work

`oc_app/modules/work` 是 Kanboard 的薄用例层。Task 状态只有 todo、派生 ready、running、
blocked、done、archived。它校验 Project 权限、依赖存在性、DAG 无环和 CAS revision；不创建
本地 Task 表、平行状态机或租约。
Kanboard 的 `ready` 只表示依赖已满足。automatic Task 创建时先保存不可派发元数据，`brief.md` 成功写入后
再发布 `materials_committed`；dispatcher 的 `ready_tasks` 只返回材料完整的 automatic Task。automatic Task
的 done 只允许中心 Automation Worker 在 Context 证据检查后写入，普通看板动作不能绕过该检查。

`work/context` 是 Work 的子 Role。它由 Task ref 推导存储地址，只保存执行所需的私有文档与 handoff；
open 只披露入口，list 只返回元数据，read 才读取选定正文。它不复制 Task 字段，也不产生第二生命周期。
`brief.md` 固定任务契约；`inherited.md` 在 Session 创建前由直接依赖的 `findings.md` 确定性重算；
`notes.md`、`findings.md` 与 `acceptance.md` 分别承担续做、跨 Task 发现和验收证据。这个编译动作只沿
Kanboard 现有依赖边读取现有 Context，不建立第二张图或新的 mailbox authority。

## Hands

Omnigent 是 Hand 运行面的权威：Agent 是稳定的 Hand 定义，Host/Harness 表示多机器执行
能力，Session 表示一次对话式工作。`hands/task_sessions` 只存 Task↔Session 引用，所有实时
状态都查询 Omnigent。
Session 创建与首条消息投递通过稳定 intent 与 delivery marker 分别恢复；TaskSession binding 只在投递已确认后建立。

## Automation

`automation/prefect_flows.py` 的 dispatcher 只扫描 automatic Ready Task。一个 Prefect Flow
Run 只负责一个 Task turn；Prefect 的 retry/pause/concurrency 不上卷成 Task 状态。Task 完成
直接回写 Kanboard；人工请求在 Omnigent Workbench 解决，reconciler 恢复 Prefect。
Attempt binding 另外记录本次业务 outcome 与原因，使 blocked/succeeded 不依赖 Prefect 引擎状态解释。

## 多机器 placement

Task 不保存 Machine、Host、Runner、Agent 或路径，也不要求 Team Profile。Project 的唯一已确认
`ProjectWorkspace` 决定 Machine；`ProjectAutomationPolicy` 的默认 `AutomationRunner` 决定 registered
Agent；Machine 的 HostLink 决定 Omnigent Host。旧 Task 的 assignee/Hand 快照仍可沿兼容路径解析，
但不再是自动执行前提。任一运行环节未确认或不可用都失败关闭。跨机器并发由中心 Prefect Worker、
Runner concurrency 与 Omnigent Host 能力共同承担。
派发时会实时重查 Host online 与 harness readiness；运行中心的展示缓存不参与准入。

## Workspace

Workspace/Desk 仍是个人文件边界；Task 可以独立存在，自己的 Context 由 Task 子 Role 按需提供。
需要仓库目录时由 ProjectWorkspace 指向 Host 上已验证的 workspace；产物真相留在工作目录或外部
系统，Task 只放链接和摘要评论。

## 单一模型约束

运行面只包含 Kanboard Task/DAG、Task Context、Omnigent Session、Prefect Attempt 和两张引用绑定表。
Task Context 是 Task 的内部子能力，不拥有业务状态或调度权。运行代码不得增加平行 Task 表、第二 DAG、
Session 镜像或机器 claim 协议。

代码锚点：`oc_app/modules/work/application/service.py`、`oc_app/modules/work/context_storage.py`、
`hands/task_sessions/application.py`、`automation/application.py`、`automation/prefect_flows.py`。
