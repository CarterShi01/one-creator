---
doc: design
title: "Storage — 真相住在哪、由谁保管、坏了怎么恢复"
status: current
canon: storage
summary: "一份 29 条的地址簿把每一份真相的物理位置、介质、托管角色与恢复策略统一声明出来。Storage 只管字节住哪，不懂任何业务语义；哪些位在正常运行时根本不该被读，也在同一份声明里。"
acceptance_questions:
  - "系统的数据一共分几类存法，各自用什么介质、怎么恢复？"
  - "怎么知道某份数据是权威、还是只是缓存或恢复证据？"
  - "结构化数据和无界正文分别住哪，为什么不用同一种存法？"
  - "Storage 和业务公民的分工边界在哪，Storage 明确不管什么？"
  - "换一台机器、或数据丢了，靠什么恢复回来？"
last_reconciled: "2026-08-16"
---

# Storage

## 这一枝解决什么问题

一个系统跑久了，"这份数据到底在哪、还在不在、能不能恢复"这个问题会变得没人答得上来。
典型的坏法是：某个模块顺手在自己旁边建了个目录存东西，备份脚本不知道它，换台机器就没了；
或者反过来，一份早就没用的旧数据还在被当成真相读。

[Storage](../glossary.md#storage) 这一枝的做法是：**所有物理位置集中声明在一份地址簿里**，每一条都必须说清楚四件事——
它住哪、什么介质、是权威还是副本、坏了怎么恢复。没登记的位置不许存东西。

## 一份地址簿

声明源是 `storage/core/layout.yaml`，29 条。全部落在一个由环境变量 `OC_STORAGE_ROOT`
指定的根下（`storage/api.py:24`），根必须是绝对路径。

代码只能通过 `storage/api.py` 拿路径——`location()`（`storage/api.py:208`）按逻辑 id
（如 `work.unit`，也就是一个 [Work Unit](../glossary.md#work-unit) 的目录）解析出实际位置，中间会代入 `{principal}` `{project}` `{unit}` 这些占位。
**不许自己拼路径**，`storage/storage-ops/check_path_boundary.py:90` 会扫出越界的写。

六个物理根，按"变化速度和恢复方式"分：

| 根 | 装什么 | 版本化 |
|---|---|---|
| `durable/git/` | 需要长期保存、要历史的一切 | git |
| `state/` | 结构化运行态 | 无（另有导出） |
| `desks/`（在 `durable/` 下） | 各 [principal](../glossary.md#principal) 的私有文件树 | 无（快照） |
| `providers/` | [Provider](../glossary.md#provider) 自己的原生家目录 | 由 provider 定 |
| `cache/` | 可丢的缓存 | 无 |
| `derived/` | 可重算的索引 | 无 |
| `recovery/` | 只在恢复时读的证据 | 无 |

## 四种托管角色

每条登记项带一个 `custody.role`，与公民自己声明的 [truth](../glossary.md#truth) 是两回事——前者说保管方式，后者说介质与归属。**这是整份地址簿里最重要的一个字段**，因为它决定了
这份数据能不能被正常读：

| 角色 | 条数 | 含义 | 正常运行时可读 |
|---|---|---|---|
| `authority` | 23 | 权威。这就是真相本身 | 是 |
| `recovery` | 4 | 恢复证据。只在灾后重建时解析 | **否** |
| `cache` | 1 | 缓存。丢了自动重建 | 是 |
| `derived` | 1 | 派生索引。可从权威重算 | 是 |

**五条位的 `normal_read` 是 `false`**——它们存在只是为了万一。把恢复证据当正常读面用，
是这类系统最常见的静默故障：它读得通、返回的数据看起来也对，但它可能已经落后很久了。
这个字段让"能不能读"变成一次查表，而不是一次判断。

## 结构化的和无界的，分开存

| | 结构化（有字段） | 无界正文 |
|---|---|---|
| 介质 | SQLite | markdown / 任意文件树 |
| 位置 | `state/oc.db` | `durable/git/...` |
| 恢复 | `sqlite-export` | `git-push` |
| 为什么 | 需要并发写、需要定序、需要索引 | 需要被人直接看和改、需要历史 |

`state/oc.db` 里九张表：`workitem` `record` `work_lease` `session` `run_event`
`runner_execution` `runner_node` `runner_kick` `export_state`（`brain-mcp/kernel/oc_store.py:54` 起）。
**共同点是它们都有界且需要定序**——租约要裁决谁先拿到，运行事件要有单调序号。

`durable/git/` 下 22 条走 git。**用 git 不是因为它是版本控制工具，是因为它同时给了历史、
增量同步和一个天然的异地恢复目标**（`recovery.strategy: git-push`，一条命令推到远端）。

## 恢复：五种策略

| 策略 | 条数 | 怎么恢复 |
|---|---|---|
| `git-push` | 22 | 推到远端仓库；恢复即 clone |
| `sqlite-export` | 2 | 定期导出（`storage/sqlite_backup.py:22`） |
| `snapshot` | 1 | 全量快照（`storage/snapshot.py:33`）——[Desk](../glossary.md#principal) 不建 git |
| `provider-policy` | 2 | 按 provider 自己的规矩 |
| `none` | 2 | 不恢复（缓存与派生，重算即可） |

**Desk 走快照而不是 git**：它是人随手放东西的地方，什么都可能进去，git 化会带来
一堆没意义的历史和潜在的敏感内容。

**Provider 家目录走 provider 自己的策略**：Storage 管它住哪、管它被备份，
但不理解里面的结构——那是 provider 的私有格式。它的 `secret_policy` 是 `exclude`
（`provider.hermes.home` 与 `recovery.legacy-provider` 两条），备份时整段排除。

其余 18 条的 `secret_policy` 是 `scan`：备份前扫一遍，扫出密钥就拦下。

## 多身份怎么隔离

四条位是 `scope: principal`，路径里带 `{principal}`，物理分区。
结构化数据不分库——`oc.db` 是全局单库，按行上的属主字段做隔离。

**分界是"会不会跨 principal 查询"**：Desk 文件永远只属于一个人，物理分开最省事；
而 WorkItem 需要按项目、按状态跨人聚合，分库会让每次查询都要先合并 N 个文件。

## Storage 明确不管什么

- **不懂业务语义**。它知道 `work.unit` 这个位在哪、怎么备份，不知道一个 [WorkItem](../glossary.md#workitem) 的
  这一期里装的是什么、什么时候该写。业务归 [`../1-citizens/`](../1-citizens/)。
- **不做上下文编译**。
- **不决定谁能读**。授权在 [`../2-interfaces/`](../2-interfaces/)；Storage 只提供位置。

反过来也成立：**公民不许自己决定物理位置**。公民声明的 `truth.paths` 写的是逻辑位
（如 `storage://project.memory`），实际路径由这份地址簿解析。

## 自检

```bash
python3 storage/storage-ops/validate_layout.py        # 地址簿本身合不合法
python3 storage/storage-ops/check_path_boundary.py    # 有没有绕过 api 直接拼路径
python3 storage/storage-ops/doctor.py                 # 实际盘上的状态对不对
bash    storage/storage-ops/run-selftests.sh          # 全部离线自检
```

`storage/storage-ops/` 下另有三个迁移器与一套备份自检——**备份脚本自己也有红绿例**，
因为备份是那种"不到用的时候不知道坏了"的东西。
