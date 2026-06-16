---
doc: design
title: "学习回流 — reflux v2(记忆按项目共享 / skill 按职责私有)"
adrs: ["0021", "0005", "0024"]
last_reconciled: "2026-06-16"
---

# 学习回流

> 当前状态。嘴搬到手(CC)后,Hermes 的学习闭环(只被人↔Hermes 交互轮喂)会断粮;reflux 把手执行学到的东西回流回脑。
> 决策史:ADR 0021(学习面回流)、0005(记忆联邦:全局 + 每项目)。设计深挖:`docs/oc-1n-modeling/reflux-v2-design.md`。

## 两半,清楚切开

| 半 | 谁做 | 何时 | 落哪 | 共享性 |
|---|---|---|---|---|
| **记忆**(项目结论/事实) | `reflux_deposit`(brain-mcp 手面工具) | CC 会话末(hook 提醒) | 项目记忆 `hermes-home/.../projects/<slug>/memory.md`(scope=project),git 备份/可移植 | 同项目所有角色可见 |
| **skill 自进化**(可复用做法/坑) | `team/scripts/oc-reflux-reflect.py`(agent 容器,每周 cron) | 每周 | **该角色** profile 的 `skills/`(原生 `skill_manage`)| **不互通**(按职责) |

- `reflux_deposit` 给每条带 `[slug][role]` 标签,供 reflect 按角色确定性分组;`role` = 卡的 assignee。
- reflect:在**每个角色 profile 下**(`HERMES_HOME=profiles/<role>`)跑文档化 `AIAgent(skip_memory=False)` → 让脑用原生 `skill_manage` 把该角色本周学习沉淀成**该角色自己的 skill**,curator 7 天治理。**零 vendor patch**(只 import 公开 `run_agent.AIAgent`)。
- **USER.md / 用户模型谁都不碰**(语义错配:手干的≠你说的)。

## 诚实边界(批判)
- **设计层面已闭合**:端到端、无人值守、零 patch、记忆按项目共享 / skill 按职责私有。
- **运行层面未证实**:只手测一次,未跑完一个真实无人值守周期,无 skill 质量/去重门。
- **本质边界**:自进化 ⊆ deposit 纪律 —— 入口靠手**自愿**上交一句话结论(hook 是提醒,非自动捕获),不是自动深度蒸馏执行痕迹。

## 记忆分层(联邦,ADR 0005 / CLAUDE.md)
- **全局**(`hermes-home/memories` MEMORY.md/USER.md):跨项目高层事实 + 用户画像 + **指针**,有界精选。
- **每项目**(`projects/<slug>/memory.md`):项目结论,reflux 落点。
- 冲突时项目层优先;**引用而不吞并**(大脑记忆 POINT 到 repo 的 ADR/设计文档,不复制)。详见 `docs/design/README.md` 四工件定位。

## 能力分层 — 项目域落 profile 轴,skill/MCP 随 profile(精化 ADR 0024)

> **演进说明**:ADR 0024 原把项目域设计成"skill/MCP/agents 三轴各自联邦";复盘后收敛为**单轴** —— **项目域只落 profile,skill/MCP 作为 profile 的装备随它走**。理由:skill/MCP 从不被独立派卡,只在 agent loop 内被消费,故不该有独立的项目 scope。脊柱框架见 [`system-model.md`](system-model.md#脊柱profile--脑手的关节第一公民)。(ADR 0024 框架已落后于本现状,待补一行修订。)

- **单位 = profile**:项目专属能力 = 项目专属 profile(+ 共享全局角色);skill/MCP 挂 profile 下、随 profile 进项目。**联邦,非每项目克隆整队**;skill 内容住共享 registry(`team/skills/`),roster 按 slug **分配**给 profile(零重复)。
- **执行器决定 profile 定义在哪**:
  - **CC 执行器**:repo 的 `.claude/skills`(skill)、`.mcp.json`(mcp)、`.claude/agents`/`CLAUDE.md`(人设)= "该项目的 CC profile",**CC 原生、随仓走、零自建**。✔ 已落:idea-factory `.claude/skills/ruthless-vc`(毒辣投资人,只在该仓激活)。
  - **Hermes 执行器**:`hermes-home/profiles/<role>`;skill 在 `<profile>/skills`(roster 从 registry 分配),mcp 在 profile `config.yaml`。
- **不再做**:① 独立的"项目 scope skill/mcp"机制(原型 `oc-workspace-skills.py`/external_dirs **已删**)—— 给 Hermes profile 装备 skill 的正路 = 既有 `roster` → `install-team`(放进 `<profile>/skills`),无独立机制;② 给 CC 另造脱离原生的 skill/mcp 管理器(违 glue-only —— CC 原生 `.claude/skills`+`.mcp.json` 已有)。
- **限爆炸**:profile 只带它被分配的 skill/MCP → 单个工作现场天然瘦;全局集再大也不撑爆任何一次上下文。融合开源流程(discover→看一眼/试一次→放进对的 profile/repo→commit)见 `docs/skill-ecosystem-and-management-research.md`。

## 关联
- ADR 0021(学习面回流回脑)· 0005(可插拔个人上下文 + 三层记忆联邦)· 0024(能力三面联邦分层 + scoping)。
