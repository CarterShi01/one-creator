---
id: "0136"
title: "Memory 以 scope 和 trust 同时承载 Task 执行记录与长期记忆"
status: accepted
date: 2026-09-07
decision: "Task Context 正文归 Memory，以 memory://project/<project>/tasks/<task>/context 稳定寻址；Work 只拥有生命周期和 DAG 编译规则。"
why: "Kanboard 适合 Task 元状态而不适合 Markdown 长正文；把短期与长期正文都放在 Memory 可统一查看和存储，同时用 scope/path/trust 保留清晰的可信度边界。"
design_refs: [10-application/context, 20-modules/work, 20-modules/knowledge, 60-data/authorities, 30-interfaces/cockpit]
deciders: [founder, architect]
related_to: ["0134"]
---

# 0136. Memory 以 scope 和 trust 同时承载 Task 执行记录与长期记忆

> **一句话**：在恢复多 Task 自动协作 Context 时，我们决定让 Memory 同时拥有 Task 范围执行记录和长期
> 记忆正文，用 URI 路径、scope 与 trust 区分，而不把长文放进 Kanboard 或创建新的 Context authority。

## 为什么 / 取舍

旧 Card 协议真正有价值的是 `brief → inherited → findings → acceptance` 的确定性交接，而不是 Card 或
mailbox 实体。Kanboard 已经提供原生 Task/DAG；Memory 已经提供中心 Markdown/Git、授权和按需读取。
因此 Work 沿原生依赖编译文档，Memory 存正文，Root 只新增整件事的 `spec.md`。

代价是 `memory://` 不能再被粗略解释为“必然长期可信”；任何消费者都必须读取 scope/trust，而不能只看 scheme。

## 后果

- Task Context URI 不含派生 Root id，DAG 修复后仍稳定。
- Task 归档不删除材料；Cockpit 可按 Project → Root → Task → Document 追溯。
- 向 Project 长期知识提升必须显式筛选并保留来源 ref。
