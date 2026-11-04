---
id: "0116"
title: "workflow 从一级目录退役,降为 /learn 的一种沉淀 method;编排是角色能力不是系统能力"
status: accepted
date: 2026-08-14
decision: "顶层 workflows/ 整体下掉。流程知识以带编排块的 SKILL.md 形态经 /learn 直接创建链路进 team/core/skills/ + catalog + binding;编排结构语法降为 team-ops/methodology/ 的一份模具。Card 输入源从四条减为三条,`/do → team_commit → plan_for_root` 与既有 learn/promote 链路一个字不改。cron 触发链本次不修,先断。"
why: "10 个模板里只有 2 个真用到 DAG、3 个是单节点、3 个是同一角色被切成三张卡(违反 workflow 自身判据);真实承重只是 cron 的受控触发入口,而 HITL 早已由 Card 层 ACP 形状的 pending/respond 覆盖。resource-model 早已规定 skill/plugin/workflow 同属资源、必经 binding 归属 profile,workflow 却绕过这道门自建了顶层目录、引擎与 CI。退役即让它回到规则上本来就该在的那条链。"
design_refs: ["work"]
deciders: [founder]
tags: [architecture, workflow, team, skill, orchestration, glue-only, retirement]
supersedes: ["0019", "0031", "0054"]
---

# 0116. workflow 从一级目录退役,降为 `/learn` 的一种沉淀 method

> **2026-11-04 入口修订：** [ADR 0148](0148-agent-source-reconciliation-unifies-agent-web-and-continuous-sync.md)
> 保留本文“workflow 退役、流程知识归 Team Skill”的裁决；Session 来源不再由 `/learn` 自行读取，而由
> Reconciliation 产出 Team draft，再进入同一决定与 apply 链。本文其余 `/learn` 字样是当时实现记录。

> **一句话(Y-statement)**:在 workflow 已建成独立编排层、却只有 2/10 的模板真正用到 DAG 的背景下,
> 面对"它到底承什么重、与 skill 边界在哪"这一问,我们决定 **把顶层 `workflows/` 整体下掉,
> 让流程知识以带编排块的 SKILL.md 经 `/learn` 直接创建链路沉淀进 team**,
> 放弃"workflow 作为独立编排层"与"给它补 DAG 表达力"两条路,以达成
> **一个沉淀落点、一条治理链、零新概念**,接受 **cron 触发链本次断掉、择期另修** 这一代价。

## 为什么 / 取舍

### 盘点:它宣称的能力与它实际承的重对不上

仓内 10 个模板的真实形状(2026-08-14 实测):

| 形状 | 个数 | 谁 |
|---|---|---|
| 真 DAG(扇出/扇入) | **2** | `cross-validate`、`oc-self-evolution-weekly` |
| 纯线性(链) | 5 | github-trending、oc-content-intel、project-learner-review、team-builder-checkup、weekly-competitor-research |
| 单节点(无 DAG) | 3 | notebook-gardener、notebook-synthesizer、oc-reflux-reflect |

**DAG 能力 2/10 被用到。** 而线性那 5 个里有 3 个(`project-learner-review` / `team-builder-checkup` /
`oc-content-intel`)**三步全是同一个角色** —— 正好违反 workflow 自己写的判据:

> 线性、单角色、一个上下文内可完成的流程应写成 skill,不必引入 Workflow。

代价是实打实的:同一个 agent 被唤醒三次、每次重装上下文,中间只能靠卡的 body 传话 ——
**把一次连贯思考人为切成三段,每段接缝处丢上下文**。这是自己造出来的边界熵。

`gate: human` 全仓只有 2 处,且是 park-before-run(卡建出来即 Blocked、人放行才跑)。
而 Card 层早已有 ACP 形状的持久待人项(`pending.py` / `work_ask` / `work_pending` / `work_respond`),
支持"人在 live run 死掉之后从另一个面回答"。**workflow 的人闸是全系统 HITL 能力的落后子集**,
留着即违反 `pending.py` 开篇"待人项唯一格式与唯一状态机"。

**净结论:workflow 的真实承重只剩 cron/event 的受控触发入口(白名单 + `run_id` 幂等 + 建 WorkItem),
而这三样与 DAG 编排无关。**

### 根因:它绕过了 P6 这道门

[`resource-model.md`](../design/resource-model.md) 早已规定:

> 任何持久 **skill/plugin/workflow** 必经 binding 归属某 profile……持久化必经 **P6 入 profile**。

规则里 workflow 与 skill 同属资源。但实际:44 个 skill 在 `team/core/skills/` + catalog + binding,
10 个 workflow 在**顶层 `workflows/`** —— 没有 binding、没经 P6、自建引擎与独立 CI。
**workflow 之所以成为一个说不清承重的孤立概念,根因就是它绕过了这道门。**

### 立场:编排是角色能力,不是系统能力

创始人定调:**team 是一切技能和经验的沉淀。** 推论两条:

1. **"叫谁"是团队知识,不是流程知识。** 参与者由 intent + roster 能力目录匹配得出;
   若写死在模板里,team 退化为被动名册,能力沉淀失去意义。
2. **"对流程的编排,本质就是某一个角色编排自己沉淀下来的经验和技能。"**
   故流程知识归 coordinator 角色的 skill,不归 usecase 输入,也不归 team-ops 工具层。

这条立场下,系统不存在"新增一个流程"这个动作,只有"**某个角色变强**"这个动作。

### 放弃的两条路

| 放弃 | 为什么 |
|---|---|
| 保留 workflow 当降级版编排层 | 留一个只剩一半功能的概念,承重仍说不清;且需继续维护第二套 as-code 治理链 |
| 给 YAML 补 DAG 表达力(条件边/循环/计算节点) | 即重走 ADR 0054 v2 的老路 —— 那套 state-graph 已被砍且有 CI 断言;真需要"固定计算穿插推理"时应引 durable 运行时跑在**一张卡内**,不是给模板加节点类型 |

## 决策内容

**① 顶层 `workflows/` 整体下掉。** 引擎、模板、独立 CI 全删。

**② 流程知识以带编排块的 SKILL.md 沉淀,走 `/learn` 直接创建链路。**

```text
/learn workflow  →  锁定 skill_candidate 落点 + 按编排 schema 写 SKILL.md
                 →  ★停下来等创始人确认(既有第 4 步,不变)
                 →  team_draft_create  →  team_draft_decide(approve)
                 →  learn-skill.py --from session
                 →  team/core/skills/<name>.md + catalog.yaml + label bindings
                 →  install-team 分发
```

这条链**已经存在**(`learn-skill.py` docstring 自陈两个 caller:`/learn` 人工策展与
`promote-learned.py` 候选晋级)。`/learn workflow` 只是二级形式:跳过 13 选 1 的落点分流、
换一种写法,**第 4 步之后一个字不改**。

**③ 编排结构语法降为 `team-ops/methodology/orchestration-schema.md`** —— 一份模具(知识层,非工具),
与 `learn.md` 已引用的"官方 skill-creator 最佳实践"并列。它补上 `patterns.md` 缺的那一半:
后者说 6 个协作模式**是什么**,前者说**怎么写成可校验的结构**。

保留字段仅 `tasks[]`(`id/role/prompt/parents/skills`)与 `inputs`。
剥掉 `project_ref`/`goal_refs`/`success_criteria`/`constraints`/`automation`/`trigger`/`coordinator_role` ——
这些分别属于触发上下文、WorkItem 与组队结果,**本就不是流程知识**,是 workflow 兼职做 WorkItem 创建
留下的跨域污染。

**`gate` 一并剥掉**(实施期修正:本 ADR 初稿把它列进保留字段,与上文"人闸是落后子集"自相矛盾)。
需要人参与的步骤改在 `prompt` 里写明用 `work_ask` 提问 —— 它能带选项、能自由文本、
能在 live run 死掉之后从另一个面回答,且守住 `pending.py` 的"待人项唯一格式与唯一状态机"。
编排块自带人闸等于开第二套。`defaults` 随 `workspace` 一并退役(它原本只用来给 step 设默认 workspace)。

**④ Card 输入源四条减为三条。** 删掉"Workflow/cron | `workflow.py instantiate` | 声明式 DAG template"
那一行。第 2 源 `/do → team_commit → plan_for_root` 与第 1/4 源不动 —— 二三两源本来就共享
同一个 `create_graph()`,差别只在"规划者是谁",本决策即取消"模板当规划者"这一物种。

**⑤ 校验并入 `team-roster-validate.yml`。** SKILL.md 编排块查 role∈roster、skills∈catalog、
parents 存在且无环。**这是 workflow 唯一值得保留的资产**,不迁即等于把治理链换成散文。

## Consequences

**好的**

- 一个沉淀落点(team)、一条治理链(team-roster-validate)、零新工具、零新 ops、零新概念。
- 3 个"同一角色切三张卡"的流合并回单一上下文,直接消掉三处人为边界熵。
- workflow 回到 `resource-model` 规定的资源格,不再是绕过 P6 的例外。
- 净变化是一份 methodology 文档 + 一段命令 spec + 一段校验逻辑,**其余全是减法**。

**代价 / 已知接受**

- **cron 触发链本次断掉。** 8 个 cron 流依赖 `work_workflow_start → workflow.py`,删除后失效。
  创始人明确接受"一段时间 cron 都是断掉的"。修复记入 [`docs/TODO.md`](../TODO.md),不在本次范围。
- **`work_workflow_start` MCP 工具与 `workflow_adapter.py` 一并停用**,其中"白名单 + `run_id` 幂等 +
  建 WorkItem"三样属于 cron 基建(非 workflow 本质),修 cron 时应改形复用而非重写。
- 2 个真 DAG 流(`cross-validate`、`oc-self-evolution-weekly`)失去确定性扇出保证。
  迁移后由 coordinator 依 skill 编排块拆卡,或在卡内以 subagent 取得独立性 ——
  **后者的上下文隔离强于跨卡,且无调度延迟**(ADR 0019"卡=隔膜"原则的直接推论)。
- ADR 0019 与 0054 转 superseded。0054 描述的 v2 state-graph 早已被砍(CI 已断言
  `workflow_v2.py` 不得存在),本次只是把状态改成与现实一致。

**不确定处(诚实标注)**

- `learn-skill.py --content-file` 期望一份写好的 SKILL.md;10 个 yaml 需先转成 SKILL.md 才能喂入。
  首个迁移(`notebook-gardener`,单节点最简)应作为接口摩擦的探针。
- 编排块的机读约定(正文中 ```yaml 且含 `tasks:` 即编排块)尚未在 skill 侧有先例,
  校验器需实现期定夹提取规则。

## Links

- 实施计划:[`docs/briefs/workflow-retirement-into-team-spec-and-plan.md`](../briefs/workflow-retirement-into-team-spec-and-plan.md)
- 被取代:[ADR 0019](0019-workflow-definition-declarative-orchestration-layer.md)(声明式编排层)·
  [ADR 0054](0054-workflow-v2-two-layer-orchestration-over-kanban-agent-runner.md)(v2 二层架构)
- 现状章节:[`card-sources.md`](../design/card-sources.md)(四源→三源)·
  [`resource-model.md`](../design/resource-model.md)(P6/learn-promote 上匝道)
- 沉淀链路:`team/core/commands/learn.md` · `brain-mcp/offline/sourcing/learn-skill.py`
- HITL 真相源:`brain-mcp/domains/execution/pending.py`(ACP 形状待人项)
