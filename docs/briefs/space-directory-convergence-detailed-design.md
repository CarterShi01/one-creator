---
doc: design
title: "空间目录收敛与 Team Role 树详细设计"
status: approved-for-implementation
owner: architect
created: "2026-10-21"
summary: "以统一目录语言呈现 Project/Resource、Team/Role 与 Notebook，令 Work 复用 Project 树、Architecture 成为只读组合视图，并收敛 Team API、Project 冗余字段和遗留存储。"
related:
  - ../adr/0144-project-tree-is-the-single-content-model.md
  - ../adr/0145-space-is-three-trees-and-two-lenses.md
  - project-tree-core-model-detailed-design.md
  - cockpit-next-frontend-implementation-standard.md
  - ../design/30-interfaces/cockpit.md
  - ../design/60-data/authorities.md
execution_plan: space-directory-convergence-implementation-plan.md
---

# 空间目录收敛与 Team Role 树详细设计

## 0. 终局

产品只让用户理解三棵真实树和两个视图：

```text
真实树                         视图
Project → Resource             Work(Project → Task)
Team → Role                    Architecture(all facts, read-only)
Notebook → Markdown
```

`Goal`、`Area` 是 Project Type，`Memory` 是 Project tag/content；`Skill`、`Tool`、`MCP` 是 Role 成员；`Task` 是 Work 状态机对象；
`Agent` 是运行主体。入口名称与领域实体不要求一一对应：Work 和 Architecture 可以是入口，但不因此拥有新的目录或存储。

## 1. UX 不变量

1. 同一对象只有一个规范位置和一个正文；快捷视图不复制对象。
2. Project 与 Work 使用同一 Project 树；切换入口时保留 Project 选择、展开状态和搜索上下文。
3. 路径栏始终说明当前位置，例如 `空间 / 产品 / 发布 / runbook.md`；所有返回动作都以路径为准。
4. Project 与 Resource 可以同树出现但视觉可区分；Project 是容器，目录只组织文件，页面可编辑，附件可预览。
5. 内部协议路径（`context/resources`、provider board、storage route）不作为主要 UI 词汇。
6. Memory 不拥有 Tab。带 `memory` tag 的 Project 和名为 memory 的 Resource 都使用普通目录交互。
7. Knowledge Promotion 是 Project 的“待沉淀”收件箱；无候选时不长期占据一级 Tab。
8. Team 的目录只含 Role；Skill/Tool/Connections 是选中 Role 页面内的成员分组。
9. Notebook 只有一个入口。Notebook Hermes 是当前路径上的助手动作，不是另一棵笔记树。
10. 桌面和移动端使用同一信息架构；移动端只是逐层钻取，不删能力。

## 2. 统一外壳

```text
┌──────────┬──────────────────────┬────────────────────────────────┐
│ 一级入口 │ 当前真实树           │ 当前对象                        │
│ 项目     │ Project / Resource   │ Project home / editor          │
│ 工作     │ Project              │ Task board / Task detail       │
│ 团队     │ Role                 │ Role page / governed editor    │
│ 笔记     │ Notebook             │ Markdown reader/editor         │
│ 架构     │ projection controls  │ read-only topology             │
└──────────┴──────────────────────┴────────────────────────────────┘
```

右侧可有一个按需上下文抽屉，但不得常驻挤压正文。目录宽度、展开节点和上次选择属于有界 UI 状态；对象选择、路径、
筛选和详情必须在 URL 中可恢复。视觉采用安静的工作目录：冷白画布、深石墨文字、单一蓝色交互色；状态色只表达真实
状态。唯一显著设计特征是可操作的路径栏，不使用装饰性大数字或卡片墙。

## 3. Project / Resource 目录

### 3.1 读取模型

后端不建立万能 Node 表。Panel/Cockpit 使用只读投影：

```text
ProjectTreeEntry
  kind: project | directory | document | asset | external
  ref: stable canonical ref
  project_ref: owning Project
  parent_ref: visible parent or null
  name, title
  types[]                   # Project only; required Team Roles
  tags[]                    # Project only
  status                    # Project only
  expandable
  writable
  bytes?, etag?, updated_at?
  badges[]                  # derived display facts, never behavior
```

Project 元数据来自 Object DB；Resource 子项按需从 Project Context 加载。Project 索引先完整返回有权访问的 Project
parent tree，Resource 只在展开具体 Project/目录时读取，避免首页扇出所有内容源。不可见父 Project 不泄漏标题；可见子树
以受限根呈现。

### 3.2 排列和路径

- 根和每个 Project 下先列直接子 Project，再列 Resource 目录/页面；组内按规范名称稳定排序。
- 第一阶段不增加持久化自定义排序；拖动只用于合法移动，不暗示任意混排顺序已被保存。
- Project `slug` 继续是稳定身份，breadcrumb 由 parent 链推导；移动不改 Project ref。
- Resource ref 保持路径身份，移动使用现有 ETag/CAS；跨 Project 移动本期不开放。
- 空 collection 默认隐藏；用户创建的 `resources/` 内容在产品树中直接显示，不暴露协议前缀。
- 六文种以有内容的普通分组显示为“产品 / 设计 / 决策 / 研究 / 手册 / 参考”，仍保留稳定 genre ref。

### 3.3 Project home

选择 Project 时显示一张朴素首页，不再先要求用户判断 Tab：

- 标题、说明、breadcrumb、status、types、tags；
- 直接子 Project 与最近 Resource；
- Work 摘要和“进入工作”；
- 待沉淀数量与入口；
- Intent 摘要与入口；
- Workspace 状态（确有绑定时）。

高级存储策略移入 Project 设置，不放在 Resource 目录首屏。

### 3.4 内容编辑

- Markdown/text 使用正文编辑器和显式保存状态；服务端 ETag 仍是冲突裁决者。
- 二进制只预览/下载，不伪装可编辑。
- 新建页面、目录、上传、移动、回收、恢复保持现有功能。
- archived Project 全树只读；页面必须解释原因。
- 搜索默认限当前 Project，可选择包含子 Project；结果标注“长期页面 / Task 材料 / 外部 Git”。

## 4. Work 是 Project lens

Work 页面不再用下拉框模拟项目范围。它使用与 Project 页面相同的 Project tree component/provider：

- 未选 Project 时可显示全部可见 Project 的工作聚合；
- 选择 Project 后右侧显示该 Project board；
- 选择 Task 后显示 DAG、Role/Agent、Session 和 Task Context；
- Project parent 不产生 Task 归属继承；“包含子项目”是显式查询选项；
- Project 页面进入 Work、Work 返回 Project 都保留相同 Project ref。

Work 模块、Kanboard adapter、DAG、Attempt、Session、Task Context 和自动化表全部保留。公共 Task ref 应逐步使用
`task://<project>/<id>`；`kanban://` 只作为 provider ref，不再进入新的 UI URL 或跨模块合同。

## 5. Team / Role 目录

### 5.1 聚合与树

公开模型：

```text
TeamSnapshot
  revision/content_digest
  roots: RoleSnapshot[]

RoleSnapshot
  role_id                    # 稳定身份；结构编辑前必须存在
  ref                        # 当前兼容 ref
  name
  parent_role_id | null
  path                       # derived display path
  description, instructions
  tags[]
  assignable
  children[]
  skills[]
  tools[]                    # origin=builtin|mcp
  connections[]             # MCP/Plugin/Connector declaration facts
  execution?                 # hand/model/fallback/project selector
  sources[]
```

Team 根是容器；Role 是唯一树节点。`division` 迁成 tag/filter，不能决定 containment。子 Role 表达真实的职责或能力边界，
不能创建只为排版的空 Role 文件夹。`assignable` 显式决定 Work 是否可分配该 Role；不再用“顶层 Profile”作为隐式条件。

### 5.2 单一读取事实源

当前 `/v1/team/roster`、`/v1/team/resources` 和 `/api/system/role-map` 收敛成一个完整 Team tree snapshot。迁移期 Panel
可在服务端由现有 declarations + compiled Role Map 组装 `/api/team/tree`；浏览器只读取这一份，不再按 name 二次 join。
稳定后 OC App 直接提供 `/v1/team/tree`，旧 roster/resources API 删除。

全局 Skill/Tool 搜索是 Team tree 的派生索引，不恢复 TeamResource 顶层对象。共享 Skill 源可显示“被 N 个 Role 使用”，修改时
展示影响范围。

### 5.3 编辑

首期开放安全的声明编辑：description、instructions、tags、assignable 和成员 attach/detach 草案。浏览器保存的是带
`base_digest` 的 typed Team Change，不直接热改 Python：

```text
edit → validate compiled diff → approve → apply/release → new snapshot
```

复用现有 Team Draft/审核记录，不再新增第二套审批模型。结构 rename/move 在 stable role_id 与 assignment 回填完成后开放。
可执行 Tool implementation 继续留在代码；UI 只编辑声明和绑定。

## 6. Notebook 与 Architecture

Notebook 保留自己的 API、Vault、Git、trash、capture、search 和 `notebook://`。导航移动到 Space，删除 source/agent 两个
入口：同一页面左树右正文，助手以按钮/抽屉打开，并携带当前 note ref。Project 与 Notebook 之间只提供显式“复制/沉淀到
Project”命令，不自动双写。

Architecture 读取 Project tree、Team tree、Task assignment、Agent runtime 和 infra；它可以画关系图，但没有写 API、表或
独立快照权威。Team 和 Architecture 复用 Role renderer 的可编辑/只读模式。

## 7. 后端与存储收敛

### 7.1 Project

- 删除持久化 `Project.board`；Work board 由 `${project}/_work` 在 adapter 内派生。
- 审计 `components`：若没有真实关闭 tasks/intent 的生产项目，删除 feature wrapper；否则降为内部设置。
- `document_policy` 仍承担真实写权威路由，但从 Project 主界面移入设置；若生产全部相同，后续改全局 adapter config。
- Runtime Project DB 是可编辑权威；仓库 YAML 只做 bootstrap/template，不得继续成为并行 current truth。

### 7.2 Team

- Role declarations/compiled snapshot 与 Team ops machine state 分离。
- 当前十张 `oc_team_*` 表结构完全同构，目标迁为 `oc_team_record(kind,id,revision,position,payload)`；保留
  `oc_team_authority`。只有在迁移 digest、幂等重跑和回滚演练通过后切换。
- `project_knowledge_promotion` 等过程表继续保留；它们是幂等/审计凭证，不是新的用户概念。

### 7.3 遗留

- `area/goal/focus` 表在 Project Tree cutover 已验证、备份与恢复演练完成后由独立维护迁移删除。
- `memory://`、Goal/Area route alias 保持只读计数；线上零命中一段观察期后删除。
- 物理存储多样性由 adapter 隐藏；不能为“看起来统一”搬动 Notebook 或 Project Git 的权威。

## 8. 安全、性能与可访问性

- 每次 Project/Resource/Task/Role 读取在 owner API 完成授权；树投影不推导权限继承。
- 目录按需加载并缓存；首页不得对每个 Project 发 Resource 请求。Project detail counts 需要批量摘要而不是 N+1。
- 树使用标准 tree/treeitem 或等价键盘模型：上下移动、左右展开、Home/End；焦点和选择分离。
- URL 支持刷新、Back/Forward、深链；旧 URL 规范化到新路径但不生成新的旧引用。
- 390px 下目录成为 drill-in 页面/抽屉，正文可独立返回；没有横向强迫滚动。
- 所有动效遵守 reduced-motion；错误和空态说明下一步，不使用模糊的“不可用”。

## 9. 发布完成定义

完成必须同时证明：

```text
one Project/Resource explorer
+ Work reuses Project selection/tree
+ one Team Role tree contract
+ Role members retained and inspectable
+ one Notebook entry with all old functions
+ Architecture read-only reuse
+ Memory/Promotion/Task Context parity
+ backend/storage duplicate removal gates
+ desktop/mobile/a11y/system E2E
+ production deploy and authenticated read/write/read verification
```

详细命令、波次、回滚和证据清单见实施计划。
