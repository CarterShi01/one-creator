# team-ops/patterns.md — harness 6 模式 + 分离判据的 **Hermes 绑定**(非定义)

> **这是 [`binding.md`](binding.md) 的一格展开,不是知识副本。** 6 模式的**定义**、4 轴分离判据的**判据表**
> 全在底座 `team/reference/harness/skills/harness/references/agent-design-patterns.md`——**那里改进,你这里零成本跟上**。
> 本文件只放 harness 给不了的东西:**这些模式在原生 Hermes 怎么落、对应你 roster 哪些角色。**
>
> 全原生纪律:模式**不是 `pattern:` 字段**,由 `description × spawn × decompose` 涌现。

## 6 模式 → Hermes 落点(绑定表)

| harness 模式 | 在 Hermes 怎么体现 | 你 roster 的实例 | 现覆盖 |
|---|---|---|---|
| **Pipeline** | decompose 出**带依赖边**的子卡链 | architect→dev/frontend→qa→code-reviewer 建造流 | 涌现(依赖边) |
| **Fan-out/Fan-in** | decompose 出**无依赖**兄弟卡 → 一角色合并 | researcher 多源检索;cto 派并行卡收日报 | 涌现 |
| **Expert Pool** | decompose **按 description 匹配**路由 | **整张 24 人 roster** | ★原生 decompose 核心 |
| **Producer-Reviewer** | 两角色;审查方描述写"独立审、不改实现" | dev 产 ↔ code-reviewer/qa/security 审 | 涌现(角色对) |
| **Supervisor** | 有 `kanban-orchestrator` 能力的角色,描述="路由/不执行" | **cto** | ★能力(kanban-orchestrator) |
| **Hierarchical** | orchestrator + decompose 递归 | cto 拆目标→子编排/leaf | ★能力(kanban-orchestrator)+decompose |

**盘点**:`kanban-orchestrator` 能力(ADR 0034 取代旧 `spawn` 字段)显式覆盖 Supervisor/Hierarchical;Expert-Pool 是 decompose 本身;Pipeline/Fan-out/Producer-Reviewer
靠**依赖边 + 角色描述**涌现。→ **想要某拓扑,就在角色 `description` 里把协作写清**(审查方写"独立审")。

## 选哪个(Hermes 决策树)

```
子任务有强先后? ─Yes→ Pipeline(decompose 拉依赖边)
否 ┐ 并行跑完要合? ─Yes→ Fan-out/Fan-in
   │ 要独立质量门? ─Yes→ Producer-Reviewer(加审查角色,描述写独立性)
   │ 任务类型杂要选人? ─Yes→ Expert Pool(=靠描述区分度,team-ops 的核心功课)
   └ 要一个帅统筹? ─Yes→ Supervisor / Hierarchical(有 kanban-orchestrator 能力的角色,如 cto)
```
真实目标常是**组合**:cto(Supervisor)拆"做功能"→ Pipeline(研究→实现)→ 末端 Producer-Reviewer(dev 产、code-reviewer 审)。

## 该不该拆成独立角色?→ 用 harness 4 轴(原样复用,别在这抄)

加角色前的"独立 vs 并入"判断,用底座的 **4 轴表**(专业性/并行性/上下文/复用性):
`team/reference/harness/skills/harness/references/agent-design-patterns.md` →「에이전트 분리 기준」节。

⚠️ 4 轴管**编制**(该不该存在为独立角色);"两个已存在角色描述是否糊到被混淆"是另一回事,
归 `checkup.py` 混淆矩阵(语义)。两者配合,见 [`STEWARDSHIP.md`](STEWARDSHIP.md) 纪律 1/3。
