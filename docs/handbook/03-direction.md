# 方向：Project 层级、Tag 与 Resource

OC 不再用 Area、Goal、Focus 三套对象表达方向。它们都是普通 Project：父子层级表达包含关系，Tag 表达分类，Resource 保存具体要求。这样，方向、工作和长期材料始终能从同一棵 Project 树进入。

## 三个最小机制

| 机制 | 表达什么 | 不做什么 |
| --- | --- | --- |
| `parent` | 一个 Project 的直接上级 Project | 不复制上级内容，不形成另一套 Scope |
| `tags` | `goal`、`area`、`focus`、`knowledge` 等平面分类 | 不自动绑定 Team、Skill、Policy、定时任务或状态机 |
| Resource | Why、期限、成功条件、预算、约束、数据要求和证据 | 不把内容字段重新扩成 Project 顶层模型 |

`goal` 和 `area` 只是普通 Tag。一个带 `goal` Tag 的 Project 仍使用同一套创建、权限、搜索、归档、Resource 和 Work 能力。

## 在 Cockpit 中查看方向

进入“空间 → 项目”：

1. Project 索引按父子层级缩进显示；
2. 选择 Tag 可查看某类 Project，例如 `goal` 或 `area`；
3. 打开 Project 后，在概览确认上级 Project、Tag、当前缺口与下一步；
4. 在“资源”中读取 `resources/goal.md`、`resources/area.md` 或其他长期材料。

前端没有单独的“目标”或“领域”页面。旧链接会迁移到 Project 索引和相应 Tag，但不会继续维护第二套 UI。

## 创建带方向语义的 Project

可以直接告诉 Agent 创建 Project，也可以使用 `/ocgoal` 这条便捷工作流。两者最终写入的是同一种 Project。

创建前确认：

- 名称与稳定 slug；
- 一句话职责或预期结果；
- 可选上级 Project；
- `goal`、`area`、`focus` 等必要 Tag；
- 要保存的详细要求 Resource。

Agent 应先展示 Project 和 Resource 的完整预演，再一次确认写入。Project 本身不要求 Workspace；只有需要在真实目录执行时才单独绑定 Workspace。

## 约束放在哪里

目标的成功条件、期限、强制约束和数据要求写在 Resource 正文中。它们可以由专门 Skill 按模板创建和复核，但 Skill 不是新业务对象，也不会让 Tag 获得隐式执行语义。

需要机器强制执行的安全或权限规则仍由对应 Authority 负责；不能仅靠一段 Resource 文字代替真正的授权边界。

## 完成标准

- 同一对象只存在一个 Project 身份和一个稳定 `project://` ref；
- 层级无环，上级 Project 可解析；
- Tag 只分类，不产生不可见副作用；
- 具体要求在 Resource 中可读、可追溯、可更新；
- 旧 Area/Goal/Memory 深链不会制造第二份对象。

## 下一步

- **推荐**：打开[Project](04-project.md)，确认它的资源和真实执行目录。
- 要开始一件工作：进入[选择正确的使用方式](05-choose-a-work-mode.md)。
- 要沉淀材料：进入[信息、Project Resource 与 Notebook](11-information-and-knowledge.md)。
