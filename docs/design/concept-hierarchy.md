---
doc: design
title: "概念层级 — 五海拔(使命/领域/目标/项目/WorkItem)+ 两横切 · Task 下沉执行域"
status: current
summary: "OC 顶层概念的单一真相源:使命/领域/目标/项目/WorkItem 五海拔 + 消息与记忆两横切；Project Intent 是 Project 内部规范图，不新增业务海拔；WorkItem 是业务改变与共享 Context 的最小持久单元。"
canon: concept-hierarchy
domains: [goal, project, workitem]
adrs: ["0113", "0112", "0110", "0109", "0062", "0065", "0069", "0073", "0074", "0075", "0076", "0077", "0081", "0086"]
last_reconciled: "2026-08-11"
---

# 概念层级(concept-hierarchy)

> **本章 = OC 顶层概念的单一真相源。** 想知道"这个系统按什么分层、每一层里装什么" → 读这里。
> 决策史在 ADR;座舱把它渲染成什么样见 [`opc-cockpit.md`](opc-cockpit.md)(本章的 UI 投影);
> agent 那一路的编译产物见 [`../abstraction-layers-overview.md`](../abstraction-layers-overview.md)。
>
> 一句话:**产品导航是人的生命周期语言,不是概念层级。概念是五海拔 + 两横切；执行 Task 是
> WorkItem 下的执行域细节，不再占一个业务海拔。**

## 0. 为什么需要这一章

在它之前,"OC 怎么分层"没有单一真相源 —— 有四套各自自洽、各有权威文档、却从未同框的"层":
信息架构五频道(0065/0073)· 运行时正交轴(abstraction-layers-overview)· 能力栈 L1/L2/L3
(system-model)· 系统拓扑 L0–L4(system-topology)。后三套**都是建基础设施时抽象出来的**,
本该住在某一格里,却因为 `docs/design/` 索引是平的而与顶层概念平铺在同一海拔。

三套的归位(它们没有一个溢出到本章之外,这反证本章是完备的):

| 镜头 | 真实身份 | 归位 |
|---|---|---|
| 能力栈 L1/L2/L3 | 能力的**主权轴**(谁掌控 = 锁死风险),不是层 | 能力海拔的一个维度 |
| 系统拓扑 L0–L4 | 基础设施的**第二读面**(拓扑视角) | 基础设施内部,与五桶 `category` 并列 |
| 声明→运行态→物化 | **横切机制**,不是层 | 各声明表共用的落地管线 |

> **命名纪律**:`L` 编号只在各自镜头内有效。跨镜头引用必须带镜头名(如"拓扑 L3"/"能力栈 L3"),
> **禁止裸用 `L2`/`L3`** —— 它们在两套体系里语义不同(L2 = 通用平台 / 容器内动态;
> L3 = 垂直工具 / 跨机承载机)。

## 1. 五海拔

```
使命          超级个体 = 上下文操作系统            CLAUDE.md(不在本仓声明层里)
  ↓
领域 Area     永不结束 · 要维持标准 · 有注意力配额   goal/core/areas.yaml
  ↓ 分配
目标 Goal     有 horizon + success · 可完成         goal/core/goals.yaml
  ↓ 分配
项目 Project  有终点的多步工作 · 归属唯一           project/core/<slug>.yaml
  │ 内部规范  Project Intent graph · 意图/约束/假设/决定/证据  project-intent://<project>
  ↓ 分配
WorkItem      一次完整业务改变 · 共享 Context · 整体验收  workitem 索引 + 项目 docs/work/
  ↓ 执行
Task/Card     单 Role 可独立执行的 DAG 节点           Execution(Backlog + oc.db)
```

WorkItem 替换旧图里的“行动/Task”作为业务海拔，但不吞消息:**WorkItem 持业务改变和 Context，消息仍是
向上横切投影。** 具体 Task/Card 只在工作需要分工、排队、依赖、重试或审计时由 Execution 域创建；简单、
当场完成的交互不强制造 WorkItem 或 Card。边界见 [`workitem-execution.md`](workitem-execution.md)。

### 1.3 Project Intent 不增加第六个业务海拔

Project Intent 是 **Project 内部结构**，不是 Goal 与 Project 之间的新层，也不是 WorkItem 的上级
backlog。业务 Goal 回答“为什么把资源投给这个 Project”；Project Intent 回答“Project 内部当前
相信什么、受什么约束、哪些决定已经生效”；WorkItem 回答“下一次完整业务改变是什么”。

因此正确关系是：`Goal → Project〔Project Intent graph〕→ WorkItem`。Intent 节点可以被多个
WorkItem 引用，同一个 WorkItem 也可以服务多个 Intent；不把两边复制成父子字段，引用与反向索引
读时派生。完整协议见 [`project-intent.md`](project-intent.md)。

### 1.1 领域 ≠ 目标(本章最重要的一条)

**领域永不结束,目标有终点。** 这不是措辞讲究,是两个不同的东西被压在一层会产生失真 ——
拆分前 `venture` 这条记录同时背着 `budget`(持续)与 `horizon: 2026-Q4`(有终点),
字面意思是"创业这件事 2026-Q4 到期"。到期的是那个目标(拿到 3 个用户),不是创业。

|  | 领域 Area | 目标 Goal |
|---|---|---|
| 时间 | 永不结束 | 有 `horizon`,到期强制复盘 |
| 判据 | `standard`(什么算健康 —— 维持型) | `success`(达成了没 —— 成果型) |
| 配额 | `budget`(注意力 %,active 求和 ≈100) | 无 —— 分量由其下项目的实际消耗体现 |
| 生命周期 | `active` / `paused` / `archived` | `active` / **`done`** / `dropped` |
| 基数 | 7(业界经验 4–7) | 每领域 1–3 |

**`done` 是刻意的**:领域永远做不完,只看领域会杀死动力;目标提供可完成、可庆祝的节奏。

**写权的分界线恰好就是这条线**:`budget`/`status` 是领域的控制器(任何工具不可写,Goodhart 防御);
`horizon`/`success`/`why` 是目标的内容(`goal_upsert` 可改)。拆分之前这条分界线已经存在,
只是没被命名 —— 见 [ADR 0076](../adr/0076-area-goal-two-horizons-content-domains-gap-cards.md)。

### 1.2 七个内容域(领域海拔的实际取值)

| 域 | 一等对象 |
|---|---|
| 创业变现 | `Signal / Idea / Opportunity / Bet / Experiment / Outcome` |
| 放大器(OC) | `Project / WorkItem / Decision / Outcome` |
| 认知成长 | `Goal / Habit / Reflection / Skill` |
| 信息摄入 | `Source / Note / Digest` |
| 人脉渠道 | `Contact / Touchpoint / Ask` |
| 财务跑道 | `Runway / Position / Threshold` |
| 健康精力 | `Metric / Habit / Checkup` |

**每个领域带自己的一等对象**,由 `areas.yaml` 的 `objects` 声明。机制不是新造的 ——
[`opc-cockpit.md`](opc-cockpit.md) §7 早就写着"不同类型的项目会各带一小组一等对象……由项目自己声明",
本章只是把声明位置从项目上提到领域(因为对象语汇是**按域**稳定的,不是按项目)。

同章还留了一句被验证过的预言:

> **"代码里要先有这些名字,否则前端会退化成'系统监控面板'。"**

0065 重构成四频道时,原六块里的「机会」与「学习」两个纯内容块消失,一等对象降级成
"项目内部语汇",此后没在任何 UI 出现过 —— 前端确实退化成了按声明字段分组的监控面板。
**本章把这些名字放回一等位置,就是为了不再犯第二次。**

## 2. 两横切

```
              ┌──────── 消息(向上 · 瞬时 · 给人看) ────────┐
              └──────────────△───────────────────────────┘
                             │ 溢出
  领域 ──分配──▶ 目标 ──分配──▶ 项目 ──分配──▶ WorkItem ──调用──▶ 能力(团队 × 基建)
                               │            └─执行─▶ Backlog Task DAG + oc.db Run
                               │ 沉淀
              ┌──────────────▽───────────────────────────┐
              └──────── 记忆(向下 · 累积 · 给未来编译用) ──┘
```

|  | 消息 | 记忆 |
|---|---|---|
| 方向 | 向上投影 | 向下沉淀 |
| 时间 | 瞬时 | 累积 |
| 主体(ADR 0100) | C0 `hand-session` | C3 `principal` / C2 `project` |
| 持久档 | **卡内之前**(旧 tier 0;C0 已登记但 `truth_owner: federated`) | **长期**(旧 tier 3:`runlog` archive + `memory` curated) |
| 给谁 | 给人**现在**看 | 给**未来的编译**用 |
| 真相 | 不持(指回老家) | **持** —— 中心 Memory 空间自 ADR 0098 起是 authority,不再"指回老家" |
| 状态 | ✅ 已建 | 🟡 **部分已建**:`memory` 落地(中心空间 + 六个工具 + 归属闸),`runlog` 写侧仍未建、座舱仍无读面 |

> ★ **两横切不是与「持久度三档」竞争的第二套模型 —— 它们是那根轴的两个端点。**
> 消息 = 最短的一端(瞬时,投影出去就没了),记忆 = 最长的一端(跨任务累积)。
> 中间那两段(**单期** = 一次改变的存续期、**长期 tier 2** = 系统存续)此前没被命名,
> 由 [`context-plane.md`](context-plane.md) §2.4 补齐。
> 同一根轴、四个刻度;本章只拥有两端,中间两段归 `context` canon。
>
> ⚠️ **ADR 0100 换了轴**:组织轴从持久度改成**主体**(C0 手侧会话 / C1 WorkItem / C2 project /
> C3 principal),`tier` 降为 `(subject, medium)` 的派生值。上表加了一行标出两端的 subject;
> 「两端 + 中间两段」这个结构没变,只是编号方式换了。现状见 [`context-layers.md`](context-layers.md)。

**记忆横切面此前未建**,但名字必须先在(§1.2 那条教训)。当时缺口是实在的、有三条硬证据:

1. `BrainSnapshot` 有一等键 `learning: {memory, notebook}`,编译到 `CockpitSnapshot` 时**整个被丢**
   —— 而 `contract/snapshot.ts` 的注释自己写着:那一步转换在 `panel/src/project.ts`,
   "**那里正是上下文编译发生的地方**"。
2. `memory` 是意图 `target` 闭集成员却不是任何频道 —— **能写不能看**,是唯一的写读不对称。
3. 双向 bus 的 scope 恰好是 `team + memory`(ADR 0063 裁决 E)—— 两者在跨域协议里平级,
   team 有频道,memory 没有。

按使命,这一层的分量最重:**"复利仍在,但复利的是被管理好的上下文"** —— 记忆就是那个被复利的东西。

**进展(2026-08-08)**:三条证据里的第 1、3 条已被 ADR 0098 解掉 —— 中心 Memory 空间落地、
`project.members` 承重成可见性判据、memory 域三层(布局/业务/索引)建起。
**第 2 条仍成立**:`memory` 依旧**能写不能看**,`audience: user` 那一份编译还没有;
这正是 [`context-layers.md`](context-layers.md) §11 缺口 #3。设计见
[`memory-plane.md`](memory-plane.md);当前卡在哪见 [`../TODO.md`](../TODO.md)。

## 3. 两个采样率:焦点顶条与消息甲板

它们是同一件事的两个采样率,不是"一个 tab 加一个顶条":

| | 焦点顶条 | 消息甲板 |
|---|---|---|
| 投影源 | 领域层(慢变量) | Task + 三域异常(快变量) |
| 定什么 | **看什么范围**(取景框) | **现在做什么**(待办) |

推论:**座舱自身的健康(新鲜度 / 意图状态 / 主题)不属于取景框** —— 它既不是注意力也不是能力,
按 ADR 0065 裁决 A 它是"某个东西的运行态",归项目/基建,不该占顶栏那个位置。

## 4. 域的作用范围:只贯穿注意力链

**七个内容域贯穿 `领域 → 目标 → 项目 → Task → 消息` 这条注意力链,不强推到能力层(团队/基建)。**

理由:能力是通用的。`architect` 同时服务创业与放大器;一台机器不属于任何生活域。
按域强切能力层,同一个角色会被复制进多个格子,反而更糊。

能力层用它自己的轴:团队问"**谁**替我做",基建问"**靠什么**做" —— 同一问题的两半,
所以两个频道共用一套行标签,网格自然浮现(哪个角色坐哪只手、那只手在哪台机、产能够不够)。
数据不合并(联邦引用不吞并),只做交叉引用。

## 5. 每个频道的内部结构是 gap 卡片,不是分类

> **一眼看清 = 看到 gap,不是看到分类。**

分类再准也只是把东西摆整齐,摆整齐 ≠ 看得清。而且只有 gap 卡片满足 ADR 0062 的第一约束
(tip 尺寸 = 创始人带宽,**恒定**):七个领域 × 一张卡,底层再长也是七张;
"按分类摆开"则随底层增长而变大 —— 那恰恰是冰山淹没水线。

| 频道 | gap 是什么 |
|---|---|
| 领域 | 配额 vs 实际烧掉 · 几个活目标 · 上次动是何时 |
| 项目 | 理想态判据 vs 当前证据 |
| Task | 成功判据 vs 当前状态 · 球在谁手里 · 下一真实动作 |
| 团队 | 要做这些事**需要**什么本事 vs **有**什么 |
| 基建 | 要跑这些事**需要**什么产能 vs **有**什么 |
| 消息 | 按**可行动性**排:等我拍板 / 该我知道 / 可忽略 |

## 6. 归属公理(升级表述)

ADR 0065 立的是"一切皆 code、一切皆项目"。加了 goal/area 两张声明表之后,更准的表述是:

> **一切声明皆住在某个项目的 git 里。**

`areas.yaml` / `goals.yaml` / `roster.yaml` / `project/core/` / `workitem/core/` 全都住在
`one-creator` 这个项目里。`workitem/core/` 声明业务协议；WorkItem 实例按 Project 持久化，快变
Card/DAG 只留在 Backlog,lease/run event 只留在 `oc.db`;两者由 Storage 托管物理落点。
公理管的是**交付物与声明的归属**(源码住哪),不管**交互**(从哪个视角看、在哪动手)。
**归属唯一(项目),视角多个(频道投影)。**

这条表述省掉了每加一张声明表就要重打一次的官司(0073 曾为此专门写过裁决 B)。

## 7. Cockpit 生命周期 = 人分辨率导航语言

座舱顶层按人的生命周期组织为**收件箱 / 运行 / 记录 / 地图**,地图再索引目标 / 项目 /
团队 / 基础设施。**那是人面组织方式,不是概念层级。** 两者的对应:

| 概念 | 导航 |
|---|---|
| 领域 + 目标(两海拔) | 「目标」频道(一个入口,内部两层) |
| 项目 | 「项目」频道 |
| WorkItem | 「运行」页(业务目标、整体验收、异常摘要) |
| Card / Run | WorkItem 下的「看板」按需下钻;Card 看 Backlog,Run 历史看 `oc.db` 投影 |
| 能力(团队 × 基建) | 两个频道,共用能力性质轴 |
| 消息(横切) | 「收件箱」—— 系统主动找人的异常投影 |
| Artifact/Record | 「记录」—— 结果与证据索引 |
| 记忆(横切) | 🟡 部分已建(中心空间 ✅ · 人面读面 ⬜ · `runlog` ⬜) |

**导航可以按人工作流平铺,概念仍按五海拔与两横切分层。**

## 关键不变量 / 边界

- **领域永不结束,目标有终点** —— 混一层就会产生 `venture` 背着 `horizon` 那种失真
- **Project 定归属,WorkItem 定业务改变,Card 定本地执行** —— Project 不保存快变 Card 列表；
  WorkItem 只保存 `runtime.root_card_ref`
- **Role / Engine / Hand 正交** —— Card assignee 定职责，worker lane 解析执行席位，不把 Machine 复制进工作对象
- **Card Run 在飞不可回生** —— cancel/reassign 后旧 run-id 永久失效;新尝试由 Execution 域创建新 lease/run
- **`budget` / `status` 任何工具不可写** —— Goodhart:指标不能被被测者修改
- **域只贯穿注意力链**,不强推能力层
- **频道内部是 gap 卡片**,不是分类 —— 这是"恒定尺寸"的唯一满足形态
- **两横切都不持真相**,每条携引用指回老家
- **L 编号禁止裸用**,跨镜头引用必须带镜头名
- **记忆横切面已命名,且已建起大半** —— 名字先在是为了不重蹈"一等对象被降级后消失"的覆辙;
  ADR 0098 之后它有了自己的 authority(中心 Memory 空间),仍缺人面读面与 `runlog`
