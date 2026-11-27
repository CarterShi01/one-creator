---
id: "0139"
title: "Root Task 是 Kanboard 原生依赖 DAG 的唯一汇点"
status: superseded
date: 2026-09-06
decision: "一次完整事项直接表示为同一 Project Kanboard 中的一组 Task 与 blocks/is blocked by 依赖边；负责最终集成和整体验收的唯一汇点 Task 是 Root Task。事项成员是 Root Task 的传递上游闭包，运行期只从原生依赖边推导，不保存 root_task_id，不创建 child-of 归属边、WorkItem、事项板或 Swimlane authority。"
why: "OC 已经用 Kanboard 承担 Task、状态列和依赖链接；再保存 root_task_id 或 child-of 会复制同一个结构事实，并产生与依赖图漂移的第二套归属。唯一汇点既能表达一件事的收口和整体验收，又能让规划、上下文交接、自动消费和 Cockpit DAG 共用同一张原生图。"
design_refs: [modules, interfaces, runtime]
deciders: [founder, architect]
tags: [work, task, kanboard, dag, planning, cockpit]
depends_on: ["0119", "0126"]
superseded_by: "0176"
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0176](0176-shared-context-space-stable-affairs-and-owner-methods.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0134. Root Task 是 Kanboard 原生依赖 DAG 的唯一汇点

## 决策

一个 OC Project 继续只对应一个 Kanboard Project：`<project>/_work`。其中每个节点都是普通
Kanboard Task，每条业务依赖都只使用原生 `blocks / is blocked by` Task Link。

```text
前置 Task ──blocks──> 后续 Task ──blocks──> Root Task
                                              最终集成与整体验收
```

- Root Task 是没有下游 Task 的唯一汇点，不是规划的第一张卡。
- Root Task 的全部传递上游依赖，加上 Root 自身，构成这一件完整事项的 DAG。
- 单 Task 事项以自身为 Root。
- 新规划必须显式提交 `root_key`，并保证所有计划 Task 最终都汇入它。
- 运行期不信任规划元数据；每次读取均从 Kanboard 依赖边推导 Root 和成员。
- 人工链接若让一个 Task 同时通向多个 Root，Cockpit 显示为“跨 DAG 前置”，从该 Task 打开
  完整 DAG 时拒绝猜测；用户可以选择具体 Root 或修复链接。

## 不采用

- 不恢复 WorkItem 对象或 `member_task_refs`。
- 不保存 `root_task_id` / `oc_root_task_id`。
- 不同时写 `child-of` 和 `is blocked by` 两类链接。
- 不为每件事创建 Kanboard Project、Swimlane 或另一块虚拟 Board。
- 不使用 Kanboard Subtask 表示可独立派发的工作节点。

这些机制都会让 OC 重新拥有一份 Kanboard 已经拥有的 Task 归属或生命周期事实。

## 提交与自动执行

`validate-plan` 接受 `root_key + tasks`，拒绝环、多汇点、悬空依赖和错误 Root。`commit-plan`
按拓扑顺序幂等创建 Task、Context brief 与依赖边；全部完成后才从 Root 向上游发布 automatic
Task 的 `materials_committed`。因此最先可运行的源 Task 不会看到半张 DAG。

Task Context 继续属于各 Task。下游开始前只沿直接 `is blocked by` 边，把上游 `findings.md`
确定性编译进自己的 `inherited.md`，不增加 mailbox 或事项级共享 Context authority。

## Cockpit

“任务看板”只投影 Root Task，一张卡代表一件完整事项；每列独立分页且在分页前筛选 Root。“执行 DAG”
才展示该 Root 上游闭包中的具体 Task。Project 内任务页复用同一 Root-only 看板。Root 详情聚焦目标与整体
状态，DAG 节点详情聚焦依赖、Context 和运行现场；DAG 按真实入口返回全局或 Project 任务看板。

## 兼容

历史 `oc_root_task_id` 元数据停止读取和写入，保留在 Provider 中也不再影响行为。历史依赖图若
已有唯一汇点会自然工作；多汇点图保持为多个 Root，OC 不静默创造或改写生产 Task。
