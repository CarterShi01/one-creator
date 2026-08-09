---
doc: design
title: "运行期存储面 — 运行期真相源迁 SQLite,存储格式与备份格式分离"
status: current
summary: "运行期结构化真相源(WorkItem/records/work-lease/session)迁进每家一个的 <home>/oc.db(SQLite WAL),声明期原样留 repo 文件;DB 永不进 git,写时同步导出成与今天布局同构的文本由 hermes-home 备份携带,导出格式同时是回滚路径;Card/Run 只读导出补零备份缺口,cron/output 移出备份;唯一实现 kernel/oc_store.py + kernel/oc_export.py"
canon: runtime-storage-plane
adrs: ["0098", "0097", "0081", "0091", "0033", "0087"]
last_reconciled: "2026-08-08"
---

# 运行期存储面(Runtime Storage Plane)—— 权威设计

> 决策见 [ADR 0097](../adr/0097-runtime-truth-in-sqlite-storage-and-backup-formats-split.md)。
> 执行路径见 [`docs/briefs/runtime-storage-migration-plan.md`](../briefs/runtime-storage-migration-plan.md)。
> 本文管**机制**:schema、API 契约、导出格式、并发语义、失败模式。

---

## 1. 一张图:三个平面

```
┌─ 声明期(repo 文件,PR 评审,CI 校验)────────────────────────┐
│  project/core/*.yaml   goal/core/*.yaml   team/core/*.yaml    │
│  workitem/core/*.schema.json                                   │
│         │ 编译                                                  │
│         ↓                                                      │
│  */.gen/*.json   ← 派生视图,可重建,不进备份                    │
└────────────────────────────────────────────────────────────────┘

┌─ 运行期(<home>/oc.db,SQLite WAL)───────────────────────────┐
│  workitem · record · work_lease · session · export_state       │
│         │ 写时导出(temp+rename)                                │
│         ↓                                                      │
│  <home>/projects/<proj>/workitems/*.yaml   ← 与今天逐字段同构   │
│  <home>/memories/records/index.jsonl                           │
└────────────────────────────────────────────────────────────────┘

┌─ Hermes 上游(不碰)──────────────────────────────────────────┐
│  <home>/kanban/boards/<board>/kanban.db   ← Card/Run/DAG        │
│         │ 只读导出                                              │
│         ↓                                                      │
│  <home>/kanban/export/<board>.jsonl       ← 新增,补零备份缺口   │
└────────────────────────────────────────────────────────────────┘

git 备份(每 2h)只带:导出文本 + memories/ + 声明物化 + jobs.json
```

**永不进 git**:任何 `.db`、`cron/output/`、`*.lock`、`.gen/`、session、lease。

## 2. 数据库位置与多用户

```python
db_path(principal=None) -> f"{home_for(principal)}/oc.db"
```

`home_for()` 就是 `brain-mcp/kernel/home.py` 今天那个函数,不改。
多家模式关(默认)→ `<HERMES_HOME>/oc.db`;开 → `<HERMES_HOME>/users/<user>/oc.db`。

**不做**"一个大 DB 加 owner 列"。理由:全仓所有 store 今天都从 `HERMES_HOME` 解析
(`home.py` 的模块注释逐个点名过),DB 跟着同一条规则就免费拿到用户维度;
加 owner 列则要求所有查询都记得带上它 —— 忘一处就是串台,而串台不报错。

⚠️ `_platform/`(users.json / ownership.json)是**平台层**,不属于任何用户的家,
维持独立文件 + 既有原子写。它今天未进备份,本轮**纳入备份**(用户表丢了 = 所有人身份没了)。

## 3. Schema

```sql
PRAGMA journal_mode = WAL;
PRAGMA synchronous  = FULL;      -- 与 Hermes kanban 同档,不为性能降耐久
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 10000;

-- ── WorkItem:业务清单(ADR 0081 的 manifest,正文存 JSON)──────────────
CREATE TABLE workitem (
  ref            TEXT PRIMARY KEY,          -- workitem://<project>/<id>
  -- ⚠️ `id` 刻意**不加 UNIQUE**(实现与本节初稿的唯一差异,是有意的)。契约说 WorkItem id
  --    全局唯一,而 `workitem_store` 今天允许同一 id 建在两个 project 下、到 `get_by_id()`
  --    才 fail-closed 成 `WorkItemCorrupt`。加约束会把错误提前到 `create()` —— 那更安全,
  --    但它是**语义变更**,而迁移 W2 的安全论证押在"契约没变"上。同时改存储引擎和不变式,
  --    出了问题归因不了。见 `docs/TODO.md`。
  id             TEXT NOT NULL,             -- wi_xxx(get_by_id 靠 ix_wi_id + fail-closed)
  project        TEXT NOT NULL,
  status         TEXT NOT NULL,             -- active | accepted | canceled
  owner          TEXT NOT NULL DEFAULT '',  -- created_by_ref 剥 scheme 后的 id
  board_ref      TEXT,
  root_card_ref  TEXT,
  binding_state  TEXT,                      -- pending | bound | failed
  revision       INTEGER NOT NULL,          -- OCC,语义与今天逐字不变
  created_at     TEXT NOT NULL,
  updated_at     TEXT NOT NULL,
  doc            TEXT NOT NULL              -- 完整 manifest(JSON);正文唯一副本
);
CREATE INDEX ix_wi_id          ON workitem(id);
CREATE INDEX ix_wi_status      ON workitem(status);
CREATE INDEX ix_wi_proj_status ON workitem(project, status);
CREATE INDEX ix_wi_owner       ON workitem(owner);
CREATE INDEX ix_wi_board       ON workitem(board_ref);
CREATE INDEX ix_wi_updated     ON workitem(updated_at DESC);

-- ── records:append-only 回执账本 ─────────────────────────────────────
-- ★ `owner` 列是 storage-convergence M4(ADR 0098)补的。此前 `record` 是唯一没有 owner 列的
--   运行期表,而 `records_api` 又零归属闸、快照也不裁 —— 四层都没有,于是任何已认证用户
--   `record_list` 就能拿到全部用户的回执,含 `actor: principal://<别人>` 与别人 WorkItem 的 id。
-- ⚠️ 默认 `''` = **未归属**,不是"属于创始人"(同 `ownership.owner_of` 纪律)。
CREATE TABLE record (
  seq        INTEGER PRIMARY KEY AUTOINCREMENT,  -- 追加序,导出增量靠它
  id         TEXT NOT NULL UNIQUE,
  at         TEXT NOT NULL,
  kind       TEXT, actor TEXT, target_ref TEXT, outcome TEXT,
  owner      TEXT NOT NULL DEFAULT '',
  doc        TEXT NOT NULL
);
CREATE INDEX ix_rec_at    ON record(at DESC);
CREATE INDEX ix_rec_owner ON record(owner, seq DESC);

-- ── work-lease:瞬时,不导出 ───────────────────────────────────────────
-- acquired_at/expires_at 是 REAL(epoch 秒),与旧 JSON 实现的 {"ts": time.time()} 同型 ——
-- 声明成 TEXT 会被列类型亲和性静默转成字符串,读回来做算术直接抛异常(实测踩过)。
CREATE TABLE work_lease (
  board TEXT NOT NULL, card_id TEXT NOT NULL,
  holder TEXT, run_id TEXT, acquired_at REAL, expires_at REAL,
  PRIMARY KEY (board, card_id)
);
CREATE INDEX ix_lease_expiry ON work_lease(expires_at);

-- ── session:不导出 ────────────────────────────────────────────────────
-- owner/created_at 拆成列(而不是只塞进 doc):`create()` 的按 owner 收上限
-- (MAX_SESSIONS_PER_OWNER)要按创建顺序淘汰最旧的,拆出来才能一条索引查询做完,
-- 不必反序列化整表逐条 json_extract。
CREATE TABLE session (
  id         TEXT PRIMARY KEY,
  owner      TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT '',
  updated_at TEXT NOT NULL,
  doc        TEXT NOT NULL
);
CREATE INDEX ix_session_owner   ON session(owner, created_at DESC);
CREATE INDEX ix_session_updated ON session(updated_at DESC);

-- ── 导出簿记:脏行识别的唯一依据 ───────────────────────────────────────
CREATE TABLE export_state (
  entity       TEXT NOT NULL,      -- 'workitem' | 'record'
  ref          TEXT NOT NULL,
  exported_rev INTEGER NOT NULL,   -- workitem=revision;record=seq
  exported_at  TEXT NOT NULL,
  path         TEXT NOT NULL,
  PRIMARY KEY (entity, ref)
);

PRAGMA user_version = 1;           -- schema 版本;迁移脚本按它分支
```

### 为什么 manifest 存 JSON 而不是 YAML 文本

要能查(`status` / `owner` / `board_ref` 都得是列),就必须解析;存 YAML 文本等于每次读又解析一遍,
把今天的问题原样搬进 DB。存 JSON:`json.loads` 比 `yaml.safe_load` 快一个量级,且导出时
`yaml.safe_dump(sort_keys=False)` 能还原今天的字段顺序(Python 3.7+ dict 保序)。

## 4. Store API 契约(**一个字不改**)

这是整个迁移能"干净一次性"的关键:`WorkItemStore` 的**公开面与错误类型完全不变**,
只换实现。所有调用方(`workitem_service` / `workitem_boards` / `workitem_dispatch` /
`adapters/workitems` / `context_reader`)零改动。

```python
class WorkItemStore:
    def create(self, document) -> dict                        # WorkItemConflict 若已存在
    def get(self, workitem_ref) -> dict                       # WorkItemNotFound / WorkItemCorrupt
    def get_by_id(self, workitem_id) -> dict                  # 不再遍历目录,索引直查
    def replace(self, ref, document, expected_revision)->dict # WorkItemConflict 若 revision 不符
    def list(self, project_ref=None) -> {"items":[], "errors":[]}
```

**新增**(可选参数,不破坏既有调用):

```python
    def list(self, project_ref=None, status=None, owner=None, limit=None)
```

`live_boards()` 从此可以只查 `status='active'`,不再"列全部再过滤"。

### 校验搬到写时

`create` / `replace` 仍跑完整 `validation_errors()`(写时义务,一次)。
`get` / `list` **不再校验** —— 数据是自己写进去的,读时重新校验 500 遍是把写时保证按 N 付了 N 遍。
`get` 保留身份一致性检查(ref ↔ doc.id/project),那是防串档的真闸,且极便宜。

契约件(`labels()` / `manifest_schema()` / validator)加 `lru_cache`,按 `core_dir` 分键,
文件 mtime 变则失效。实测这一条把单条校验从 3.93 ms 压到 0.43 ms。

## 5. 并发语义

| 关注点 | 今天 | 迁移后 |
|---|---|---|
| 跨进程互斥 | `<project>/workitems/.lock` 的 flock(**整个项目**粒度) | SQLite `BEGIN IMMEDIATE`(**行**粒度) |
| 原子落盘 | temp → fsync → `os.replace` | 事务 |
| 丢更新 | `revision` OCC(仅 WorkItem 有;其余 20 处裸写没有) | `UPDATE ... WHERE revision=?` + rowcount 判定,**全实体统一** |
| 读写并行 | 读不加锁(可能读到刚 rename 的旧版) | WAL:读者不阻塞写者 |

`replace()` 的冲突判定:

```sql
UPDATE workitem SET ..., revision = :new_rev
 WHERE ref = :ref AND revision = :expected_rev;
-- rowcount == 0 → 先查在不在:不在 → WorkItemNotFound;在 → WorkItemConflict
```

语义与今天逐字相同(含"不可变字段被改 → Conflict"、"revision 必须 +1"),
只是判定从"读出来比对"变成"带条件更新",从而消除了读与写之间的窗口。

## 6. 板扇出(SQLite 侧的第二个热点,本轮一并收)

ADR 0087 一活一板**保留**。贵的不是板多,是**每板 15 次连接**(实测冷 7.02 ms / 热 0.79 ms):

| 措施 | 效果 |
|---|---|
| 一次快照构建内**按板复用连接**(建 `BuildContext` 持有) | 每板 15 次 → 1 次 |
| `board_columns()` 六次 `list_cards` 合并成一条 `GROUP BY status` | 6 → 1 查询 |
| `boards()` 三次 `list_cards` + `board_activity` 合并 | 4 → 1 |
| `workitems.read()` 的 N+1 `subgraph()` 改聚合查询 | N → 1 |

⚠️ **这些都不改 Hermes**,只改 OC 侧的调用方式。

## 7. 导出:格式、时机、自愈

### 7.1 布局(与今天同构 = 回滚路径)

```
<home>/projects/<project>/workitems/<wi_id>.yaml   ← 逐字段同构,今天什么样还什么样
<home>/memories/records/index.jsonl                ← 追加
<home>/kanban/export/<board>.jsonl                 ← 新增:一行一记录,带 type 字段
```

Card 导出用 JSONL 而非单个 JSON:板是**以追加为主**的,JSONL 的新增只在 diff 里出现新行。

### 7.2 写路径顺序(刻意不用分布式事务)

```
BEGIN IMMEDIATE → UPSERT 行 → COMMIT
                → 写导出文件(temp + rename)
                → UPSERT export_state
```

崩溃点分析:

| 崩溃位置 | 后果 | 恢复 |
|---|---|---|
| COMMIT 前 | 事务回滚,什么都没发生 | 无需处理 |
| COMMIT 后 / 导出前 | DB 领先导出 | 脏行清扫补导 |
| 导出后 / 记 export_state 前 | 导出已是最新,簿记落后 | 清扫幂等重导,无害 |

**脏行 = 一条索引查询**:

```sql
SELECT w.ref FROM workitem w
  LEFT JOIN export_state e ON e.entity='workitem' AND e.ref=w.ref
 WHERE e.exported_rev IS NULL OR e.exported_rev <> w.revision;
```

`backup.sh` 在 commit 前跑一次清扫。因此导出是**最终一致 + 自愈**的,
不需要两阶段提交,也不需要"两者都要"的额外对账脚本 —— 对账就是这条查询。

### 7.3 导出器 ⟷ 导入器互为验收

导入器(`import` 子命令)不只为迁移存在,它是**导出器的验收装置**:
`export → import → 状态哈希比对`。没有导入器,导出器的 bug 会静默地让备份失真,
而备份失真只在你真的需要恢复的那天才发现 —— 那是最坏的一种失败。

## 8. 失败模式与降级

| 失败 | 行为 |
|---|---|
| `oc.db` 不存在 | 建库 + 建表(幂等),空库正常工作 |
| `oc.db` 损坏 | **抛**,不静默降级。恢复:从导出文本 `import` 重建 |
| 导出目录不可写 | 业务写**成功**(DB 已 COMMIT),记脏行 + 告警;不因备份问题阻断主路 |
| Hermes 不可达 | 与今天一致:WorkItem 业务面照常,`_execution` 标 `graph-unavailable` |
| 磁盘满 | SQLite 抛 `disk I/O error`,事务回滚;不产生半截数据 |

## 9. 明确不做

- 不动 Hermes 的 `kanban.db` 物理存储(上游 fork,glue-only 总纲)。
- 不动声明层与 `.gen/`。
- 不把正文迁进 DB —— 它的逐条 git 历史是人真的会读的。
  (⚠️ 更新:正文后来确实搬了家,但搬去的是 ③ **中心 Memory 空间**这个 markdown 介质,
  不是 DB;见 [`memory-plane.md`](memory-plane.md)。本条"不进 DB"的判断没有被推翻。)
- 不引入独立数据库服务、不引入 Redis。
- 不重写 git 历史。
- 不做双写 —— 导出格式即回滚路径,双写只会多引入一个不一致源。
