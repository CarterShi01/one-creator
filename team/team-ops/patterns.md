# team-ops/patterns.md — 6 种团队协作拓扑(设计时词汇)

> **这是词汇,不是字段。** 借 `team/reference/harness` 的 6 模式,给"这支队怎么协作"一套共享语言,
> 设计角色/写描述时用它对照。**全原生纪律(owns 退役后)**:模式**不写成 `pattern:` 结构字段**——它由
> 三样原生件**涌现**:① 各角色 `description`(谁做什么、不做什么)② `roster.spawn`(`leaf` 工/`orchestrator` 帅)
> ③ 原生 `kanban_decompose`(把目标拆成子卡图 + 按描述路由 + 依赖边)。设计就是**让这三样组合出你想要的拓扑**。

## 6 模式 × Hermes 怎么体现 × 现 roster 实例

| 模式 | 一句话 | 何时用 | Hermes 怎么体现 | 现 roster 实例 | 现覆盖 |
|---|---|---|---|---|---|
| **Pipeline 流水线** | 顺序依赖,A 的产出喂 B | 步骤有强先后(研究→设计→实现→验) | decompose 出**带依赖边**的子卡链 | architect→dev/frontend→qa→code-reviewer 的建造流 | 涌现(decompose 依赖) |
| **Fan-out/Fan-in 扇出扇入** | 并行独立子任务→汇总 | 子任务互不依赖、可并跑 | decompose 出**无依赖**的兄弟卡 → 一个角色合并 | researcher 多源检索后综合;cto 派多张并行卡再收日报 | 涌现 |
| **Expert Pool 专家池** | 一堆专才,按情形挑一个 | 任务类型多样,得选对人 | decompose **按描述匹配**把卡路由到最合适角色 | **整张 24 人 roster 本身就是专家池** | ★原生核心(decompose) |
| **Producer-Reviewer 产-审** | 生成方 + 独立审查方 | 产出需质量门、要独立性 | 两个角色,审查方描述里写明"独立审、不改实现" | dev(产)↔ code-reviewer/qa/security(审) | 涌现(角色对) |
| **Supervisor 监督者** | 中枢角色动态分派、管状态 | 需要一个"帅"统筹、不自己下手 | `spawn: orchestrator` 的角色,描述="路由/派活/不执行" | **cto**(路由型总指挥) | ★显式(spawn) |
| **Hierarchical 层级委派** | 帅把大目标递归拆给下级 | 目标大、需多层分解 | orchestrator 角色 + decompose 递归 | cto 拆目标→子编排/leaf | ★显式(spawn+decompose) |

**盘点**:`spawn: leaf/orchestrator` 显式覆盖 **Supervisor + Hierarchical**;Expert-Pool 是原生 decompose 的核心;
**Pipeline / Fan-out / Producer-Reviewer 三种是"涌现"的**——靠依赖边 + 角色描述,没有显式声明。这通常够用,
但意味着:**你想要某个拓扑,得在角色 `description` 里把协作关系写清**(如审查方写"独立审查、不改实现")。

## 怎么选(决策指南)

```
子任务之间有依赖吗?
├─ 有强先后 ──────────────→ Pipeline(decompose 拉依赖边)
└─ 无 ┐
      并行跑完要合吗? ──Yes─→ Fan-out/Fan-in
      产出需独立质量门吗? ─Yes─→ Producer-Reviewer(加审查角色,描述写明独立性)
      任务类型杂、要选人? ─Yes─→ Expert Pool(靠描述区分度,= team-ops 的核心功课)
      需要一个帅统筹多角色? ─Yes─→ Supervisor / Hierarchical(spawn: orchestrator)
```

> 一个真实目标常是**组合**:cto(Supervisor)拆一个"做功能"目标 → Pipeline(研究→实现)→ 末端 Producer-Reviewer(dev 产、code-reviewer 审)。模式不互斥,是积木。

## 该不该拆成独立角色(4 轴分离判据,借 harness)

加新角色前,用 4 轴判断"独立 vs 并入"——**这直接决定专家池的区分度**(描述会不会糊):

| 轴 | 倾向独立 | 倾向并入 |
|---|---|---|
| **专业性** | 领域/技能明显不同 | 领域重叠 |
| **并行性** | 能和别人同时独立跑 | 总是顺序依赖在别人后面 |
| **上下文** | 自带大量专属上下文(分开省 token) | 轻、快、共享上下文即可 |
| **复用性** | 多个目标/拓扑都会用到 | 只在一个场景用一次 |

⚠️ 4 轴是"该不该**存在**为独立角色";"两个已存在角色**描述是否糊到被路由混淆**"是另一回事——那靠
`routing/score_native` 混淆矩阵测(语义),不靠这张表。两者配合:4 轴管**编制**,混淆矩阵管**描述区分度**。

## 和 team-ops 闭环的关系

- **设计时**:用本文件的词汇 + 4 轴,决定角色编制与协作拓扑,落到各角色 `description`。
- **验证**:`routing/score_native` 混淆矩阵看实际路由有没有按设计的拓扑走、描述够不够区分。
- **演化**:混淆 → sharpen 描述(把协作/边界写更清)→ regen → 再测。

## 来源

`team/reference/harness`(revfactory,pin `cceac68`)`skills/harness/references/agent-design-patterns.md`
—— 6 模式 + 4 轴分离判据原表;本文件是其 **Hermes 原生落地版**(无 owns、无新字段,纯描述+spawn+decompose)。
