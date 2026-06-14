---
doc: design
title: "学习回流 — reflux v2(记忆按项目共享 / skill 按职责私有)"
adrs: ["0021", "0005", "0024"]
last_reconciled: "2026-06-15"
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

## 能力分层(skill/MCP/agents)— 同一联邦法,延伸到 scoping(ADR 0024;⚠️ 决策已定,实现待落地)

> ⚠️ **本节是已 accept 的设计方向,尚未实现**(无 file:line 地面真相)。落地后此处补代码锚点 + 刷 `last_reconciled`。

记忆是联邦分层资产;**能力(skill/MCP/agents)是第二类该遵守同一法的资产**——不再只挂 profile 一根轴:

- **三层 union,冲突项目胜**(与记忆同方向):全局/profile 层(`HERMES_HOME/skills`、profile `mcp_servers`)**永驻不切**;项目层 `hermes-home/projects/<slug>/`(新增 `skills/`+`mcp.yaml`+`team.yaml`)切 workspace 时套用;精选 tap = 可信供应链来源。
- **build 时统一激活**:run/session 构建那一刻(gateway 设 profile-override 同位、agent build 前)由 workspace-activation 钩子按 slug 一次性重写 `external_dirs` + merge `mcp_servers` + 选 roster/`default_profile`——绕开 mcp 无热重载(build 时切,非会话中途)。
- **profile 守正交**:`default_profile` 是可覆盖指针,不是项目专属人格。
- **分层即限爆炸**:项目 skill 只在该 workspace 常驻 → 活动集天然有界;叠加 progressive disclosure + 描述质量 + 人工裁剪。
- **融合开源 skill 流水线**:discover(分级)→ vet(当不可信代码:CI 阻断扫描 + 沙箱 + mini-eval)→ integrate as-code(SHA-pin + lockfile + PR)→ maintain(用量 + eval 回归 + 人工裁剪)。
- 项目 bundle 与 `projects/<slug>/memory.md` 同处,随 notebook cron 一并备份。调研论据见 `docs/skill-ecosystem-and-management-research.md`。

## 关联
- ADR 0021(学习面回流回脑)· 0005(可插拔个人上下文 + 三层记忆联邦)· 0024(能力三面联邦分层 + scoping)。
