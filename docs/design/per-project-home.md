---
doc: design
title: "每项目运行空间 — 声明在 repo、中心数据在 Storage、手侧只物化"
status: current
summary: "项目声明、中心运行数据、项目代码与手侧缓存四者分层:声明住 one-creator repo,运行数据由 Storage 按 project 托管,工作交付住项目 repo,手侧 .oc 只是可弃物化。"
adrs: ["0113", "0112", "0110", "0098", "0097", "0069", "0041", "0040", "0039", "0004"]
last_reconciled: "2026-08-11"
---

# 每项目运行空间

> 本章定义 project scope 的物理归位。业务实体的字段与状态机仍归
> Project / Team / Memory / WorkItem / Execution 各域;Storage 只提供统一寻址、介质与备份策略。

## 1. 四个不同的家

| 层 | 作用 | 真相源 / 落点 |
|---|---|---|
| 项目声明 | slug、title、category、description、exposure | `project/core/<slug>.yaml` |
| 中心运行数据 | registry、squad、memory、intent、资料、work unit | Storage Catalog 的 `project.*` / `work.unit` |
| 项目交付物 | 代码、项目内 docs、产物 | 项目自己的 repo/文件树 |
| 手侧物化 | slug 锚、可弃 context/squad/gate 缓存 | `<workdir>/.oc/` 与各手原生位 |

“中心”不等于“一张大表”。Storage 根内同时有 Git 树、SQLite、Desk 文件、
Provider Home 等介质;统一的是 Catalog 地址协议与 custody,不是强行变成同一格式。

## 2. Storage 中的 project scope

Catalog 的语义 ID 是唯一公共地址;调用方不存绝对路径,不从兄弟目录推导。

| Catalog ID | 内容 | 业务 owner | 备份 |
|---|---|---|---|
| `project.registry` | 该运行环境对项目的本地绑定 | Project | durable Git |
| `project.squad` | 项目启用的 role/profile 子集 | Team | durable Git |
| `project.about` | 项目说明 | Project | durable Git |
| `project.suggestions` | 项目级建议 | Project | durable Git |
| `project.memory` | 项目精选记忆 | Memory | durable Git |
| `project.intent` | Project Intent graph | Project Intent | durable Git |
| `project.docs/notes/resources` | 中心化项目资料 | Resources | durable Git |
| `work.unit` | WorkItem 单期 Context + Backlog Card/DAG | Execution / Context | durable Git |

典型寻址:

```python
from storage import collection_path, location

memory = location("project.memory", project=slug).path
unit = location("work.unit", project=slug, unit=workitem_id).path
all_units = collection_path("work.unit", project=slug)
```

## 3. `work.unit` 是最终路径,不是导出副本

`work.unit` 按 `Project × WorkItem` 分区,同时承载这一期的 Context 文件与
Backlog 卡树。Card/DAG 是业务 truth,WorkItem/Record 的 SQLite 导出则只是 recovery format:

- 正常读写经 `work.unit` 与 `work.runtime-db`;
- `recovery.workitem-export` / `recovery.record-export` 的 `normal_read=forbidden`;
- 任何业务逻辑读 recovery export 都是 bug。

## 4. 手侧 `.oc/` 边界

`.oc/project` 是一行 slug 锚。其他 `squad.json` / `team.json` / `gate.json` 等是可弃缓存。
手通过 Brain MCP 按 slug 读中心状态,不需要、也不应直读核心机文件系统。

- 项目可以不是 Git 仓库;
- 手可以与核心机不同机;
- 脑短时不可达时,手可用最近物化副本继续,但必须标明未对齐;
- 物化副本不得回写成声明或中心真相。

## 5. Hermes 的位置

Hermes 不再拥有“每项目之家”。它与 Claude Code/Codex 一样是手,另外兼任常驻
Gateway/cron Provider。它的原生 profile/session/config/cron/memory 住
`provider.hermes.home`,由 Storage 管理 custody,但仍属 Provider 私有格式。

Provider 内的 `projects/` 或 profile webui state 只能是 Hermes 原生物化/兼容状态,
不能重新成为 OC Project/Memory/Execution 的 authority。

## 6. 备份与恢复

- Storage durable Git 单向 push 是 project-scoped 中心数据的异机副本;
- principal Central Desk 与 Hermes Provider Home 走独立 snapshot;
- SQLite 先用 SQLite backup API 取一致副本,再导出可审计 recovery 文件;
- restore 顺序是 durable Git → SQLite → Desk → Provider,完成后重建 derived/cache。

## 关键不变量

- 声明单向下行,手侧物化不回写。
- 运行数据按 Catalog ID 寻址,业务代码不拼 Storage 子路径。
- `project` scope 要求合法 slug;`work.unit` 额外要求合法 unit id。
- Project 业务 owner 与 Storage physical custodian 不合并。
- Hermes Provider Home 可托管、可备份,但不得被 OC 业务代码作为通用数据根。
