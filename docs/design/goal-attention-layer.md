---
doc: design
title: "目标层 — 注意力配额的真相源 · 三层注意力模型 · 错配度 · 焦点派生"
status: draft
summary: "第五频道「目标」:goals.yaml 声明 · 目标↔项目多对多 · 错配度公式与阈值 · FocusFrame 降为派生 · 与 category/division/substrate 的正交性"
adrs: ["0073", "0074", "0065", "0069"]
last_reconciled: "2026-07-26"
---

# 目标层(goal-attention-layer)

> 当前状态:**设计已定稿,代码未落地**(ADR-0073 accepted;实施见 `docs/briefs/goal-layer-spec-and-plan.md`)。
>
> 一句话:**目标是注意力的分母。** 没有它,"注意力配得对不对"只能猜;有了它,错配是一个可以算的数。

## 1. 三层注意力模型

```
目标   慢变量 · 季度级 · 有 budget          ← "我为什么值得花注意力"(底层)
  ↓ 分配
项目   归属层 · 周级 · 有成本/产出           ← "注意力实际花在哪"
  ↓ 溢出
消息   投影层 · 实时 · 有 severity           ← "现在需要我处理的那几条"(外显)
```

创始人原话:**"目标是我的 Attention 的底层,消息是外显需要处理的 Attention 消息。"**

**这三层不是包含关系,是转换关系**:目标把注意力**分配**给项目;项目把异常**溢出**成消息。
每一层的时间尺度、作者、可写性都不同:

| 层 | 时间尺度 | 谁写 | 可写性 |
|---|---|---|---|
| 目标 | 季度 | 只有创始人 | `budget`/`status` **任何工具不可写**(ADR-0073 裁决 D) |
| 项目 | 周 | 创始人 + agent(经意图队列) | `exposure` 单向门,其余可 upsert |
| 消息 | 实时 | 机器(纯投影) | 不可写 —— 它不持真相(ADR-0062/0065) |

## 2. 五频道里的位置

```
消息  →  目标  →  项目  →  团队  →  基础设施
 ↑        ↑        ↑        ↑         ↑
什么需要  我为什么  我正在用  我用什么   我能调动
现在看?  值得花?  能力干啥? 本事?     什么?
```

**为什么在消息与项目之间**:目标是消息的**底层**(消息是注意力的外显),
又是项目的**上层**(项目是注意力的落地)。位置就是语义。

**为什么不做成顶条**:顶条是取景框(只读投影,要稳);目标需要**编辑 / 复盘 / 看配额分布**,
那是一个可操作面,顶条放不下。两者并存 —— 顶条是目标的本周只读投影(§6)。

## 3. 声明:`goal/core/goals.yaml`

单文件装全部目标(照 `team/core/roster.yaml` 的形态,不照 `project/core/<slug>.yaml`)。
理由:基数极小(3-5 条)且需要互相对照 —— `budget` 求和这条不变式天然是全局的。

```yaml
version: 1
goals:
  - slug: venture
    title: 创业
    why: "为什么这值得占我的注意力(一句话,给未来的自己看)"
    budget: 50
    horizon: 2026-Q4
    success:
      - "OC 有 3 个外部真实用户"
    status: active

  - slug: growth
    title: 成长
    why: "..."
    budget: 30
    horizon: 2026-Q4
    success: ["..."]
    status: active

  - slug: learning
    title: 新信息学习
    why: "..."
    budget: 20
    horizon: 2026-Q4
    success: ["..."]
    status: active
```

### 3.1 字段契约

| 字段 | 必填 | 类型 | 语义 | 谁可写 |
|---|---|---|---|---|
| `slug` | ✓ | `^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$` | 唯一标识 = project 侧 `goals[]` 的引用值 | 创始人 |
| `title` | ✓ | string | 短标题(人读,频道列表 / 顶条) | 创始人 · `goal_upsert` |
| `why` | ✓ | string | **为什么值得** —— 给未来的自己与 learner 的判据背景 | 创始人 · `goal_upsert` |
| `budget` | ✓ | int 0-100 | ★ **注意力配额 %**。全体 active 求和 ≈ 100 | ⛔ **只有创始人手改** |
| `horizon` | ✓ | `YYYY-Qn` 或 `YYYY-MM-DD` | 到期 = **强制复盘点**(过期 learner 必报) | 创始人 · `goal_upsert` |
| `success` | ✓ | string[] ≥1 | 成功判据 —— **人写的尺子**,learner 拿它对照 | 创始人 · `goal_upsert` |
| `status` | ✓ | `active`\|`paused`\|`archived` | 生命周期 | ⛔ **只有创始人手改** |

### 3.2 为什么 `budget` 与 `status` 不给工具

> **指标不能被被测者修改(Goodhart)。**

`project-learner` 被考核的核心产出是"错配度 = |实际份额 − budget|"。
如果它(或任何 agent)能改 `budget`,就能通过调配额让错配自动消失,整个诊断退化成噪声。

`status` 同理:把一个高错配目标改成 `archived` 也能让告警消失。

对照:`project_upsert` 已经把 `exposure` 排除在工具之外(单向门)。**同一条纪律的第二个实例。**

## 4. 目标 ↔ 项目:多对多

```yaml
# project/core/one-creator.yaml
goals: [venture, learning]
```

### 4.1 为什么不能与 `category` 合并

| | `category` | `goal` |
|---|---|---|
| 回答 | 这**是什么**种类的东西 | 这**为什么**值得我花时间 |
| 作者 | 项目自己知道 | **只有创始人知道** |
| 变化 | 几乎不变 | 会变(配额 / 到期 / archived) |
| 基数 | **单值** | **多对多** |
| 用途 | CI 校验 · 物化路径 · 分组展示 | 注意力预算 · 错配诊断 |

硬证据:`one-creator` 同时服务「创业」与「新信息学习」,而它的 `category` 只能是 `os`。

**两个不同作者的轴强行合并,会长成 ADR-0065 花力气斩掉的那种重叠标签。**

### 4.2 与其余三个轴的正交性矩阵

| 轴 | 值域来源 | 回答 | 与 goal 的关系 |
|---|---|---|---|
| `category` | `project/core/labels.yaml` | 是什么种类 | 正交(§4.1) |
| `division` | `team/core/labels.yaml`(组织树只有一棵) | 归属哪个职能 | 正交 —— 职能是"谁干",目标是"为什么干" |
| `substrate` | 从某台机的 `.git` 状态推导(ADR-0069 第③层) | 物化到什么底座 | 正交 —— 那是物化层观测,不是意图 |
| `exposure` | 声明层 | 出不出私域 | 正交 —— 但注意:`goal` 本身**不参与出境判定**,出境只看 project 的 `exposure` |

## 5. 错配度:注意力模型的核心量

```
实际份额(g) = Σ_{p ∈ projects(g)} w(p) / Σ_{p ∈ all active} w(p) × 100
其中  w(p)  = α · token成本(p) + β · 卡动次数(p)
错配度(g)   = | 实际份额(g) − budget(g) |
```

### 5.1 权重与阈值(v1 取值,需跑几周校准)

| 参数 | v1 值 | 理由 |
|---|---|---|
| `α`(token 成本权重) | 0.7 | 成本是最诚实的注意力代理 —— 它不会撒谎 |
| `β`(卡动次数权重) | 0.3 | 补上"人花了时间但没烧多少 token"的那部分 |
| 归一化 | 各自先做 min-max 归一再加权 | 两者量纲差几个数量级 |
| `warn` 阈值 | 错配度 > 15 | 15pt ≈ 一个小目标的整个配额 |
| `high` 阈值 | 错配度 > 30 | 30pt = 配额与现实差了一半以上 |
| 观察窗 | 默认 28 天 | 小于 4 周会被单周波动主导 |

> ⚠️ **阈值第一版必然要么太吵要么太哑。** 它写在 checkup 的配置里、不写死在代码里,
> 跑 4-6 周后按实际噪声率调一次(ADR-0074 §五代价 3)。

### 5.2 多对多带来的份额归属

一个项目挂 N 个目标时,它的权重**在这些目标间均分**(v1 取最简)。

不做"加权归属"(如 `goals: [{slug: venture, share: 0.7}, ...]`)的理由:
那要求创始人为每个项目再填一组数,而这组数**没有可验证的真相** —— 它只会变成拍脑袋。
均分至少是诚实的近似。若日后发现均分严重失真,再引入 share,**但要先有失真的证据**。

## 6. `FocusFrame` 降为派生投影

ADR-0065 定"焦点(主线/本周重点/不做清单)不是 tab,是常驻顶条"。**这条保留**,数据来源改派生:

| 字段 | 派生规则 |
|---|---|
| `mainline` | `budget` 最高的 `status: active` 目标的 `title`;并列时取 `horizon` 最近的 |
| `weekly` | 该目标下**本周有动静**的项目(有卡动 / 有实例 / 有 memory 写入),按权重降序取 ≤3 |
| `notdoing` | `status: paused` 的目标 `title` + 本周期被明确降配额(budget 下调)的目标 |

**净收益:消掉一个第二真相源。** 顶条与目标层不可能不一致 —— 因为它就是目标层的一个视图。

**迁移期风险**:现有 `FocusFrame` 是人工填的,改派生后那份数据没了。
过渡做法:先让派生值与人工值并排显示一周,确认派生结果可读之后再切。

## 7. 生命周期

```
        创始人手建
            │
            ▼
        active ──── budget 调整(创始人手改) ────┐
         │  ▲                                  │
         │  └──────────────────────────────────┘
         │
    ┌────┴────┐
    ▼         ▼
 paused    archived
(暂时不做)  (结束)
    │         │
    │         └─▶ 不变式 4:archived 目标下不许有 running 项目
    └─▶ 进 FocusFrame.notdoing
```

**`horizon` 到期 = 强制复盘点**:learner 的 D2 必报一条 —— 不是"你做得不好",
而是"这个目标到期了,续 / 改配额 / 归档,三选一"。

> 这条是本层最大落地风险的对策:**如果创始人不填 budget、或填完不复盘,整层退化成装饰。**
> `horizon` 是唯一一个会主动来找他的字段。

## 8. 校验(接进既有闸,不新建)

四条不变式加进
[`project/materialize/model/validate_projects.py`](../../project/materialize/model/validate_projects.py):

| # | 不变式 | 级别 | 为什么 |
|---|---|---|---|
| 1 | 每个 active 项目至少挂 1 个 active goal | **硬(阻断)** | 无主项目 = 注意力黑洞。**这条最值钱** |
| 2 | `goals[]` 引用必须在 goals.yaml 闭集内 | **硬** | 同 `category`/`division` 的闭集纪律 |
| 3 | active 目标 `budget` 之和 ∈ [95,105] | 软(警告) | 允许短期不平,但每次 CI 都提醒 |
| 4 | `archived` 目标下不许有 running 项目 | **硬** | 归档了还在跑 = 声明与现实脱节 |

goals.yaml 本身的形校验走新增的 `goal/core/goals.schema.json` +
`goal/goal-ops/validate_goals.py`(极薄,只做 schema + slug 唯一 + 枚举)。

> **为什么是 `goal-ops/` 而不是 `materialize/model/`**(team/project 的 validator 都住后者):
> `materialize` 承诺的是「编译声明、投影到各手」。**goal 什么都不物化**——
> 建一个永远不会装编译器的 `materialize/` 是让目录名承诺一个不存在的东西。
> goal 只有两层:`core/`(声明)+ `goal-ops/`(治理工具),同构于 `team/team-ops/`。

## 9. 快照投影

```
goal/core/goals.yaml
   ↓ project/materialize/compile/views/gen-projects-view.py(顺带输出)
project/.gen/projects.v1.json   { projects: [...], goals: [...] }
   ↓ dumper/adapters/projects.py
BrainSnapshot.goals: GoalRecord[]
   ↓ oc-cockpit/panel/src/project.ts::buildGoals()
CockpitSnapshot.goals: GoalCard[]
   ↓ web/src/(目标频道)
```

`GoalCard` 比 `GoalRecord` 多三个计算字段(投影时算,不进声明层):
`actual_share` / `mismatch` / `attention`。字段级 spec 见 `docs/briefs/cockpit-goal-channel-spec-and-plan.md`。

## 10. 明确不做

- **不为 goal 建三层 materialize 架构** —— 3-5 条声明不需要 resolver / IR / 多手物化器
- **不改 `category` 闭集** —— 一字不动
- **不给 goal 加 `exposure`** —— 出境只看 project;goal 是内部的注意力账,不出境
- **不做加权归属(share)** —— 均分,除非拿到失真的证据(§5.2)
- **不为 goal 单独建治理角色** —— 目标↔项目失配本来就是 `project-learner` 算的(ADR-0074)
