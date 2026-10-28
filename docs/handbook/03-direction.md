# 方向：Project 层级、Type、Tag 与 Resource

OC 不再用 Area、Goal、Focus 三套对象表达方向。它们都落在同一棵 Project 树中：父子层级表达包含关系，Type 规定必须遵守的 Team Role 方法，Tag 只做筛选，Resource 保存具体要求。

## 四个最小机制

| 机制 | 表达什么 | 不做什么 |
| --- | --- | --- |
| `parent` | 一个 Project 的直接上级 Project | 不复制上级内容，不形成另一套 Scope |
| `types` | `goal`、`area` 等强制行为类型 | 不因声明 Type 自动执行 Skill、建 Task 或启动定时任务 |
| `tags` | `focus`、`knowledge`、`goal:<slug>` 等平面分类或关系提示 | 不绑定 Role，不产生行为 |
| Resource | Why、期限、成功条件、预算、约束、数据要求和证据 | 不把内容字段重新扩成 Project 顶层模型 |

一个 `types` 包含 `goal` 的 Project 仍使用同一套 Project 身份、权限、Resource 和 Work 能力，但创建、修改、审查和生命周期判断必须先打开 `team/goal` Role。`area` 同理。

## Type 为什么不是 Tag

Tag 像贴纸：忽略它不影响对象是否合法。Type 是契约：只要 Project 声明了该 Type，对应 Team Role 就是 required，Agent 不能跳过，也不能用相近 Role 代替。

Project 还可能绑定其他 Role，Agent 也可以按任务临时选择 Role；这些只是可选协作者。Type Role 与它们的区别是“必须用”。多个 Type 必须全部解析、全部参与；缺一个时只允许读取最小身份用于修复，类型相关写入会被阻断。

## 在 Cockpit 中查看方向

进入“空间 → 项目”：

1. Project 索引按父子层级显示；
2. Project Type 单独显示，并可进入对应 Team Role 查看方法、Skills 和 Tools；
3. Tag 仍可用于筛选，但不会被显示成类型；
4. 在“资源”中读取 `resources/goal.md`、`resources/area.md` 或其他长期材料。

前端没有单独的“目标”或“领域”页面，也不会为自定义 Type 增加专页。

## 创建带方向语义的 Project

直接告诉 Agent 创建 Project，或使用通用 `/project` 入口。`/ocgoal`、`/ocarea` 之类按类型增长的专用命令已经退役。

创建前确认：

- 名称与稳定 slug；
- 一句话职责或预期结果；
- 可选上级 Project；
- 必须遵守的 Type，例如 `goal` 或 `area`；
- 只用于筛选的普通 Tag；
- Type Role 要求的详细 Resource。

Agent 先解析全部 Type，打开每个 Type Role 及相关 Skill，再展示 Project 和 Resource 完整预演。确认后仍由 Project owner Tool 写入。添加 Type 本身不会自动执行任何动作。

## Goal 与 Area

- `goal` Type：有限、可判定的结果。Why、horizon、success、evidence 和 constraints 写入 `resources/goal.md`。
- `area` Type：长期责任域。Purpose、scope、standards、constraints 和 review cadence 写入 `resources/area.md`。
- 当前焦点可用普通 `focus` Tag 表达；它不需要独立 Focus 对象。
- Area 与 Goal 的包含关系使用 Project `parent`，不恢复专用关系表。

## 自定义 Project Type

先在 Team 中创建并发布一个 Role，例如 `research-program`，让它定义 instructions、Skills、可用 Tools、Resource 模板和约束。发布后，Project 即可声明 `types: [research-program]`。不需要修改 Project schema、增加命令或新建页面。

## 完成标准

- 同一对象只有一个 Project 身份和稳定 `project://` ref；
- `types[]` 全部解析到 Team Role，缺失时 fail closed；
- Type Role 定义方法，但 Project owner 仍是唯一写权威；
- `tags[]` 只分类，不产生不可见副作用；
- 具体要求在 Resource 中可读、可追溯、可更新；
- 不存在 Goal/Area 专用对象、命令和页面。

## 下一步

- **推荐**：打开[Project](04-project.md)，确认它的资源和真实执行目录。
- 要开始一件工作：进入[选择正确的使用方式](05-choose-a-work-mode.md)。
- 要沉淀材料：进入[信息、Project Resource 与 Notebook](11-information-and-knowledge.md)。
