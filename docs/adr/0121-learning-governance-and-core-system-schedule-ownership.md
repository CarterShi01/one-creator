---
id: "0121"
title: "学习终态走显式 DraftDecision；核心机系统 schedule 归 Operations 声明"
status: superseded
date: 2026-08-27
decision: "退役没有生产者的 weekly reflux pending/WorkItem cron；把 /learn → Memory 或 Team Draft → 人审 → PR/apply 固定为学习沉淀主链。学习周报只做当前 DraftDecision、Contexture Team 声明、usage ledger 与 Provider metadata 的可观测读模。核心系统 cron 只提供时钟并调用固定 maintenance contract。核心机系统 schedule 在 ops/schedules/hermes 声明并 reconcile 到 Provider Home，不由 Distribution 拥有。"
why: "Contexture/Team 迁移后，旧 pending 已无生产者，team-builder Profile 与旧 draft 工具名均不存在；周报仍扫描退役 team 目录和 Provider Home，usage sweep 与 heartbeat 也停在旧路径。给脚本换路径或给 Hermes founder token 只能把失败后移。学习真相必须回到当前 Team DraftDecision 与声明，Provider Home 必须经窄 API 解释，而核心机部署期望属于 Operations。"
design_refs: [flows, runtime, integrations]
deciders: [founder, architect]
tags: [learning, team-draft, hermes, schedule, operations, provider-boundary]
project: "one-creator"
supersedes: ["0056"]
superseded_by: "0130"
depends_on: ["0116", "0120"]
related_to: ["0021", "0053", "0059"]
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0130](0130-contexture-team-ops-skillopt-provider-native-cron.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0121. 学习终态走显式 DraftDecision；核心机系统 schedule 归 Operations 声明

> **演化说明（ADR 0125）**：本文关于学习主链、maintenance credential、Provider Home 和宿主 heartbeat
> 的结论继续有效；第 5 条的文件 ownership 已细化为 Hermes 拥有 system job canonical declarations，Ops
> 选择目标环境并执行 reconcile。
>
> **已由 ADR 0130 取代**：`/learn` 主链继续有效；`oc-learning-report`、maintenance credential/endpoint
> 与周报 freshness heartbeat 已删除。新的自动 Skill 优化通过 Team Ops Provider 候选与人工审核闭环。

## 决策

1. 学习沉淀主链是 `/learn` 人工策展：项目材料进入 Memory，Team 变更进入 DraftDecision；approve
   只授权后续 PR/apply，不在运行时直接改 Contexture 声明。
2. `oc-reflux-reflect` 当前实现退役。旧 `ledger.reflux/pending.md` 没有生产者，producer 又引用不存在的
   `team-builder` 和旧工具名；在定义新的 `LearningCandidate` 输入之前，不保留空转的周期自动提炼。
3. `oc-learning-report` 保留为观测件，不是控制件。它联邦读取当前 Team drafts、已编译 skill 声明、
   OC usage ledger 和 Hermes Provider metadata，并留下 freshness receipt。
4. Hermes 原生 cron 只拥有物理时钟。内部报告通过带机器 key 的固定 maintenance endpoint 回到 OC App，
   不借用交互链的 founder credential，也不挂 OC Storage。Resident Hermes 的外部交互链仍以 founder
   operator credential 连接 OC App，这是终态职责，不属于 cron 的维护权限。
5. 核心机固定系统任务是部署期望，归 `ops/schedules/hermes/jobs.json`；reconciler 安装 wrapper 并更新
   Provider-native job。Distribution 只交付可移植 Hand 能力，不承担核心机器运营声明。
6. learning heartbeat 继续放在宿主 cron，以避免与被监视的 Hermes 调度器同故障域；它检查 usage sweep
   与 learning report receipt 新鲜度，不再检查已退役的 pending/reflect_run。

## 后果

- 学习闭环不再有“人工 `/learn`”与“旧 weekly reflux”两套候选协议。
- 周报的零值表示当前 DraftDecision/声明事实，而不是旧埋点无人写造成的假零。
- Provider Home 的 native usage shape 被限制在 metadata API 内，OC App adapter 不再直接扫描。
- 若未来恢复自动学习，必须先新增显式、可审计的 `LearningCandidate` use case、真实存在的治理角色和
  Runner policy；不能靠扫描聊天或复活旧 pending 文件。

## 验收

- `/learn` 使用当前 `team/ops/govern/create-draft` 参数合同且不引用退役路径。
- Hermes system schedule reconcile 后只有 `idea-top3-lark` 与 `oc-learning-report` active，旧 reflux paused。
- 核心 schedule manifest 的 wall-clock 时区固定为 `Asia/Shanghai`，不再隐式继承镜像的 UTC。
- usage sweep 在 OC App 内写 Storage，并从 Hermes Provider API 获取 metadata。
- maintenance endpoint 拒绝错误机器 key；学习报告成功留下 Notebook、Lark 与 freshness receipt。
- 宿主 heartbeat 在 Hermes 停止时仍能独立运行并报告陈旧状态。
