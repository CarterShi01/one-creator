---
description: "管理 Project 看板上的 Task、依赖 DAG、执行方式和运行引用"
argument-hint: "[list | new <目标> | graph [task-id] | ready | <task-id>]"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/work
  requirements:
    profiles: []
    operations:
    - oc-app://tool/work/list-tasks
    - oc-app://tool/work/get-task
    - oc-app://tool/work/ready-tasks
    - oc-app://tool/work/task-graph
    - oc-app://tool/work/create-task
    - oc-app://tool/work/update-task
    - oc-app://tool/work/move-task
    - oc-app://tool/work/add-dependency
    - oc-app://tool/work/remove-dependency
    - oc-app://tool/work/add-comment
    - oc-app://tool/work/task-attempts
    resources: []
---

# /work — Project Task 看板

OC Work 是 Task、状态和依赖关系的唯一事实源。每个 Project 固定使用 `<project>/_work`。

- `list`：列出 Task。
- `new <目标>`：起草一个 Task；写入前展示 title、description、依赖、assignee 与 execution 配置。
- `graph [task-id]`：查看完整 DAG 或某个连通子图。
- `ready`：列出所有依赖已完成的 Task。
- `<task-id>`：读取 Task；需要时查看 `task-lease`，它给出每次尝试的持有者、进展时间线与问答。

状态只使用 `backlog / ready / running / blocked / done / archived`。修改时尽量携带 `expected_revision`。

自动执行 Task 使用 `execution_mode=automatic` 并指定 Team Profile `assignee`；Task 只固化 Profile 对应的 Hand，不保存机器或 Agent。依赖满足后，Task 由服务该 Project、种类相符的 Agent 经 `work/claim` 领取并持租约执行，只有持有者能凭证据提交完成。OC 不调度、不启动任何 Agent，也不保存 Agent 的会话。
