---
doc: design
title: "工作系统：Kanboard Task、Omnigent Hands、Prefect Automation"
status: current
summary: "一个业务 DAG、一个运行资源权威、一个自动化尝试权威；OC 只保留薄关联。"
canon_ref: modules
last_reconciled: "2026-08-30"
owns: [work, hands, automation, workitem, work-plan, execution, workspace]
---

# 工作系统

术语索引：[Hand](../glossary.md#hand)、[Host](../glossary.md#host)、[WorkItem](../glossary.md#workitem)、
[Work Unit](../glossary.md#work-unit)、[authority](../glossary.md#authority)。

当前主链路是：

```text
Project
  └─ Kanboard <project>/_work
       └─ Task + dependency DAG + lifecycle
            ├─ task_session_binding ──> Omnigent Agent/Host/Session
            └─ automation_attempt_binding ──> Prefect Flow Run
```

## Work

`oc_app/modules/work` 是 Kanboard 的薄用例层。Task 状态只有 todo、派生 ready、running、
blocked、done、archived。它校验 Project 权限、依赖存在性、DAG 无环和 CAS revision；不创建
WorkItem、Execution、lease 或本地 Task 表。

## Hands

Omnigent 是 Hand 运行面的权威：Agent 是稳定的 Hand 定义，Host/Harness 表示多机器执行
能力，Session 表示一次对话式工作。`hands/task_sessions` 只存 Task↔Session 引用，所有实时
状态都查询 Omnigent。

## Automation

`automation/prefect_flows.py` 的 dispatcher 只扫描 automatic Ready Task。一个 Prefect Flow
Run 只负责一个 Task turn；Prefect 的 retry/pause/concurrency 不上卷成 Task 状态。Task 完成
直接回写 Kanboard；人工请求在 Omnigent Workbench 解决，reconciler 恢复 Prefect。

## 多机器 placement

Task 只保存逻辑 `host_selector`。部署侧 `OC_AUTOMATION_PLACEMENTS_JSON` 将它解析成 Omnigent
Host ref 与绝对 workspace，因此看板不泄漏或复制机器路径。跨机器并发由 Omnigent Host
能力与 Prefect worker/concurrency 共同承担。

## Workspace

Workspace/Desk 仍是文件边界；Task 可以独立存在，不要求预先创建 OC Work Unit。
需要仓库目录时由 placement 指向 Host 上已声明的 workspace；产物真相留在工作目录或外部
系统，Task 只放链接和摘要评论。

## 迁移兼容

`workitem`、`work_plan`、`execution` 和 `hands/runner` 当前构成迁移兼容链，只服务既有数据。
Cockpit Project 页的 Task 主入口不调用它们，既有 WorkItem 集中显示在“兼容工作项”标签。

代码锚点：`oc_app/modules/work/application/service.py`、`hands/task_sessions/application.py`、
`automation/application.py`、`automation/prefect_flows.py`。
