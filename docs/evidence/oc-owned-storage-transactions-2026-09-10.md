---
doc: evidence
title: "OC owned storage P2b：事务、注入与租约隔离本地证据"
status: draft
last_reconciled: "2026-09-10"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# P2b 实施与验证

## 权限和结论

- 分支 `refactor/oc-owned-storage-convergence`；代码已落盘，**没有 commit、push、部署或生产迁移**。Git 全部经 WSL Ubuntu，测试同步执行，解释器为仓库虚拟环境 Python **3.14.7**。
- 没有读取真实环境文件、DB、token 或 provider 私有数据。测试只使用 Linux 临时目录、本地回环 HTTP 和内存 fake；最终批次移除继承的 `OC_*` 配置，再注入隔离路径。
- 保留已有 P0/P1/P2a 工作；未改冻结的 v1 SQL 常量。P0 registry 仅更新实际退役入口的引用/说明。未实施 Account JSON、Team、Usage、provider 或文件机制迁移。
- **最终批次 47/47 入口通过**；其中 P2a 机制 **26/26**，新增 P2b 事务/装配 **19/19**。额外真实本地 Account HTTP、单 Facade HTTP **2/2** 通过。
- 本地 P2b 工程验收完成，**不是生产放行**；P1 远端恢复门、只读挂载 Account 门、停写/升级授权仍由后续窗口独立满足。

依据：[执行计划 P2b](../briefs/oc-owned-storage-execution-plan.md)、[P2a 历史证据](oc-owned-storage-sql-2026-09-10.md)。P2a 文档保留历史实测数字，本页记录后续真实变化。

## 实际接口与归属

### Repository 和 Storage

- [relational.py](../../storage/relational.py)：`SQLiteFactory.read()`、`transaction()`、`uow()`；`SQLiteRepository` 仅绑定工厂与可借用句柄，`_read/_write` 不包含任何业务 SQL。
- 以下 **15 个** Repository 均接受 `constructor(path=None, *, factory=None, connection=None)`：Goal；Project、Binding、KnowledgePromotion、Workspace；ProjectIntent、Adoption；Audit、FounderCommunication、Information、Work receipt；Hands host-link、TaskSession；AutomationAttempt、AutomationControl。
- 生产装配必须传 `factory=runtime.relational`。明确 `constructor(path)` 保留为独立调用/测试配置；**无 path 且无 factory 拒绝**，Repo 不再读取 global env。`repository_factory` 位于 [bootstrap/storage.py](../../oc_app/bootstrap/storage.py)，只在明确 path 兼容分支装配 owner registry，不作 I/O。
- 无外层事务：读使用关闭型只读连接，写用原 `BEGIN IMMEDIATE` 短事务；原 SQL、CAS/revision、外键、排序、业务异常保留。
- 参与事务：调用者传 Storage 工厂创建的、仍 active 且同资源的 `connection`。参与 Repo 不 begin、commit、rollback、close；借用结束后连接仍活跃。拒绝不同库、非 Storage 管理句柄、失效句柄；SQLite 默认线程保护和进程 ID 检查禁止跨线程/进程复用连接。
- UoW 默认退出 rollback，必须显式 `commit()`；重复重入/嵌套所有权拒绝。SQL `execute/executemany` 或借用操作抛错会标记 rollback-only，即使上层捕获异常也不能提交先前写入。`executescript()` 拒绝，防止隐式提交。
- rollback-only 防护覆盖当前 Repo 的 connection API 与借用边界，不是任意 raw SQL/Cursor 的防绕过沙箱；调用方仍必须遵守 owner/participant 合同。
- 删除 [Object DB](../../oc_app/platform/persistence/object_db.py)、[Hands persistence](../../hands/control/adapters/persistence.py) 的 connect/transaction 转发；保留 owner schema。687 个受影响目录 Python 文件 AST 检查通过，旧入口 import 消费数为 **0**。

### 应用事务和消息

- [Information 应用端口](../../oc_app/modules/information/application/ports.py) 明确定义 `InformationUnitOfWork`：事务内 Repository、仅本地 enqueue 的 Outgress、commit/rollback/lifecycle。应用不 import SQLite driver。
- [queue_delivery](../../oc_app/modules/information/application/service.py) 从 **读取事件开始**就在 UoW 内，依次校验、Outbox append、事件 CAS save、显式 commit。缺 UoW 直接报错，绝无非原子 fallback。
- [SqliteInformationUnitOfWork](../../oc_app/modules/information/adapters/outbox.py) 将事件 Repo 和 MessageStore 绑定同一连接；原 Lazy store 名仅保留为冷 MessageStore 的 import alias，无额外初始化或连接机制。
- 内存 fake 必须显式实现同一端口，测试使用隔离副本并在 commit 时发布；没有基于对象类型的生产自动降级。
- [消息 adapter](../../oc_app/platform/messaging/sqlite_store.py) 的 append/inbox record 可加入同一事务。claim 必须独立提交，拒绝借用应用 UoW，避免返回未提交 claim 后发 HTTP。
- `OutboxMessage.lease_token` 仅 claim 返回时填写；每次领取产生独立随机 token（一次 claim 批内可共用，确认还同时绑定 message_id）。mark/release 必须提供 token，并检查 worker_id、token、claimed 状态及未过期的五分钟租约。
- [worker](../../oc_app/platform/messaging/worker.py) 原样传递 token；同名 worker 重新领取后的旧 token 无法确认或释放。HTTP 在 claim 事务结束之后；外部发送失败或发送后确认失败仍可能重投，合同为 **at-least-once**，不声称 exactly-once。

### 进程配置

- [configure_storage](../../oc_app/bootstrap/storage.py) 一次解析 `(catalog, runtime)`；`StorageCatalog.pin_root()` 捕获原先动态环境 root，后续 env 改变不改变已装配资源。
- [ApplicationServices](../../oc_app/bootstrap/services.py) 暴露 `storage_runtime/relational`，15 个 Repo 和 Information Outbox/UoW 共享同一工厂对象。
- 显式 `storage_root`、Catalog、runtime 和 DB path 冲突 fail closed。生产默认路径来自 Catalog；兼容的 `goal_db_path/object_db_path` 测试覆盖必须处于所选 root 内，path-only 的文件 root 取该路径父目录，不混用 ambient env。兼容 path 覆盖仅改 runtime SQL 目标，**不改 Catalog 声明的默认布局路径**；后续 consumer 必须传已有 runtime，不得重新从默认 layout 猜 SQL path。
- 主服务入口配置一次 → `runtime.check()` → auth → compile/serve；[service bootstrap](../../oc_app/bootstrap/service.py) 通过公开 Contexture 配置构造注入 channels，不修改第三方实现。HTTP/MCP 继续共享一个对象图。
- [background workers](../../oc_app/bootstrap/background_workers.py)、[delivery host](../../oc_app/hosts/workers/information_delivery.py)、[Automation runtime](../../automation/runtime.py)、[operations](../../oc_app/bootstrap/operations.py)、[Founder reconciliation](../../oc_app/bootstrap/condition_reconciliation.py) 接受并传播同一 Catalog/runtime。Automation dispatch 的 control 与 application 共用配置，HITL 直接复用 application.repository；CLI 启动只 check，不重跑历史 import。
- [auth bootstrap](../../oc_app/bootstrap/authentication.py) 将 Project 读取视图钉到该进程工厂；Credential/Session verifier 接受实例级 ProjectAPI，不被另一 ApplicationServices 的全局兼容接缝重新指向不同库。Architecture 主入口同样显式装配，只读 check。
- Account 用户/credential/device 的 **JSON authority、路径 overrides 与全局兼容 API 未迁移**；Team/Usage 的非 SQL 文件装配本轮也不收口。不能把 SQL 注入完成表述成这些 P3 数据集已统一。

## Schema 追加和升级约定

1. 当前 **16 migrations / 26 业务表**；增加的 `messaging.v2` owner=`messaging`、version=2、dependency=`messaging.v1`。原 15 个 v1 身份/checksum 不改；测试比较升级前后全部 v1 ledger checksum 相等。
2. v2 仅 `ALTER TABLE oc_outbox ADD COLUMN lease_token TEXT`，并将旧 `claimed` 重排为 `pending`、清除旧 worker/time。已有 pending 保持 pending，sent 保持 sent；payload、attempts 和 inbox 不删。
3. 切换合同：经批准备份/恢复验证 → 停止并排空全部旧 worker/写者 → 显式 init 或 upgrade → check → 只启动新版本。**禁止旧新 worker 混跑**；旧发送可能已发生但未确认，升级重排允许重复投递，依赖 delivery_id/消费幂等而非承诺不重复。
4. 既有 v1 ledger：显式 upgrade 应用一个新 migration；旧 runtime 在看到未知 v2 ledger 后 fail closed。
5. 既有无 ledger 库：显式 init 先严格核验冻结完整 v1 prefix，登记 15 条 baseline，再在同一事务执行 v2 并登记 applied。新空库显式 init 执行全部 16 条。未知表保护、FK/结构检查、DDL+ledger 同事务保持。
6. **没有放松完整 26 表基线，也没有懒建缺表。**仅创建子集的 fixture 应先显式初始化完整测试库，或明确选择合法 owner registry；不让 runtime 偷补。生产部分历史库仍需 owner 核验后的显式迁移方案。
7. 未来 P3 追加新的 migration ID/owner version/dependencies/SQL，bootstrap 在当前完整历史序列末尾注册，保持确定 prefix；不要改历史 SQL、checksum、baseline flag 或移动旧依赖来冒充升级。migration 必须能在空参考 schema 顺序重放；复杂真实数据转换另走明确导入合同。
8. schema migration、历史数据 import、layout activation 分开。历史 [binding](../../automation/migrate_bindings.py) / [workspace-runner](../../automation/migrate_workspace_runners.py) 工具改用统一工厂、明确 `--database`，要求先执行 storage SQL init/upgrade；绑定转换还比较原 doc 防并发覆盖。没有在启动时执行这些脚本。
9. 回退不自动删列/ledger、不恢复旧凭证或业务快照覆盖新写入。P2a binary 会拒绝 v2 ledger，不能声称直接二进制回退可用；需要经核验的兼容版本或批准恢复流程。

## 测试记录与真实失败修复

入口：[verify_oc_sql_batch.py](../../storage/storage-ops/verify_oc_sql_batch.py)，WSL 仓库工作目录运行虚拟环境解释器，参数 `-B storage/storage-ops/verify_oc_sql_batch.py`；同步逐项执行。

| 实际执行 | 结果 |
| --- | --- |
| 初轮旧 39 入口 | 38/39；唯一失败为启动门测试仍 patch 已退役的 `check_storage_startup` |
| 扩展中间回归 | 暴露两处测试 with 续行补丁缩进错误；改为括号化 context manager 后单项通过；没有修改业务目标断言 |
| **最终固定批次** | **47/47，0 失败**；16 Storage 自测入口 + 30 业务检查 + 1 Distribution binding |
| 最终 P2a 机制套件 | **26/26**，74.622 秒 |
| 最终 P2b 套件 | **19/19**，61.526 秒 |
| 本地 HTTP 实际进程 | Account session / Single Facade **2/2**；登录、会话、权限、撤销、MCP/REST 单对象图通过 |
| HITL 离线 seam | `reconciler-preserves-human-control`：violated=false，resume_calls=0 |
| 静态/编辑器/Git | 687 Python AST 通过，旧 mechanics import=0，检查的核心文件无编辑器错误；diff --check 通过（有既有 CRLF 提示） |

HTTP 首轮失败不是被隐瞒的通过：Account 在 20 秒内未 live；隔离测量表明 WSL `/mnt/c` 冷导入约 **45.12 秒**，schema check 约 **0.11 秒**。保留原测试默认 20 秒，提供测试专用 `OC_TEST_STARTUP_TIMEOUT`，本轮显式使用 **90 秒**后通过全部原断言，不改生产配置。Facade 结构测试的 clear-env 去掉 root 后 fail closed，已补明确临时 root，cold 测试仍不初始化 DB。杀进程后补 wait 回收。

此结果不代表 20 秒启动 SLA 已通过。

HITL 审计另暴露已不存在的 Work TaskContext import，改为现有 Memory adapter 公共出口后目标 seam 通过；没有借机改变工作流业务语义。

### 新增合同覆盖

[selftest_transactions.py](../../storage/storage-ops/selftest_transactions.py) 验证：

- Outbox append 后事件保存失败，两者全回滚；两次写入已成功但 commit 前失败，两者全回滚；真实 SQL execute 出错、上层捕获后仍不允许半提交。
- 缺 UoW 拒绝，显式内存 UoW 成功/失败路径；独立 Repo 后续重试可用。
- 三个 spawn 进程同时 queue 同一事件仅一个成功；三进程 claim 15 条互不重复；三进程 Project CAS 仅一个 revision 更新成功。
- 租约到期立即拒绝旧确认；同 worker 名重领后旧 mark/release 都拒绝，新 token 可正常重试和确认。
- append+inbox 同事务、关闭后句柄不可用；真实 Project+membership+Outbox 同事务 rollback/commit，与独立 Repo 可见性一致。
- 全部 15 Repo 借用期间 patch connect/commit/close 为抛错仍通过；不自行关闭/提交。
- 不同 root/path/runtime 拒绝、环境改变后 Catalog 保持原 root、cold ApplicationServices/Automation/worker/auth/真实 service compile 不打开 DB/网络。
- v1 checksum 保持、显式 v2 升级状态策略、旧 runtime 拒绝；worker 外部调用可取得另一写事务，证明网络不占 claim 事务。

## 给 P3 的注入约定与余项

- 首选 `configure_storage(storage_root=...)` 或显式 Catalog 获取一个 runtime，再传 `storage_catalog=catalog, sql_runtime=runtime` 给进程装配；Repo 一律 `factory=runtime.relational`。新用例 UoW 由应用端口暴露领域 Repo，不把 driver 传到 application。
- 独立短写用 `factory.transaction()`；多 Repo 原子写使用一个 `factory.uow()` 和同一 `unit.connection` 构造参与者，成功显式 commit，任何异常退出销毁所有参与者。连接不保存到跨请求/线程/进程对象。
- 保存失败后不捕获并继续提交。需要可恢复子操作必须后续显式设计 SAVEPOINT；本批不定义隐式嵌套/自动 retry。HTTP/provider 操作不放入 SQL UoW。
- Account P3 仍需完整迁移 users/credentials/device/session/global overrides 并验证真实只读挂载、WAL/SHM、撤销及时性。此次回环测试不能代替生产 UID/GID 和只读卷演练。
- Team/Usage/Schedule/文件迁移、全 provider 备份、远端 P1 恢复和生产窗口仍未执行；本轮没有扩大这些 owner 工作。
- 多 agent 工作树中出现的其他改动没有纳入本批结论；未重置或提交其他修改。所有业务断言和性能数字只对应上述实际运行，不代表全仓所有测试或全栈生产验收。

## B01–B12 对照

- B01/B04：单机 SQLite、跨进程竞争测试；没有新服务/PG/分布式事务。
- B02/B03/B07：仅 OC 表，owner schema 与消息语义保留，Storage 无业务 import；无第三方私有调用。
- B05/B06/B11：正文/Git/native 和独立客户端/agent 状态未误迁。
- B08/B09：保留 P1 工具与回归；没有宣称远端恢复门完成。
- B10：显式生命周期、root/version 冲突关闭；没有 lazy init、双写、旧 JSON fallback 或自动清数据。
- B12：只扩展已有 Storage，新增一级目录为 0；旧 SQL connect/transaction 转发已退出消费并删除。
