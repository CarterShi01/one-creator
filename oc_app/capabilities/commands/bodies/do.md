---
description: "把一句意图判断为当前会话直接完成，或进入 Project Task 看板"
argument-hint: "<一句话>"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/do
  requirements:
    profiles: []
    operations:
    - oc-app://tool/work/planning/context
    - oc-app://tool/work/planning/validate-plan
    - oc-app://tool/work/planning/commit-plan
    - oc-app://tool/work/task-graph
    resources: []
---

# /do — 从意图到行动

先判断这件事是否需要跨时间、跨 Session、跨机器或多人协作。打开并遵循
`work/planning/plan-work`；规划阶段不创建另一套 Plan 或 Squad 状态。

- 单人且能在当前会话完成：直接做，不创建 Task。
- L1 — 需要持续跟踪但无需拆分：规划成一个 Task。
- L2 — 存在独立产物、不同能力所有者、可并行工作或独立重试边界：规划成小型 DAG。
- L3 — 分解本身需要专业判断：从当前 Project 可用的 Team Profile 中选择最小互补的 advisor 组合，在本会话中作为规划视角；advisor 不是持久队伍，也不会 enable/disable 任何资源。

规划必须分两遍：先不看角色，按结果、验收和真实信息交接划分 workstream；再匹配 Team
Profile，细化边界和依赖。只有后置 Task 缺少前置 Task 的具体产物时才建立依赖，不用 DAG
表达普通先后顺序。

先调用 `planning/context` 获取已有工作和适用 Profile，避免重复建卡。草案中的每个 Task 都要有：
稳定 `key`、标题、`outcome`、可观察的 `acceptance`、`required_capabilities`、`depends_on`、
`execution_mode` 和可选 `assignee`。自动执行必须选择 Team Profile；Task 提交时固化该 Profile
的 Hand。Task 不选择机器、Runner、Agent、Lane 或 Host；Project Workspace 与同 Hand 的 enabled
Runner 在规划之后负责物理路由。人工工作使用 `execution_mode=manual`。

调用 `planning/validate-plan` 做无副作用校验，并向用户展示一屏预演：Task、依赖、advisor
视角、执行 Profile、Hand 覆盖和能力缺口。用户明确确认前不要提交。确认后，把同一份 tasks、
advisors 和 `plan_digest` 交给 `planning/commit-plan`；不要逐卡调用 `create-task`。提交会以幂等
方式创建 Task、依赖边及每张卡的 `brief.md` Context。

创建后返回 Project、Task key/id 对照、状态、执行分配和 DAG 摘要。所有业务工作只进入这一套
Task/DAG；跨 Session、跨机器或交接材料进入对应 Task Context。
