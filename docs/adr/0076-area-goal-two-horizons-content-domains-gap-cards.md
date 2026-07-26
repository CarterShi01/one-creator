---
id: "0076"
title: "领域层:Area 与 Goal 拆成两个海拔 · 七内容域各带一等对象 · 频道内部是 gap 卡片 · 概念层收口成 canon"
status: accepted
date: 2026-07-27
deciders: [founder, architect]
tags: [concept-hierarchy, goal, area, attention, information-architecture, declaration-layer, para, gtd]
decision: "把 ADR 0073 建的 goal 层拆成**两个海拔**:①【领域 Area】永不结束、要维持标准、持 `budget` 与 `standard`,新表 `goal/core/areas.yaml`(7 条,单文件);②【目标 Goal】有终点、持 `horizon` 与 `success`、`status` 增加 `done`,`goals.yaml` 每条必填单值 `area` 指回领域,并**移除 `budget`**。project 侧加**必填单值 `area`**(归属唯一)、`goals[]` 降为可选多值(服务于哪些目标,可跨域)。四条裁决:【A·不新建 `area/` 顶级目录】team/project/goal 三表平级是因为三个正交问句,而 Area 与 Goal 是同一问句的父子两层;拆成两个顶级目录会让『每个 Goal 必须属于一个 active Area』跨目录校验,正是 ADR 0069 §8.3 那类静默失败的温床。故 Area 住 `goal/core/`,与 goals.yaml 并排,目录名 `goal/` 保留。【B·必须两个文件而非一文件两键】`dumper/apply.py` 的文本手术按**行首** `- slug:` 匹配,两个列表同文件会串。【C·七个内容域各带一等对象】`areas.yaml` 的 `objects` 声明该域的内容名词(创业变现带 Signal/Idea/Opportunity/Bet/Experiment/Outcome 等),机制沿用 opc-cockpit §7『不同类型的项目各带一小组一等对象、由项目自己声明』,只是声明位置从项目上提到领域。【D·域只贯穿注意力链】领域→目标→项目→消息共用域轴;能力层(团队/基建)**不按域切**,它用自己的『谁替我做 × 靠什么做』网格。另立两条表述:概念层收口成 `docs/design/concept-hierarchy.md`(canon),并写死『五频道是导航语言,概念是五海拔+两横切』与『每个频道的内部结构是 gap 卡片,不是分类』;归属公理升级为『一切**声明**皆住在某个项目的 git 里』。"
why: "第一性:ADR 0073 把 `budget`(持续)与 `horizon`/`success`(有终点)塞进同一条记录,直接产生了一处可验证的失真 —— 种子数据里 `venture` 这条同时是『创业』(永不结束)和『2026-Q4 到期』,字面读就是『创业这件事本季度结束』。到期的是那个目标(拿到 3 个外部用户),不是创业本身。这不是展示层能修的,是数据模型错了。更硬的证据是:0073 裁决 D 凭直觉把 `budget`/`status` 划为『任何工具不可写』而 `horizon`/`success`/`why` 划为可写 —— **那条写权分界线恰好就是 Area/Goal 的分界线**,设计当时已经摸到了两个海拔,只是没命名。业界三个成熟范式独立地做了同一次拆分:PARA 把 Projects(有终点)与 Areas of Responsibility(永不结束、要维持标准)分开,并点名『只用 area 的镜头看工作,你永远不知道盘子里有多少,于是每个 area 都感觉比实际更重』——这正是创始人反馈的『看不清楚』的定义;GTD 六海拔把 H2 Areas of focus(4-7 个、ongoing、maintenance)与 H3 Goals(specific outcome by a specific date)分成两层,而七个域正落在 4-7 这个区间;Daniel Miessler 的 PAI/LifeOS 在 Life Dashboard 里把 Telos 与 Goals 做成分开的两个路由,并把 Health/Finances 做成一等 tab。第二,内容对象的丢失是可追溯的回归:opc-cockpit §7 原本定义了 Signal/Idea/Opportunity/Bet/Experiment/Outcome/Learning 等一等对象,并留下一句预言『代码里要先有这些名字,否则前端会退化成系统监控面板』;ADR 0065 重构四频道时把六块里的「机会」与「学习」两个纯内容块吸收进项目与投影层,一等对象降级成『项目内部语汇』,此后没在任何 UI 出现过 —— 前端确实退化成了按声明字段(category/division/substrate/exposure)分组的监控面板。把 objects 放回领域这个一等位置,是修这次回归而不是加新概念。第三,`area` 单值必填带来一个白捡的收益:0073 §5.2 因为 goals 多对多被迫做『一个项目挂 N 个目标时权重均分』,并自认『这组数没有可验证的真相……均分至少是诚实的近似』;归属唯一之后份额可精确计算,均分这个近似整个消失(注意:这只解决归属精度,per-project token 成本源仍缺,S4 仍跑 cards-only 基准)。最后,选『不新建顶级目录』而非对称建 `area/`,是因为新增一张顶级声明表要走 ADR 0069 §8.1 全矩阵 11 格,并再造一个必须在两仓两处代码同步的意图 target 闭集 —— 而 Area 与 Goal 之间是父子引用,跨目录校验只会把静默失败的面积做大。"
design_refs: ["concept-hierarchy", "goal-attention-layer", "project-declaration-layer"]
project: "one-creator"
supersedes: null
superseded_by: null
depends_on: ["0073", "0069", "0065"]
related_to: ["0062", "0074", "0075"]
kanban: ""
---

# 0076. 领域层(Area 与 Goal 两个海拔)

> **一句话(Y-statement)**:在"ADR 0073 把持续量(`budget`)与有终点量(`horizon`/`success`)
> 塞进同一张 `goals.yaml`,导致 `venture` 这条记录字面意思是『创业 2026-Q4 到期』"的 context 下,
> 面对"注意力的参照系既要有永久的配额、又要有可完成可庆祝的节奏"这道题,
> 我们决定**把它拆成领域(永不结束)与目标(有终点)两个海拔,并让七个内容域各带自己的一等对象**,
> 放弃"新建 `area/` 顶级目录"与"只在展示层区分",
> 以达成**数据模型不再失真 · 份额可精确归属 · 被 0065 弄丢的内容对象回到一等位置**,
> 接受**改造一套刚落地并跑通的 goal 层(契约/前端/阈值都已按单层定型)**的代价。

## 一、失真是可验证的,不是审美问题

拆分前的种子数据:

```yaml
- slug: venture
  title: 创业
  budget: 50            # 持续的
  horizon: 2026-Q4      # ← 字面意思:"创业"这件事 2026-Q4 到期
  success: ["OC 有 3 个外部真实用户"]
```

到期的是那个目标,不是创业。**展示层修不了这个** —— 你没法在前端假装同一条记录
既是永久的又是有期限的。

而字段其实早就自己分好了组,只是没被命名 —— 0073 裁决 D 划的那条写权线:

| 字段 | 性质 | 0073 的写权 |
|---|---|---|
| `budget` `status` | 持续 → **领域** | ⛔ 任何工具不可写(Goodhart) |
| `horizon` `success` | 有终点 → **目标** | ✅ `goal_upsert` 可改 |

**凭直觉划的写权分界线,恰好就是两个海拔的分界线。**

## 二、业界三个范式独立做了同一次拆分

- **PARA**(Tiago Forte):Projects(有终点)vs Areas of Responsibility(永不结束、要维持标准)。
  他给一位高管做教练时发现对方的"项目清单"里**没有一项是项目,全是 area**,并点名后果:
  *"as long as you view your work through the lens of areas, you'll never quite know just how much
  is on your plate — every area feeling more burdensome than it really is."*
  ——**这正是创始人反馈的"看不清楚"的定义。**
- **GTD 六海拔**:H2 Areas of focus(**4–7 个**、ongoing、maintenance)≠ H3 Goals
  (*specific outcome by a specific date*)。七个内容域正落在 4–7 区间。
- **PAI / LifeOS**(Daniel Miessler,最相似的开源实现):Life Dashboard 把 **Telos 与 Goals
  做成分开的两个路由**,并把 Health / Finances / Business 做成一等 tab。
  ⚠️ 它的 22 个路由**不可抄** —— 直接违反 ADR 0062 的"tip 尺寸恒定 = 创始人带宽"。

## 三、四条裁决

### 裁决 A:不新建 `area/` 顶级目录

team / project / goal 三表平级,是因为它们回答**三个正交问句**(谁 / 什么 / 为什么)。
Area 与 Goal 回答的是**同一问句的两个海拔** —— 父子,不是兄弟。

拆成两个顶级目录的代价是具体的:新增一张顶级声明表要走 ADR 0069 §8.1 全矩阵 11 格
(声明源/schema/校验闸/派生视图/applier/MCP 工具/意图 target/快照投影/频道/治理 profile/不可写字段),
且 §8.3 已经点名意图 `target` 闭集在**两个仓两份代码**里各写一遍、"只改一处是静默失败"。
更关键的是:"每个 Goal 必须属于一个 active Area"这条不变式**跨目录校验**,
正是那类静默失败的温床。

故:`areas.yaml` 与 `goals.yaml` **并排住 `goal/core/`**,一个校验器管完。
**目录名 `goal/` 保留** —— 改成 `attention/` 是纯审美,成本是 ≥6 处引用加一个双处同步的闭集。

### 裁决 B:必须两个文件,不是一个文件两个键

硬的实现级理由:`dumper/apply.py` 的文本手术按**行首** `- slug:` 匹配
(`goals.yaml` 注释里已写死"缩进了就 upsert 不到")。两个列表放同一文件,
两边的项都是 `- slug:` 顶格 → upsert 必然串。

### 裁决 C:七个内容域各带自己的一等对象

`areas.yaml` 的 `objects` 字段声明该域的内容名词:

| 域 | objects |
|---|---|
| 创业变现 | Signal / Idea / Opportunity / Bet / Experiment / Outcome |
| 放大器(OC) | Project / WorkItem / Decision / Outcome |
| 认知成长 | Goal / Habit / Reflection / Skill |
| 信息摄入 | Source / Note / Digest |
| 人脉渠道 | Contact / Touchpoint / Ask |
| 财务跑道 | Runway / Position / Threshold |
| 健康精力 | Metric / Habit / Checkup |

**机制不是新造的**:[`opc-cockpit.md`](../design/opc-cockpit.md) §7 早写着
"不同类型的项目会各带一小组一等对象(如成长类项目:`Goal / Habit / Reflection / Skill`……),
由项目自己声明",本 ADR 只把声明位置**从项目上提到领域**(对象语汇是按域稳定的,不是按项目)。

同章还留了一句被验证过的预言:

> **"代码里要先有这些名字,否则前端会退化成'系统监控面板'。"**

ADR 0065 重构四频道时,原六块里的「机会」与「学习」两个纯内容块被吸收进项目与投影层,
一等对象降级成"项目内部语汇" —— 此后没在任何 UI 出现过,前端确实退化成了按声明字段
(`category`/`division`/`substrate`/`exposure`)分组的监控面板。**本裁决是修这次回归。**

### 裁决 D:域只贯穿注意力链,不强推能力层

`领域 → 目标 → 项目 → 消息` 共用域轴;**团队与基建不按域切**。

理由:能力是通用的。`architect` 同时服务创业与放大器;一台机器不属于任何生活域。
强行按域切会把同一个角色复制进多个格子,更糊。能力层用自己的轴:
团队问"**谁**替我做",基建问"**靠什么**做",两者共用行标签,网格自然浮现。

## 四、数据模型

```yaml
# goal/core/areas.yaml —— 永不结束,持配额与维持标准
- slug: venture
  title: 创业变现
  why: "永久理由,不是这一季的"
  budget: 50                 # ⛔ 仅创始人手改
  standard: "什么算健康"      # ★ 新 —— 领域没有 success,只有维持标准
  status: active             # ⛔ 仅创始人手改
  objects: [Signal, Idea, Opportunity, Bet, Experiment, Outcome]

# goal/core/goals.yaml —— 有终点,可完成
- slug: first-3-users
  area: venture              # ★ 新:必填单值,闭集 = areas.yaml
  horizon: 2026-Q4
  success: ["..."]
  status: active             # ★ 增加 done —— 目标会完成
  # budget 已移除(那是领域的)

# project/core/<slug>.yaml
area: os                     # ★ 新:必填单值 —— 归属唯一
goals: [first-3-users]       # 降为可选多值 —— 服务于哪些目标,可跨域
```

**维护型项目只挂 `area` 不挂 `goals`**(如"备份 kanban.db" 属于放大器域但不服务任何有终点的目标)
—— 这类在拆分前的模型里无法表达。

### 白捡的收益:错配度不再均分

0073 §5.2 因 goals 多对多被迫"权重在这些目标间均分",并自认
"那组数**没有可验证的真相**……均分至少是诚实的近似"。
`area` 单值后归属唯一 → 份额可精确计算,均分这个近似整个消失:

```
实际份额(area) = Σ_{p.area == area} w(p) / Σ_all × 100
```

> ⚠️ 这只解决**归属精度**。全仓仍缺 per-project token 成本源(见 `docs/TODO.md`),
> 故 S4 仍跑 `cards-only` 基准 —— 精度问题没被本 ADR 解决,别混为一谈。

## 五、两条表述的收口

- **概念层收口成 canon**:新增 [`docs/design/concept-hierarchy.md`](../design/concept-hierarchy.md),
  写死"**五频道是导航语言,概念是五海拔 + 两横切**"与"**每个频道的内部结构是 gap 卡片,不是分类**"。
  后者的依据是 ADR 0062 的第一约束:tip 尺寸恒定 —— 七个领域 × 一张卡,底层再长也是七张;
  按分类摆开则随底层增长而变大,那正是冰山淹没水线。
- **归属公理升级**:0065 的"一切皆 code、一切皆项目" → **"一切声明皆住在某个项目的 git 里"**。
  省掉每加一张声明表就要重打一次的官司(0073 曾为此专门写过裁决 B)。

## 六、后果

- **收益**:数据模型不再失真;份额可精确归属;被 0065 弄丢的一等对象回到一等位置;
  概念层第一次有单一真相源;`done` 状态给出可完成、可庆祝的节奏(PARA 指出的动力问题)。
- **代价**:
  1. **改造一套刚落地并跑通的 goal 层** —— 契约(`GoalRecord`/`GoalCard`)、fixture、
     前端 `GoalDomain.tsx`、私域 `thresholds.yaml` 与份额计算都已按单层 goal 定型
  2. 意图 `target` 闭集要加 `area`,**两仓两处必须同时改**(只改一处 = 静默失败)
  3. 七个领域里有三个(人脉渠道 / 财务跑道 / 健康精力)在系统里**零存量** ——
     声明先立起来,数据源另说(人的产能来自 `founder-ambient/`,见 concept-hierarchy §4)
- **可逆性**:中。`areas.yaml` 删掉、`area` 字段忽略、`budget` 搬回 goals 即回到 0073 形态。
- **0073 不标 superseded** —— 本 ADR 是它的**增量修订**(同 0065 被 0073 修订的先例);
  0073 的裁决 A(目标 ≠ category)、裁决 C(FocusFrame 派生)、裁决 D(Goodhart)**全部保留**,
  裁决 D 的作用对象从 goal 改为 area。

## 七、后续动作

- 改的设计章节 = `design_refs`:`concept-hierarchy`(新建)· `goal-attention-layer`(改写为两层)·
  `project-declaration-layer`(三表对称 → 加 area 一列)
- ⚠️ 新增 design 章节后必须跑 `gen-design-index.py docs/design` 刷 README 索引(CI 守 diff)
- `project.category` 与七个内容域高度重叠(`os`/`venture`/`knowledge`/`growth`/`ops`/`lab`),
  **本 ADR 不动它** —— 废弃与否留后续决策,避免一次改动牵连过多闭集

> 注:这是**决策档案**,不是现状参考。系统**现在**怎么样看
> [`docs/design/concept-hierarchy.md`](../design/concept-hierarchy.md);本文过期会被加历史 banner。
