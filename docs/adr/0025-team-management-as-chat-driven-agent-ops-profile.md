---
id: "0025"
title: "团队管理 = 对话式 agent-ops profile(team-ops 全生命链路的唯一入口)"
status: accepted
date: 2026-06-16
decision: "把'团队管理'本身做成一个特殊 profile —— `agent-ops`(L2 Agent,division meta,hand:none + terminal/file,在容器内跑),创始人 chat 即驱动全生命链路:搜内部(advisor)→搜外部→评估复用业界vs自写→写/取(as-code)→vet→安装/部署(install-team/project.sh/gen-team)→体检(checkup/score_native)→维护合并下线(STEWARDSHIP)。它串既有工具,不重写;能力封装在 `team/skills/team-ops-lifecycle.md`。"
why: "team-ops 此前是散件:advisor 能推荐、STEWARDSHIP 是 playbook、checkup 能体检、install-team/project.sh 能部署 —— 但缺一个把它们缝成一条可对话驱动链的【入口】。按既定原则'profile = 第一公民 = 业界 L2 Agent',团队管理也该是一个 profile(你跟它聊就把队伍建好),而非散落的 CLI + 你脑子里记命令。chief-consultant 只做只读推荐,真正能写/装/部署/体检的'正主'(agent-ops)一直未建 —— 本 ADR 补上。"
design_refs: ["collaboration"]
deciders: [founder, architect]
tags: [team-ops, agent-ops, profile, capability-lifecycle, glue-only, chat-driven]
depends_on: ["0007", "0017", "0024"]
related_to: ["0013", "0016", "0021"]
agent: architect
model: claude-opus-4-8
session: "2026-06-16 落地 team-ops 全生命链路对话式管理 profile"
---

# 0025. 团队管理 = 对话式 agent-ops profile

> ⚠️ **部分更新(ADR 0035,2026-06-20)**:本 ADR 多处写"搜内部 = advisor 推荐"。advisor 的 build/advise/list/show + 静态能力图谱已退役(重造原生发现面 + 写活 SOUL);**"搜内部"一站改为座舱 Opus 读实时 roster(`/team <目标>` / chief-consultant 只读咨询)**。agent-ops profile 本身、team-ops 其余站不变 —— 0025 不被 supersede,仅此一站随 0035 更新。

> **一句话(Y-statement)**:在"team-ops 的能力都散在脚本/文档里(advisor 推荐 · STEWARDSHIP playbook · checkup 体检 · install-team/project.sh 部署),缺一个对话入口把它们缝成一条可驱动的链"下,面对"按 profile=第一公民/L2 Agent,团队管理也该是一个能聊的 profile,而 chief-consultant 只读推荐、正主未建",我们决定**把团队管理做成 `agent-ops` 这个特殊 profile**(chat 驱动全生命链路、串既有工具不重写),放弃"继续散件 + 你记命令"和"纯 CLI 工具堆",以达成**对话即把队伍建好、且全程 as-code 可追溯**,接受**大动作(install/部署/push/装第三方)必须 HITL 创始人拍板**。

## 为什么 / 取舍

工具早齐了,缺的是"把它们当一支手艺、由一个角色对话驱动"。这与"profile 是第一公民"一脉:**管理团队的能力,本身也封装成一个 L2 Agent**。

| 选项 | 优点 | 缺点 |
|---|---|---|
| **A(选中)对话式 agent-ops profile + team-ops-lifecycle skill** | 一个对话入口贯通全链;复用全部既有工具;as-code 可追溯;符合"profile=第一公民" | 要写 1 角色 + 1 skill(薄);hand:none 在脑内执行需 terminal 工具 |
| B 留散件 + 你记命令 | 零新增 | 全链路靠你脑子缝;无统一入口;新人/未来你都难复用 |
| C 纯 CLI 工具堆(只扩 advisor/checkup) | 不引入新 profile | 不是"对话管理";违背"管理能力也该是个 Agent"的对齐 |

## 后果

- **落地件(均已 ✓)**:
  - `team/roles/agent-ops.md`(SOUL,team 的"队长/HR/军械官")+ `roster.yaml` 角色(meta/core/hitl/hand:none/toolsets `[hermes-cli,terminal,file]`/skills `[team-ops-lifecycle]`)。
  - `team/skills/team-ops-lifecycle.md`:9 站,每站绑真命令(advisor / `/skills search` / 概念对齐评估 / as-code 写 / vet / install-team+project.sh+gen-team / checkup+score_native+selftest / STEWARDSHIP)。
  - `capability-descriptions` + `advisor build`:`agent-ops=R50`、`team-ops-lifecycle=S29` 入能力图谱,注入 chief-consultant。
  - `gen-profiles` 物化为 Hermes profile(**chat 可选**);`selftest_projector` 26/26(hand:none → 不进 CC subagent,无回归)。
- **关系**:`chief-consultant`=只读推荐(hand:none,纯 chat);`agent-ops`=其**超集**(内含 advise,还真写/装/部署/体检/下线)。
- **门(不变量)**:install-team / project.sh --apply / git commit-push / 装第三方 / 改凭证 = **HITL**(先方案+diff+影响,创始人 YES 才执行);一切落 `team/` as-code,绝不手塞项目 repo 的 `.claude`。
- **改了哪些设计章节(`design_refs`)**:`team-roster`(新建章节,承载 team 模型 + 概念对齐 + agent-ops 生命链路)。
- **后续(非本 ADR)**:agent-ops 可加"搜外部"的薄 helper(把 `/skills search` / marketplace 拉成结构化候选);用量/混淆驱动的自动合并提示。

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 `docs/design/`(team-roster / system-model 脊柱节)。
