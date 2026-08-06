---
doc: design
title: "OC 系统模型 — Context OS · WorkItem 业务轴 · Hermes 执行轴"
status: current
summary: "Brain MCP 编译上下文和暴露受控协议面；WorkItem 管业务/Context/整体验收；Hermes Card/DAG/Run 管本地执行；Role、Engine、Hand 与 A2A boundary 正交"
adrs: ["0009", "0010", "0021", "0033", "0034", "0079", "0080", "0081", "0083", "0097"]
last_reconciled: "2026-08-06"
---

# OC 系统模型

OC 是超级个体的上下文操作系统。它不自造规划脑或执行平台，而是在 MCP / AG-UI / 按需 A2A
协议边界上编译恰好保真的 Context，并把现有开源部件缝成可移植工作流。

## 1. 两根工作轴

```text
业务轴:Area → Goal → Project → WorkItem → Artifact / Record
执行轴:WorkItem.root_card_ref → Hermes Card DAG → Run → Worker Lane
```

| 对象 | authority | 回答 |
|---|---|---|
| Area / Goal | `goal/core/` | 长期维持什么、阶段拿下什么 |
| Project | `project/core/` + 项目 repo | 代码/决策/记忆归属在哪里 |
| WorkItem | `$HERMES_HOME/oc.db`(`workitem` 表,ADR 0097) | 一次完整业务改变、共享 Context、整体验收 |
| Task/Card | Hermes `tasks` | 哪个 Role 现在做哪一项 |
| DAG | Hermes `task_links` | 依赖与解锁关系 |
| Run | Hermes `task_runs` + events | 一次具体执行尝试 |
| Artifact | WorkItem Artifact Index | 被正式接受的逻辑交付物 |
| Record | append-only metadata index | 发生了什么、证据引用在哪里 |

本地没有第二套 Brain Task Store。`task/` 协议、`task_*` MCP、Task backend provider 与
TaskProjection 均已删除。

## 2. Brain MCP 的位置

Brain MCP 是薄控制与投影入口，不是中央规划智能。它负责：

- principal / role 能力面与 fail-closed 准入；
- WorkItem 业务操作与 Hermes root binding；
- Context/Artifact 按接收者裁剪读取；
- Hermes 看板薄反腐层、run-id 并发守卫透传；
- Cockpit metadata-only snapshot、按需 Card 正文与有限动作闭集；
- metadata-only Records。

规划仍由 Hermes/CC/Codex 等 Agent 完成，细粒度执行事实仍写回 Hermes。

## 3. 四根正交轴

| 轴 | 例子 | 语义 |
|---|---|---|
| Role/Profile | pm、architect、dev、qa | 职责与能力包；Card assignee |
| Engine | hermes、claude-code、codex | 执行平台类型 |
| Hand | hermes-core、cc-core、codex-windows-dev | Engine × Machine 的具体席位 |
| A2A boundary | remote Agent server | 独立远端长期 Task authority |

跨 Role、跨 Engine 都不自动等于 A2A。只要 Hermes 持 Card/Run，外部能力就是 worker lane。
真实远端 authority 出现时才经 agentgateway 增加薄 A2A lane adapter，本地不恢复 Task Store。

## 4. 能力栈

| 层 | 内容 | OC 策略 |
|---|---|---|
| L1 | Brain MCP、声明/Context/WorkItem 协议、glue | 自己持有、薄且可移植 |
| L2 | Hermes、Claude Code、Codex 等通用 Agent | 谁强用谁，随时换 |
| L3 | 浏览器、Notion、GitHub、垂直专业工具 | 优先经 MCP/现有协议复用 |

能力从哪来与工作 authority 在哪是两件事。Team 管 Role 与装备，Infra 管 Machine/Hand/Component，
Hermes 管本地执行，WorkItem 管业务边界。

## 5. 关联章节

- [`workitem-execution.md`](workitem-execution.md)：WorkItem / Card / Run / Workflow / A2A current canon。
- [`context-plane.md`](context-plane.md)：Context carrier 与按接收者编译。
- [`team-meta-model.md`](team-meta-model.md)：Role / Engine / Hand 资源模型。
- [`opc-cockpit.md`](opc-cockpit.md)：人的 exception-first 投影。
- [`control-plane.md`](control-plane.md)：Brain 三个能力面与写边界。

决策史见 ADR 0077（已被取代）、0080、0081、0083；历史实现细节留在 git，不回填进 current 章。
