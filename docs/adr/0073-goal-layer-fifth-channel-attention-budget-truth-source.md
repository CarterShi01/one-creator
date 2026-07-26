---
id: "0073"
title: "目标层:第五频道 · 注意力配额的真相源 · 焦点顶条降为派生投影 · budget 任何工具不可写"
status: accepted
date: 2026-07-26
deciders: [founder, architect]
tags: [cockpit, goal, attention, information-architecture, declaration-layer, focus, goodhart]
decision: "在 ADR-0065 的四频道之上**新增第五个正交频道「目标」**,位于 消息 ↔ 项目 之间,并为它建一张与 team/project 同构的声明表 `goal/core/goals.yaml`(单文件,3-5 条)。四条裁决:①【目标 ≠ category,不合并】两者作者不同(`category` 是项目自己知道的类型分类、单值;`goal` 是只有创始人知道的注意力轴、**多对多**),强行合并会造出 ADR-0065 花力气斩掉的那种重叠标签。②【归属公理不破】目标声明住在 one-creator repo(= 某个项目的 git)里,与 `team/core/roster.yaml`、`project/core/<slug>.yaml` 并排;目标不是交付物、是**分配轴**,所以『一切皆项目』的归属公理照旧成立,五频道仍然全是投影。③【焦点顶条降为派生】`FocusFrame` 的 `mainline`/`weekly`/`notdoing` 不再独立填写,改为从目标层派生(mainline ← budget 最高的 active goal;weekly ← 该目标下本周有动静的项目;notdoing ← paused 目标 + 被降配额项目)—— 消掉一个第二真相源。④【`budget` / `status` 任何工具不可写】只有创始人在私域手改,`goal_upsert` 与任何 agent 都不得触碰,理由是 Goodhart:整个注意力模型的核心指标是『错配度 = |实际份额 − budget|』,**指标不能被被测者修改**,否则 agent 可以通过改配额让错配自动消失。"
why: "第一性:CLAUDE.md 已把 OC 定义成一台上下文编译器,而编译器必须有一个**参照系**才能判断『这段上下文值不值得占带宽』。ADR-0065 建了四频道,但四个问句里没有一个回答『我为什么值得花时间在这上面』—— 于是所有注意力判断只能拿 `focus.week_top` 当尺子,那是一个**周变量、无配额、人工维护的软标**:它能说『本周想干这三件』,却说不出『我说要创业,可 80% 的 token 烧在基础设施上』。缺的不是一个 tab,是**注意力的分母**。把目标建成一张 as-code 声明表而不是几个前端标签,是因为目标有自己的慢变量真相(为什么要它 / 成功什么样 / 给多少配额 / 何时到期复盘),这些不属于任何单个项目 —— 塞进 project 的 label 会让目标的定义碎在 N 个文件里、无处 review,而 team/ 与 project/ 已经把『声明表 + schema + CI 闸 + 派生视图』这条编译器管线跑通了两遍,第三遍是**应用已验证的模式**,不是造新轮子(glue-only)。选单文件 `goals.yaml` 而非每目标一文件,是因为目标基数极小(3-5),照 `roster.yaml` 的形态比照 `project/core/<slug>.yaml` 的形态更省。焦点降为派生与 budget 不可写这两条不是附带的整洁癖:前者消掉的是**第二真相源**(ADR-0062/0065 反复守的那条线),后者堵的是**自我满足的指标**(治理型 agent 一旦能改自己被考核的分母,整个 ADR-0074 的诊断就退化成噪声)。"
design_refs: ["goal-attention-layer", "project-declaration-layer"]
supersedes: null
superseded_by: null
depends_on: ["0065", "0069"]
related_to: ["0062", "0066", "0071", "0072", "0074", "0075"]
---

# 0073. 目标层(第五频道 · 注意力配额的真相源)

> **一句话(Y-statement)**:在"ADR-0065 建了四频道、但没有一个频道回答『我为什么值得花时间』,
> 导致所有注意力判断只能拿 `focus.week_top` 这个周变量软标当尺子"的 context 下,
> 面对"注意力错配无法被度量"的题,我们决定**新增第五个正交频道「目标」并为它建一张
> 与 team/project 同构的 as-code 声明表**,放弃"把目标做成项目的一个 label"与
> "把目标合并进 `category`",以达成**注意力有分母、错配可计算、焦点顶条不再是第二真相源**,
> 接受**多一张声明表与一条 CI 闸的维护成本**,且 **glue-only**(第三次应用已跑通两遍的
> 『声明表 + schema + CI + 派生视图』管线,不造新机制)。

## 一、缺的不是一个 tab,是注意力的分母

ADR-0065 的四个问句:

| 频道 | 问句 |
|---|---|
| 消息 | 什么需要现在看? |
| 项目 | 我正在用能力干什么? |
| 团队 | 我用什么本事? |
| 基础设施 | 我能调动什么? |

四个都是"是什么 / 有什么 / 在干什么",**没有一个回答"为什么值得"**。

于是任何"注意力配得对不对"的判断只能拿 [`FocusFrame`](../../../oc-cockpit/contract/cockpit.ts) 的
`weekly`(本周重点 ≤3)当参照系。那是个**周变量、无配额、人工维护**的软标:
它能表达"本周想干这三件",表达不了"我说要创业,而 80% 的 token 烧在 os 基础设施上"。

**第五个问句**:

| 频道 | 问句 | 是什么 |
|---|---|---|
| **目标** | 我**为什么**值得花注意力在这上面? | 注意力配额的真相源 · 慢变量 · 季度级 |

## 二、三层注意力模型

```
目标   慢变量 · 季度级 · 有 budget          ← "我为什么值得花注意力"(底层)
  ↓ 分配
项目   归属层 · 周级 · 有成本/产出           ← "注意力实际花在哪"
  ↓ 溢出
消息   投影层 · 实时 · 有 severity           ← "现在需要我处理的那几条"(外显)
```

创始人原话:**"目标是我的 Attention 的底层,消息是外显需要处理的 Attention 消息。"**

由此得到一个可计算的量(ADR-0074 的核心输入):

```
实际份额(goal) = Σ(该目标下项目的 token 成本 + 卡动次数) / 总量
错配度          = |实际份额 − budget|
```

**发现靠机械,解释靠 LLM。** 这条分工是 ADR-0074 成立的前提,而它成立的前提是本 ADR 的 `budget`。

## 三、四条裁决

### 裁决 A:目标 ≠ `category`,不合并

创始人举的例子(创业 / 成长 / 新信息学习)与现有 `category` 闭集
(`os` / `venture` / `knowledge` / `growth` / `ops` / `lab`,见
[`project/core/labels.yaml`](../../project/core/labels.yaml))**高度重叠**。但它们不是同一个东西:

| | `category` | `goal` |
|---|---|---|
| 回答 | 这**是什么**种类的东西 | 这**为什么**值得我花时间 |
| 作者 | 项目自己知道 | **只有创始人知道** |
| 变化 | 几乎不变 | 会变(配额调整 / 到期 / archived) |
| 基数 | 单值 | **多对多** |

多对多是硬证据:`one-creator` 同时服务「创业」与「新信息学习」,而它的 `category` 只能是 `os`。

**两个不同作者的轴强行合并,就会长成 ADR-0065 花力气斩掉的那种重叠标签。** 故:
`category` 闭集**一字不改**,新增独立的 goal 轴,project 侧以 `goals: [..]` 多对多引用。

### 裁决 B:归属公理不破 —— 目标是分配轴,不是交付物

ADR-0065 的归属公理是"一切皆 code、一切皆项目",且"四频道全是投影,真相只在项目的 git 里"。
新增一个持真相的频道,看上去违反。**不违反**:

- 归属公理管的是**交付物的归属**;目标不是交付物,是**分配轴**
- 目标声明的老家就是 `one-creator` 这个项目的 git,与
  [`team/core/roster.yaml`](../../team/core/roster.yaml) 和
  [`project/core/<slug>.yaml`](../../project/core/) 并排 —— **它本身就住在某个项目里**
- 频道仍然是投影:目标频道读的是 `snap.goals`,不持第二份真相

### 裁决 C:焦点顶条从独立真相降为目标的派生投影

ADR-0065 定"焦点(主线 / 本周重点 / 不做清单)不是 tab,是横跨四频道的常驻顶条"。这条**保留**,
但它的**数据来源**改为派生:

| 字段 | 原来 | 现在 |
|---|---|---|
| `mainline` | 人工填 | ← `budget` 最高的 `active` goal |
| `weekly` | 人工填 ≤3 | ← 该目标下本周有动静的项目切片 |
| `notdoing` | 人工填 | ← `status: paused` 的目标 + 被明确降配额的项目 |

**净收益:消掉一个第二真相源。** 原来顶条要人另外维护一份,它与目标层必然打架;
现在顶条是目标层的一个视图,不可能不一致。这正是 ADR-0062/0065 反复守的那条线。

### 裁决 D:`budget` 与 `status` 任何工具不可写(Goodhart 防御)

[`declare_api.py`](../../brain-mcp/intent/control/declare_api.py) 的 `project_upsert` 已经
把 `exposure` 排除在工具之外(单向门)。goal 的对应物是 **`budget` 和 `status`**:

> **指标不能被被测者修改。**
> ADR-0074 的核心产出是"错配度 = |实际份额 − budget|"。如果任何 agent 能改 `budget`,
> 它就能通过调配额让错配消失 —— Goodhart 定律的教科书失效模式。

故 `goal_upsert` 只能改 `title` / `why` / `success` / `horizon`;
**`budget` 与 `status` 只有创始人在私域手改**,任何 MCP 工具、任何意图队列、任何 agent 都不得触碰。

## 四、数据模型(细节见 design/goal-attention-layer)

```yaml
# goal/core/goals.yaml —— 注意力配额的真相源(慢变、人写)
version: 1
goals:
  - slug: venture
    title: 创业
    why: "一句话:为什么这值得占我的注意力"
    budget: 50                          # ★ 注意力配额 %,创始人独占写权
    horizon: 2026-Q4                    # 到期 = 强制复盘点
    success: ["OC 有 3 个外部真实用户"]  # 人写的尺子,给 project-learner 当判据
    status: active                      # ★ active | paused | archived,创始人独占写权
```

project 侧引用(闭集来自上表):

```yaml
# project/core/<slug>.yaml
goals: [venture, learning]
```

四条不变式接进既有的
[`validate_projects.py`](../../project/materialize/model/validate_projects.py)(**不新建校验器**):

1. 每个 active 项目**至少挂 1 个 active goal** —— 无主项目 = 注意力黑洞(这条最值钱)
2. `goals` 引用必须在闭集内
3. `budget` 之和 ∈ [95, 105](软门,只警告)
4. `archived` 目标下不许有 running 项目

## 五、为什么是单文件而不是每目标一文件

`team/core/roster.yaml` 是单文件装 23+ 角色;`project/core/<slug>.yaml` 是每项目一文件。
两种形态都在 repo 里跑着,选哪种看**基数**:目标是 3-5 条、且需要**互相对照**才能判断配额是否合理
(sum ≈ 100 这条不变式天然是全局的),所以照 `roster.yaml` 的单文件形态。

**不为 goal 建三层 materialize 架构** —— 3-5 条声明不需要 resolver / IR / 多手物化器。
它只需要:一个 yaml + 一个 schema + 一段接进 `validate_projects.py` 的校验 + 派生视图里多一个键。

## 六、后果

- **收益**:注意力有了分母,"错配"从主观判断变成可计算的数;焦点顶条不再是第二真相源;
  三张声明表(roster / projects / goals)对称,同一套编译器管线第三次复用;
  为 ADR-0074 的机械诊断提供了硬尺子。
- **代价**:
  1. 多一张声明表 + 一条 CI 闸的维护成本(小,但不是零)
  2. **前端从四频道改为五频道** —— `DomainKey` / `NAV_KEYS` / `DOMAINS` / `deriveDomainAttention`
     都要动,且 [`contract/cockpit.ts`](../../../oc-cockpit/contract/cockpit.ts) 明写"不许在本仓
     擅改字段,要改先回私域对齐" → 规格必须写在 `docs/briefs/` 里(见 B6)
  3. `FocusFrame` 改派生意味着**现有人工填的焦点数据要迁移**,迁移期两套并存会有一段不一致
  4. `budget` 需要创始人**真的去维护**。如果他不填、或填完不复盘,整层退化成装饰
     —— 这是本 ADR 最大的落地风险,靠 `horizon` 到期强制复盘缓解
- **可逆性**:**中高**。目标层是纯增量:goals.yaml 删掉、`goals:` 字段忽略、第五频道摘掉,
  系统回到 ADR-0065 的四频道。唯一不可逆的是 `FocusFrame` 改派生后人工填的那份数据没了
  —— 但那份数据本来就该是派生的。

## 七、后续动作

- 新增 [`docs/design/goal-attention-layer.md`](../design/goal-attention-layer.md)(本 ADR 的 design_ref)
- 扩写 [`docs/design/project-declaration-layer.md`](../design/project-declaration-layer.md)
  的"三表对称"节(team / project / goal)
- ⚠️ **新增 design 章节后必须跑 `gen-design-index.py docs/design` 刷 README 索引**(CI 守 diff)
- ADR-0065 **不标 superseded** —— 本 ADR 是它的**增量修订**(四频道 → 五频道),
  0065 的两条硬裁决(实例归项目 / 系统健康顺缝劈分)与归属公理**全部保留**
- 实施规格见 [`docs/briefs/goal-layer-spec-and-plan.md`](../briefs/goal-layer-spec-and-plan.md)(B1)
  与 [`docs/briefs/cockpit-goal-channel-spec-and-plan.md`](../briefs/cockpit-goal-channel-spec-and-plan.md)(B6)
