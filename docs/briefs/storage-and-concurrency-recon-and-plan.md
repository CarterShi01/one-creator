# 存储与并发 —— 全面摸排与解决方案

> 状态:摸排完成(实测数据),方案待创始人裁决
> 日期:2026-08-06 · 分支 `work/team-memory-public-sync`(已同步 origin/master `48f3ce8`)
> 提问原话:「事实真相源都以文件存在,MCP 是 control 中心……workitem 和 card 涨到 500 张,
> 系统是不是就沉重不堪?我第一个想到的是加存储,但用什么存储、什么结构、文件怎么办?」

---

## 0. 一句话结论(先说,再证)

**问题不是"文件存不下",而是"每问一个小问题,都要把整个仓库重新读一遍、重新校验一遍"。**

500 个 WorkItem 的磁盘占用约 **2 MB** —— 存储容量在任何维度上都不是瓶颈。真正的瓶颈是
**读放大**:没有索引、没有缓存,一次座舱快照会把全部 WorkItem 清单**完整反序列化 + 完整
JSON-Schema 校验 7 遍**。

所以「加存储」这个直觉**方向对了一半**:该加的不是"另一个真相源",而是
**一层可随时 `rm` 掉重建的派生索引**。真相源继续是文件,一个字节都不用搬。

⚠️ 如果照搬现有访问模式换 Postgres —— 一次页面加载仍然是 7 次全表扫 + 8000 次连接 ——
**一样慢**。换存储引擎解决不了访问模式问题。

---

## 1. 摸排:现在到底怎么存的

### 1.1 三层真相源,三种物理形态

| 层 | 内容 | 物理形态 | 权威性 | 增长轴 |
|---|---|---|---|---|
| **声明层** | `project/core/*.yaml` · `goal/core/*.yaml` · `team/core/roster.yaml` · `workitem/core/*.schema.json` | repo 内 YAML/JSON,git 版本化 | 人写,评审,权威 | 慢变(项目 7 个、角色 30 个) |
| **派生视图** | `project/.gen/projects.v1.json` · `team/.gen/*` · `workitem/.gen/workitem-contract.v1.json` | 编译产物 JSON | **可弃,可重建** | 跟声明层 |
| **运行期** | WorkItem manifest · Card/Run · records · memory · sessions · cron | 见下 | 系统跑出来的 | **无界增长 ← 全部风险在这里** |

**声明层与派生视图的分层是对的,不要动。** `.gen/` 这个模式恰好就是本文要给运行期开的药方
—— 它在声明层已经存在了,只是从没往运行期延伸。

### 1.2 运行期的四种落点(实测现状)

| 资源 | 存储 | 现状规模 | 写并发保护 | 读结构 |
|---|---|---|---|---|
| **WorkItem manifest** | 每件一个 YAML:`$HERMES_HOME/projects/<proj>/workitems/wi_*.yaml` | **106 件**(104 active) | ✅ flock + temp/fsync/rename + `revision` OCC | ❌ **无索引**,全目录扫 + 逐条 yaml 解析 + 逐条 schema 校验 |
| **Card / Run / DAG** | Hermes SQLite,**一个 WorkItem 一个 `kanban.db`**(ADR 0087) | **129 个 board.db**,共 29.9 MB,中位 112 KB;抽样 30 板共 **147 张卡**(≈5 张/板) | ✅ WAL + `busy_timeout` + 索引齐全 | ✅ 单板内有索引;❌ **跨板只能一个个连** |
| **Records 回执** | append-only JSONL:`memories/records/index.jsonl` | 520 行 / 144 KB | ✅ threading.Lock + 文件锁 | ⚠️ `list_(limit)` 读**整个文件**再切最后 N 条 |
| **projects 注册表** | `hermes-home/projects/<slug>/project.yaml` 扁平 k:v | 65 个目录(含 wi_* 板目录) | ❌ **无锁、非原子写**(见 §3) | 全目录扫 |

hermes-home 总计 6.2 GB,但其中 4.1 G 是 `home/`、1.1 G 是 `profiles/`、253 M 是一个 predeploy
压缩包 —— 都是**运行时/分发物**,与本文讨论的真相源无关。真相源那部分是 MB 级。

### 1.3 一次座舱快照的实际扇出

`projection/snapshot.py::_build()` 顺序跑 22 个源。其中吃 WorkItem 清单的有 **7 处**:

```
A_kanban.boards()        → scan_boards() → live_boards() → store.list()   ← 全量
A_kanban.runs()          → scan_boards() → live_boards() → store.list()   ← 全量
A_kanban.blocked()       → scan_boards() → live_boards() → store.list()   ← 全量
A_kanban.pending()       → scan_boards() → live_boards() → store.list()   ← 全量
A_kanban.boards_detail() → scan_boards() → live_boards() → store.list()   ← 全量
A_kanban.graphs()        → scan_boards() → live_boards() → store.list()   ← 全量
A_workitems.read()       →                                 store.list()   ← 全量
```

**七次,每次都是从零开始的全量。** `scan_boards()` 每次新建一个 `WorkItemStore()`,
`live_boards()` 每次重新 `list()`,进程内零缓存 —— 实测第二次调用与第一次同价。

同一份快照在 SQLite 侧的扇出(每块**活板**):

| 调用 | 每板连接数 |
|---|---|
| `boards()` | 3×`list_cards` + 1×`board_activity` = **4** |
| `runs()` | 1 |
| `blocked()` | 1 |
| `pending()` | 1 + 每张 blocked 卡再 2 次 |
| `boards_detail()` | 6×`list_cards` + 1×`board_digest` = **7** |
| `graphs()` | 1×`graph_roots` + k×`subgraph` |
| `workitems.read()` | 每件 WorkItem 1 次 `subgraph`(N+1 查询) |
| **合计** | **≈15 次连接/板 + N 次 subgraph** |

---

## 2. 实测数字 —— 它现在有多重,500 张会怎样

全部数据来自本机真实 hermes-home(106 件 WorkItem / 129 块板),只读测量,未写入任何真实数据。

### 2.1 单条成本拆解(WorkItem 读路径)

```
api.validation_errors(doc)  [每条 manifest 校验一次]   :  3.93 ms
  └ api.labels()      —— 每条都重新 yaml 解析 labels.yaml:  3.38 ms   ← 占校验成本 86%
  └ api.manifest_schema() —— 每条都重新 json.load     :  0.05 ms
  └ 纯 jsonschema 校验(validator 复用)              :  0.43 ms
yaml.safe_load(manifest)                              :  1.96 ms
```

**每读一条 WorkItem,`labels.yaml` 被重新解析一次。** `validation_errors()` 里
`manifest_schema()` 调两次、`label_dimensions()`→`labels()` 调一次,全部是无缓存的磁盘读 + 解析。
这一条就吃掉了校验成本的 86%,而它的结果对 500 条 manifest 而言**完全相同**。

### 2.2 整体成本(实测 + 外推)

| N(WorkItem 总数) | 一次 `store.list()` | 一次快照(×7) | 说明 |
|---|---|---|---|
| **106(今天)** | **1.31 s**(实测) | **9.2 s** | 已逼近 preflight 12 s 探活超时 |
| 250 | 3.1 s | 22 s | |
| **500(你问的)** | **6.2 s** | **43 s** | |
| 1000 | 12.3 s | 86 s | |

实测 **12.32 ms/件**,随 N **线性**增长且**与 active 无关** —— `list()` 没有状态过滤,
终态的活照样要被完整解析 + 校验一遍。

SQLite 侧(实测每次 `connect+query`:**冷 7.02 ms / 热 0.79 ms**,热是同进程内路径已缓存):

| N | 活板数 | 连接次数 | 稳态耗时 | 冷启动首次 |
|---|---|---|---|---|
| 106(今天) | ~115 | ≈1,830 | ≈1.4 s | ≈12.8 s |
| 500 | ~511 | ≈8,165 | ≈6.5 s | ≈57 s |

**合计:N=500 时一次座舱快照 ≈ 43 s(YAML)+ 6.5 s(SQLite)+ 其余源 ≈ 50 s。**
而座舱前端 120 s 轮询、panel 侧 60 s TTL、大脑侧 `OC_COCKPIT_SNAPSHOT_TTL` 默认 **0(不缓存)**
—— 意味着系统将几乎**永远处在构建快照的状态里**。

### 2.3 这不是预言,是复发

`brain-mcp/intent/control/workitem_dispatch.py:86` 的注释已经记录了同一个形状的生产事故:

> 实测 51 块板 → `recall_board{view:"boards"}` 从毫秒级涨到 **~13 秒**,直接超过 preflight
> 的 12s 探活超时,表现成"端点不可达"、进而让依赖它的 e2e 场景被整片 skip。
> ——「**这是一次全量 e2e 才抓得到的回归**:单测里 store 是个返回两条记录的假对象。」

当时的修法是在那一个类里加了 `_owner_index` 局部记忆。**修的是症状,不是形状。**
同一个形状今天在快照路径上原样存在,而且乘了 7。

### 2.4 顺带发现:104/106 是 active

`live_boards()` 的设计意图是"只扫活板,让结束的活退出热路径"。但实测 **106 件里 104 件仍是
`active`** —— 补偿机制没有补偿到任何东西,因为**活从来没有被终结**。

这是**流程卫生问题,不是存储问题**,但它决定了存储方案的假设:不能假设"活板数远小于总数"。
500 件全 active 的板扇出就是 500。

---

## 3. 并发:实际的正确性缺口(与性能分开看)

**做得对的(应当作为模板):** `native/workitem/workitem_store.py` —— 跨进程 flock + 进程内
RLock + `tempfile`→`fsync`→`os.replace` 原子落盘 + `revision` 乐观并发。教科书级,别动。

**有真实缺口的:**

| 位置 | 问题 | 后果 |
|---|---|---|
| `registry/projects_registry.py:256` `write()` | 直接 `open(path,"w")` 截断写,**无锁、无 temp+rename** | 崩溃/并发 → 半截文件;`ensure()` 是 read-modify-write → **丢更新** |
| `intent/control/appliers.py`(约 20 处) | 座舱意图落声明层,同样是裸截断写 | 公网提交并发时可写坏 `project/core/*.yaml` 等声明文件 |
| `native/records/records_tools.py::list_()` | 有锁,但**读整个 JSONL** 再切最后 N 条 | 今天 520 行无感;append-only 无界增长,迟早成第二个 O(N) |
| `intent/control/appliers.py` `save_state()` | 裸写 | 同上 |

这几条与"500 张卡"无关,是**独立的、便宜的**修复,建议一并做掉。

---

## 4. 方案

设计前提三条(来自 CLAUDE.md,不是我加的):
① **glue-only** —— 能不造轮子就不造;② **真相源不可弃** —— 派生的才可弃;
③ **声明层留在 git** —— 它的价值就是人写、可评审、可版本化。

### 第 0 层 · 免费的(不动架构,拿掉绝大部分成本)

这三条**不是优化,是修 bug** —— 按 `docs/TODO.md` 的阶段一定义(「修挡路的 bug」),
9.2 s 的快照 + 已复发过的 12 s 超时事故,属于挡路。

**① 缓存契约件。** `workitem/api.py` 的 `labels()` / `manifest_schema()` /
`artifact_index_schema()` 加 `functools.lru_cache`,并把 jsonschema validator 也缓存复用
(按 `core_dir` 分键;文件 mtime 变了再失效)。
→ 实测:每条校验 **3.93 ms → 0.43 ms**。

**② 读路径不再逐条 schema 校验。** 校验属于**写入时**的义务 —— `create()` / `replace()`
已经各校验一次了。为了渲染一个列表把 500 条 manifest 重新校验一遍,是把写时保证的代价按 N 付了 N 遍。
- `WorkItemStore.list(validate=False)`,投影层用它;
- 保留 `get()` 的身份校验(path ↔ manifest 一致,极便宜,是防串档的真闸);
- 全量校验挪到离线 `workitem doctor` / CI(`workitem/workitem-ops/validate_workitems.py` 已存在)。
→ 每条 **12.32 ms → ≈2.4 ms**。

**③ 一次请求只列一次。** 把 `store.list()` 的结果做成**请求作用域**的对象,由
`snapshot._build()` 建一次、传给 7 个适配器 —— 就是 `workitem_dispatch._board_owner_index`
那个局部修法,提升为通用的 `BuildContext`。**不做跨请求缓存**(陈的归属比慢危险得多,
那份注释的判断是对的)。
→ **7 次 → 1 次。**

**第 0 层合计(N=500):43 s → ≈1.2 s,约 35×。零新组件、零迁移、零新真相源。**

### 第 1 层 · 派生索引(真正的解,把 O(N) 永久消掉)

新增 `$HERMES_HOME/index.db` —— **SQLite,WAL,纯派生,可 `rm` 重建**:

```sql
CREATE TABLE workitem (
  ref TEXT PRIMARY KEY,          -- workitem://<proj>/<id>
  id TEXT, project TEXT, status TEXT, owner TEXT,
  board_ref TEXT, root_card_ref TEXT, binding_state TEXT,
  updated_at TEXT,
  path TEXT, mtime REAL, size INTEGER,   -- ← 增量刷新的判据
  doc_json TEXT                          -- 整份 manifest,免二次读盘
);
CREATE INDEX ix_wi_status  ON workitem(status);
CREATE INDEX ix_wi_proj    ON workitem(project, status);
CREATE INDEX ix_wi_owner   ON workitem(owner);
CREATE INDEX ix_wi_board   ON workitem(board_ref);
```

**不变式(必须写进 ADR):**
1. **YAML 永远是权威。** index.db 删掉 = 下次访问重建,零数据损失。
2. **写路径不变** —— 仍走 `WorkItemStore` 的 flock + 原子写 + revision OCC;索引更新在**同一个
   临界区内**顺带做。索引写失败 → 标脏,不回滚业务写(权威已经落盘了)。
3. **刷新靠 `os.stat`,不靠信任。** 每次打开比对 (path, mtime, size);500 次 `stat` ≈ 5 ms,
   对比 6200 ms 的解析+校验。任何绕过 store 直接改 YAML(手工编辑、git pull)都会被 stat 抓到。
4. **只能回答"哪些/多少",不能回答"是什么"。** 正文仍从 `doc_json` 或原文件出 —— 保持
   `metadata-only` 那条快照纪律。

顺带解掉:`get_by_id()` 今天要遍历所有项目目录做存在性探测,索引一条 SQL 就完。

**为什么是 SQLite 而不是 Postgres / Redis / DuckDB:**

| 选项 | 判断 |
|---|---|
| **SQLite** ✅ | 已是硬依赖(Hermes 的 kanban/state/response_store 全是它),零运维、零网络跳、单文件可删、WAL 恰好匹配"1 写 N 读"的实际流量 |
| Postgres | 为一个 MB 级、单机、单写者的数据集引入一个服务 + 备份 + 迁移 + 网络跳。**与 glue-only 直接冲突** |
| Redis | 它可丢 —— 可丢的东西不能当真相源;当缓存则 SQLite 已经够,还少一个进程 |
| DuckDB | 分析型,面向列扫;这里是点查 + 小范围过滤,选它是选错形状 |

### 第 2 层 · 板扇出(SQLite 侧那 8000 次连接)

**① 一次构建内复用连接。** 今天每个 `list_cards` 都 `connect_closing` 开一次关一次。
按板持有一个连接跑完这次构建:**每板 15 次 → 1 次**。

**② 合并查询。** `board_columns()` 现在按列跑 6 次 `list_cards`;一条
`SELECT ... GROUP BY status` 就够。`boards()` 的 3 次同理。

**③ 消掉 `workitems.read()` 的 N+1。** 它对每件 WorkItem 单独跑一次 `subgraph()`。
若 root card 都在各自的 `wi_*` 板上,那本就是"整板统计",一条聚合查询即可,不必递归 CTE。

**④ ADR 0087「一活一板」——逻辑保留,物理再议。**
逻辑模型(一个 WorkItem 一块板)是好的;贵的是**物理上一个 WorkItem 一个 SQLite 文件**。
- **现在**:不动物理模型,靠 ①②③ 把每板成本从 15 次压到 1 次 → N=500 时 ≈0.4 s。够用。
- **超过 ~1000 块板再考虑**:改成"一个项目一个 db + `board` 做列",跨板查询回到索引。
  但这要动 Hermes fork,成本高,**现在不做**。

**⑤ 真正该先问的:为什么 104/106 都是 active。** 板回收原语 Hermes 没有,`live_boards()`
是补偿 —— 但活不终结,补偿就是空转。建议加 WorkItem 终态清扫(按 `horizon` 过期或人工批量
accept/cancel)。**这一条的收益比上面四条加起来都大**,而且它是流程问题不是代码问题。

### 第 3 层 · 并发正确性(独立、便宜、建议一起做)

把 `workitem_store` 的 `_file_lock` + `_atomic_write` 抽成共享工具(可放
`brain-mcp/tenancy/oc_filelock.py` 旁),然后:
- `projects_registry.write()` 改用它,`ensure()` 的 read-modify-write 收进同一个锁;
- `appliers.py` 那约 20 处裸写全部换掉;
- `records_tools.list_()` 改成从文件尾反向读 N 条(或建同款派生索引)。

### 明确不做的

- ❌ 不上 Postgres/MySQL/任何独立数据库服务
- ❌ 不把声明层搬进数据库(它的价值就是 git 可评审)
- ❌ 不把 index.db 变成第二真相源(它必须随时可删)
- ❌ 不做跨请求的 WorkItem 快照缓存(陈的归属 > 慢)
- ❌ 不改 Hermes 的 kanban 物理布局(现在)

---

## 5. 建议次序与收益

| # | 动作 | 层 | 工作量 | N=500 收益 |
|---|---|---|---|---|
| 1 | 契约件 lru_cache | 0 | ~1 h | 校验 3.93→0.43 ms/条 |
| 2 | `list(validate=False)` + 校验挪到写时/CI | 0 | ~2 h | 12.32→2.4 ms/条 |
| 3 | 快照 `BuildContext`,一次构建列一次 | 0 | ~3 h | **7× → 1×** |
| — | **小计** | | **~1 天** | **43 s → ≈1.2 s** |
| 4 | 每板连接复用 + 列查询合并 | 2 | ~1 天 | 6.5 s → ≈0.4 s |
| 5 | `projects_registry` / `appliers` 原子写 + 锁 | 3 | ~半天 | 修正确性缺口 |
| 6 | WorkItem 终态清扫(流程) | 2⑤ | 待定 | 板扇出与 N 解耦 |
| 7 | `index.db` 派生索引 + ADR | 1 | ~2-3 天 | O(N) → O(log N),永久 |

**1-3 是挡路 bug 的修复(今天 9.2 s 已在超时边缘),建议立刻做。**
4-6 是紧随其后的低成本收口。7 是结构性的解,可以等到 1-3 验证完成本模型之后再上 ——
但它是唯一能让"涨到 500 / 1000 / 5000"这个问题**永久消失**的一条。

---

## 6. 一条方法论上的教训(值得进 memory)

那次 51 块板 → 13 秒的事故,注释里已经写清楚了根因:
**「单测里 store 是个返回两条记录的假对象,列 51 次也是毫秒级 —— 复杂度问题在小夹具上不显形。」**

今天这一轮摸排到的所有问题,**全部是同一个形状**:功能正确、单测全绿、在真实数据规模上二次方或
线性放大。这类问题只有两种东西抓得到:**带真实规模夹具的性能断言**,或**生产上的超时**。

建议加一条 CI 闸:用 500 条合成 manifest 跑 `store.list()` 与一次 snapshot 构建,**设时间上限**。
它比任何注释都可靠。
