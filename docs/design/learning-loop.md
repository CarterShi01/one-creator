---
doc: design
title: "学习回流 — reflux v2(记忆按项目共享 / skill 按职责私有)"
adrs: ["0021", "0005", "0024"]
last_reconciled: "2026-06-16"
---

# 学习回流

> 当前状态。嘴搬到手(CC)后,Hermes 的学习闭环(只被人↔Hermes 交互轮喂)会断粮;reflux 把手执行学到的东西回流回脑。
> 决策史:ADR 0021(学习面回流)、0005(记忆联邦:全局 + 每项目)。设计深挖:`docs/research/oc-1n-modeling/reflux-v2-design.md`。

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

> **演进说明**:ADR 0024 原把项目域设计成"skill/MCP/agents 三轴各自联邦";复盘后收敛为**单轴** —— **项目域只落 profile/角色,skill/MCP 是它的装备随它走**(skill/MCP 从不被独立派卡,只在 agent loop 内消费;派活/路由的颗粒是 profile)。脊柱框架见 [`system-model.md`](system-model.md)。ADR 0024 已补 2026-06-16 修订对齐。

- **单位 = profile/角色**:项目专属能力 = **roster 里打 `project: <slug>` 标签的角色**(+ 共享的全局角色);skill/MCP 挂角色下、随它进项目。**联邦,非每项目克隆整队**;skill 内容住共享 registry(`team/skills/`),roster 按 slug **分配**给角色(零重复)。
- **统一管理 + 部署(OC 全程不感知具体项目、不碰项目 repo)**:
  - 定义:`team/core/roster.yaml`(角色 + `project:` 标签)+ `team/roles/<role>.md`(SOUL),单一真相源。
  - `gen-profiles` → `install-team` → `hermes-home/profiles/<role>` = 真 Hermes profile(**chat 可选**)。
  - `project.sh cc --apply` **项目感知**:按活动 slug(`OC_PROJECT` 或 cwd 经 brain-mcp `slug_from_path`)部署 `{全局角色 ∪ project==活动slug 的角色}` 到**执行器** `~/.claude/agents/<role>.md`,**prune 掉别项目的角色**。远程 Codex 同套(`OC_CC_HOME` + git 契约)。
  - ✔ 首例:**ruthless-vc**(`project: idea-factory`,毒辣投资人)——进 idea-factory 才部署、别处自动 prune(`selftest_projector` 26/26 含此校验)。
- **区分两类(别再混)**:**OC 团队角色**(如 ruthless-vc:可复用、跨执行器)→ 归 OC 团队、投影到执行器;**随仓走、仓主自管的 skill**(如 idea-factory 的 `run-llm-batch` build 工具)→ 才住项目 repo 的 `.claude`。
- **不再做**:独立的"项目 scope skill/mcp"机制(原型 `oc-workspace-skills.py`/external_dirs **已删**);给 CC 另造脱离原生的管理器(违 glue-only)。
- **限爆炸**:角色只带被分配的 skill/MCP + projector 只部署该项目的角色 → 单个工作现场天然瘦;全局超集再大也不撑爆任何一次上下文。
- **scoping 边界(诚实)**:CC 执行器**严格 scoped**(按项目 prune);Hermes chat 的 profile 下拉**全局可见**(原生无按项目过滤,严格隐藏需改 webui,暂缓)。

## 关联
- ADR 0021(学习面回流回脑)· 0005(可插拔个人上下文 + 三层记忆联邦)· 0024(能力三面联邦分层 + scoping)。
