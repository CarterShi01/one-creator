# team-ops/patterns.md — 协作拓扑的 OC 绑定

> 这是 [`binding.md`](binding.md) 的展开，不复制 harness 的模式定义。定义与
> 4 轴角色分离判据仍读
> `team/reference/harness/skills/harness/references/agent-design-patterns.md`。

协作模式由规划 Role 产生的 DAG 与 Role 边界表达；确认后只经 Brain
`team_commit` 持久化。它们不是 Hermes native decompose/kanban 配置。

## 6 模式 → OC 落点

| harness 模式 | OC 中的表达 | Roster 实例 |
|---|---|---|
| Pipeline | DAG 中有向依赖链 | architect → dev/frontend → qa → code-reviewer |
| Fan-out/Fan-in | 无依赖兄弟卡 + 汇总节点 | researcher 多源检索，规划 Role 汇总 |
| Expert Pool | `team_surface` 中的 Role 描述匹配 | 整张 roster，可按 project/division scope 收窄 |
| Producer-Reviewer | 产出 Role 与独立审查 Role 分卡 | dev ↔ code-reviewer/qa/security |
| Supervisor | 规划 Role 只拆解/升级，不执行叶子 | cto |
| Hierarchical | 分阶段规划，每次都经显式确认与 `team_commit` | cto → 专业规划 Role → leaf |

`kanban-orchestrator` 是历史兼容 skill slug，只表示规划能力，不赋予 Hermes
Card/DAG authority。

## 选择模式

```text
子任务有强先后？ → Pipeline
可并行且需汇总？ → Fan-out/Fan-in
需要独立质量门？ → Producer-Reviewer
任务类型杂、需选专家？ → Expert Pool
需要只统筹不执行的角色？ → Supervisor / Hierarchical
```

真实目标通常组合多个模式。Role 的 `description` 要写清产出、不做什么与
交接对象；依赖则放在 DAG，不把运行态塞回 Roster。

## 该不该拆成独立 Role

使用 harness 4 轴（专业性/并行性/上下文/复用性）。它管编制；已存在 Role
的语义混淆另由 `team_checkup` 混淆矩阵发现。两者不应混为“多拆就更强”。
