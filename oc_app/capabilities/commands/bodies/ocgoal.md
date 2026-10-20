---
description: "用 Project + Tag + Resource 管理目标、领域与当前焦点"
argument-hint: "[list | new <目标> | area <描述> | focus | review]"
oc:
  schema: oc.entrypoint/1
  ref: entrypoint://oc/ocgoal
  requirements:
    profiles: []
    operations:
    - oc-app://tool/project/create-project
    - oc-app://tool/project/update-project
    - oc-app://tool/project/resource/write
    resources: [project://index]
---

> `/ocgoal` 是一条便捷工作流，不是一种新的业务对象。Goal、Area 和 Focus 都是普通 Project；差异只来自父子层级、Tag 与 Resource。

# /ocgoal — 创建和复核带目标语义的 Project

始终先读 `project://index`。Tag 只分类，不自动绑定 Team、Skill、Policy、定时任务或状态机。

- `/ocgoal`、`/ocgoal list`：筛选带 `goal` Tag 的 Project，并展示父 Project、状态和资源入口。
- `/ocgoal area <描述>`：起草普通 Project，Tag 必须含 `area`。
- `/ocgoal new <描述>`：起草普通 Project，Tag 必须含 `goal`；已有上级时写入 `parent`。
- `/ocgoal focus`：打开带 `focus` Tag 的 Project；没有时可起草一个普通 Project。
- `/ocgoal review`：检查父引用、重复 slug、归档父项以及 goal/area/focus Project 是否有清楚的描述和要求资源。

## 创建流程

1. 从用户描述起草 `slug`、`title`、`description`、`parent` 和排序后的 `tags`。除 `goal` / `area` / `focus` 外，不擅自发明控制型 Tag。
2. 单独起草 Resource：目标通常写入 `resources/goal.md`，长期领域写入 `resources/area.md`，当前焦点写入 `resources/focus.md`。其中可以自由表达 Why、期限、成功条件、约束、数据要求和明确不做；这些是内容，不是新的结构字段。
3. 展示 Project 与 Resource 的完整预演，等用户一次明确确认。
4. 调用 `project/create-project`。创建成功后调用 `project/resource/write` 写入 `project://<slug>/context/resources/<name>.md`。
5. 回读 Project 与 Resource；任一步结果不确定时先回读，不要重复创建。

Project 不要求本地 Workspace。只有它确实需要代码目录或自动执行时，才另走 `/project bind <slug>`。

## 更新流程

回读 Project revision 后调用 `project/update-project`；正文使用 Resource etag 做 CAS。更新 Tag 不会触发 Skill、Team、Policy 或自动化。

## 边界

- 不调用线程级 `create_goal` / `update_goal`；它们只管理当前对话目标。
- 不写旧 `area://`、`goal://`、`memory://`，也不修改旧 Goal 表。
- 不把期限、成功条件、预算或约束重新扩成 Project 顶层字段；它们属于 Resource 正文。
