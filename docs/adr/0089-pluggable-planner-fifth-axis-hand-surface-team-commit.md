---
id: "0089"
title: "规划权是第五根正交轴 —— `team_commit` 进手面,`planner_ref` 落点,拆卡契约显式化"
status: proposed
date: 2026-08-04
deciders: [founder, architect]
tags: [planner, decompose, hand-surface, blindness, persona, single-writer, workitem, orthogonal-axes]
decision: "把**规划权(谁把一件 WorkItem 编译成 Card DAG)**确立为 CLAUDE.md 四轴之外的**第五根正交轴**,并把它从座舱独占拆下来:①【面】`team_commit` 从 `TEAM_INTENTS`(cockpit-only)移入 `HAND_SURFACE`(15 → 16),新增常量 `PLAN_INTENTS` 承载,不往 `HAND_SURFACE` 字面量塞裸串;`TEAM_INTENTS` 收缩为 `{team_discuss}` —— **议事与规划不是一回事**,议事继续座舱专属。②【只开一半失明】ADR 0011 的失明有两半(看不见整板 / 不能写控制结构),「看得见团队」那半 ADR 0041 已开,本 ADR 只开第二半的**规划**部分;**`recall_board` 的整板失明保持关闭** —— 规划一件新活需要看见团队,不需要看见别人的卡。③【溯源】WorkItem manifest 新增 `planner_ref`(**非 identity 字段**,可变),`stage_plan` / `prepare_goal` 各写各的标识;**不得复用 `created_by_ref`** —— owner 是租户不变式,planner 是能力绑定,合并了就无法表达『A 帮 B 拆 B 的活』。④【契约】`_normalize_subtasks` 从**静默丢弃**改为**显式校验报错**(非 dict / 空 title / 越界 `depends_on` 各自带 index 回错)。⑤【守边界】原断言 `TEAM.isdisjoint(HAND)` 被本 ADR 作废,**必须**以『`team_commit ∈ HAND`』+『`team_discuss ∉ HAND`』+『`DEMOTED ∩ HAND == ∅`』替代,不得只删不补(沿用 ADR 0084 ⑤ 纪律)。⑥【不做】座舱看板上直接触发拆卡**不在本 ADR**:那要往 `BOARD_ACTIONS` 闭集加动作,正面撞 ADR 0083 §3 已逐条判过的『改依赖边 = 改执行计划,风险等级完全不同』,需单独立项。"
why: "调研发现**缺口不在能力,在面定义** —— 可插拔规划器早已实现并在生产并行跑:`plan_tools.py:76` 的 `prepare_goal(..., decompose_fn=None, ...)` 里 `decompose_fn` 就是注入参数(`:95` `decompose_fn or _default_decompose`),两个规划器已经挂在上面(默认走原生 aux LLM;`stage_plan:236` 的 `_structural` 走 CC/Opus 自己拆好的图、完全不调 LLM),且 `stage_plan:191-206` 已用**与原生同一套** `_build_roster`/`_normalize_assignee_choice`/`default_assignee` 做 profile-landing parity。Hermes 侧同样早就把规划与写图切开:`kb.decompose_triage_task(conn, task_id, root_assignee, children, author, auto_promote)` 是**纯结构原语、不含 LLM**,任何能产出 children 列表的规划者都能走同一条写图路径,**Hermes 零改动**。故真正挡住『任意手可发起规划』的只有 `gate/persona.py` 的一条早期面定义。为什么必须另立判据而不能照抄 0041/0084:0041 放开只读三件时**明确保留**『写/编排(team_commit/team_discuss)仍 cockpit-only』;0084 放开 WorkItem intake 时用的是『intake vs 变更』,并**同样没有**覆盖 `team_commit`。本 ADR 的新判据是『**规划发生在领卡之前/之外,不在执行路径上**』—— 与 0084 同源但作用于编排面,且必须配一条限定:**规划要看见团队(已开),不要看见整板(仍关)**,否则等于把失明整个拆掉。代价已核实且接受:(a) 手能直接把一张目标拆成整张子图 —— 但 ADR 0009 单写者不破,brain-mcp 仍是唯一写者,**变的是『谁能请求』而非『谁能写』**(与 0084 同一条兜底);(b) 图爆炸风险由原生 triage 门 + `work.md` 收窄壳挡,沿用 ADR 0038『wire 给能力、壳给纪律』的既定分工;(c) 并发拆同一件活只会撞 `workitem_store.py:180` 的 `expected_revision` 乐观并发,后果是白烧一轮 LLM 而非数据损坏,故**规划租约是省钱机制不是安全机制**,后置。③ 之所以现在就必须做:两个规划器**已经在并行生产**了却分不出哪张图是谁拆的,这是**现存缺陷**而非未来需求。④ 之所以必须同步做:单规划者时静默丢弃叫宽容,多规划者时它叫**不可诊断** —— 分不清是 planner 拆得少还是被悄悄吃了。命名上顺带纠一处:本架构**不是**数据库意义的『无主』(那是 Dynamo 式多副本各自接受写,买分区可用性、付冲突合并),而是**存算分离 + 单写者定序 + 规划者可插拔**;沿用错词会诱导实现者去建根本不需要的 quorum/merge 机械,本 repo 已因类似误判留下过一套从未部署即删除的第二 Task authority(`docs/design/task-plane.md`)。"
design_refs: ["control-plane", "execution-model", "command-surface", "workitem-execution"]
project: "one-creator"
supersedes: null
superseded_by: null
depends_on: ["0011", "0041", "0084", "0009", "0081", "0087"]
related_to: ["0038", "0083", "0048", "0033"]
kanban: ""
---

# 0089. 规划权是第五根正交轴

> **一句话(Y-statement)**:在"可插拔规划器早已实现、两个规划器已在生产并行跑,而
> `gate/persona.py` 的一条早期面定义仍让规划只能从座舱发起"的 context 下,面对
> "怎么让任意一只手都能发起拆卡而不把失明边界整个拆掉"的题,我们决定
> **把规划权确立为第五根正交轴,只开 `team_commit`、只开失明的第二半、并同步补上
> `planner_ref` 与显式契约**,放弃"整个 `TEAM_INTENTS` 进手面"与"顺手在座舱看板上加拆卡动作",
> 以达成**零新引擎 · Hermes 零改动 · 座舱前端零改动 · 危险动作仍不可表达**,
> 接受**手能凭空拆出整张子图**与**必须以新断言替换被作废的旧断言**。

## Context

### 1. 缺口不在能力,在面定义(已逐条核实)

| 层 | 状态 |
|---|---|
| Hermes 写图原语 | ✅ `kb.decompose_triage_task(...)` 纯结构、不含 LLM,吃 children 列表 |
| brain-mcp 可插拔机制 | ✅ `plan_tools.py:76` `decompose_fn` 是注入参数(`:95` 有默认回落) |
| 第二个规划器 | ✅ `stage_plan:236` `_structural` —— CC/Opus 拆好的图,不调 LLM |
| profile 落地校验 | ✅ `stage_plan:191-206` 与原生同一套 roster/default_assignee |
| 拆卡契约 | ⚠️ `_normalize_subtasks:157` 有形状,但**静默丢弃** |
| 规划者溯源 | ❌ WorkItem `IDENTITY_FIELDS` 无 `planner_ref` |
| **手面** | ❌ `HAND_SURFACE` 无 `team_commit`(`gate/persona.py`) |

**本 ADR 不新增任何引擎,只重判一条边界 + 补两个已经欠着的洞。**

### 2. 为什么 ADR 0041 / 0084 的论证都不能照抄

- **0041** 放开只读三件(`team_surface/roster/resources`)时,论证是「只读咨询不在执行路径上」,
  并**明确保留**「写/编排(`team_commit`/`team_discuss`)仍 cockpit-only」。
- **0084** 放开 WorkItem intake 时,判据是「intake vs 变更」,作用域是 `workitem_*`,
  **同样没有覆盖** `team_commit`。

→ 必须另立判据:**规划发生在领卡之前/之外,不在执行路径上**。与 0084 同源,但作用于编排面。

### 3. 这条判据必须配一条限定,否则失明被整个拆掉

ADR 0011 的失明是**两半**:

| 半 | 内容 | 现状 | 本 ADR |
|---|---|---|---|
| 一 | 看不见整板 / 看不见团队 | 团队那部分 **0041 已开** | **整板仍关**(`recall_board` persona-aware 不动) |
| 二 | 不能写控制结构 | 全关 | **只开规划**(`team_commit`),`team_discuss` 仍关 |

**规划一件新活需要看见团队,不需要看见别人的卡。** 这条限定是本 ADR 能成立的前提。

## 为什么 / 取舍

### 选项对比

| 选项 | 评价 |
|---|---|
| 维持现状(规划座舱独占) | ❌ 与"任意手可发起规划"的目标直接冲突;且早期约束不应约束目标架构 |
| 整个 `TEAM_INTENTS` 进手面 | ❌ 顺手把 `team_discuss` 也放开 —— 议事是另一回事,无判据支持 |
| **只开 `team_commit` + 保整板失明**(本 ADR) | ✅ 判据清晰、可断言、可回滚 |
| 在座舱看板加 plan 动作 | ⏸ 撞 ADR 0083 §3 已判裁决,单独立项 |
| 建 WorkItem 级规划租约 | ⏸ 省钱不救命,后置(见下) |

### 接受的代价

1. **手能凭空拆出整张子图。** 兜底同 ADR 0084:单写者不破,变的是「谁能请求」。
2. **并发拆同一件活会白烧一轮 LLM。** 撞 `expected_revision` 后一方失败退出,
   数据不坏。租约因此是**省钱机制不是安全机制**,后置到实施计划 W4。
3. **旧断言作废。** 必须补新断言,见 decision ⑤。

### 命名纠偏(顺带)

本架构**不是**数据库意义的「无主」。无主(Dynamo/Cassandra)的分类轴是
*谁接受对复制状态的写*,买分区可用性、付版本向量与冲突合并;
而这里状态恒有唯一 authority(ADR 0081),打平的是**发起权**。

正确表述:**共享存储 · 单写者定序 · 规划者可插拔**(简称「单内核、多规划者」);
逐件排他叫 **一活一规划者**,沿用 ADR 0087「一活一板」的命名,无存储含义。

沿用错词的实际风险:诱导实现者建根本不需要的 quorum/merge 机械 ——
本 repo 已留下过一套从未部署即删除的第二 Task authority(`docs/design/task-plane.md`)。

## 后果

**好:**
- Hermes 零改动、座舱前端零改动、无新引擎(glue-only 总纲)。
- 规划者可换而产物可验(④ 的 schema 是唯一收口)。
- 两个已在跑的规划器终于可溯源(③)。

**坏 / 代价:**
- 手面 15 → 16,失明边界被再削一刀(逐条论证见 Context §3)。
- 需要一次 `tools/gen-cockpit-artifacts.py` 重生成 + 四道 semantic 闸复绿。

**后续动作(= `design_refs`,accept 的同一个 PR 要更新):**
- `control-plane` —— 手面计数 15 → 16;规划不再是座舱独占。
- `execution-model` —— 补「规划者可插拔」一节,写明 `decompose_fn` 接缝与两个已有规划器。
- `command-surface` —— `/work plan` 去掉座舱面限定。
- `workitem-execution` —— 新增 `planner_ref` 字段说明,并写明它与 `created_by_ref` 的区别。

**实施计划:** [`docs/briefs/pluggable-planner-spec-and-plan.md`](../briefs/pluggable-planner-spec-and-plan.md)(W0–W4)。

> ✅ **核心机 preflight 已于 2026-08-04 完成**(只读核验,未部署、未改动):
> brain-mcp 源码 bind-mount 自本 repo,**部署态与 repo 零漂移**;thin/座舱确为两个独立容器
> (`OC_MCP_PERSONA` 缺省 → `hand` / `=orchestrator`);`HAND_SURFACE == 15` 且
> `team_commit ∉ HAND_SURFACE`;`decompose_fn` 注入接缝在部署版本中逐行确认。
> **失明第一半不受本 ADR 影响已实证** —— `recall_board` 的整板拦截由
> `brain-mcp/intent/serve/recall_api.py:103` 的 `PERSONA.is_orchestrator()` **独立运行时判定**,
> 不依赖面成员关系,故把 `team_commit` 移入手面不会波及它。核验明细见实施计划 §2 卷首。

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看 `docs/design/`;本文过期会被加历史 banner。
