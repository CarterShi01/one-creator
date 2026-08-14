---
doc: design
title: "运行期存储面 — principal SQLite · Backlog 文件 · Recovery Export"
status: current
summary: "运行期有界结构真相住在中央 Object DB 与 principal runtime SQLite，Card/DAG 真相住在 work.unit 内 Backlog markdown；Catalog v2 将 authority、recovery-only、cache/derived custody 明确分类，正常逻辑禁止回读 recovery。路径与 activation 由 Storage Custody 接管，运行期没有 legacy Home fallback。"
canon: runtime-storage-plane
adrs: ["0113", "0112", "0110", "0098", "0097", "0081", "0091", "0033", "0087"]
last_reconciled: "2026-08-14"
---

# 运行期存储面

> 本章展开 [`storage-plane.md`](storage-plane.md) 中 SQLite 与 recovery export 的机制。业务对象边界见
> [`workitem-execution.md`](workitem-execution.md)；决策史见 ADR 0097、0110、0113。
>
> 代码入口：`brain-mcp/kernel/oc_store.py`、`brain-mcp/kernel/oc_export.py`、
> `brain-mcp/domains/execution/backlog_backend.py`。物理地址只能由 Storage Catalog 注入。

## 0. 一张图

```text
声明期（主仓 Git）
project/core · goal/core · team/core · schemas
                    │ compile
                    ▼
derived views（可重建，不备份）

运行期有界结构（每 principal 一个 SQLite WAL）
$OC_STORAGE_ROOT/state/tenants/<principal>/oc.db
  workitem · record · work_lease · session · run_event · export_state
                    │ 写时 export（temp + fsync + rename）
                    ▼
Recovery-only 文本（durable Git）
exports/tenants/<principal>/{workitems,records}/...

Card / DAG 正文（durable Git authority）
projects/<project>/work/<unit>/backlog/{config.yml, markdown cards}
```

`oc.db`、WAL/SHM、lock、cache、derived 永不进 Git。Backlog markdown 本身就是 Card authority，不再有
Hermes Kanban DB 或额外 Card export。

Catalog v2 不改变上述地址，只把过去混在 `medium`/读约定里的事实拆为 `backend`、`custody` 与
`recovery`。`normal_read: false` 的 recovery store 只能以显式 admin/recovery purpose 解析；runtime
调用无法因为知道 store id 就绕过该闸。中央 Object DB 的 activation evidence 使用独立 `object-db`
scope，与 legacy principal runtime DB 的 P13 cleanup 目标严格区分。

## 1. 地址与 tenant

生产地址：

```python
storage.location("work.runtime-db", principal=principal).path
# $OC_STORAGE_ROOT/state/tenants/<principal>/oc.db
```

- principal 从认证上下文注入；请求不得用任意 path 或 owner 选择别人的库。
- 每 principal 一库是物理纵深，表内 `owner` 仍是业务归属/查询防线；二者不互相替代。
- Storage 组装后 `oc_store.db_path()` 只从 `storage_port` 获取地址。
- 未设置或未激活 `OC_STORAGE_ROOT` 时生产启动直接失败。`OC_DB_PATH` 仅是显式隔离测试 pin；迁移工具
  通过独立参数读取旧源，运行期不保留 `HERMES_HOME` 兼容支路、不双读、不双写。
- `platform.users` 与 `platform.ownership` 在 `durable/git/platform/`，位于所有 principal 之外。

## 2. SQLite contract

连接统一执行：

```sql
PRAGMA journal_mode = WAL;
PRAGMA synchronous  = FULL;
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 10000;
```

主要表：

| 表 | Authority | 关键性质 |
|---|---|---|
| `workitem` | WorkItem 业务索引/状态/绑定 | `ref` 主键、revision OCC、owner、完整 manifest JSON |
| `record` | append-only 业务回执 | 全局 seq、唯一 id、owner、JSON document |
| `work_lease` | Card 在飞定序 | `(board, card_id)` 主键、holder/run_id/TTL；claim 与迟到写守卫 |
| `session` | Brain 会话状态 | owner、创建/更新时间、容量回收 |
| `run_event` | Card/Run append-only OUTBOX | 所有读写必须带 board；游标 id 单调不复用 |
| `export_state` | recovery 导出簿记 | entity/ref → 已导出 revision/seq/path |

Custody 层不向业务发裸连接；连接与事务只从 `oc_store` 进入。SQLite schema 迁移只向前，代码回滚遇到
更高 `user_version` 必须响亮拒绝。

## 3. 事务与并发

写事务统一 `BEGIN IMMEDIATE`：在“读—判断—写”之前取得写锁，配合 `busy_timeout` 有界排队。

WorkItem 使用 revision OCC：

```sql
UPDATE workitem
   SET doc=:doc, revision=:new_revision, updated_at=:updated_at
 WHERE ref=:ref AND revision=:expected_revision;
```

`rowcount == 0` 时再区分 not-found 与 conflict。不可变字段检查、revision 必须 `+1` 等语义由 WorkItem
领域保持，Storage/SQLite 只提供原子条件写。

Card claim 不写回 markdown 状态：`work_lease.split_and_acquire` 在事务内清理过期租约并原子领取；
`verify` 绑定 holder/run_id，迟到的 complete 被拒。谁“正在做”由 lease 回答，不制造第二套 Card 状态。

## 4. Card/DAG 与 DB 的边界

| 内容 | Authority |
|---|---|
| Card title/body/status/assignee/依赖 | `work.unit` 内 Backlog markdown |
| `ready` | 由 DAG 和依赖终态现算，不持久化 |
| `archived` | unit/card 物理归档位置派生 |
| 在飞 holder/run_id/TTL | `oc.db.work_lease` |
| status/done/fail/blocked/discovery 等事件 | `oc.db.run_event` |
| WorkItem 整体状态、Context refs、root Card binding | `oc.db.workitem` |

Backlog 的 `.locks` 只保护单文件写入，不是跨 Hand claim；跨 Hand 正确性只由 `work_lease` 提供。
Card 写经 Brain 单写与进程内串行，不能让外部 Hand 绕过 Brain 直接改 authority。

## 5. Recovery export

Catalog 明示两个正常读取禁止的 store：

```text
recovery.workitem-export
  durable/git/exports/tenants/<principal>/workitems/

recovery.record-export
  durable/git/exports/tenants/<principal>/records/
```

写路径：

```text
BEGIN IMMEDIATE → UPSERT → COMMIT
                         → 原子写 export
                         → 更新 export_state
```

DB commit 是业务成功点；导出失败不能把已经提交的业务事务伪装成失败。崩溃窗口由
`oc_export.dirty_refs()` 找出，`sweep()` 幂等补导：

| 崩溃点 | 结果 | 恢复 |
|---|---|---|
| COMMIT 前 | SQLite 回滚 | 无 |
| COMMIT 后、export 前 | DB 领先 | dirty sweep |
| export 后、簿记前 | export 已新、簿记旧 | 幂等重导 |

备份调度必须在 `backup_git.py --commit` 前显式跑 export sweep；Git 工具只负责 secret-gated
commit/push/remote receipt，不隐式修改 DB。正常业务逻辑不得把导出当查询基准或 fallback。

## 6. 导出与导入互验

Recovery 不是“文件写出来了”就算成功：

```text
source DB → export → fresh empty DB import → semantic hash compare
```

`export_state` 是簿记，不参与业务 hash。恢复后还必须跑 `PRAGMA integrity_check`、schema version、owner
隔离与 WorkItem/Record 数量/内容对账。没有 import round-trip 的 export 只是未经验证的愿望。

## 7. 迁移

Legacy DB 可能有活跃 WAL，禁止直接复制主 `.db` 文件：

1. 在线 pre-copy 只用于文件类 authority，不把热 DB 声称为 final。
2. 停写窗口停止 Brain/Cockpit/cron 等全部 DB writer。
3. 用 SQLite backup API 生成一致目标库并 `integrity_check`。
4. 对比 schema、表计数与业务语义 hash。
5. WorkItem/Record export 进入新的 recovery stores。
6. 验证成功才激活 `oc-core`；无 activation 时 Storage 组装 fail closed。

## 8. 失败模式

| 失败 | 行为 |
|---|---|
| DB 不存在 | 仅在已激活/明确 fresh install 的正确 tenant 地址建库；迁移期空根不能静默冒充现有数据 |
| DB 损坏 | 抛错，不降级读 recovery；由运维在空根 import 后切换 |
| export 不可写 | 业务事务保留成功，留下可查询 dirty state 并告警 |
| Provider/Hermes 不可达 | WorkItem/Backlog/DB authority 仍可用；Hermes 外部入口、cron/worker 显式不可用 |
| 磁盘满 | SQLite 事务回滚；不得留下半个业务 mutation |
| remote backup 陈旧 | Doctor backup gate 红，不影响在线读，但禁止 cutover/清 legacy |

## 9. 不变量

1. 有界、需事务/查询的结构进 DB；无界、按地址整篇读取的正文进 Memory/Work 文件。
2. Card 内容/DAG 与 run/lease/event 分属 Backlog 和 SQLite，不重复同一事实。
3. DB 本体不进 Git；recovery export 只出不进。
4. principal 由认证上下文注入；tenant 目录和 owner 谓词共同守隔离。
5. 所有写事务经 `oc_store`，所有 export 经 `oc_export`，不散落第二实现。
6. Hermes Kanban 已退役，不是恢复或降级路径。
7. 选中 Storage 根不等于数据存在；`oc-core` activation 与备份/restore evidence 缺一不可。

## 10. 相邻章节

| 想知道 | 去哪 |
|---|---|
| Storage Catalog、备份与 activation | [`storage-plane.md`](storage-plane.md) |
| WorkItem/Card/Run 业务边界 | [`workitem-execution.md`](workitem-execution.md) |
| owner、visibility 与 principal | [`tenancy.md`](tenancy.md) |
| Git 与 snapshot 灾备拓扑 | [`repo-topology.md`](repo-topology.md) |

---
*维护：SQLite schema、事务、导出/恢复或 DB 地址变化时就地更新本章并刷新 `last_reconciled`。*
