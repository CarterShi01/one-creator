---
id: "0008"
title: "动态系统的内外双环:内/外环边界契约 + 控制平面单写者(OC 独占外环)+ dispatcher 劈半"
status: accepted
date: 2026-06-11
deciders: [founder, architect]
consulted: [dev]
informed: [qa, pm]
tags: [architecture, react-loop, orchestration, control-plane, single-writer, kanban, outbox, reconciler, dynamic, proportionality]
project: "one-creator"
agent: architect
model: claude-opus-4-8
session: "2026-06-11 动态系统讨论(Hermes 怎么解动态 / 内外环边界 / 借 Opus 不交环)"
trigger: "把 CC 独立成交互式中枢后,统一 ReAct 环被劈开;系统时刻在变、路由随状态变,'增量怎么写回 board' + '谁能做外环' 无契约"
supersedes: null
superseded_by: null
depends_on: ["0002", "0006", "0007"]
related_to: ["0004"]
kanban: ""
---

# 0008. 动态系统的内外双环:内/外环边界契约 + 控制平面单写者 + dispatcher 劈半

> **Y-statement**:在"把 CC 独立成交互式中枢(ADR 0002)后,原本住在 Hermes 一处的统一 ReAct
> 编排环被劈开、而系统时刻在变(手的执行状态、路由方向随之变)"的背景下,面对"增量怎么写回 board、
> 谁有权做外环重导、怎么不失稳"的问题,我们决定**把系统形式化为内外双环**:内环=单任务 ReAct
> (CC/Codex 原生,拥有一张卡)、外环=跨手重导(从 board 当前状态幂等重导 readiness/路由),并把
> 老 dispatcher **劈成两半**——(a) 便宜的"只读重导 tick"(留,跑 ①)+ (b) spawn 执行器(杀,换
> CC/Codex 经 my_work **pull**);确立**控制平面单写者:外环重导归 OC 独占**(状态可多读、控制结构
> 必单写);内环只吐**幂等自陈事件**(outbox),外环唯一**reconcile 成结构**;并形式化**内/外环边界表**
> (kind × crosses × gate → 内环 / outbox 事件 / HITL)。放弃"把 CC 放回当 API 手让 Hermes 统一编排"
> (踩回 ③ 封号雷 + auto_decompose 过度编排)、"让外部 CC/Codex 也做外环"(多主裂脑);以达成动态可
> 重路由、不失稳、不锁死、成本安全,接受"外环 OC 独占=吞吐瓶颈、靠 board 外置 + 幂等 tick 缓解"。

## Context and Problem Statement

ADR 0002 把中心从 Hermes 移到交互式 CC、0006 立了"prepare 计划 + execute 反馈"的杠杆环、0007 落了
多脑(CC/Codex 经 MCP 同级)。继续追问"这是一个动态系统——手的执行状态时刻在变,路由方向也随之改,
该怎么设计"时,暴露出一个结构性丢失:

1. **统一 ReAct 环被劈开了。** 旧 Hermes 是**单一有状态 orchestrator 跑一个 ReAct 环**(goal→分解→派
   手→看 feedback→重排),手是纯函数。它扛动态的本事来自两条纪律(与 LangGraph checkpointer /
   Temporal durable-execution / 黑板架构同构):**① 把演化中的控制状态外置成持久可观测工件(board);
   ② 控制环无状态 + 幂等 + 每 tick 从当前状态重新推导**——"路由变了"= "状态变了、重导了一遍"。
2. **但 Hermes 同时是"过度编排"元凶 + 踩封号雷。** `auto_decompose` = 任务工厂(凡事先拆树);
   Hermes-orchestrator + CC-当-API-手 = headless ③ = 计费池 + 封号(见 [[oauth-haiku-shim-caused-account-ban]])。
   所以"回到 Hermes 统一编排"是三输,不能回。
3. **抽走 CC 弄丢的不是解法,是"环"。** board(状态)还在、my_work(pull)还在;丢的是那个"重导 tick"——
   因为它**和贵 spawner 焊死在一个 dispatcher 里**,为杀 spawn 把重导也一起关了(ADR 0002 把
   `dispatch_in_gateway` 设 false,等于两件一起关,系统不再重导,卡烂在 ready)。
4. **两个无契约的难点:** (a) 内环(CC 干一张卡)边做边学,**哪些发现该写回 board、怎么写**?
   (b) 创始人想"借外部 CC/Codex(Opus)做外环",这是否要它们对接 board、会不会失稳?

## Decision Drivers

- **动态可重路由不失稳**:状态时刻变,路由必须跟着变,但不能多主裂脑。
- **成本安全**(ADR 0002 三引擎):重导环必须跑 ① / 纯读,绝不带 ③ spawn。
- **不锁死 / 多脑**(ADR 0007):内环可换 CC↔Codex;外环可按需借更强的脑。
- **崩溃可续**:内环(易失 context)挂掉,新内环能从 board 续上。
- **glue-only**:用现成模式(outbox + reconciler + 黑板),不自研编排框架。

## Decision Outcome

### 一、内外双环(嵌套 ReAct)

| 环 | 是什么 | 拥有 | 跑在 | 动作 |
|---|---|---|---|---|
| **内环** | 单任务 ReAct(CC/Codex 原生) | 一张卡 | 交互式 ②(便宜) | 做;边学边把**结构增量**经 outbox 写回 |
| **外环** | 跨手重导 tick(=老 dispatcher 减 spawn) | 整块 board | ①(便宜,能跑勤) | 从当前 board 幂等重导 readiness/路由;surface/nudge;**永不 spawn** |

- **重路由 = 涌现**:内环吐增量 → board 变 → 外环重导 → 另一张卡 ready / 换角色命中。**没人"改路由",系统重导一遍。**
- **比例闸压在边界上**:内环发现的子问题,`crosses==none` 留内环(直接做)、`crosses≥role` 才吐事件升外环——与"撞墙才爬"的棘轮同一条线。

### 二、dispatcher 劈半(这是把 ADR 0002 那个布尔的正解)

| 老 dispatcher 焊死的两件事 | 劈开后 | 处置 |
|---|---|---|
| (a) 从状态重导计划/路由 | 外环 tick | **保留**,跑 ① / 纯读,安全 —— 动态性的来源,杀不得 |
| (b) spawn 执行器 | —— | **杀掉**,换 CC/Codex 经 my_work **pull**(交互式 ②) |

> `dispatch_in_gateway` 不该是开/关一个 spawn 布尔;正解是把它替换成"只做 (a)、绝不做 (b)"的只读 reconcile tick。它同时关掉:过度编排(比例)、卡烂在 ready(零驱动)、动态重路由失稳。

### 三、控制平面单写者:外环重导归 OC 独占

**状态可多读,控制结构的变更必单写。** 多 agent 各自对同一块 board 独立重导 = 多主裂脑(重复 promote /
双重派单 / 依赖打架)——不是"复杂",是无共识机制下的正确性破坏。对位:Temporal 单 workflow worker 拥有
一条流的推进、K8s 单 leader controller reconcile、LangGraph 单 graph runtime。**故:外环归 OC 独占。**

**借 Opus ≠ 交环(关键澄清)。** "谁拥有/驱动外环、谁写 board"(必须单一=OC)与"某次重导里那一下用哪个
模型思考"(可借 Opus)**正交**。借法:OC 拥环、拥 board;遇到难路由,把**那个纯函数问题**(给定 board
状态 → 路由怎么走)一次性甩给交互式 Opus-CC 当**无状态 oracle**,CC 返裁决、**OC 写回**,CC 全程不碰
board。→ **不必为借脑而破单写者。** 外环 tick 默认跑 ①(能跑勤),只在撞难路由才升档借 Opus(环自己也"撞墙才爬")。

### 四、内/外环边界契约(本 ADR 核心:形式化两张表)

边界用三镜头照,收敛到一条线:**信息**(board=路由的充分统计量,写回当且仅当会改变外环重导)、
**权限**(内环写"关于自己的事实"、外环写"结构":worker 报状态 / controller 改结构)、
**持久**(写回粒度 = 崩溃时愿意丢掉重来的粒度)。

#### 表 A — 内环每个状态变化 → 去哪(内环侧契约)

| 内环触发 | crosses | 撞 7 硬门? | 处理 | 写什么 | 结构由谁写 |
|---|---|---|---|---|---|
| 卡内推进(第 k 步) | none | 否 | 内环私有 | **不写**(过程,可丢) | — |
| 卡级 checkpoint | none | 否 | 写 board | `status` 自陈(幂等) | 内(自陈,无结构权) |
| 新需求·本卡 scope 内 | none | 否 | 内环直接做 | **不写** | — |
| 新需求·超 scope·同角色同项目 | scope | 否 | 直接做 + 留痕 | `discovery` | 内吐 → OC 决定折叠/兄弟卡 |
| 新需求·需别的角色/手 | role | 否 | 升外环 | `discovery`(`suggest_role`) | **OC** 建卡 + 路由 |
| 新需求·跨项目/repo | project | 否 | 升外环 | `discovery`(`target_project`) | **OC** 在他项目建卡 |
| 撞 blocker(缺凭证/等他卡) | * | 否 | 升外环 | `blocked` | **OC** 标 blocked / surface |
| 任意动作撞 7 硬门 | * | **是** | **HITL** | `gate` + sticky-block | **OC** 交回创始人 |
| 完成 | — | — | 写 board | `done` | **OC** promote 依赖 |
| 失败 | — | — | 写 board | `fail` | **OC** 重路由/重试/升级 |

**一句话规则:** `gate` 优先 → 永远 HITL;否则 `crosses==none` 留内环(只在 checkpoint 写 `status`
自陈);`crosses≥role` 必发 `discovery` 交 OC reconcile;`done/fail/blocked` 永远是自陈事件。
**内环永不对 board 做结构手术(不自己 promote、不自己改路由)。**

`crosses` 取值:`none`(本卡 scope 内)< `scope`(超卡 scope、同角色同项目)< `role`(需别的角色/手)
< `project`(跨项目/repo)。这是 board 该不该被惊动的**机检信号**。

#### 表 B — 外环(OC 单写者)reconcile

| 事件 kind | OC 结构动作 | 用哪个脑 |
|---|---|---|
| `status` | 更新卡进度,无结构变 | — |
| `done` | promote 依赖它的卡 | ① |
| `fail` | 重路由 / 重试 / 升级人 | ① 默认,难则借 Opus |
| `blocked` | 标 blocked + 可能 surface 给创始人 | ① |
| `discovery`(role/project) | 建子卡 + 连依赖 + 路由 | ① 默认,**难路由借 Opus oracle** |
| `gate` | sticky-block,交回创始人 | 人 |

### 五、机械落点:outbox(内)+ reconciler(外)——现成模式,非自研

1. **内环 = 往 outbox 投幂等自陈事件**(不直接改 board 结构):
   ```
   {kind: status|done|fail|blocked|discovery|gate,
    card: <id>, by: <executor>, idempotency_key: <...>,
    payload: { ... }}   # discovery 例:{need, crosses, suggest_role|target_project}
   ```
2. **外环 OC = 唯一消费者**,每 tick(或 board-event 触发)把"上次以来的新事件"按表 B reconcile 成结构。

对位成熟模式:**outbox 模式**(内环投事件)+ **reconciler/controller**(OC 单写者排空 outbox、mutate 控制平面)
+ **黑板架构**(board=共享权威状态,多手对它反应)。glue 只是:把 board 的 comment/事件流接成 outbox,
把"关掉的 dispatcher"重生成"只读 reconcile tick"。

## Considered Options

| 选项 | 优点 | 缺点 | 风险 |
|---|---|---|---|
| **A(选中)内外双环 + 外环 OC 独占 + dispatcher 劈半 + 边界表** | 动态可重路由、不失稳、成本安全、崩溃可续、glue-only | 外环单写=吞吐瓶颈;边界表要维护 | 内环吐事件粒度没调好 → chatter / 外环 thrash(靠"崩溃可续粒度"约束) |
| B 回到 Hermes 统一编排(CC 当 API 手) | 环统一、重路由是母语 | 踩 ③ 封号雷 + auto_decompose 过度编排 | 已被 ADR 0002 否决 |
| C 让外部 CC/Codex 也做外环(借 Opus) | 借到强脑 | 多 agent 对同 board 独立重导 = 多主裂脑 | 正确性破坏;且借脑不必交环(见决策四) |
| D 纯内环、无外环(CC 自己端到端) | 最简 | 单 agent 不全知,多手并发即失序;卡烂在 ready | 跨手编排崩 |

## Consequences

- **好**:动态性被"状态外置 + 幂等重导"吸收,"路由变"= 查表式的"状态变→重导";单写者杜绝裂脑;
  成本安全(外环 ① / pull 执行 ②,无 ③ spawn);内环崩溃可由 board 续上;借 Opus 不破单写者。
- **坏 / 代价**:外环 OC 独占 = 潜在吞吐瓶颈(靠 board 外置 + 幂等 tick + 必要时借 Opus 缓解,暂不引共识);
  内/外环边界表需随真实事件分布校准(v1 **先 log 不硬 enforce**,看 chatter/漏升分布再调 `crosses` 阈值)。
- **后续动作**:
  1. brain-mcp:把"关掉的 dispatcher"重生成**只读 reconcile tick**(外环,跑 ①,零 spawn),实现表 B。
  2. kanban:把 comment/事件流接成 **outbox**(幂等自陈事件 `status|done|fail|blocked|discovery|gate`)。
  3. 内环侧(CC/Codex 指引):按表 A 决定"内环处理 / 吐 outbox / HITL";`crosses` 作为机检信号。
  4. 难路由 **Opus-oracle** 接口:OC 把纯函数路由问题甩给交互式 CC、收裁决、自己写回。
  5. v1 埋点:记每个 `discovery` 的 `crosses` 与"内环本可处理却升了/该升却没升"的分歧,校准边界。

## Links

- Kanban: (现场各角色意见在卡评论)
- depends_on: [[0002]](recenter CC / 三引擎成本)、[[0006]](杠杆环:prepare+execute 反馈)、[[0007]](多脑 CC/Codex 同级 + my_work pull)
- related_to: [[0004]](project scope —— `crosses: project` 的判定依据)
- 记忆:[[hermes-dispatcher-scans-all-boards]]、[[oauth-haiku-shim-caused-account-ban]]、[[hitl-governance-blueprint]]
