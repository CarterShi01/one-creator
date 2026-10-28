---
doc: design
title: "Project Tree 核心模型瘦身详细设计"
status: approved-for-implementation
owner: architect
created: "2026-10-20"
summary: "以 Project parent/types/tags 与统一 Resource 树替代 Area、Goal、Knowledge、Memory 的独立内容模型，并由 Team Type Role 承载强制行为。"
related:
  - ../adr/0144-project-tree-is-the-single-content-model.md
  - ../adr/0143-tenant-access-v2-separates-authentication-authorization-and-resource-scope.md
  - ../design/20-modules/portfolio.md
  - ../design/20-modules/knowledge.md
  - ../design/20-modules/project-workspace-lifecycle.md
  - ../design/30-interfaces/cockpit.md
  - ../design/60-data/authorities.md
execution_plan: project-tree-core-model-implementation-plan.md
---

# Project Tree 核心模型瘦身详细设计

## 0. 终局摘要

本次改造不是把旧类型换名字，也不是在 Project 上叠加通用规则引擎，而是删除不必要的分类边界：

```text
Project
├── parent: ProjectRef | null       # 唯一层级
├── types: ProjectType[]            # 强制解析到 Team Role
├── tags: Tag[]                     # 惰性筛选描述，无行为
├── resources/                     # 普通内容
├── memory/                        # 兼容原物理存储的内容分支
├── product|design|adr|.../        # 既有六文种
├── intent                         # Project 内部规范图
└── work                           # Task/DAG 与执行材料
```

`Area`、`Goal`、`Knowledge`、`Memory` 不再是顶层 owner model。Area/Goal 成为 Project Type，其他概念可继续作为内容或 Tag，但不再各自拥有
数据库表、Contexture 根 Role、HTTP 入口、Panel 投影和 Cockpit 页面。

### 0.1 本次发布边界

- 迁移 Project/Area/Goal 元数据与上下文。
- 将 Long-term Memory 的所有能力放进 Project Resource API 与 Project UI。
- Task Context 的存储与生命周期继续由 Work 执行语义约束，但通过 Project Resource 入口阅读。
- 删除 Cockpit 的 Goal/Area 专页和 Memory 顶层页；Project/Resource 使用同一朴素页面结构。
- Skill/Policy 不新增模型；沿用 Team Resource 的 `kind/tags`。
- 不迁移 Notebook，不改变 Obsidian、Notebook Hermes、capture 或 agent/source 双视图。
- 不删除 Project Intent、Task、Workspace、Authorization 等真实状态机；它们不是分类重复。

## 1. 设计不变量

1. 任一内容型对象恰好归属一个 Project；Project 本身可以有一个父 Project。
2. `parent` 是唯一树关系，必须指向存在且同 Tenant 的 Project，不允许自身引用或环。
3. `types` 是规范化 Role name 集合：去重、稳定排序；全部必须解析到 Team Role，缺失时语义写入 fail closed。
4. `tags` 是规范化字符串集合：去重、稳定排序、没有空值；读取标签不会触发写入、调度或 Agent 执行。
5. Project 内容的规范引用统一为 `project://<slug>/context/<collection>/<path>`。
6. Project 和 Resource 共用一个树形浏览器；Type 可链接 Role，Tag 只能作为筛选/徽标，两者都不能偷偷选择另一套页面组件。
7. Project 的安全边界仍是 Authorization Project Scope；本次的 parent 不是权限继承。
8. 子 Project 不因 parent 自动获得父 Project 的成员、Workspace、Task、Policy 或凭据。
9. archived Project 的 Resource 只读；迁移后的 done/dropped Goal 不可被旧写口复活。
10. Memory 的检索、按需读取、追加、ADR 摄取、Task Context 与权限负例必须保持行为等价。
11. Notebook 的 Authority、URI、存储和界面在本轮完全不变。

## 2. Project 领域模型

```python
Project(
    slug: Slug,
    title: str,
    description: str,
    parent: Slug | None,
    types: list[ProjectType],
    tags: list[Tag],
    status: Literal["active", "paused", "archived"],
    exposure: Literal["private", "public"],
    document_policy: ProjectDocumentPolicy,
    owner_ref: Principal,
    revision: int,
    created_at: str,
    updated_at: str,
)
```

移除字段：

| 字段 | 新落点 |
|---|---|
| `area` | `parent` |
| `goals[]` | `goal:<slug>` tags；未来可由树重排替代 |
| `category` | `category:<value>` tag |
| `division` | `division:<value>` tag |
| `members` | 已由 Authorization Project Membership 接管；只保留迁移证据后删除 |

`document_policy` 保留，因为它控制真实存储路由。`board` 与 `components` 均不再保存：Work board 可由 Project
slug 派生，而全部 Project 共享 Resource、Work、Intent 能力，能力开关没有形成真实差异。

### 2.1 Type 与 Tag 语法

Type 是无 namespace 的 Team Role name：

```text
goal
area
research-program
```

每个 Type 都是强制行为契约；完整规则见 ADR 0146。

Tag 允许无 namespace token 或一个 `:` 命名段：

```text
memory
knowledge
category:product
division:engineering
goal:ship-v1
state:done
```

Tag 是小写、可移植、长度受限的 token，可选一个 `:` 命名段。Tag 只筛选和描述，不绑定 Role。

## 3. Resource 模型与存储

Resource 不增加中心表。它是 Project Context 中已有 `ContextTree` 的公共称呼：

```text
project://p/context/
  resources/          通用页面和文件
  memory/             原长期记忆内容，保持现有物理数据
  notes/              Project 内普通记录，不等于 Notebook
  product/
  design/
  adr/
  research/
  runbook/
  reference/
```

列表条目统一返回：

```json
{
  "ref": "project://p/context/resources/overview.md",
  "name": "overview.md",
  "kind": "document",
  "bytes": 123,
  "etag": "...",
  "updated_at": 123456789
}
```

读取、写入、追加使用现有 ETag/CAS 与路径安全规则。语义搜索可以跨当前调用者有权访问的 Project，但搜索结果
必须返回 Project Resource ref，不能再创造 `memory://` 新引用。

## 4. 旧对象迁移

### 4.1 Area

```text
Area(slug=a)
→ Project(slug=a, parent=null, types=[area])
→ resources/overview.md
```

正文模板保留 title、why、standard、budget、objects、旧状态、源 revision 与迁移 provenance。

### 4.2 Goal

```text
Goal(slug=g, area=a)
→ Project(slug=g, parent=a, types=[goal], tags=[state:<legacy-status>])
→ resources/overview.md
→ 原 goal://g/context/** 逐文件复制为 project://g/context/resources/**
```

active → active；done/dropped → archived，并用历史 tag 区分。why、horizon、success 写入 overview。

### 4.3 旧 Project

```text
area=a       → parent=a
category=c   → tag category:c
division=d   → tag division:d
goals=[g...] → tags goal:g...
```

若 parent 与已有 Project 冲突、形成环或原 Area 缺失，计划阶段即失败。迁移不会猜测 parent。

### 4.4 Memory

- `content/memory/projects/<p>/...` 保持原位，由 Project `memory` collection 直接接管，避免大文件复制风险。
- `memory://project/<p>` 规范化为 `project://<p>/context/memory/memory.md`。
- Task Context 规范化为 Project 下的 work/task resource ref，但第一阶段保留旧 task ref 的只读解析。
- Global Memory 在迁移时进入明确的 `memory` Project；若 slug 冲突且目标不是带 `memory` tag 的 Project则阻断。
- ADR ingest 仍做标题/编号去重，再追加到选中 Project 的 memory Resource。

## 5. Application 与协议

Project API 增加：

```text
list_resources(subject_ref, path, limit)
read_resource(subject_ref, ref, byte_budget)
write_resource(subject_ref, ref, body, expected_etag)
append_resource(subject_ref, destination, body, title, expected_etag)
search_resources(query, project?, tags?, limit)
ingest_adr(project, markdown)
```

现有 `list_context/read_context/write_context/append_context` 在内部委托到同一实现，作为短期兼容名后删除。
HTTP 统一到 `/v1/project-resources/*`。旧 `/v1/memory/*` 和 Goal/Area 路由只在迁移窗口只读存在，前端切换后撤除。

Contexture 只保留 Project owner 根 Role；Resource 与 Type resolver 成为 Project 子 Role。Goal/Area 的行为由
`team/goal`、`team/area` Type Role 及其 Skill 定义，但数据写入仍只走 Project owner Tools。Memory Role 退役。

## 6. Team、Agent、Skill、Policy

- Team 与 Agent 不合并。
- Team Resource 已有 `kind`，继续承载 skill/policy/mcp/prompt 等材料。
- Project Type 按稳定 name 解析 Team Role；它是 required，不是建议。任何 Type 缺失都阻断类型相关写入。
- Type 解析只披露行为，不自动安装能力、不运行 Skill、不触发任务。普通 Tag 不参与 Role 解析。

## 7. 前端信息架构

```text
空间
├── 项目
├── 团队
├── 工作
└── 架构

笔记
├── Notebook Hermes
└── Obsidian 原文
```

Project 索引是树，不再按 Area 特制分组。支持文本、Type 与 Tag 筛选。Project 详情的主要结构：

```text
Project breadcrumb / types / tags / status
├── 概览
├── 内容（统一 Resource 树，含 memory/knowledge/documents）
├── 意图
└── 工作
```

旧“记忆、文档、知识提升”可作为同一内容页里的 collection/lens，但不能继续成为三套视觉对象。知识提升审批作为
Project 操作保留，不再声称 Knowledge 是顶层内容容器。

Notebook 仍使用原来的 KnowledgePage transport 也可以，但用户可见一级名称改为“笔记”；服务端不得为此迁移 Notebook。

## 8. 权限

- `parent` 不产生 Authorization 继承。
- Project list/tree 先按 Project Membership 过滤，再组树；不可用隐藏父节点泄漏标题。
- 可见子节点的不可见父级显示为“受限上级”，不返回其元数据。
- Resource list/search/read/write 统一调用 Project scope authorize。
- Global Memory 迁入 Project 后不再由 founder 布尔旁路；使用正常 Project Membership。
- archived 只读与 ETag/CAS 在 HTTP、MCP、Panel 三个入口等价。

## 9. 删除清单

最终删除：

- `oc_app/modules/goal` 运行期 Module、Goal Context 与 Goal HTTP/MCP surface；
- `GoalRole`、`ProjectMemoryRole` 与应用根里的 Area/Goal resources；
- Area/Goal/Memory 的 Panel authority reads 和专用 DTO/projection；
- Cockpit Goal/Area 页面、Memory 顶层页面与对应导航；
- Project 的 `area/goals/category/division/members` 业务字段；
- 长期使用的 `memory://`、`goal://` 对外引用。

保留：

- migration reader、source digest 与审计 receipt；
- Task Context 的执行期约束；
- Project Intent、Document Policy、Knowledge Promotion 等 Project 内部能力；
- Notebook 全部现有实现。

## 10. 可观测性与失败策略

迁移 receipt 至少记录：源/目标计数、每类 digest、冲突列表、复制字节数、幂等重跑结果、备份标识。日志不得包含
Memory/Goal Context 正文。Resource 搜索不可用时页面显示 unavailable，不回退扫描未授权目录。

任何一步失败时：旧 writer 保持冻结、目标不激活、前端不切流。已经写入但未激活的目标 Project 由 migration id
标记，可幂等验证或精确回滚，不能广泛删除数据库或内容根。
