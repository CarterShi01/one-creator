# 运行期存储面迁移 —— 执行路径

> 决策 [ADR 0097](../adr/0097-runtime-truth-in-sqlite-storage-and-backup-formats-split.md) ·
> 机制 [`docs/design/runtime-storage-plane.md`](../design/runtime-storage-plane.md)
> 摸排数据 [`docs/briefs/storage-and-concurrency-recon-and-plan.md`](storage-and-concurrency-recon-and-plan.md)
>
> 创始人裁决(2026-08-06):收敛四实体 · 一实体一文件导出 · cron/output 移出备份 ·
> Card 导出纳入备份 · **一次性切换(不双写)** · **迁移期不做止血** · 写时即时导出。

---

## 0. 开工前置(必须先确认)

| # | 项 | 状态 |
|---|---|---|
| P1 | 备份 cron `*/10` → `0 */2` | ✅ 已生效(2026-08-06) |
| P2 | 心跳阈值 1h → 3h(与 P1 耦合,不改必每天误报) | ✅ 脚本已改 + crontab 加 env 兜底 |
| P3 | 心跳 crontab 路径修正(`infra/ops` → `infra/infra-ops`) | ✅ 已修(2026-08-02 起失效了 4 天) |
| P4 | **磁盘只剩 8.6 GB(已用 90%)** | ⚠️ **未处理** —— 见下 |

**P4 必须在 W4 之前处理。** 迁移期会同时存在:原文件 + DB + 导出文件 + 备份仓。
最容易回收的三处:`profiles.predeploy.20260701-0934.tgz`(253 MB,一次性发布快照)、
`cron/output`(52 MB,W6 本就要移出)、`hermes-home/home/`(4.1 GB,容器内 home,查清可弃部分)。

## 1. 阶段总览

一次性切换的**风险控制不靠双写,靠三件事**:① 导出格式即旧格式(回滚路径);
② 导入器与导出器互为验收;③ 每阶段有独立可回滚的 commit。

| 阶段 | 内容 | 产出 | 可独立回滚 |
|---|---|---|---|
| **W0** | 契约与骨架 | `oc_store` 基础层 + schema + 迁移框架 | ✅ 纯新增 |
| **W1** | 导出器 / 导入器 | 双向 + round-trip 验收 | ✅ 纯新增 |
| **W2** | **WorkItem 迁移** ← 最疼,最先 | store 换实现,API 不变 | ✅ 指回旧实现 |
| **W3** | records / lease / session | 三个 store 换实现 | ✅ 同上 |
| **W4** | Card 只读导出 | 补零备份缺口 | ✅ 纯新增 |
| **W5** | 板扇出收口 | 连接复用 + 查询合并 | ✅ 纯优化 |
| **W6** | 备份瘦身 + 并发缺口收口 | gitignore + 原子写 | ✅ |
| **W7** | 收口 | 删旧路径 · 文档回写 · CI 性能闸 | — |

**W2 排最前**,因为创始人裁决了迁移期不止血 —— 9.2 s 的快照必须最早消失。

---

## W0 · 契约与骨架(纯新增,零风险)

**新增** `brain-mcp/native/store/oc_store.py`:

- `db_path(principal=None)` → `f"{home_for(principal)}/oc.db"`,复用 `tenancy/home.py`,**不直读 `HERMES_HOME`**
- `connect()` — WAL / `synchronous=FULL` / `busy_timeout=10000` / `foreign_keys=ON`,
  **首连建表后缓存路径**(照抄 `kanban_db.connect()` 的 `_INITIALIZED_PATHS` 模式,实测省 6.2 ms/次)
- `txn()` — `BEGIN IMMEDIATE` 上下文管理器
- `migrate()` — 按 `PRAGMA user_version` 分支,幂等

**验收**:裸 host 上建空库 → 建表 → 重连不重复建表;4 个容器并发连接不报 `database is locked`。

---

## W1 · 导出器 / 导入器(纯新增)

**新增** `brain-mcp/native/store/oc_export.py`:

```
oc_export export [--entity workitem|record|all] [--dirty-only]
oc_export import <path>          # 从导出文本重建 DB
oc_export verify                 # round-trip:export → import → 状态哈希比对
oc_export sweep                  # 脏行清扫(backup.sh 调用)
```

导出布局见设计文档 §7.1 —— **WorkItem 的路径与今天逐字段同构**,这是回滚路径的全部依据。

**验收(硬闸)**:
1. 拿今天真实的 106 件,`import`(从现有 YAML)→ `export` → 逐件 `yaml.safe_load` 深比对**全等**;
2. `export → import → export` 二次导出与一次导出**字节相同**(证明导出是确定性的)。

---

## W2 · WorkItem 迁移(核心阶段)

### 改什么

| 文件 | 改动 |
|---|---|
| `brain-mcp/native/workitem/workitem_store.py` | **换实现**:flock+YAML → `oc_store` 事务。**公开面与错误类型一个字不改**(见设计 §4) |
| `workitem/api.py` | `labels()` / `manifest_schema()` / `artifact_index_schema()` / validator 加 `lru_cache`(mtime 失效) |
| `brain-mcp/native/workitem/workitem_boards.py` | `live_boards()` 改 `list(status='active')`,不再列全量再过滤 |
| 迁移脚本 `tools/migrate_workitems_to_db.py` | 一次性:读全部 YAML → 校验 → 入库 → 立即导出 → 比对 |

**零改动**(API 契约不变的证明):`workitem_service.py` · `workitem_dispatch.py` ·
`adapters/workitems.py` · `context_reader.py` · `recall_api.py` · `housekeeping_tick.py`。
若这些文件出现改动,说明契约被破坏了 —— **把它当作 code review 的红线**。

### 验收

| # | 项 | 判据 |
|---|---|---|
| A1 | 语义 round-trip | 106 件深比对全等 |
| A2 | OCC | N 进程并发 `replace` 同一件 → 恰好 1 成功,`revision` 严格 +1 |
| A3 | 错误面不变 | Conflict/NotFound/Corrupt/ValidationError 触发条件逐条对齐旧实现 |
| A4 | 崩溃自愈 | COMMIT 与导出之间 `kill -9` → `sweep` 补齐 |
| A5 | 性能 | `store.list()` N=500 < 100 ms(今天 6.2 s) |
| A6 | **回滚演练** | 代码指回旧实现 + 用导出文件 → 系统正常 |

**A6 不通过就不许进 W3。** 它是"一次性切换"这个决定的全部安全网。

---

## W3 · records / work-lease / session

| 文件 | 改动 | 导出 |
|---|---|---|
| `brain-mcp/native/records/records_tools.py` | JSONL → `record` 表;`list_(limit)` 改索引查询,不再读整个文件 | JSONL 追加 |
| `brain-mcp/intent/control/work_lease.py` | JSON → `work_lease` 表 | **不导出**(瞬时,带 TTL) |
| `brain-mcp/native/sessions/session_tools.py` | `index.json` → `session` 表 | **不导出**(今天本就未跟踪) |

⚠️ records 是 **append-only 账本**(ADR 0053 中性账本),迁移后语义不变:只追加,不改写。

---

## W4 · Card 只读导出(补零备份缺口)

**新增** `brain-mcp/native/store/kanban_export.py` —— 只读 `hermes_native.kb()`,
导出 `<home>/kanban/export/<board>.jsonl`(一行一记录,带 `type`:task / link / run / comment / event)。

⚠️ **绝不写 Hermes 的库**(ADR 0033 反腐层纪律:`kanban_db` 只经 `hermes_native` 一个 import 站点)。

**验收**:导出后能重建一个语义等价的 board(不要求字节等价 —— 上游 schema 不归我们控制)。

---

## W5 · 板扇出收口(见设计 §6)

`adapters/kanban.py` + `snapshot.py`:`BuildContext` 按板复用连接;
`board_columns` 六查询合一;`workitems.read()` 的 N+1 改聚合。

**验收**:N=500 合成数据,一次 snapshot < 3 s(今天外推 50 s)。

---

## W6 · 备份瘦身 + 并发缺口收口

### 6.1 备份

| 改动 | 文件 |
|---|---|
| `cron/output` 移出跟踪(`git rm -r --cached`,**不重写历史**) | `hermes-home/.gitignore` |
| `_platform/` 纳入备份(用户表丢了 = 所有人身份没了) | 同上 |
| 任何 `.db` / `*.lock` 显式排除(防手滑) | 同上 |
| commit 前跑 `oc_export sweep` | `hermes-home/scripts/backup.sh` |

⚠️ 备份 job 自己的 output 有 6,327 个文件 —— 移出后"每次都有东西可提交"这个现象会消失,
2h 一次的空跑将不产生提交。**这是预期行为,不是备份坏了。**

### 6.2 并发缺口(**不进 DB,但必须修**)

这两处不在四实体范围内,但裸截断写的 bug 是真实的,顺手用同一个原子写工具收掉:

- `brain-mcp/registry/projects_registry.py::write()` — 无锁 + 非原子;`ensure()` 读-改-写会丢更新
- `brain-mcp/intent/control/appliers.py` — 约 20 处裸写(座舱意图落声明层)

抽 `brain-mcp/native/store/atomic_file.py`(flock + temp/fsync/rename),从今天
`workitem_store.py` 那份教科书实现里提取 —— 它正好要被 DB 替掉,把它的正确性留下来。

---

## W7 · 收口

- 删旧文件读路径(YAML 直读、JSONL 全量读),**不留双路径**
- CI 性能闸:500 件合成夹具 + 时间上限。
  > 防的是那次 51 块板事故的原话:「单测里 store 是个返回两条记录的假对象,复杂度问题在小夹具上不显形。」
- 文档回写:`CLAUDE.md`(运行期存储那段)· `workitem/api.py` docstring(仍写着"instance storage lives under `$HERMES_HOME/projects/<project>/workitems`")· `docs/TODO.md`
- `hermes-home/README.md` 说明 DB 不进备份、导出才是备份

---

## 2. 风险登记

| 风险 | 影响 | 缓解 |
|---|---|---|
| **导出器静默失真** | 备份看着在跑,恢复那天才发现是坏的 | 导入器互为验收(W1 硬闸)+ `sweep` 每次备份前对账 |
| **迁移期不止血**(创始人裁决) | 9.2 s 快照持续 2-3 周;N 过 ~250 可能炸 preflight | W2 排最前;若期间真炸,回头做 3 小时的 `lru_cache` + `validate=False` |
| 磁盘 90% 满 | 迁移期多份副本可能撑爆 | **P4 必须在 W4 前处理** |
| API 契约被悄悄破坏 | 调用方跟着改 = 失去"换实现"的干净性 | 把"六个调用方零改动"设为 review 红线 |
| 4 容器并发写 `oc.db` | 锁竞争 | WAL + `busy_timeout=10000`,与 `kanban.db` 今天同款(已验证 ext4 本地 bind mount) |
| 上游 Hermes schema 漂移 | Card 导出失效 | 导出只读、失败不阻断主路;`selftest_hermes_contract` 已守着 |

## 3. 明确不做

不动 Hermes kanban 物理存储 · 不动声明层与 `.gen/` · `memories/` 不进 DB ·
不引入独立数据库服务 · 不重写 git 历史 · 不做双写 · 不改 ADR 0087 一活一板。
