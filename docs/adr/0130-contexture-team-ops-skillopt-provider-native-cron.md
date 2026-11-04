---
id: "0130"
title: "Team Ops 保持 Contexture-first；SkillOpt-Sleep 以受限 MCP 接入并复用原生 cron"
status: accepted
date: 2026-08-31
decision: "Team 的运营入口是 Contexture team/ops 元 Role；Agent、Cockpit 与系统日程复用同一 TeamOpsApplication。第一期只接入固定 revision 的 SkillOpt-Sleep，包装为 allowlisted internal MCP；只允许评测、暂存、历史与日程操作，不暴露 adopt/auto-adopt。物理调度直接复用 SkillOpt-Sleep 自带 cron，OC 的 TeamRoutine 只保存所有权、参数、权限上限和状态投影。/learn 主动学习线路保留，旧 oc-learning-report 周报线路删除。"
why: "Contexture 类声明已经是 Team 本体，再建 Team Blueprint 或通用工作流会产生第二模型。OC 的原则是拼装成熟组件而不是重写算法与调度器；同时外部自进化组件不能获得修改 Team 声明的隐式权力。最小边界是在 MCP adapter 中收窄上游能力，在 application use case 中统一身份、证据、候选和审核。"
design_refs: [capabilities, modules, cockpit, runtime]
deciders: [founder, architect]
tags: [team, contexture, mcp, skillopt, skill-evolution, cron, governance]
project: "one-creator"
supersedes: ["0121"]
superseded_by: null
depends_on: ["0125"]
related_to: ["0059", "0116"]
---

# 0130. Team Ops 保持 Contexture-first；SkillOpt-Sleep 以受限 MCP 接入并复用原生 cron

> **2026-11-04 边界修订：** [ADR 0148](0148-agent-source-reconciliation-unifies-agent-web-and-continuous-sync.md)
> 保留 Contexture-first、SkillOpt Provider、reviewed taskset 与人工治理闸；Session acquisition/Coverage 归
> Reconciliation，触发与 Provider job 治理归 Schedule。`/learn` 仅作迁移 preset，TeamRoutine 不再拥有来源
> cursor；本文所称原生 cron 只可作为 Schedule 管理的 Provider mechanism。

## 决策

1. Team 的唯一结构事实继续是 Contexture `Role / Skill / Tool` 声明。`team/ops` 是系统内部元 Role，
   不可派工、没有 Hand；其子 Role 固定按职责渐进披露为 `inspect / discover / develop / govern / operate`。
2. 三种调度入口共享一套 use case：Agent 调用 Contexture Tool；人通过 Cockpit/HTTP；系统由 Provider
   原生日程触发。入口不各自实现业务逻辑。
3. 第一期 Provider 只接入 Microsoft SkillOpt-Sleep，revision 固定为
   `db46cd9ae7ce12f1dbd73c945185816aa738751d`。OC 自己的 MCP Server 只暴露：
   `evolve_skill / skill_history / schedule_skill / unschedule_skill`。
4. `adopt` 与 `auto-adopt` 不进入 MCP allowlist。目标 Skill 完整复制到 Provider Home 的隔离工作区；
   Provider 只写 staging。通过 gate 的结果仍必须由人先 `promote-run` 成 Team draft，再 Decision，最后
   才可能经 PR/apply 修改声明。
5. Taskset 必须显式标记 `reviewed=true`；未审 Session/transcript 不直接交给 Provider。RunReceipt 统一
   表示人工和 cron 运行，保存 Provider、目标、taskset、gate、score、artifact 和来源 routine。
6. 不为 SkillOpt-Sleep 再造 scheduler。`create/disable/restore` 直接调用上游内置 cron；`TeamRoutine`
   只是 OC 对“谁创建、跑什么、用哪份证据、权限上限、当前状态”的治理投影。当前只承诺上游支持的
   daily hour/minute；部署环境没有系统 cron 时必须显示 unavailable 并拒绝创建或恢复。
7. `/learn` 保持人工主动学习入口。旧 `oc-learning-report`、固定 maintenance endpoint、Hermes 周报 job
   和其 freshness receipt 全部退役；新的自动优化结果进入同一 candidate/draft 审核线，不另产一份周报。

## 人类交互

Team 保留四个一级子页：

- **能力全景**：交互式 Contexture Team 树与共享能力图；
- **构建**：导入已审 taskset，发起 SkillOpt 预演或优化；
- **审核**：机器候选、`/learn` drafts 与结构体检；
- **运行**：Provider 状态、原生 cron routines 与统一运行回执。

天/周级后台任务不单独增加 Tab。它们是 Team 运行方式，放在“运行”中；未来跨领域通用调度仍属于
全局 Automation，而不是 Team 再造调度中心。

## 扩展规则

后续 Skill authoring、scanner、behavior eval 或 discovery 组件遵守同一模式：优先使用其 MCP；否则把
CLI/SDK 包成独立 internal MCP；固定版本与许可；按 operation 做 allowlist；Provider 输出 artifact 与
assessment，OC 只做翻译、授权、预算、路由、审计和人工 gate。新组件不必一次全部接入，也不得因接入
而改变 Contexture Team 的对象模型。

## 验收

- Runtime Role Map 能展开 `team/ops` 五个子 Role，Agent 可渐进发现新 Tool。
- Human HTTP 与 Contexture Tool 调用同一个 `TeamOpsApplication`。
- 未审 taskset 被拒绝；真实 SkillOpt mock run 只写 staging，不改 live Skill。
- MCP tools/list 中不存在 adopt；cron 参数中不存在 `--auto-adopt`。
- Candidate 必须显式送审；Decision 不直接 apply。
- Cockpit 四个子页可键盘访问，窄屏无横向溢出，并明确显示 scheduler availability。
