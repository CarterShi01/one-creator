---
description: "把一句意图判断为当前会话直接完成，或进入 Project Task 看板"
argument-hint: "<一句话>"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/do
  requirements:
    profiles: []
    operations:
    - oc-app://tool/work/list-tasks
    - oc-app://tool/work/create-task
    - oc-app://tool/work/task-graph
    - oc-app://tool/work/context/write
    resources: []
---

# /do — 从意图到行动

先判断这件事是否需要跨时间、跨 Session、跨机器或多人协作。

- 单人且能在当前会话完成：直接做，不创建 Task。
- 需要持续跟踪或协作：在当前 Project 的 `_work` 看板创建 Task。
- 需要拆分：先展示 Task 和依赖草案；用户确认后创建 Task，并用依赖边组成 DAG。
- 要自动执行：选择一个 Team Profile 作为 `assignee`，Task 会固化该 Profile 的 Hand。Task 不选择机器、Runner 或 Agent；Project 的已确认 Workspace 决定机器，该机器上同 Hand 的唯一 enabled Runner 才能领取。Prefect 会发现 ready Task 并启动 Omnigent Session。
- 要人工执行：保留 `execution_mode=manual`。
- 需要跨 Session、跨机器或交接的材料：写入该 Task 的 `work/context`；Task 本身只保留标题、简述、状态、依赖和执行选择。不要复制这些结构化字段到 Context。

创建后返回 Project、Task id、状态和 DAG 摘要。所有业务工作只进入这一个 Task/DAG。
