---
doc: design
title: "Cockpit 统一信息架构与层级工作区详细设计"
status: approved-for-implementation
owner: architect
created: "2026-10-22"
summary: "以 Team 这一最复杂场景校准全站 A0-A3 导航，并将 A4/A5 定义为可变的内容披露而非固定页面层级；统一 Project、Team、Notebook 与 Architecture 的树、页签、详情和 URL 心智。"
related:
  - ../adr/0145-space-is-three-trees-and-two-lenses.md
  - space-directory-convergence-detailed-design.md
  - project-directory-product-and-frontend-detailed-design.md
execution_plan: cockpit-unified-information-architecture-implementation-plan.md
---

# Cockpit 统一信息架构与层级工作区详细设计

## 1. 决策摘要

Cockpit 只固定四种导航职责；层级编号表达 scope，不要求每个页面都把四层完整画出来：

| 层 | 回答的问题 | 稳定载体 | URL 状态 |
|---|---|---|---|
| A0 应用目的地 | 我来做哪类工作？ | 左侧递归 Application Navigation | `v/kind/team_area/system` |
| A1 实体范围 | 我正在看哪个真实对象？ | 页面内真实树/目录 | `obj/team_node/note/role_ref` |
| A2 对象分区 | 这个对象的哪一部分？ | 对象级 Tabs | `ptab/team_view` |
| A3 分区视图 | 这一部分用哪种工作视图？ | 次级 Tabs/Segment/Saved view | `content_view/work_view/...` |

A4 内容与 A5 详情/动作是**弹性披露层**，不是继续增加的导航栏。优先在同一工作区使用正文、index-detail、split pane、
drawer、popover 或 inline expansion；只有对象具备独立生命周期、复杂编辑、明确分享/深链需求时才进入独立页面。因而用户
通常只看到 A0 + A1 + 一行 A2，复杂区最多再出现一行 A3，不会被五六排导航包围。

## 2. 全站抽象

```text
ApplicationShell
├─ A0 ApplicationNavigation（递归、跨对象工作目的地）
└─ Workspace
   ├─ ContextHeader（当前位置与事实摘要，不是导航层）
   ├─ A1 ScopeExplorer?（真实实体树；无树页面可省略）
   └─ ObjectWorkspace
      ├─ A2 SectionNavigation?（对象稳定分区；只有一个分区时隐藏）
      ├─ A3 ViewNavigation?（分区内部工作方式；只有一个视图时隐藏）
      └─ A4/A5 ContentDisclosure（正文、列表详情、split/drawer/inline）
```

约束：

1. 同一局部工作区最多两行有意义的导航（A2/A3）；标题、breadcrumb、筛选器不伪装成新层级。
2. 上层变化重置不再适用的下层状态；下层变化不改变上层 scope。
3. cardinality 为 1 的层自动折叠；简单页面可以直接表现为 `A0 → A4`。
4. 常规浏览不跳离当前工作区；Back、Forward、刷新和深链必须恢复 A0-A3 及当前详情选择。
5. A0 只容纳跨实体的长期任务目的地，绝不塞入具体 Project、Role 或 Markdown 节点。

## 3. A0 递归导航

```text
空间
├─ 项目
├─ 团队
│  ├─ 角色与能力
│  ├─ 能力建设
│  ├─ 治理
│  └─ 学习任务
├─ 笔记
└─ 架构
```

`能力建设 / 治理 / 学习任务` 与某个 Role 无关，分别是跨 Role 的供给建设、决策队列和后台例程，因此属于 A0；它们不再
作为 Team 页面内的一排 Tab。导航支持任意深度，但产品默认展开当前路径祖先，折叠状态仅为本地 UI 状态。移动端 More
使用相同模型，不另造一份扁平菜单。

## 4. 三棵真实树

Cockpit 只有三棵可编辑业务树：

```text
Project → Resource
Team → Role
Notebook → Markdown
```

Task 是 Work 状态对象；Skill、MCP、Tool 是 Role 成员；Architecture 是事实投影。任何成员分类、状态、筛选结果都不得
伪造成 A1 节点。共享树组件只统一键盘、展开、选择、路径、虚拟化和 loading/empty/error 行为；领域 adapter 仍决定 ref、
权限、children、metadata 和动作，前端不持久化万能 `Node`。

## 5. Team：覆盖最复杂情况

### 5.1 角色与能力

```text
A0 团队 / 角色与能力
A1 Team → Role
A2 Team 根：无对象 Tab，仅团队概况
A2 具体 Role：概况 | Skills | MCP | Tools
A4 列表/正文
A5 同工作区详情（split、drawer 或 inline）
```

- 左树仅显示 Team/Role；只有存在子 Role 才显示展开箭头。
- 每行明确显示 `3 Role · 5S · 2M · 4T`；禁止再用“11 成员”混合层级和能力。
- 选择 Team 根时不出现对象 Tab，只展示 Role 分布、能力覆盖、缺口与治理状态等团队级聚合。
- 选择具体 Role 后才出现 `概况 / Skills / MCP / Tools`；这些标签描述该 Role 的能力装备，不属于 Team 根。
- Skills 展示方法/流程正文；MCP 展示 server/connection 与可用边界；Tools 展示调用合同。由 MCP 提供的 Tool 在 Tools 中标记
  `origin=MCP · <server>`，不会再生成一个同名的 MCP 树节点。
- 点击 Skill/MCP/Tool 更新 `team_item`，在当前 Role workspace 打开详情；不再使用 `obj` 把普通浏览送去另一张对象页。
- 搜索命中成员时保留其 Role 祖先，并切至相应 A2；清除搜索后 scope 不丢失。

### 5.2 其他 Team 目的地

| A0 目的地 | scope | 主形态 | 不做什么 |
|---|---|---|---|
| 能力建设 | 跨 Role 的 acquisition/optimization work | queue + preview/detail | 不伪装成 Role 子页 |
| 治理 | draft/health/decision | queue + governed detail | 不把批准等同于 apply |
| 学习任务 | routine/run/history | operational table + detail | 不复制通用 Task/DAG 引擎 |

它们可以在行内或 drawer 中引用目标 Role，并提供“回到角色与能力”的上下文链接。

## 6. Project、Notebook 与 Architecture 映射

### Project

每个 Project 节点都具备同一 A2：`概况 / 内容 / 工作`。A3 仅在需要时出现：

- 概况：状态 / 意图（简单时意图作为 inline extension，不强制第二行 Tabs）；
- 内容：项目资料 / 长期文档 / 沉淀审核；
- 工作：看板 / 执行 DAG / 自动化。

因此 Project 节点拥有自己的内容详情 Tabs 是正确的：它们是 A2/A3，不属于 A0。Project 树选择变化只改变 scope；同一
`ptab/work_view/content_view` 在兼容的 Project 间可保留，缺失视图则回退默认。

### Notebook

Notebook 通常折叠为 `A0 笔记 → A1 Markdown → A4 正文`。搜索、历史、助手是动作/抽屉，不为了形式统一强加空 Tabs。

### Architecture

Architecture 是只读投影：A0 进入，A1 可使用复用的 Role renderer，A3 可在“声明架构/运行命令面”之间切换。它不拥有
独立实体树和写 authority。

## 7. 前端组件分层

| 层 | 组件 | 责任 |
|---|---|---|
| frontend-core | tree/route selectors | 纯数据算法、canonical URL、无 React/DOM |
| ui/primitives | `AccessibleTree`, Tabs, Segment | ARIA、roving focus、键盘与基础 token |
| ui/patterns | `HierarchyExplorer`, `ObjectWorkspace`, `SectionNavigation`, `ViewNavigation`, `IndexDetail`, `OperationalWorkspace`, `ActionBoundary` | 稳定交互语法，不含领域取数 |
| floorplans | F1-F10 | slot 与 responsive layout，不决定业务 IA |
| surfaces | Project/Team/Notebook/Architecture adapters | authority、ref、权限、文案、路由映射 |

已有页面逐步迁到同一 primitive/pattern，不能用一个巨型 Tree 组件吞掉 Project Resource、Role member 和 Markdown 的领域差异。

## 8. 状态、响应式与可访问性

- URL：destination、scope、section、view、selected detail；本地 store：expanded、focus、pane size。
- `team_area=roles|build|governance|learning` 是新语义；旧 `lens=panorama|build|review|run` 规范化到新 URL。
- Team 普通成员详情使用 `team_view` + `team_item`；旧 Skill/Tool `obj` 链接规范化后仍可恢复。
- 树遵守上下、左右、Home/End；焦点和选择分离；展开按钮与选择动作不能混为一个不可预测点击。
- 390px 下 A1 变为可返回的 drill-in/drawer，A4/A5 单列切换；不缩成不可点的三栏。
- reduced-motion、触控目标、长名称、空态、partial authority 与错误恢复纳入 contract。

## 9. 验收原则

1. Team 页面不再出现第二套“角色目录/能力建设/审核/任务”页面级 Tabs。
2. 11 个能力条目不会阻止 Role 展开；展开性只由 child Role 决定，计数语义明确。
3. Role 内可直接浏览 Skills/MCP/Tools 并查看完整详情，常规旅程不跳子页面。
4. Project 任一节点都恢复 `概况/内容/工作` 与其 A3；Team、Project、Notebook 使用同一树交互语法。
5. 桌面/移动、键盘、刷新、Back/Forward、旧链接迁移与生产真实数据均通过。

