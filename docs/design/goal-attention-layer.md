---
doc: design
title: "领域与目标层 — 两个海拔 · 注意力配额的真相源 · 错配度 · 焦点派生"
status: current
summary: "第五频道「目标」的声明层:areas.yaml(永不结束·持配额)与 goals.yaml(有终点·持 horizon)两张表 · 项目归属唯一使错配度不再均分 · 阈值与基准 · FocusFrame 降为派生"
canon_ref: concept-hierarchy
last_reconciled: "2026-08-08"
---

# 领域与目标层(goal-attention-layer)

> 当前状态:**声明层与写通道已落地**(ADR 0073 建、ADR 0076 拆两海拔);
> 座舱侧目标频道已建,正待改造成两层展示。行为以代码为准。
>
> 一句话:**领域是注意力的分母,目标是可完成的节奏。**
> 没有分母,"注意力配得对不对"只能猜;没有节奏,永远做不完的清单会杀死动力。

## 0. 领域 ≠ 目标(本章最重要的一条)

拆分前一条记录同时背着 `budget`(持续)与 `horizon`(有终点),
字面意思是「创业这件事 2026-Q4 到期」—— 到期的是那个目标(拿到 3 个用户),不是创业。
**那是数据模型失真,展示层修不了。**

|  | 领域 Area | 目标 Goal |
|---|---|---|
| 时间 | 永不结束 | 有 `horizon`,到期强制复盘 |
| 判据 | `standard`(什么算健康 —— 维持型) | `success`(达成了没 —— 成果型) |
| 配额 | `budget`(active 求和 ≈100) | 无 —— 分量由其下项目的实际消耗体现 |
| 生命周期 | `active`/`paused`/`archived` | `active`/**`done`**/`dropped` |
| 基数 | 7(业界经验 4–7) | 每领域 1–3 |

**写权的分界线恰好就是这条线**:ADR 0073 裁决 D 凭直觉把 `budget`/`status` 划为
"任何工具不可写"、`horizon`/`success` 划为可写 —— 当时已经摸到了两个海拔,只是没命名。

## 1. 四层注意力模型

```
领域   永不结束 · 有 budget            ← "我为什么值得花注意力"(分母)
  ↓ 分配
目标   有终点 · 有 horizon/success   ← "这一阶段要达成什么"(可完成、可庆祝)
  ↓ 分配
项目   归属层 · 有成本/产出        ← "注意力实际花在哪"
  ↓ 溢出
消息   投影层 · 有 severity          ← "现在需要我处理的那几条"(外显)
```

创始人原话:**"目标是我的 Attention 的底层,消息是外显需要处理的 Attention 消息。"**

**这四层不是包含关系,是转换关系**。每一层的时间尺度、作者、可写性都不同:

| 层 | 时间尺度 | 谁写 | 可写性 |
|---|---|---|---|
| 领域 | 年/季度 | 只有创始人 | `budget`/`status` **任何工具不可写**(0073 裁决 D,0076 搬到领域) |
| 目标 | 季度 | 创始人 + `goal_upsert` | `status` 不可工具写(完成/放弃是人的判断) |
| 项目 | 周 | 创始人 + agent(经意图队列) | `exposure` 单向门,其余可 upsert |
| 消息 | 实时 | 机器(纯投影) | 不可写 —— 它不持真相(ADR 0062/0065) |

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

## 3. 声明:两张表,一个校验器

```
goal/core/areas.yaml    领域 —— 永不结束,持 budget 与 standard · 7 条
goal/core/goals.yaml    目标 —— 有终点,持 horizon 与 success,每条必填单值 area
goal/goal-ops/validate_goals.py   两表 + 交叉引用,一个校验器管完
```

**为什么不新建 `area/` 顶级目录**(ADR 0076 裁决 A):team/project/goal 三表平级
是因为三个**正交问句**;领域与目标是**同一问句的父子两层**。拆成两个顶级目录会让
「每个 Goal 必须属于一个 active Area」跨目录校验 —— 正是 ADR 0069 §8.3 那类静默失败的温床。

**为什么必须两个文件而不是一文件两键**(裁决 B):`dumper/apply.py` 的文本手术按**行首**
`- slug:` 匹配(goals.yaml 注释里早写死"缩进了就 upsert 不到")。两个列表同文件 → 两边项都顶格 → upsert 必串。

```yaml
# goal/core/areas.yaml —— 永不结束的那一层
version: 1
areas:
- slug: venture
  title: 创业变现
  why: "**永久理由** —— 不是这一季的理由(那是 goal 的事)"
  budget: 50                 # ⭐ 仅创始人手改
  standard: "什么算健康"      # 领域没有 success,只有维持标准
  status: active             # ⭐ 仅创始人手改
  objects: [Signal, Idea, Opportunity, Bet, Experiment, Outcome]   # 该域的一等对象

# goal/core/goals.yaml —— 有终点的那一层
version: 1
goals:
- slug: first-3-users
  area: venture              # ⭐ 必填单值,闭集 = areas.yaml
  title: 拿到 3 个外部真实用户
  why: "这一阶段为什么追它"
  horizon: 2026-Q4
  success: ["OC 有 3 个外部真实用户"]
  status: active             # active | done | dropped
```

### 3.1 字段契约

**领域(areas.yaml)**

| 字段 | 必填 | 语义 | 谁可写 |
|---|---|---|---|
| `slug` | ✓ | 唯一标识 = goals/projects 侧 `area` 的引用值 | 创始人 |
| `title` | ✓ | 短标题(人读) | 创始人 · `area_upsert` |
| `why` | ✓ | **永久理由** —— 这个域为什么值得占注意力 | 创始人 · `area_upsert` |
| `budget` | ✓ | ★ **注意力配额 %**。active 求和 ≈ 100 | ⛔ **只有创始人手改** |
| `standard` | ✓ | ★ **维持标准** —— 什么算健康。含 `TODO(...)` 占位 → warning | 创始人 · `area_upsert` |
| `status` | ✓ | `active`\|`paused`\|`archived`(**没有 done** —— 永不结束正是它的定义) | ⛔ **只有创始人手改** |
| `objects` | ✓ | ★ 该域的**一等对象**(内容名词) —— 见 §3.3 | 创始人 · `area_upsert` |

**目标(goals.yaml)**

| 字段 | 必填 | 语义 | 谁可写 |
|---|---|---|---|
| `slug` | ✓ | 唯一标识 = project 侧 `goals[]` 的引用值 | 创始人 |
| `area` | ✓ | ★ 归属领域,**单值**,闭集 = areas.yaml | 创始人 · `goal_upsert` |
| `title` `why` | ✓ | `why` = **这一阶段**的理由(与 area.why 分工) | 创始人 · `goal_upsert` |
| `horizon` | ✓ | 到期 = **强制复盘点**(过期 learner 必报) | 创始人 · `goal_upsert` |
| `success` | ✓ | 成功判据 —— **人写的尺子** | 创始人 · `goal_upsert` |
| `status` | ✓ | `active`\|**`done`**\|`dropped` —— `done` 提供可完成可庆祝的节奏 | ⛔ 工具不可写 |
| ~~`budget`~~ | | **已移至领域** —— 给有终点的东西配额没意义 | — |

### 3.2 为什么 `budget` 与 `status` 不给工具

> **指标不能被被测者修改(Goodhart)。**

`project-learner` 被考核的核心产出是"错配度 = |实际份额 − budget|"。
如果它(或任何 agent)能改 `budget`,就能通过调配额让错配自动消失,整个诊断退化成噪声。
`status` 同理:把一个高错配领域改成 `archived` 也能让告警消失。

**0076 把这条防线整体搬到了领域** —— 配额既然住领域,被测者能改的分母也就该在领域上封死。
`area_upsert` 与 `_apply_area` 的签名里**根本没有**这两个参数,且 declare_api 自检有一条
**签名形状断言**盯着它 —— 哪天被加进签名,自检当场红。

对照:`project_upsert` 已经把 `exposure` 排除在工具之外(单向门)。**同一条纪律的第二个实例。**

### 3.3 每个领域带自己的一等对象

| 领域 | `objects` |
|---|---|
| 创业变现 | Signal / Idea / Opportunity / Bet / Experiment / Outcome |
| 放大器(OC) | Project / WorkItem / Decision / Outcome |
| 认知成长 | Goal / Habit / Reflection / Skill |
| 信息摄入 | Source / Note / Digest |
| 人脉渠道 | Contact / Touchpoint / Ask |
| 财务跑道 | Runway / Position / Threshold |
| 健康精力 | Metric / Habit / Checkup |

**机制不是新造的**:[`docs/briefs/opc-cockpit-draft-design.md`](../briefs/opc-cockpit-draft-design.md) §7 早写着"不同类型的项目会各带一小组
一等对象……由项目自己声明",0076 只把声明位置**从项目上提到领域**(对象语汇按域稳定)。
同章还留了一句被验证的预言:**"代码里要先有这些名字,否则前端会退化成系统监控面板。"**

## 4. 项目侧:归属唯一 + 服务多个

```yaml
# project/core/one-creator.yaml
area: amplifier                          # ★ 必填单值 —— 归属唯一
goals: [first-3-users, explain-every-layer]   # 多值可选,可跨领域
```

| | `area` | `goals[]` |
|---|---|---|
| 语义 | **归属**(它属于哪个域) | **服务于**(它推进哪些目标) |
| 基数 | 单值必填 | 多值可选,可跨域 |
| 用途 | 份额聚合、频道归组 | 目标进展视图 |

**维护型项目只挂 area 不挂 goals**(如"验证 Storage 异机备份可恢复" 属于放大器域但不服务任何有终点的目标)
—— 拆分前的模型无法表达这类。

归属唯一与 ADR 0065 的归属公理同构(**归属唯一,视角多个**),也与 PARA/GTD 的
"project 属于一个 area" 一致。

### 4.1 为什么不能与 `category` 合并

| | `category` | 领域/目标 |
|---|---|---|
| 回答 | 这**是什么**种类的东西 | 这**为什么**值得我花时间 |
| 作者 | 项目自己知道 | **只有创始人知道** |
| 变化 | 几乎不变 | 会变(配额 / 到期 / 归档) |
| 用途 | CI 校验 · 物化路径 · 分组展示 | 注意力预算 · 错配诊断 |

**两个不同作者的轴强行合并,会长成 ADR-0065 花力气斩掉的那种重叠标签。**

> ⚠️ 0076 后 `category`(os/venture/knowledge/growth/ops/lab)与七个内容域确实高度重叠。
> **本轮刻意不动它** —— 废弃与否留后续决策,避免一次改动牽连过多闭集。

### 4.2 与其余三个轴的正交性矩阵

| 轴 | 值域来源 | 回答 | 与领域的关系 |
|---|---|---|---|
| `category` | `project/core/labels.yaml` | 是什么种类 | 正交(§4.1) |
| `division` | `team/core/labels.yaml`(组织树只有一棵) | 归属哪个职能 | 正交 —— 职能是"谁干",领域是"为什么干" |
| `substrate` | 从某台机的 `.git` 状态推导(ADR-0069 第③层) | 物化到什么底座 | 正交 —— 那是物化层观测,不是意图 |
| `exposure` | 声明层 | 出不出私域 | 正交 —— 领域/目标**不参与出境判定**,出境只看 project 的 `exposure` |

## 5. 错配度:注意力模型的核心量(**算在领域上**)

```
实际份额(a) = Σ_{p.area == a} w(p) / Σ_{p ∈ all active} w(p) × 100
其中  w(p)  = α · token成本(p) + β · 卡动次数(p)
错配度(a)   = | 实际份额(a) − budget(a) |
```

### 5.0 ★ 0076 白捡的一个精度:不再均分

拆分前 goals 是多对多,于是一个项目挂 N 个目标时权重只能**均分**。ADR 0073 §5.2 自认:

> "那要求创始人为每个项目再填一组数,而这组数**没有可验证的真相**……均分至少是诚实的近似。"

`area` 单值必填后归属唯一 → **份额可精确计算,这个近似整个消失**。

> ⚠️ 但它只解决**归属精度**。全仓仍缺 per-project token 成本源(见 `docs/TODO.md`),
> 故 S4 照旧跑 `cards-only` 基准并把 `basis` 标出去 —— **别把两件事混为一谈**。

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

归属唯一(`area` 单值必填)后,一个项目的权重**整份计入它的领域** —— 根本没有分配问题。

0076 之前这里是多对多**均分**,而 ADR 0073 §5.2 自认那组数
"**没有可验证的真相**……均分至少是诚实的近似"。归属改单值后这个近似整个消失 ——
也就不再需要"加权归属(share)"那个曾被考虑又否决的方案。

`goals[]` 仍然是多对多,但它**不参与份额计算** —— 只用于目标进展视图。
两件事分开之后,多对多不再污染度量。

## 6. `FocusFrame` 降为派生投影

ADR-0065 定"焦点(主线/本周重点/不做清单)不是 tab,是常驻顶条"。**这条保留**,数据来源改派生:

| 字段 | 派生规则 |
|---|---|
| `mainline` | `budget` 最高的 `status: active` **领域**的 `title` |
| `weekly` | 该领域下**本周有动静**的项目(有卡动 / 有实例 / 有 memory 写入),按权重降序取 ≤3 |
| `notdoing` | `status: paused` 的**领域** `title` + 本周期被明确降配额的领域 |

**净收益:消掉一个第二真相源。** 顶条与领域层不可能不一致 —— 因为它就是领域层的一个视图。

**迁移期风险**:现有 `FocusFrame` 是人工填的(`dumper/focus.yaml`),改派生后那份数据没了。
公网侧已实现派生但 `OC_FOCUS_DERIVED=1` 才开、**默认关**;
迁移纪律:先并排显示一周确认可读,再翻默认值并删 `focus.yaml`。

## 7. 生命周期(两层各一套)

**领域** —— 永不结束,所以它**没有 `done`**:

```
    创始人手建 ──▶ active ◀──── budget 调整(只有创始人手改)
                    │
              ┌─────┴─────┐
              ▼           ▼
           paused      archived
          (暂时不做)   (不再是我的责任)
              │           └─▶ 不变式 12:archived 领域下不许有 running 项目
              └─▶ 进 FocusFrame.notdoing
```

**目标** —— 有终点,`done` 就活在这一层:

```
    active ──▶ done      (达成了 —— 可完成、可庆祝的那一下)
       └────▶ dropped    (不追了)
```

PARA 指出的动力问题:只看永不结束的领域,会让人"年复一年醒来面对同一份永不结束的责任清单"。
**`done` 就是那个 turnover** —— 它是目标层存在的一半理由(另一半是 `horizon`)。

**`horizon` 到期 = 强制复盘点**:learner 必报一条 —— 不是"你做得不好",
而是"这个目标到期了,续 / 改目标 / 标 done,三选一"。

> 这条是本层最大落地风险的对策:**如果创始人不填 budget、或填完不复盘,整层退化成装饰。**
> `horizon` 是唯一一个会主动来找他的字段。

## 8. 校验(接进既有闸,不新建)

**两表自身 + 交叉引用**归 [`goal/goal-ops/validate_goals.py`](../../goal/goal-ops/validate_goals.py)
—— 两张表同目录,一个校验器就能拿到两边(这正是 ADR 0076 裁决 A 不新建 `area/` 目录的理由):

| # | 不变式 | 级别 |
|---|---|---|
| 1 | 两表各过自己的 schema | 硬 |
| 2 | 各表内 slug 唯一 | 硬 |
| 3 | 至少 1 条 active 领域 / active 目标 | 硬 |
| 4 | `goals[].area` ∈ areas 闭集 | 硬 |
| 5 | active 目标不得挂在 archived 领域下 | 硬 |
| 6 | active 领域 `budget` 之和 ∈ [95,105] | 软 |
| 7 | `standard` 含 `TODO(...)` 占位 | 软(同 project 的 description 纪律) |

**跨两份名册的对账**归
[`validate_projects.py`](../../project/materialize/model/validate_projects.py) 第 9-12 条:

| # | 不变式 | 级别 | 为什么 |
|---|---|---|---|
| 9 | 每个项目必须挂在一个 **active 领域**下 | **硬** | 无主项目 = 注意力黑洞。**这条最值钱** |
| 10 | `area` ∈ areas 闭集 且 `goals[]` ⊆ goals 闭集 | **硬** | 同 `category`/`division` 的闭集纪律 |
| 11 | active **领域** `budget` 之和 ∈ [95,105] | 软 | 允许短期不平,但每次 CI 都提醒 |
| 12 | archived 领域 / done、dropped 目标下不许挂还在跑的项目 | **硬** | 声明与现实脱节 |

> **为什么是 `goal-ops/` 而不是 `materialize/model/`**(team/project 的 validator 都住后者):
> `materialize` 承诺的是「编译声明、投影到各手」。**领域/目标什么都不物化**——
> 建一个永远不会装编译器的 `materialize/` 是让目录名承诺一个不存在的东西。
> 故只有两层:`core/`(声明)+ `goal-ops/`(治理工具),同构于 `team/team-ops/`。

## 9. 快照投影

```
goal/core/areas.yaml + goals.yaml
   ↓ project/materialize/compile/views/gen-projects-view.py(顺带输出)
project/.gen/projects.v1.json   { projects: [...], areas: [...], goals: [...] }
   ↓ dumper/adapters/projects.py
BrainSnapshot 的领域/目标键
   ↓ oc-cockpit/panel/src/project.ts
CockpitSnapshot 的领域/目标卡
   ↓ web/src/(目标频道 —— 两层展示)
```

领域卡比声明多四个**计算字段**(投影时算,不进声明层):
`actual_share` / `mismatch` / `level` / `basis`。
**全部由私域算好放进快照** —— 阈值与权重住私域 `thresholds.yaml`,
在前端复制一份就是第二处真相,调阈值时必漂。
唯一在前端算的是 `horizon_expired`(只需要"声明 + 今天",不依赖任何私域计算,
而它是本层唯一会**主动来找创始人**的字段,不能因为某条链路没接就哑掉)。

## 10. 明确不做

- **不为领域/目标建三层 materialize 架构** —— 它们不投影到任何手,只被读
- **不新建 `area/` 顶级目录** —— 父子两层不是三张正交表(ADR 0076 裁决 A)
- **不改 `goal/` 目录名** —— 改成 `attention/` 是纯审美,成本是 ≥6 处引用 + 一个双处同步的闭集
- **本轮不动 `category` 闭集** —— 它与七个内容域确实高度重叠,但废弃与否留后续决策,
  避免一次改动牵连过多闭集
- **不给领域/目标加 `exposure`** —— 出境只看 project;它们是内部的注意力账
- **不做加权归属(share)** —— 归属唯一之后这个问题不存在了(§5.0)
- **不为它们单独建治理角色** —— 三层失配本来就是 `project-learner` 算的(ADR-0074)
