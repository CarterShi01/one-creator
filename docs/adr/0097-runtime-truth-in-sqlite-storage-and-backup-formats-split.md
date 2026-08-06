---
id: "0097"
title: "运行期真相源迁 SQLite —— 存储格式与备份格式分离"
status: accepted
date: 2026-08-06
deciders: [founder]
tags: [storage, sqlite, backup, workitem, concurrency, performance]
decision: "把**运行期**结构化真相源(WorkItem manifest · records 回执 · work-lease · session)从散文件迁进每个家一个的 `<home>/oc.db`(SQLite,WAL);**声明期**(project/goal/team 的 core YAML 与 schema)原样留在 repo 文件里,一个字节不动。同时把**存储格式与备份格式分离**:DB 本身**永不进 git**,写入时同步导出成人类可读文本(可变实体一实体一文件 YAML;append-only 账本仍是 JSONL),由既有的 `hermes-home` git 备份携带。导出格式**与今天的文件布局逐字段同构**,因此它同时是**回滚路径**——这正是敢做一次性切换的依据。附带三条收口:① Hermes 的 Card/Run 历史(今天零备份)只读导出成文本纳入备份;② `cron/output`(备份仓 95% 的文件)移出备份;③ 备份 cron 从 10 分钟改 2 小时。"
why: "实测坐实:一次座舱快照把全量 WorkItem 清单**完整反序列化 + 完整 JSON-Schema 校验 7 遍**(6 个 kanban 适配器各自 `scan_boards()→live_boards()→store.list()`,加 `workitems.read()`),进程内零缓存。N=106 时已耗 9.2 s,N=500 外推 43 s，而 preflight 探活超时是 12 s。同一形状已经炸过一次(`workitem_dispatch.py:86` 记录:51 块板 → 13 秒 → 端点不可达 → e2e 整片 skip),当时只加了个局部记忆修症状。根因不是『文件存不下』(500 件约 2 MB),是**没有索引 + 没有缓存 + 校验按 N 付了 N 遍**——照搬同一访问模式换任何数据库都一样慢。选 SQLite 而非 Postgres:它已是硬依赖(Hermes 的 kanban/state/response_store 全是它)、零运维、单文件、WAL 恰好匹配『一写多读』的实际流量,与 glue-only 总纲一致。选『DB 不进 git、导出文本进 git』:SQLite 是二进制,页会散着变,git 的 delta 压缩基本失效,若直接提交 .db,按今天的备份节奏就是每次全量重写——而 `.git` 已经 156 MB。"
design_refs: ["runtime-storage-plane"]
depends_on: ["0081", "0091"]
related_to: ["0056", "0069", "0083", "0087", "0053"]
project: "one-creator"
superseded_by: null
---

# 0097. 运行期真相源迁 SQLite —— 存储格式与备份格式分离

> **一句话(Y-statement)**:在"运行期真相源全是散文件、每问一个小问题都要把整个仓库重新读一遍并重新校验一遍"的 context 下,
> 面对"N=106 已耗 9.2 s 快照、N=500 外推 43 s、而同形状事故已经炸过一次"的题,我们决定
> **把运行期迁进每家一个的 `oc.db`,并把存储格式与备份格式分离(DB 跑、文本备)**,
> 放弃"引入独立数据库服务"与"把声明层也塞进 DB",
> 以达成**O(N) 全量扫描永久消失、并发正确性一次性统一、Card 历史第一次有备份**,
> 接受**多一层导出机制要维护**与**运行期的逐条 git 历史改由导出产生**。

## Context

三件事同时成立,才构成这个决策:

1. **性能**:实测 12.32 ms/件的读成本,线性且**与 active 无关**(`list()` 无状态过滤,终态的活照样全解析全校验)。其中每读一条就重新 yaml 解析一次 `labels.yaml`(3.38 ms,占单条校验成本 86%),而它对 500 条的结果完全相同。
2. **并发**:`workitem_store.py` 做得教科书级(flock + temp/fsync/rename + revision OCC),但它是**孤例**——`projects_registry.write()` 与 `appliers.py` 约 20 处是裸截断写,无锁无原子性,`ensure()` 的读-改-写会丢更新。逐处补是 20 次机会犯错。
3. **备份边界与价值边界是反的**:29.9 MB 的 Card/Run 执行史**零备份**,而可再生的 `cron/output` 被逐条提交了 6,000 多次(8,966 / 9,395 个被跟踪文件,每天新增约 435 个)。

## 为什么 / 取舍

| 选项 | 结果 |
|---|---|
| 维持文件 + 加派生索引(可删可重建) | 性能能解,但两份东西要保持一致;并发那 20 处仍要一处一处补 |
| **运行期迁 SQLite,声明期留文件(选中)** | 索引/事务/并发一次性统一;声明层的 PR 评审价值完整保留 |
| 全部(含声明层)迁 SQLite | PR 评审不了一个 blob;而声明层压根不是性能问题(7 个项目、30 个角色) |
| 换 Postgres | 为 MB 级、单机、单写者的数据集引入服务 + 备份 + 迁移 + 网络跳。与 glue-only 直接冲突 |
| Redis | 它可丢——可丢的东西不能当真相源 |

### 为什么"存储格式 ≠ 备份格式"是这个决策的核心

把 `.db` 直接提交进 git 会同时踩三个坑:二进制不可 diff、每次提交全量重写、`.git` 已 156 MB。
而把 DB 导出成**与今天布局同构**的文本,一次拿到四样东西:

- git 里仍是可读、可 diff、逐条历史的 YAML/JSONL;
- 备份仓不膨胀(改一件只提交一个文件);
- 灾难恢复有一份不依赖 SQLite 的副本;
- **它就是回滚路径**——万一 DB 方案不成立,把代码指回文件实现即可。

最后一条是**敢做一次性切换而不做双写**的全部依据。

## 决策明细

### ① 分区判据(照搬 CLAUDE.md「声明期的不分区,运行期的归人」,只是落到存储上)

| | 声明期 | 运行期 |
|---|---|---|
| 谁写 | 人写,PR 评审,CI 校验 diff | 系统跑出来 |
| 增长 | 慢变、有界 | 无界 |
| 存哪 | **repo 文件不动**:`project/core/` · `goal/core/` · `team/core/` · 各 schema | **`<home>/oc.db`** |
| 备份 | repo 本身 | DB 不进 git;**导出文本**进 git |

`.gen/` 编译视图两边都不算:派生、可重建、不进备份。

### ② DB 挂在家层级,不挂 profile,也不是"一个大 DB 加 owner 列"

路径 `<home>/oc.db`,`home` 由 `tenancy/home.py::home_for(principal)` 解析。
依据是 `home.py` 自己的注释:「我扫过全仓:WorkItem、sessions、cron、kanban.db、memories、
records、work-leases、项目物化——**没有一个例外,全都已经从 `HERMES_HOME` 解析**」。
DB 跟着同一条规则,多用户(`OC_MULTI_HOME`)就是零改动免费拿到,不新增抽象。

**两个 DB,永不合并**:OC 的 `oc.db`(我们写的)+ Hermes 的 board `kanban.db`(上游的)。

### ③ 迁移范围(收敛到四个实体)

**进 DB**:WorkItem manifest · records 回执 · work-lease · session。
**不进 DB**:`memories/`(MEMORY.md / USER.md / runlogs)——它的逐条 git 历史是**人真的会读**的,
md 正文塞进 DB 收益为零。这是刻意的例外,不是遗漏。

### ④ 导出规则(判据:"机器没了,你想要它回来吗")

| 实体 | 导出形态 | 理由 |
|---|---|---|
| WorkItem | 一件一 YAML,**路径与今天完全一致** | 可变实体,一实体一文件才有逐条 diff |
| records | JSONL 追加 | append-only 账本,追加本身就产生干净 diff |
| Card/Run/评论/事件 | 一板一 JSONL(只读导出,**不碰 Hermes 存储**) | 补上今天真实存在的零备份缺口 |
| work-lease | **不导出** | 带 TTL 的瞬时状态,恢复一个过期的租约比没有更糟 |
| session | **不导出** | 今天本就未跟踪,维持 |

"一实体一文件"针对**可变实体**;append-only 账本保持 JSONL——这不是对该原则的违反,
而是同一个目标(干净 diff)在两种数据形状上的正确落法。

### ⑤ 导出时机:写时即时 + 备份前自愈清扫

写路径的顺序是 `BEGIN IMMEDIATE → 写行 → COMMIT → 写导出文件(temp+rename) → 记 export_state`。
崩溃落在 COMMIT 与导出之间 → DB 领先于导出,由 `export_state.exported_rev != revision`
这条**索引查询**识别为脏行,备份前清扫补导。故导出是**最终一致且自愈**的,不需要分布式事务。

### ⑥ 三条附带收口

- **备份 cron `*/10` → `0 */2`**(创始人:太频繁)。⚠️ 心跳阈值 `OC_HB_BACKUP_MAX_S` 与它**耦合**,
  必须同步 1h → 3h,否则每天误报。
- **`cron/output` 移出备份**:可再生的运行期产物,按 ① 的判据本就不该进 git。
  只 `git rm -r --cached`,**不重写历史**。
- **Card 导出纳入备份**:今天 29.9 MB 执行史随机器一起丢。

## 后果

**好**
- WorkItem 的 O(N) 全量扫描永久消失;`get_by_id()` 不再遍历所有项目目录。
- 并发正确性**一次性**统一到 SQLite 事务,不必逐个补那 20 处裸写。
- Card 历史第一次有备份;备份仓停止被 cron 日志淹没。
- 回滚路径天然存在(导出即旧格式),因此不需要双写。

**代价 / 风险**
- 多一层导出机制要维护;导出器有 bug = 备份悄悄失真。**故验收必须包含语义 round-trip 与回滚演练**,不能只测功能。
- 运行期的逐条 git 历史从"文件本身"变成"导出产物",中间多一跳。
- **迁移期(2-3 周)不做止血**(创始人裁决):快照维持 9.2 s,若 N 涨过约 250 可能触发 preflight 超时。
  缓解:WorkItem 排在迁移最前面,最疼的一块最早消失。
- 备份改 2h 后,磁盘级故障的 RPO 从 ≤10 分钟变成 ≤2 小时。写时即时导出把**磁盘上**的可读副本拉回近实时,
  但**离机**副本仍是 2h 粒度。这是创始人明确接受的取舍。

**不做**
- 不动 Hermes 的 kanban 物理存储(上游 fork,glue-only)。
- 不动 ADR 0087 一活一板——它的物理形态恰好让"一板一导出文件"很自然;
  其性能问题用连接复用 + 查询合并解决(见设计文档 §6)。
- 不重写 git 历史(`filter-repo` 的收益是磁盘,代价是 Mac 端 Obsidian 副本要重新 clone)。
- 不把声明层、不把 `memories/` 迁进 DB。

## 验收(全部通过才算完成)

1. **语义 round-trip**:106 件 migrate → export,逐件 `yaml.safe_load` 深比对全等。
2. **导入回放**:export → import → DB 状态哈希与迁移后一致(导出器与导入器互为验收)。
3. **并发**:N 进程并发 `replace` 同一件,恰好 1 成功,`revision` 严格 +1,零丢更新。
4. **崩溃自愈**:在 COMMIT 与导出之间 `kill -9`,重启后清扫补齐导出。
5. **性能闸(进 CI)**:500 件合成数据,`store.list()` < 100 ms、snapshot < 3 s。
   ——这条是防复发的关键:那次 51 块板事故的原话是「单测里 store 是个返回两条记录的假对象,复杂度问题在小夹具上不显形」。
6. **回滚演练**:把代码指回文件实现,系统正常运行——证明导出格式确实是回滚路径。
