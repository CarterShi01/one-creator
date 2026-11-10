---
id: "0126"
title: "Project work 收敛为 Kanboard Task、Omnigent Hand、Prefect Attempt"
status: superseded
date: 2026-08-30
deciders: [founder]
tags: [work, kanboard, omnigent, prefect, simplification]
decision: "新工作链路只保留三个权威对象：Kanboard Task/DAG、Omnigent Agent/Host/Session、Prefect Flow Run；OC 只做认证、用例校验和引用关联。WorkItem/WorkPlan/Execution/Runner 进入迁移兼容期，不再被新 Task 路径调用。"
superseded_by: "0154"
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0154](0154-agents-pull-work-under-a-lease-and-omnigent-exits.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

> 2026-11-10 由 [ADR 0154](0154-agents-pull-work-under-a-lease-and-omnigent-exits.md) 取代：Omnigent 与 Prefect 已删除，自动 Task 由 Agent 经 MCP 持租约领取；OC 不运行自动化。

# ADR 0126 · 三个开源权威，一条薄链路

## 原始目的

在多机器节点上拆分和执行任务；短任务保持简单，长链路或跨节点任务用看板和 DAG
观察；Hand 集中管理；有 Ready Task 时自动唤起合适的 Hand。

## 权威边界

| 系统 | 唯一负责 | 明确不负责 |
|---|---|---|
| Kanboard | Project Task、人工可见生命周期、Task 依赖 DAG | Session、重试、Host 在线状态 |
| Omnigent | Agent（Hand）、Host、Harness、Session、Workbench/HITL | 业务 Task/DAG、Prefect 重试 |
| Prefect | 一次自动化尝试、调度、并发、重试、暂停/恢复 | 业务 DAG、Task/Session 真相 |
| OC App | Project 鉴权、领域约束、三方引用 join | 复制上述三者的状态机 |

因此系统中只允许一张业务 DAG：`<project>/_work` 的 Kanboard Task link。Prefect
每个 Flow Run 只执行一个 Ready Task turn，不能再造第二张业务 DAG。

## 渐进落地

1. Project 自动对应 Kanboard `<project>/_work`；Ready 由依赖全部 Done 推导。Cockpit
   Project 页直接创建、移动、归档 Task，编辑依赖并查看 DAG。
2. Task 通过 `task_session_binding` 关联 Omnigent Session；OC 不保存 transcript、文件、
   terminal、绝对路径或 Session 状态。
3. `oc-work-automation` 扫描 automatic Ready Task，以 Prefect 幂等 Flow Run 唤起
   Omnigent Agent。HITL 时 Task→Blocked、Prefect→Paused；Workbench 处理后 reconciler
   恢复。多机器 placement 由部署配置把逻辑 selector 映射到 Host/workspace。

## 兼容和删除闸

旧 `workitem`、`work_plan`、`execution`、`hands/runner` 当前只服务迁移前数据。新路径有
AST 回归闸，禁止导入它们。删除旧代码必须等到：

- Cockpit 全局 Work 页和命令正文不再调用旧工具；
- 旧 WorkItem/board 数据完成只读导出或明确废弃；
- `oc-runner-hermes` 连续一个观察窗口无 claim；
- 旧 HTTP/Contexture 调用计数为零；
- 再单独执行 schema/table/data 删除，不与代码切流混在一次发布中。

本 ADR supersede `docs/design/20-modules/work.md` 中“新工作仍先建 WorkItem”的默认链路；
旧 ADR 作为历史决策保留，不物理删除。
