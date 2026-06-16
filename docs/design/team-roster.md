---
doc: design
title: "团队 — team-as-code(roster→profile)+ 概念对齐 + agent-ops 全生命链路"
adrs: ["0007", "0024", "0025"]
last_reconciled: "2026-06-16"
---

# 团队(team-as-code)

> 当前状态。team = 一支 **as-code 声明、可移植、一条命令重建**的 agent 天团;`team/` 是蓝图,`hermes-home/profiles/` 是实例。
> 操作细节与花名册全景见 [`../../team/README.md`](../../team/README.md);决策史:ADR 0007(统一能力模型)、0024(profile 单轴 + 项目级)、0025(agent-ops)。

## 三层概念(与业界对齐)
| 层 | 本仓的词 | 业界对应 |
|---|---|---|
| **L3 编排** | **team**(roster 全体 + cto 编排 + kanban) | crew · squad · orchestrator-workers · agent-graph |
| **L2 代理/角色** | **profile** ★(第一公民) | **Agent** · subagent(CC) · profile(Hermes) · AgentCard(A2A) · CrewAI Agent |
| **L1 能力/工具** | **skills / mcp / plugins** | tool · skill(SKILL.md) · MCP · function |

- **profile = 业界 L2 Agent**(详对照表见 team/README.md 概念对齐节)。skill/mcp 是 profile 的**装备**(L1),随 profile 走,**不独立 scope**(ADR 0024)。
- **OC 独有第四维 = `hand`**(运行时解耦):同一逻辑 agent 物化成 Hermes profile 或 CC subagent;可移植标准对齐 A2A AgentCard。这是"不锁执行层"的来源。
- **项目级 profile**:roster 打 `project: <slug>` → 只对该项目部署(projector 按活动 slug 过滤+prune);缺省=全局。首例 `ruthless-vc@idea-factory`。

## 蓝图→实例的管线(单一真相源 = roster)
```
team/roster.yaml(角色 + 能力分配 + 边界=description 路由面)+ roles/<role>.md(SOUL)
   │ gen-profiles.py        物化分发样板
   ▼ team/.gen/profiles/<role>/(SOUL+config+distribution+skills)
   │ install-team.sh         单向 git→机器
   ▼ hermes-home/profiles/<role>(运行实例;chat 可选)      ← L2 在大脑
   │ project.sh cc --apply   项目感知投影
   ▼ ~/.claude/agents/<role>.md(CC subagent;按活动项目 prune)  ← L2 在手
```
skill/mcp/plugin 各有 registry(`skills/`·`tools.yaml`·`bridge/plugins.yaml`),roster 按 slug 分配(零重复)。

## agent-ops — 团队管理的对话入口(ADR 0025)
团队管理本身也是一个 **profile**(不是散脚本):`agent-ops`(meta/hand:none + terminal/file,在容器内跑)。创始人跟它 chat,它照 `team-ops-lifecycle` skill 把全链路落到 as-code 并部署 —— **串既有工具,不重写**:

| 站 | 工具 |
|---|---|
| 搜内部 / 推荐 | `advisor.py advise/list/show`(能力图谱;chief-consultant 也用这段) |
| 搜外部 | `/skills search` · `docs/team-references.md` 精选 · github/marketplace |
| 评估 复用vs自写 | 概念对齐(L1/L2)+ 契合/成熟/license/可移植/座位约束 |
| 写/取 → as-code | `roster.yaml` + `roles/<role>.md` + registry |
| vet(第三方) | 看源/权限/license + 试一次 |
| 装/部署(HITL) | `install-team.sh` + `project.sh cc --apply` + `gen-team.sh` + `advisor build` |
| 体检 | `team-ops/checkup.py`(混淆矩阵)· `routing/score_native.py` · `selftest_projector` |
| 维护/合并/下线 | `team-ops/STEWARDSHIP.md` |

- **门**:install/部署/push/装第三方/改凭证 = HITL(先方案+diff+影响,创始人 YES);一切 as-code,不手塞项目 repo。
- **分工**:`chief-consultant`=只读推荐;`agent-ops`=超集(还真写/装/部署/体检/下线)。

## 触发 ⊥ profile(别把"何时跑"塞进 profile)
**profile 只定义 who + what + where(`hand`),不定义 when / how-often。** 一个 profile 被谁/何时叫起来 —— 手动 chat、定时 **cron**、看板卡、workflow、按需 —— 是**正交的『触发层』**,住在调度器(`hermes-home/cron/jobs.json` 等),`cron --profile <name>` 指向 profile,profile 不知情。这和[`card-sources.md`](card-sources.md)的"卡 4 源头"同构:**cron 只是又一个触发源**,profile 永远在它下游。

落地铁律:
- profile 的 SOUL/skill/roster **不写**"我是 cron 触发的 / 我定期跑"——只写"被叫起来时干什么"。
- `hand: none` 是**执行器**(= 在 brain 原生跑,故**可**无人值守),不是"自动化触发";二者别混。
- 要自动化 = 在调度器**单独建一个 cron job 指向该 profile**(独立工件,可加可删,profile 一行不动)。

## 质量两分
`team-ops/`(含 routing 遥测)= 测**团队设计**对不对(混淆/路由);`eval/` = 测**已交付工作**对不对(独立核验)。

## 关联
- ADR 0007(统一能力模型 + OC connector)· 0024(profile 单轴 + 项目级)· 0025(agent-ops 对话式管理)· 0013(subagent 收窄)· 0016(对齐原生)。
- 操作手册:`team/README.md`(加角色/迁移)· `team/team-ops/STEWARDSHIP.md`(playbook)。
