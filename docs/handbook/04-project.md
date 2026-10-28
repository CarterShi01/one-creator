# 打开、创建或接管 Project

Project 是 OC 唯一的长期内容与工作对象。它可以代表工程、业务方向、目标、长期领域、知识主题或持续职责；差异来自父子层级、强制 Type、无行为 Tag、Resource 和是否绑定执行 Workspace。

## 已有 Project

进入“空间 → 项目”，从同一棵树打开 Project。概况应回答：它是谁、上级是谁、必须遵守哪些 Type Role、有哪些 Tag、当前缺口是什么、下一步进入内容还是工作。

不要因为一个 Project 使用 `goal` 或 `area` Type 就在其他位置再建同名对象。旧 Goal/Area 链接只用于迁移到这个 Project。Type 是必须使用对应 Team Role 的行为契约；Tag 只筛选，不能承载强制行为。

## 创建 Project

告诉已接入 Agent“创建一个 Project”。创建前只需确认：

1. 名称和稳定 slug；
2. 一句话职责或预期结果；
3. 可选上级 Project；
4. 必须遵守的 Type（可空；每项必须有同名 Team Role）；
5. 只用于分类或关系提示的 Tag；
6. 初始 Resource（如果已有详细目标、约束或资料）。

Project 可以没有代码目录。方向、知识、目标和资料型 Project 不应被迫伪造 Workspace。需要在本地执行时，再在目标机器绑定真实目录。

Cockpit 主要用于浏览、判断和进入工作；创建由 Agent 预演后写入，避免浏览器同时承担目录身份和本机安全检查。

## 绑定或接管 Workspace

一个 Project 可以绑定多个 Workspace。绑定流程是：

1. 在目标机器进入真实目录；
2. 告诉已接入 Agent“将当前目录绑定到 `<project>`”；
3. Agent 只读检查 canonical root、已有锚、目标 Project 与冲突；
4. 用户确认后事务性写入锚并登记 Workspace；
5. 回读 Project 与 Workspace receipt。

不要手写 `.oc/project`，不要用目录名猜 Project slug，也不要把一个目录绑定成多个 Project 身份。

## Project 页面

Project 使用三组固定页面和二级视图：

- **概况 / 状态、意图**：身份、上级、Type、Tag、状态，以及项目内部的假设、约束、决定和证据图；
- **内容 / 项目资料、长期文档、沉淀审核**：日常 notes/resources、六类长期文档，以及把 Task 产出晋级为长期文档的治理队列；
- **工作 / 看板、执行 DAG、自动化**：完整工作、执行上下文，以及本项目的自动化文本定义与运行就绪度。

项目资料与长期文档共用现有 Resource/Document 能力，不是两套内容模型。Task Context 使用 `project://<slug>/work/tasks/<id>/context/...`，但产品入口留在“工作 / 执行 DAG”，并继续遵守 Task 生命周期和权限，不能由普通 Resource 写入绕过。项目自动化说明保存为普通 `resources/automation.md`；Workspace、Runner 与执行开关继续使用现有运行 authority。

## 文档保存规则

六类长期文档（产品、设计、决策、调研、运行手册、参考）每类只选择一个位置：

- `project-resource`：由 OC 管理在 Project Resource 树内；
- `project-git`：由 Agent 在已确认 Workspace 的相对路径中维护。

稳定 `project://` 引用不因保存位置改变。原 Memory 的追加、检索和长期复用能力现在位于 Project Resource，不再形成独立 Memory 对象。

## 完成标准

- Project 列表、父子层级、Type、Tag 和深链在刷新后稳定；
- 每个 Type 都能解析到同名 Team Role；缺失时写操作 fail closed；
- 没有 Workspace 的 Project 仍可正常保存方向与资源；
- 需要执行时可选择一个已确认 Workspace 和 Agent；
- Resource 的文本、二进制、搜索、移动、回收和恢复能力可用；
- 同一内容没有 Goal、Memory、Desk 等平行身份。

## 下一步

- **推荐**：进入[选择正确的使用方式](05-choose-a-work-mode.md)。
- 要整理材料：进入[信息、Project Resource 与 Notebook](11-information-and-knowledge.md)。
- 需要后台执行：进入[自动执行](09-automatic-work.md)。
