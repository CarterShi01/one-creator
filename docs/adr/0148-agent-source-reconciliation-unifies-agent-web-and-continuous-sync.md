---
id: "0148"
title: "Source Reconciliation 统一 Agent、Web 与持续上下文更新"
status: accepted
date: 2026-11-05
decision: "新增 Reconciliation owner Module，把当前 Session、Agent 历史、上传会话与持续同步统一为 source selector + scope + SyncBinding；Schedule 只作为受治理结果或 Binding trigger。Agent MCP、Web/BFF 和后台触发器只作为薄 adapter 调用同一 Application API。全量与增量仅是 Coverage 范围差异；业务结果仍由 Project、Team、Schedule 各自拥有。"
why: "Project Adoption、/learn、Team Learning 与各页面分别建立了来源读取、去重、任务和定时语义，无法表达跨 Agent 的长期覆盖，也会让 Agent 与 Web 长成两套操作。现有 Adoption 的冻结计划、双水位、幂等 receipt 和 saga 是正确内核，但单 Project/必绑定边界过窄；应泛化而不是叠加新的 importer 或学习任务。"
design_refs: [modules, portfolio, governance, knowledge, mcp, agent-adapters, integrations, authorities, cockpit]
deciders: [founder, architect]
tags: [reconciliation, agent, session, sync, coverage, cockpit, schedule, team, simplification]
project: "one-creator"
related_to: ["0021", "0093", "0116", "0130", "0142", "0143", "0146"]
---

# 0148. Source Reconciliation 统一 Agent、Web 与持续上下文更新

> **一句话（Y-statement）**：在 Session Adoption、主动学习、后台 Team Learning、上传和 Agent 管理各自
> 尝试消费同一批历史的情况下，我们决定新增唯一的 `Reconciliation` owner Module，让所有入口共享一套
> Scope、Coverage、计划、审查、幂等提交和持续 Binding；以减少产品词汇和重复状态机，接受一次删除旧表、
> 工具、页面与命令别名的数据迁移成本。

## 决策

1. 产品动作只叫“更新到 OC”。不新增面向人的 `/reconcile` 命令；Agent 通过自然语言路由到稳定
   Reconciliation Role；兼容期内 `/learn` 与 `/adopt` 只是同一协议的 preset，不再拥有独立状态机。
2. 新增 `oc_app/modules/reconciliation/`，唯一拥有 `SyncBinding`、`CoverageCheckpoint`、
   `ReconcileRun`、`ReconcilePlan` 与 `OperationReceipt`。
3. Agent MCP、Cockpit Web/BFF、onboarding/upload 和 Schedule/event 都是薄 adapter。它们提交同一
   `RequestReconciliation`、`DecideReconciliation`、`PutSyncBinding` 与 `SetSyncBindingState` Command；
   不在入口侧编排 `stage/apply/finalize`。
4. Schema 不设 `full|incremental` 或 `cold_start` mode。第一次运行只是 Coverage 为空；全量、增量和时间窗
   分别是 `all_available`、`uncovered` 和显式 Scope。一次性请求使用 ephemeral Binding，持续同步保存同一
   Binding。
5. Reconciliation 只拥有跨来源消费过程。Project、Team、Schedule 继续拥有各自业务对象；Session、Agent、
   transcript 和外部 Schedule 继续由 Provider 拥有。
6. 历史只作为不可信 evidence。Team 的 system prompt 演化只能形成受治理的 Role/Skill/Command/Binding
   draft，经 taskset、评测、决定、apply、Contexture compile 和回滚生效；Agent 不能直接改 live prompt。
7. Schedule Module 拥有 OC trigger 与 Provider job ref。定时器只调用 `reconcile(binding_ref)`；不得复制
   采集、去重或写入逻辑。
8. 内部 instructions 分为极小 Hand 路由核、Contexture Role/Skill playbook 与无 Tool 的 evidence compiler。
   Prompt 代码化、版本化并经 fixtures/eval/canary 发布；Application 而不是 Prompt 拥有 saga、重试、CAS、
   Coverage 和 receipt。历史 evidence 永远不能进入 privileged instructions。

## 对存量决策的修订

- **ADR 0093**：保留 `/do`、`/next`、操作预算和双面同源原则；撤销“`/learn` 永久保留且命令必须恰好
  四个”的成员闭集。新的封顶规则是“不因领域动作增加 slash command”。`/learn` 与 `/adopt` 仅作为
  Reconciliation 的兼容 preset；是否删除由真实调用观测另行裁决，不再预设一个 release 后强删。
- **ADR 0116**：保留“workflow 不是一级模型、流程经验归 Team Skill”；把“经 `/learn` 直接读取 Session”
  改成“Reconciliation 产出 Team draft，再走既有决定/apply”。
- **ADR 0130**：保留 Contexture-first、固定 revision Provider、reviewed taskset、评测闸和禁止 auto-adopt；
  Reconciliation 负责 source acquisition/Coverage，Schedule 负责 trigger/provider job，TeamRoutine 只表达
  固定 reviewed taskset 的优化配置，不再拥有来源 cursor。
- **Project Adoption**：冻结 plan digest、candidate/committed Coverage、receipt、saga 与 finalizer 已泛化进
  Reconciliation；公开 Role、Application 装配和展示入口删除。旧 Module/表暂以只读恢复资产保留，确认生产
  存量已迁移或为空后再物理删除；不得接受新流量或双写。

## 后果

- 好：Agent 说一句话与用户在网页点击得到同一 run、同一 exact diff、同一 receipt；入口切换不会分叉。
- 好：冷启动与长期同步不再是两套产品，上传也只是一个 Source Adapter。
- 好：Team 回到候选治理与能力演化，Schedule 回到触发治理，Agent 管理页成为来源关系管理面。
- 代价：必须在部署前审计 Project Adoption 与 Team Learning 存量；有数据则迁移/导出，无数据则记录零存量
  receipt。旧公开读写路径已经切断，兼容资产不得长期双写。
- 代价：各 Host/Client 必须提供经过认证的 Current Context Envelope，不能让模型猜 Session id。
- 风险：若只共用数据库却让 MCP 与 BFF 各自编排 saga，仍会形成两套语义；Application API 是发布 Gate。
- 风险：若把 task playbook 复制进每个 Agent bundle，或让 evidence 与 system instructions 混在同一消息，
  会重新产生版本漂移和 prompt injection 面；极小 kernel 与 typed envelope 是发布 Gate。

详细产品、领域模型、接口和迁移 Gate 见
[`../briefs/agent-source-reconciliation-terminal-spec-and-plan.md`](../briefs/agent-source-reconciliation-terminal-spec-and-plan.md)。
