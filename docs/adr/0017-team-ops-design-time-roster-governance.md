---
id: "0017"
title: "team-ops = 设计时 roster 治理元层(测行为 vs 改设计:与 eval 正交,消费不重算)"
status: accepted
date: 2026-06-12
deciders: [founder, architect]
consulted: [dev, qa]
informed: [pm]
tags: [architecture, team, team-ops, roster, eval, owns, governance, harness, design-time]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-12 harness 方法论 → team-ops + eval 边界 + ADR 治理"
trigger: "学习 revfactory/harness 方法论时,发现拟建的 team-ops 与现有 team/eval 职责疑似重叠(owns 重叠检测两边都做),需用 ADR-0012 自身原则切清边界并立 team-ops 章程"
supersedes: null
superseded_by: null
depends_on: ["0016"]
related_to: ["0012", "0014"]
kanban: ""
---

# 0017. team-ops = 设计时 roster 治理元层(测行为 vs 改设计)

> **Y-statement**:在原生对齐(ADR 0016)体制下,面对「角色 `owns` 重叠 = 团队设计债,而原生
> Hermes 只消费 profile、没有 roster 设计时校验」,我们决定**新设 `team/team-ops/` 设计时元层**
> (静态结构校验 + roster 生成/治理,**消费 eval 的证据但绝不重算**),放弃「塞进 eval / 只靠
> score_native 动态发现 / 推翻现设计从 0 重来」,以达成**复用每个现有钩子的最小补缺**,接受
> **多一层 OC 自建工具(但与 eval 同类:补原生空白,非重造原生已有)**。

## Context and Problem Statement

ADR 0016 把 team 全押原生:角色 = 原生 profile、路由 = 原生 `kanban_decompose`、评测 = 原生
`batch_runner` / `score_native`。实测**路由引擎本身已 SOTA**(`bench/` clinc 92% / massive-zh 86%),
但 `score_native` 混淆矩阵反复显示真瓶颈 = **角色 `owns` 重叠**(gtm 集群、researcher↔market-researcher、
dev↔pm 压线)= **团队设计债**,加路由提示无效,得改角色边界。

关键空白:**原生 Hermes 只消费 profile,没有「roster 设计时质量校验」这一环。** owns 契约(源自
ADR 0012,已被 0016 吸收为路由面输入)+ `score_native` 混淆矩阵(**动态**测重叠)已 live,但缺一个
**静态、设计时、零 LLM、pre-commit** 的校验器——重叠要等花一次 LLM 评测跑才暴露。

学习 `revfactory/harness`(team/reference/)方法论时,拟建的 team-ops(seat-validator 等)与现有
`team/eval/` 疑似重叠:**两边都「检测 owns 重叠」**。按 ADR-0012 自身铁律(边界按独占交付物切,
不按能力/方法切),「用不同方法做同一交付物」正是反模式——必须切清,否则 team-ops 沦为 eval 的影子。

## Decision Drivers

- **不推翻**:现 team 设计仅 1 天大、已独立收敛到 harness 同一核心原则(owns-as-boundary ≡ harness
  Phase 3-0 去重);推翻 = 毁掉 live 路由面 + 债务仪 + 正确的 0012/0016 = 摧毁复利。
- **不与 eval 重叠**:按交付物切——eval 出**分数/证据**,team-ops 出**roster 改动**。
- **glue-only(ADR 0016 体制)**:只补原生空白(roster 设计时治理),不重造原生已有(路由/执行引擎)。
- **复用现有钩子**:`roster.yaml` 的 owns/does_not、`gen-profiles.py`、`gate.py`、`score_native`。

## Considered Options

| 选项 | 优点 | 缺点 | 风险 |
|---|---|---|---|
| **A · 新设 team-ops 设计时元层(选中)** | 边界干净(测/改正交);复用所有钩子;补真缺口;吸收 harness 方法论为资产 | 多一层 OC 自建工具 | 若 validator 越界去「测行为」→ 和 eval 撞(靠下方纪律封死) |
| B · 塞进 `eval/validators/` | 不新增目录 | execution-truth(那是干啥的)vs spec-truth 二次重叠;eval 变「既测又改」职责不纯 | 重蹈 owns 重叠覆辙 |
| C · 推翻 roster 从 0 重设计 | — | 毁掉 live 路由面 + 债务仪 + 0012/0016 | 高 |
| D · 只靠 `score_native` 动态发现重叠 | 零新增 | 要花 LLM run 才发现;无设计时 pre-commit 拦截;无生成/治理面 | 债务持续漂移 |

## Decision Outcome

**选 A:新设 `team/team-ops/`。** 核心是下面这条**边界**(本 ADR 要钉死的钉子):

| | **eval/**(已存在) | **team-ops/**(本 ADR 新设) |
|---|---|---|
| 问题 | 这支队**跑得对不对**?(行为真值) | 这支队**设计得对不对**?(结构真值) |
| 方法 | **RUN it**(LLM 路由探针 / 执行验证 / benchmark) | **READ the spec**(owns 集合代数 / schema / 拓扑),**零运行** |
| 交付物 | **分数 / 证据**(80%、混淆矩阵、PASS/FAIL) | **roster 改动 / 门**(合并、boundary 字段、准入闸、生成) |
| 对 owns 重叠 | **测出来**(混淆矩阵,动态、要跑) | **改掉它**(结构 lint + 强制声明 boundary + 挡坏 commit,静态) |
| 接口 | 不依赖 team-ops | **消费** eval 的混淆矩阵排序「哪个结构重叠真咬人」,**绝不重算** |

类比:**eval = 温度计(读),team-ops = 温度调节器(改)。** 同主题(owns 重叠 / 热),不同交付物。

**纪律(违反即违背本 ADR)**:team-ops 的 seat-validator **只做结构判定**(owns 集合不相交?schema 完整?
`skill.targets ⊇ hand`?),**不准算混淆矩阵、不准跑探针**;要回答「这个结构重叠真咬人吗」,它**读
`score_native_result`**,不自己测。边界靠「team-ops 依赖 eval」强制,而非两边各做一份。

二者单独亮灯证明是两件事:① 结构重叠但描述够分 → seat-validator 亮、混淆矩阵不亮;② 结构干净但描述含糊
→ 混淆矩阵亮、seat-validator 不亮。不同失败模式 = 不同交付物。

**组件与优先级**(团队质量体系因此成 4 层:设计[team-ops] → 机制/路由/执行[eval] 三层):
1. **`seat-validator.py`(先做)** — owns 集合两两重叠 + harness 4 情形表(完全包含→禁建复用 / 部分可一般化→
   合并 / 有意特化→须显式 boundary 辩护 / 不相交→放行)+ `skill.targets ⊇ hand`(**重拾 ADR 0014 Phase3
   废弃的座位校验器本意**)。作为**独立设计门**挂 `gate.py`,不混进路由分。
2. **`roster.yaml` 加 `boundary:` 字段** — 有意特化的重叠对必须声明消歧;`gen-profiles.py` 写进 profile
   描述 → 直接 sharpen 路由面、压低混淆矩阵 off-diagonal(连接静态校验 ↔ 动态路由的桥)。
3. **`patterns.md`** — 6 模式词汇(Pipeline / Fan-out-in / Expert-Pool / Producer-Reviewer / Supervisor /
   Hierarchical)文档化,供 decompose 选拓扑(现有 `spawn: leaf/orchestrator` 仅覆盖 2/6)。
4. **`team-architect`(推迟)** — 给业务领域生成 roster 候选条目 diff;24 角色手写够用,~75 人 super-team 再做。

## Consequences

- **好**:团队设计债有了**设计时、零 LLM、pre-commit** 的拦截,不必等评测跑才发现;harness 方法论被吸收为
  OC 资产;eval / team-ops 各司其职、互不重叠;落地 `super-team-blueprint` 规划的「agent-ops 元层」。
- **坏 / 代价**:多一层 OC 自建工具(但与 `eval/` 同类——补原生空白、非重造原生,故不违 0016 glue-only,
  判例:eval 自身也是 OC 自建且 0016 保留);需维护 `boundary:` 字段纪律(由 seat-validator 强制)。
- **后续动作**:① 实现 `team/team-ops/seat-validator.py` + 挂 gate;② `roster.yaml` 加 `boundary:` 字段 +
  `gen-profiles` 写入描述;③ `patterns.md` 文档化;④ team-architect 留待 super-team 规模。

## Links

- Kanban: —(现场讨论见本会话)
- depends_on: **0016**(原生对齐体制,team-ops 是其下的 OC 增量)
- related_to: **0012**(owns-as-boundary 原则源,已被 0016 吸收为路由面输入;team-ops 是其设计时执法者)、
  **0014**(其 Phase3 座位校验器槽位已随 0014 被 0016 supersede;本 ADR 重拾该校验本意并扩到 owns 重叠)
