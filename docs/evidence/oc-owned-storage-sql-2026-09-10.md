---
doc: evidence
title: "OC owned SQL P2a：统一机制与显式生命周期本地证据"
status: draft
last_reconciled: "2026-09-10"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# OC owned SQL P2a 本地实施记录

## 范围与权限

- 分支：`refactor/oc-owned-storage-convergence`。未 commit/push；所有 Git 经 WSL Ubuntu。
- 使用仓库虚拟环境 Python **3.14.7**；没有使用系统 Python 3.10 执行业务测试。
- 所有 DB/恢复/并发故障夹具都在 Linux 临时目录；没有读取、迁移或操作生产 DB，没有启动部署全栈。
- P0/P1 的资源 JSON、preflight、owned_backup 和 sqlite_backup 既有改动保持原样。本批仅更新已有 backup 自测的 SQL setup。
- 不迁 Account/Team/Schedule/Usage，不改文件机制或 Ops/provider 内部，不宣称 P1 远端门、P2b 或生产门通过。
- 依据：[执行计划 P2a/P2b](../briefs/oc-owned-storage-execution-plan.md)、[B01–B12](../briefs/single-host-storage-convergence-plan.md)。

## 实际修改与接口

| 位置 | 实际行为 |
| --- | --- |
| [relational.py](../../storage/relational.py) | 唯一 SQLite 工厂、关闭型连接 context、显式短事务、借用参与接口、显式 commit UoW、错误类型 |
| [migrations.py](../../storage/migrations.py) | owner migration 注册依赖排序、checksum/独立 ledger、结构核验、跨进程锁、事务执行、未知对象保护 |
| [runtime.py](../../storage/runtime.py) | 冷构造的最小 `StorageRuntime`；`initialize/upgrade/check`，以及现有 Catalog 装配接口 |
| [公共 API](../../storage/api.py)、[包出口](../../storage/__init__.py) | 导出 `StorageRuntime/SQLiteFactory/SQLitePolicy/SQLiteUnitOfWork/Migration/MigrationRegistry` 与错误类型 |
| [bootstrap/storage.py](../../oc_app/bootstrap/storage.py) | 显式注册 Object DB 各 owner、Hands、Messaging，共 **15 个 migration、26 个业务表** |
| [Object DB](../../oc_app/platform/persistence/object_db.py)、[Hands](../../hands/control/adapters/persistence.py) | schema 声明保留；旧 connect/transaction 仅委托，无独立连接、PRAGMA 或 DDL 初始化 |
| [Messaging](../../oc_app/platform/messaging/sqlite_store.py) | 构造不访问 DB；查询/幂等/claim/投递语义仍属 Messaging；事务委托统一工厂，可显式借用 connection |
| [UoW 端口](../../oc_app/platform/persistence/unit_of_work.py) | 保留 Protocol，导出实际 `SQLiteUnitOfWork`；不声称 15 Repository 已全部加入应用 UoW |
| [SQL CLI](../../oc_app/hosts/cli/storage_sql.py) | 生产可调用的显式 `init/upgrade/check`；必经 bootstrap owner 注册 |
| [主服务](../../oc_app/hosts/service/main.py)、[Information worker](../../oc_app/hosts/workers/information_delivery.py) | 真正入口在启动消费者之前调用 `check_storage_startup()`，不是每次 connect migration |

### 调用合同

- `storage_runtime(path)` 冷构造；不传 path 时必须显式配置 `OC_STORAGE_ROOT`。CLI 可显式选择 `--database`，不会根据 path 是否非空自动初始化。
- `runtime.initialize()`：新库创建；已有无 ledger 库只能在完整基线兼容后登记。`runtime.upgrade()` 要求已有库和 ledger；`runtime.check()` 只读核验。
- CLI：用虚拟环境 Python 执行 `-B -m oc_app.hosts.cli.storage_sql init --database <approved-target>`；将 action 换成 `upgrade` 或 `check` 即对应生命周期。省略 `--database` 时按显式 `OC_STORAGE_ROOT` 的 Catalog 解析。错误返回 JSON `blocked` 和 exit 2。
- `with runtime.relational.connect() as connection`：保留原 SQL 消费方式；退出**关闭**句柄，不隐式 commit，未完成事务回滚。
- `with runtime.relational.transaction() as connection`：独立短事务 `BEGIN IMMEDIATE`，成功 commit、异常 rollback、最终关闭。
- `with runtime.relational.uow() as uow`：默认退出 rollback，须显式 `uow.commit()`。`uow.connection` 是共享句柄。
- `factory.transaction(connection=uow.connection)` 只借用，绝不 begin/commit/rollback/close；拒绝无活动事务和不同资源。`SqliteMessageStore(path, factory=factory, connection=uow.connection)` 可参与同一事务。
- 嵌套 `immediate_transaction`/同一 UoW 重入明确拒绝。没有线程隐式上下文或全局连接；调用者不得跨线程/进程共享句柄。
- 现有 15 Repository `constructor(path)` 保持；默认 env/config 全接线是 P2b，不把本批兼容转发描述成最终进程级注入完成。

## 生命周期、兼容与失败语义

1. **冷装配**：Storage/全部 15 Repo/Messaging/ApplicationServices/worker factory 构造均不打开 DB、不做网络；布局声明读取允许。没有 `_INITIALIZED` 路径缓存或构造 DDL。
2. **策略统一**：WAL 只由显式 init/upgrade 最后一步激活；所有连接 busy timeout **30 秒**（保留消息原先较长上界，而不是降到 10 秒）、`foreign_keys=ON`、`synchronous=FULL`、`sqlite3.Row`。测试可通过 `SQLitePolicy` 缩短锁等待。
3. **运行 fail closed**：`mode=rw` 不创建缺失 DB；`mode=ro` 不使用 immutable。缺 ledger、非确定前缀、版本未知/过旧、checksum/owner/dependency/result 错误均拒绝。每次 connect 校验 ledger 和 WAL，不跑 migration。启动/check 额外核验实际结构和 FK 数据。
4. **已有基线**：用 owner 声明生成独立内存参考结构，对持久库的 `sqlite_schema` SQL token 做严格核对，包含列、类型、NOT NULL、PK/UNIQUE/CHECK/FK/COLLATE、索引表达式/顺序/partial 定义，另跑已登记表 FK 检查。不是 IF NOT EXISTS 成功即接受。
5. **保守兼容**：忽略 SQL 空白、注释、IF NOT EXISTS，保留 literal/quoted identifier 差异。语义等价但不同拼写的 DDL、额外 owned-table 索引/trigger 都可能拒绝，需要 owner 核验后单独方案；本批不猜测或自动补齐部分旧库。
6. **未知数据**：未知表及数据保留，新增 migration 不得访问/删除/ALTER 未登记既有对象；不改历史 `PRAGMA user_version`。首次登记需要完整 26 表，缺一部分即拒绝，不自动创建缺少的领域子集。
7. **ledger**：独立 `oc_storage_migration`，记录 migration ID、owner、version、SHA-256 checksum、依赖、result (`applied/baseline`)、时间。历史声明应冻结；后续 schema 必须追加 migration，不能修改已登记 SQL 常量冒充升级。
8. **串行与原子性**：Linux/WSL `flock` 使用规范目标路径旁的持久 lock 文件，覆盖核验、事务和 WAL 激活；SQLite `BEGIN IMMEDIATE` 另保护写锁。锁超时显式报 `StorageBusy`。没有进程内锁冒充跨进程锁。
9. **迁移提交**：逐语句 execute，SQLite `complete_statement` 处理引号/trigger；禁止迁移 SQL 操纵事务、PRAGMA、ATTACH 或 ledger。全部待应用 DDL + ledger 同事务。失败/进程死亡两者一起回滚；失败没有伪造一条事务外的成功/失败 ledger，CLI 返回 blocked。
10. **独立 WAL 断点**：journal mode 无法在 schema 事务内切换，因此最后单独激活；若中断，ledger 可能已提交但 runtime 因非 WAL 拒绝，显式重跑 upgrade 完成。不会启动时偷跑或自动删库重建。
11. **空目标失败**：第一次初始化若失败可能留下空 DB/目录/锁文件；没有业务表和 ledger 半提交，不自动删除现场。显式再次 init 才重试。

### 只读的真实界限

`check` 对目标只执行 SELECT/连接级 PRAGMA/FK 检查，不做目标 DDL、WAL 切换或 mkdir；内存参考库的 DDL 不触及业务 DB。
活跃 WAL 读可见后续提交，测试证明未用 immutable。SQLite 只读 handle **可能更新 SHM reader marks**；不能承诺所有 sidecar 字节不变，WAL/SHM 不存在时的文件创建与访问权限仍受 SQLite/VFS 环境影响。
本批实测保障是无业务 DB/WAL 内容修改、无新增目录/文件（测试条件已有 live WAL/SHM）与 SQL trace 无写语句。
**只读挂载 UID/GID、WAL/SHM 缺失、checkpoint/主进程重启与实时凭证撤销的生产场景未验证**，Account 只读门没有通过。

## 测试与实际结果

入口：[verify_oc_sql_batch.py](../../storage/storage-ops/verify_oc_sql_batch.py)。在仓库工作目录，以 WSL Ubuntu 的虚拟环境解释器执行 `-B storage/storage-ops/verify_oc_sql_batch.py`。
它使用当前虚拟环境解释器依次同步运行全部 Storage selftests 和固定业务清单，将 `OC_STORAGE_ROOT/OC_PLATFORM_ROOT/TMPDIR/PYTHONPATH` 显式指向临时环境/源码，故不会沿用生产根。全栈/Panel/真实 provider 不在此入口内。

- 首轮 **37 入口，35 通过、2 失败**：Information lazy 第二个库漏了 setup；suggestion writer 按文件执行缺 `PYTHONPATH`。前者修复显式 init 并增加缺库拒绝断言；后者由批次入口提供源码导入路径，不改 writer。
- 第二轮扩展只读测试首次错误地比较 SHM 全字节，暴露 SQLite reader-mark 行为；改为明确区分业务 DB/WAL 与 SHM，并增加只读 SQL trace 证明，而不是通过 immutable 绕过。
- 随后全量 **38/38** 通过：15 个 Storage 自测入口 + 22 个业务 SQL 自测 + Distribution binding。
- 额外 Account domain 夹具 **通过**。
- 新增 [selftest_relational.py](../../storage/storage-ops/selftest_relational.py) 最后独立运行 **26/26** 通过，覆盖：冷装配/缺库、全部 26 表、重复 init、旧库值/未知数据/user_version、错误列/索引/约束/FK、checksum/版本/依赖、增量升级、失败新建/失败升级、真实进程终止、三进程并发、锁超时、WAL 断点、活跃库只读、启动拒绝、UoW rollback/commit/借用/关闭、跨库拒绝、trigger 分割、Storage 无业务 import、恢复后 ledger 识别、未知表保护。
- **最终落盘入口运行：39/39 通过，0 失败**（15 Storage selftests + 23 OC 业务检查 + 1 Distribution binding）；其中机制合同 **26/26** 通过（99.221 秒）。这是最终代码再跑的结果，不是累计/推测通过数。
- 相关 Python 目录 AST 解析 **通过**；编辑器新核心文件检查无错误。

### 已更新 setup 的业务清单

运行通过的 SQL 相关自测：

- [Information](../../oc_app/tests/check_information.py)、[Messaging/平台](../../oc_app/tests/check_platform_boundaries.py)、[TaskSession/Attempt](../../oc_app/tests/check_task_join_persistence.py)。
- [Automation control](../../oc_app/tests/check_automation_control.py)、[binding migration](../../oc_app/tests/check_binding_migration.py)、[workspace runner migration](../../oc_app/tests/check_workspace_runner_migration.py)。
- [Goal](../../oc_app/tests/check_goal_domain.py)、[Project domain](../../oc_app/tests/check_project_domain.py)、[Project repository](../../oc_app/tests/check_project_repository.py)、[Project use case](../../oc_app/tests/check_project_use_case.py)、[workspace](../../oc_app/tests/check_project_workspace.py)。
- [Intent domain](../../oc_app/tests/check_project_intent_domain.py)、[Intent repository](../../oc_app/tests/check_project_intent_repository.py)、[Intent use cases](../../oc_app/tests/check_project_intent_use_cases.py)。
- [Knowledge promotion](../../oc_app/tests/check_project_knowledge_promotion.py)、[Adoption contract](../../oc_app/tests/check_project_adoption_contract.py)、[Adoption saga](../../oc_app/tests/check_project_adoption_saga.py)。
- [Founder](../../oc_app/tests/check_founder_communication.py)、[Founder HTTP](../../oc_app/tests/check_founder_communication_http.py)、[Founder command HTTP](../../oc_app/tests/check_founder_signal_command_http.py)。
- [Work planning](../../oc_app/tests/check_work_planning.py)、[Audit](../../oc_app/tests/check_audit_domain.py)、[Account domain](../../oc_app/tests/check_account_domain.py)、[Distribution binding](../../distribution/tests/selftest_project_binding.py)、[Object DB backup](../../storage/storage-ops/selftest_object_db_backup.py)。

已补显式 init **但未运行其服务/全栈场景**：

- [Runtime HTTP](../../oc_app/tests/check_runtime_http.py)
- [Account HTTP session](../../oc_app/tests/check_account_http_session.py)
- [Panel facade](../../oc_app/tests/check_panel_single_facade.py)
- [Single facade host](../../oc_app/tests/check_single_facade_host.py)
- [Distribution facade](../../oc_app/tests/check_distribution_facade.py)
- [Distribution bootstrap](../../distribution/tests/selftest_single_facade_bootstrap.py)
- [E2E seed](../../e2e/system/seed.py)

源码扫描剩余命中 [runtime options](../../oc_app/tests/check_runtime.py) 仅导入配置函数，
[workflow seam audit](../../tools/verification/audit_workflow_seams.py) mock Repository，不因本批需要创建真实 DB。
在此次扫描的 tests/tools-verification/e2e/Hands/Automation 范围内，未再发现明确 constructor(path)/服务启动场景缺 SQL setup；**不是整个仓库所有动态消费与全栈测试都已通过**。

## 退役、部署顺序与 P2b

- 两个历史 connect facade 仅转发；P2b 完成各 Repo/用例/host 显式 factory 注入并迁移 import 后删除，schema 声明另按 owner 拆分，不继续保留三套 mechanics。
- 生产部署仍须获准窗口：P1 备份/恢复演练 → 停写确认 → 显式 init（核对完整 legacy baseline）/upgrade → check → 启动主服务和 worker。没有迁移生产或给当前版本自动发布权限。
- 旧 binary 回退只能在证明兼容 additive schema 后执行；不自动删 ledger、回滚 DDL 或删除未知数据。新写入后不把旧快照称为无损回退。
- P2b：按进程统一 Catalog/runtime 注入全部 15 Repo，消除默认 env 与显式 root 混用；将 Information event 更新与 outbox append 接入同一 UoW，并增加两个顺序的业务故障注入。本批只证明底层参与接口，不声称 `queue_delivery` 已原子化。
- P2b：消息 claim 的旧 worker-ID fencing 语义保留；同 worker ID 复用仍需要独立 lease token/generation。本批没有升级消息业务 schema或承诺 exactly-once。
- P2b：覆盖其余 Automation/CLI/usage/otel host 启动与配置；当前实际接线是主服务 main 和 Information delivery worker run，其他调用可显式使用 `check_storage_startup()`，普通 SQL 使用仍 fail closed。
- 当前 migration 锁仅 Linux/WSL 支持，Windows 原生明确拒绝；不宣称 Windows VFS/网络文件系统正确性。维护窗口仍必须停止业务写者，flock 仅协调遵循该 runner 的迁移者，不能阻止人工 sqlite 工具。
- Schema 核验基于严格的声明重放参考，迁移应保持自包含、确定、可在空参考 schema 顺序执行；复杂依赖真实数据的后续迁移需要明确 owner 验证合同，不能直接当通用 ETL runner 使用。

## B01–B12 对照

- B01/B04：单机 SQLite，保留跨进程互斥，无新服务/引擎/分布式事务。
- B02/B03/B07：只处理 OC 表；owner 提供声明、bootstrap 注册，Storage 无业务 import；未动 provider。
- B05/B06：没有把 Markdown/Notebook/Git/native 或文件数据误迁 SQL。
- B08/B09：复用既有 backup 恢复测试；不改 P0/P1 或 Ops 编排，不声称远端恢复门。
- B10：显式生命周期、fail closed、无 fallback/双写/自动删除未知数据。
- B11：外围 budget/spool/client 离线状态未集中迁移。
- B12：只扩展既有 Storage；新增一级目录数为 0，旧兼容入口明确 P2b 退役条件。
