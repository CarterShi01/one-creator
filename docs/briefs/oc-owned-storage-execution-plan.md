---
doc: brief
title: "OC 自有存储统一：详细执行、验收与回滚计划"
status: draft
last_reconciled: "2026-09-10"
source_commit: "107ae63f9d94f3f84bdf40423efed60913d2baca"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# OC 自有存储统一：详细执行、验收与回滚计划

> **local-implemented / production-blocked（2026-09-11）**：P0–P5/O1 本地实现已落盘。
> [最终状态](../evidence/oc-owned-storage-final-status-2026-09-10.md) 汇总当前代码/测试/剩余输入；不是生产迁移授权。
> 下文保留阶段设计和未来生产程序；历史基线数字不替代最终证据，未操作生产/远端/部署，未 commit/push。
> 目标依据：[更新后的设计](single-host-storage-convergence-plan.md)；范围依据：[代码修改范围](oc-owned-storage-change-scope.md)；
> 源码事实：[完整盘点](../research/storage-inventory-2026-09-10.md)。执行时若 HEAD 已变化，先更新差异清单，不能直接沿用历史数字。

## 0. 执行目标与不可重开的边界

**完成已有 Storage 的机制收口，而不是再建一层。新增一级目录数为 0。**
沿用 [storage/](../../storage/) 的 Catalog、Desk、安全文件访问、激活、SQLite backup、snapshot 和 storage-ops。
新增实现只能放进已有 owner 边界；业务 Repository 不全搬入 Storage，旧通用机制不能以兼容为名永久保留。

完整决策以目标设计的 **B01–B12** 为准，执行中保持：

- 单机优先；本期建议 SQLite + 本地文件，先原位收口，不引入 PG/对象存储/HA/分布式事务。
- 只改 OC 自有表、机器状态、正文/附件的 OC 访问实现；不改变第三方引擎、实例、私有格式、schema 或内部行为。
- Provider 日常使用走公开顶层接口；已存在的私有耦合单列问题，不借机扩大工程，不新增同类耦合。
- Markdown、Notebook、Git/workspace 和人维护的声明保留原生形态；统一不等于全部进 SQL。
- 备份真实恢复材料到 Git/可选 LFS；各 owner 可用不同流程/仓库/格式/时点，Ops 只集中编排。
- 不做全系统 checkpoint；不同时间点恢复后的外部引用经公开接口对账，不自动重放外部副作用。
- 数据切换必须先备份/演练，之后单主读写；不长期双写，不静默 fallback，不自动清旧数据。
- resource-agent budget/spool、客户端离线状态本期保持独立生命周期；不是缓存，也不强迫接中心库。

### 0.1 三种权限与产物边界

| 工作类型 | 可做什么 | 不能自动延伸到什么 |
| --- | --- | --- |
| 本轮文档 | 更新设计、范围、执行步骤与门禁 | 不表示已实施或已通过测试 |
| 后续代码实施 | 隔离分支的代码、夹具、测试、迁移工具和受控演练 | 不读取/输出真实凭证，不连接生产写入，不自动提交或推送 |
| 生产窗口 | 经明确批准的目标、数据集、写者、命令、时段与回退方案 | 不顺带停整个栈、改 provider、删卷、重置库或发布业务数据 |

开发证据可脱敏存入已有 [docs/evidence/](../evidence/)；实际数据、身份材料、包含私密路径/内容的 manifest 放受控运维位置。
源码 Git 与私有灾备 Git 是不同用途的仓库，真实 payload 不进入代码 master 或 Ops 源码目录。

## 1. 现状锚点与实现归属

### 1.1 应继承的现有能力

| 现有位置 | 执行动作 | 不做什么 |
| --- | --- | --- |
| [storage/api.py](../../storage/api.py)、[storage/model.py](../../storage/model.py)、[storage/core/layout.yaml](../../storage/core/layout.yaml) | 扩展 Catalog 资源与能力装配，保留逻辑 ID/custody/recovery | 不另建 Catalog，不把代码目录当运行数据根 |
| [storage/adapters/filesystem.py](../../storage/adapters/filesystem.py)、[storage/desk.py](../../storage/desk.py) | 复用安全访问、文件实现与 Desk 政策 | 不从零造第二套 Desk 或弱化路径防护 |
| [storage/activation.py](../../storage/activation.py)、[storage/validation.py](../../storage/validation.py) | 延续显式布局激活与校验，按需适配 OC 迁移 | 不将布局 activation 等同数据库 schema 版本或数据导入完成 |
| [storage/sqlite_backup.py](../../storage/sqlite_backup.py)、[storage/snapshot.py](../../storage/snapshot.py) | 扩展 OC 恢复覆盖和协调，保留空目标恢复合同 | 不直接 copy 活跃 SQLite/WAL，不声称校验和通过就是恢复演练通过 |
| [storage/storage-ops/](../../storage/storage-ops/) | 放 OC migration/verify/recovery 工具与测试 | 不为本期重跑 provider home migration |

### 1.2 必须收回或退役的机制

| 当前位置 | 本期终态 | 上层继续拥有 |
| --- | --- | --- |
| [oc_app/platform/persistence/object_db.py](../../oc_app/platform/persistence/object_db.py) | 连接、PRAGMA、事务与初始化机制委托 Storage/显式 migration 生命周期 | 现有 schema 声明可先保留，领域行映射仍在各 Repository |
| [hands/control/adapters/persistence.py](../../hands/control/adapters/persistence.py) | 不再独立连接/初始化 | Hands host link 的表定义、查询与业务语义 |
| [oc_app/platform/messaging/sqlite_store.py](../../oc_app/platform/messaging/sqlite_store.py) | 复用 SQL/UoW，构造不建表 | 消息模型、幂等、claim/lease/fencing、投递状态 |
| [oc_app/platform/persistence/unit_of_work.py](../../oc_app/platform/persistence/unit_of_work.py) | 接入真正事务实现，移除未接线的空承诺 | 用例可依赖的事务端口 |
| 旧 atomic_file（已退役，现为 [FileStore](../../storage/files.py)） | 锁/原子更新复用 Storage；零消费者残留删除 | 无需保留无业务用途转发 |
| [oc_app/platform/context_storage.py](../../oc_app/platform/context_storage.py) | 文本能力委托统一边界/锁/CAS/持久化 | 文本读取/编辑语义或兼容 facade，不保留第二套机械实现 |
| Account/Team/Schedule/Usage 的文件 adapter | 机器业务状态迁 SQL、原 JSON/JSONL 停主写 | 业务序列化、查询、导出；人工声明和正文不误迁 |

当前 32 个 Catalog 声明、26 个 SQL 表声明、15 个业务 SQL Repository 是源码基线，不是线上实例数，也不是迁移后数量上限。
三套 SQL mechanics 默认可访问同一 DB；先确认实际资源，不能误设计成必须把三个生产数据库合并。
业务 Repository 的完整 15 文件清单及所有文件消费者见[修改范围](oc-owned-storage-change-scope.md)，本页不另维护一份易漂移名单。

## 2. 阶段依赖、评审批次与放行责任

### 2.1 推荐顺序

| 阶段/建议评审批次 | 主要产出 | 依赖/放行条件 |
| --- | --- | --- |
| P0 / R00 | OC 资源、写者、备份、兼容与退役清单 | 只读盘点；运行信息需获准采集 |
| P1 / R01 | OC 备份覆盖与空环境恢复证据 | P0；生产切换前必须完成 |
| P2a / R02 | 统一 SQL 工厂、显式 migration、兼容基线 | P0；代码/夹具可与 P1 并行，上线前过 P1 |
| P2b / R03 | 实际 UoW、15 Repository 接线、Information 原子性、全 host 装配 | P2a |
| P2c / R04 | 统一文件安全/锁/CAS/持久化原语 | 可与 P2a 并行开发；实盘切换过 P1 |
| P3a / R05–R06 | Account 与 Schedule 各自 SQL 迁移 | P2a/P2b；Account 只读认证单独放行 |
| P3b / R07–R08 | Team 状态、Usage event/cursor 各自 SQL 迁移 | P2a/P2b，必要文件原语由 P2c 提供 |
| P4 / R09 | 文件调用方收口、内容冲突处置与旧路由退役 | P2c；与受影响状态批次协调，非机械等待全部 P3 |
| O1 / R10 | Ops 薄备份编排、调度和真实状态汇总 | P0 可开发；接 OC job 需 P1 合同，provider 按 owner 就绪程度接入 |
| P5 / R11 | 防回潮门禁、收敛证据、现状文档与最终验收 | 所有本期必做批次、观察期与恢复门槛 |

R 编号是评审建议，不是硬性提交数量；大批可拆小，不能为了减少提交把不同数据集强行同窗切换。
P0/P1 是数据安全前置，不是要求先建完整 Ops 平台。P1 可以调用已有 owner 工具/经过核验的 wrapper。

### 2.2 职责与批准

- Storage owner：通用机制、资源解析、迁移执行器、文件和备份原语；不能决定业务冲突如何合并。
- 领域 owner：schema/数据转换/等价断言、业务权限、旧主写退出；可由同一开发者兼任，但职责分开记录。
- OC bootstrap/发布负责人：配置、migration 注册、只读/读写模式、进程版本与维护步骤。
- Ops owner：调用/调度/互斥/回执/恢复依赖，不接管领域语义或 provider 内部 schema。
- 系统负责人/用户：批准实际停写、外部数据发布、破坏性恢复、旧数据删除及可接受的数据损失；评审代码不自动授予这些权限。

每批关闭需附：变更位置、B01–B12 核对、测试命令与结果、数据变更说明、旧路径退出、部署顺序、回退类别、剩余阻塞。

## 3. P0：把源码盘点变成可执行的资源清单

**输入**：源码盘点、当前 HEAD、owner 源 Compose、已批准的只读运行元数据。

1. 经 WSL Ubuntu 核对 Git HEAD/状态，保护已有未跟踪目录；不把“准备工作”变成清理用户内容。
2. 按 OC 所有权列每个数据集的 store ID、owner、权威/投影/声明/恢复分类、敏感级别。
3. 核实当前实际路径、挂载源、容器别名和 native root；用资源身份去重，同库多表/父子目录不能重复计算容量。
4. 比对配置入口：显式注入 Catalog、默认库路径、Account overrides、Team 手拼路径、Notebook root、旧 fallback。
5. 为每个介质列全写者和读者：API、投递 worker、automation worker、CLI、cron、采集器、Agent/编辑器和只读 architecture。
6. 只在已授权范围采集容量、文件数、最大文件、行数、修改时间、schema 特征与剩余空间；默认不输出正文、token/hash ledger 内容。
7. 标出旧/新路径的独有数据、重复数据和冲突；声明存在但无调用证据的 store 不能直接认定为空或可删。
8. 记录备份材料、恢复工具、格式版本、覆盖缺口和远端/密钥是否已配置，不以“有脚本”认定可恢复。
9. 建立兼容/退役清单：旧入口、消费者、替代能力、过渡期、关闭条件、验证用例、数据保留批准。

**资源清单最小字段**：`dataset_id`、`owner`、`store_id`、`resource_id`、`authority_kind`、`readers`、`writers`、`schema_or_format`、`sensitivity`、`size`、`backup_recipe`、`migration_batch`、`retirement_gate`。
实际路径等敏感明细留在受控证据中，代码仓可以只保留脱敏资源 ID。

**退出条件**：本期 OC 数据集无未知主写/未知恢复去向；不迁移清单明确。无法确认的项标阻塞，不靠猜测继续。
**停止条件**：遇到真实位置与源码默认不同、同 ID 不同内容、未登记外部写者、容量不够；先修正 plan，不能强制覆盖。

## 4. P1：先建立 OC 可恢复基线

**输入**：P0 清单、可用 staging、测试目标、已确认的备份目的地/访问方式。未配置远端时可以本地演练，但不算完整通过。

1. 复用 [storage/sqlite_backup.py](../../storage/sqlite_backup.py)，通过 SQLite backup API 导出一致 DB；记录 engine/schema/code 版本与校验。
2. 明确 OC 文件覆盖：Account 等尚未迁 SQL 的状态、正文、Desk 内容/metadata/trash、Notebook/native 内容和必要引用。
3. 复用 [storage/snapshot.py](../../storage/snapshot.py)，缺覆盖的 OC 文件树由 owner 补 adapter/受控 recipe；不能把现有 Hermes 白名单快照当全 OC 或全 Hermes 备份。
4. 对必须一致恢复的 OC DB/文件，在窗口内暂停全部相关 OC 写者并等待在途写入结束，捕获两种介质后再放行；只持 Desk 锁不足以阻挡当前 Project/native 写者。
5. native tree 若不能停写，须使用已验证的文件系统快照或明确记录降级一致性；本批迁移所需权威数据未获一致证据时，不放行该批生产切换。
6. live root 与 staging/备份仓分离；排除递归收集，保留必要内容、权限、空目录和路径引用。嵌套 Git 的 refs、dirty/untracked、LFS/submodule 按清单覆盖。
7. 按敏感级别加密，再发布到独立私有 Git/可选 LFS；不输出凭证，不把解密私钥和密文放在同一未保护恢复包。
8. 从声明的远端实际取回 payload；若是 LFS，必须取回对象而非只验证 pointer/HEAD。核对字节/hash并在受控隔离环境解密。
9. 恢复到空目录/新 DB，以恢复版本执行只读完整性/外键/引用检查和业务探针；隔离环境关闭自动投递、采集和 provider 外部写入。
10. 记录捕获时点、覆盖/排除、大小、时长、最低剩余空间、解密及恢复结果；以实测确定本批可停写窗口和恢复预算。

**通过标准**：本批全部权威数据远端可取回、可解密、可在空目标恢复，ID/权限/正文/引用断言通过。
暂未接入的 provider 不阻塞 OC 的 P1，但报告必须显示第三方备份未覆盖，不能称为整机全量灾备。
**回退**：P1 不切业务 authority；备份失败不触发“自动修复”线上数据。窗口失败要记录每个暂停进程是否安全恢复。

## 5. P2：原位补齐已有 Storage

### 5.1 P2a：统一 SQL 工厂和显式 schema 生命周期

**改动位置**：[storage/](../../storage/)、[OC persistence](../../oc_app/platform/persistence/)、[Hands persistence](../../hands/control/adapters/persistence.py)、[Messaging store](../../oc_app/platform/messaging/sqlite_store.py)。

1. 在现有 Storage 公共入口提供有限装配对象/连接/UoW 契约；`StorageRuntime` 是建议名称，不要求建立全局 singleton 或新服务。
2. 配置只解析一次，按进程显式注入；生产 root 必须明确且有效，临时 path 仅在测试构造入口，不能依赖注释充当隔离。
3. 单一 SQLite 工厂负责连接关闭、row mapping、busy timeout、外键、读写模式和错误分类。核对现有 10 秒/30 秒差异，明确统一默认及测试依据，不随意改为更弱的持久化配置。
4. WAL 初始化/模式调整由显式可写初始化路径处理；普通只读连接不建目录、不建表、不变更 journal mode。
5. 将连接中的 DDL 移至受控 migration 生命周期。Storage 提供执行机制，schema/迁移由领域贡献，bootstrap 显式注册顺序；底层不 import 业务 owner。
6. 对新空库创建受版本控制的 schema；对已有库先检查表/列/索引/约束兼容性，再登记识别出的基线。未知结构需明确修复计划，不用 `IF NOT EXISTS` 掩盖。
7. 增加一份 migration ledger，至少记录 migration ID、owner、checksum、依赖、版本与执行结果；不盲目重置既有 `PRAGMA user_version`，不删除未识别表。
8. 单一迁移执行者取得跨进程互斥后执行。可事务化的 DDL 与版本登记同提交；不可事务步骤须独立断点/恢复合同，不能假装已原子化。
9. 老连接入口暂时只转发新工厂；构造不再隐式建表。独立历史迁移工具显式选择其兼容版本，不能在启动时自动重跑。
10. 发布顺序固定为：备份 → 核验/迁移 → 启动受影响消费者。服务只检查可读/可写 schema 范围，版本过旧/过新均 fail closed，不临时新建第二个库。

**必测**：空库、既有库、缺列/错约束、未知表保留、checksum 变化、重复执行、并发迁移、失败中断、锁超时、恢复库后版本识别。
不得用 `executescript()` 的隐式提交破坏声明的 migration/UoW 原子性；以故障注入证明实际语义。
**退出条件**：原数据路径/业务值不变；三套 mechanics 只剩一套实现，表所有权仍清晰。
**回退边界**：additive schema 只有证明旧代码兼容才能回退二进制；不自动逆转 DDL 或删除 ledger/新表。

### 5.2 P2b：真实 UoW、业务接线与所有进程装配

**主要位置**：[services.py](../../oc_app/bootstrap/services.py)、[background_workers.py](../../oc_app/bootstrap/background_workers.py)、[operations.py](../../oc_app/bootstrap/operations.py)、[authentication.py](../../oc_app/bootstrap/authentication.py)及 15 个 SQL Repository。

1. UoW 独占一个连接/事务生命周期；应用用例显式开始/提交/回滚，参与其中的 Repository 不自行 commit/close 或另开连接。
2. 无外层事务的单 Repository 操作可使用同一工厂的短事务；有外层事务时必须显式参与。嵌套 UoW 先明确拒绝或定义 SAVEPOINT，不静默产生独立事务。
3. 保留 `BEGIN IMMEDIATE` 所保护的读-校验-写序列、CAS/revision、唯一约束、外键和稳定排序；连接不能跨线程/进程复用。
4. 修改 [Information service](../../oc_app/modules/information/application/service.py) 与 [outbox adapter](../../oc_app/modules/information/adapters/outbox.py)：event 状态更新和 Outbox append 使用同一 UoW。
5. 外部网络调用留在提交之后。消息 adapter 保有 payload 冲突检测、租约和 fencing；过期 claim 被重新领取后，旧领取者不能确认/释放新 claim，即使 worker 名被复用也必须有隔离证据。
6. 接线覆盖 Goal、Project/Intent/Adoption、Audit、Founder、Information、Work receipt、Hands host/task-session、Automation attempt/control；不复制 provider 对象生命周期。
7. API、投递 worker、CLI、usage/otel 作业使用同一配置/工厂，消除默认 env 与注入 root 混用；查阅存储状态不能触发采集或迁移。
8. 建立生命周期测试：import/装配可读取布局声明，但不访问业务 DB/文件、不做网络；显式初始化后服务启动校验版本。
9. 错误转换保留原 API/CLI 契约；重试限于有界、可重试的事务故障，不盲目重跑包含外部副作用的整个用例。

**必测**：Outbox append 后 event 保存失败两者全回滚；任意顺序故障不留下半提交；重复消息同 payload 幂等、异 payload 冲突；旧 worker fencing；多进程 CAS；连接泄漏和异常清理。
**通过标准**：业务/消息共同事务有故障证据，而非仅“同一个文件”；所有消费者资源 ID 一致，无新增第三方调用。
**回退边界**：若新增消息 fencing 字段，切换前停止旧 worker 并定义旧 claim 处理，禁止旧新 worker 混跑绕过新合同。

### 5.3 P2c：文件原语收口，先不搬正文

**改动位置**：[storage/adapters/filesystem.py](../../storage/adapters/filesystem.py)、[storage/desk.py](../../storage/desk.py)、[FileStore（旧 atomic_file 替代）](../../storage/files.py)、[ContextTree](../../oc_app/platform/context_storage.py)。

1. 以已有 `DirectoryBoundary` 为安全基底，抽取通用 read/stat/list/stream、条件替换、锁和原子持久化；不在每个业务 adapter 重写。
2. 保持相对路径规范、保留名、symlink/TOCTOU 防护、权限与边界。Linux/WSL 是当前主要验证目标；Windows 不支持的原语明确报错或有经过测试的实现，不以 `Path.resolve()` 代替安全保证。
3. 跨进程锁按实际资源统一身份和顺序；Desk 与 Project 指向同文档时必须遵循同一政策/互斥协议，避免套两把不相干的锁或嵌套死锁。
4. 在锁内检查 CAS、配额和替换条件，再写同文件系统临时对象、flush/fsync、replace、必要目录 fsync；失败清理规则明确。
5. 迁移前记录各 adapter 的 ETag/mtime/hash 合同，对已有客户端进行兼容回归；不把统一 token 算法当无感变更。
6. 保留 streaming、大文件限制、错误分类及 native path capability；不默认所有数据都可迁对象存储。
7. 通用原语不吸入 Notebook 分类、Memory heading 语义、Project 文种或 founder-only 权限。Desk quota/trash 保持高层政策，所有中央写者必须经过它。
8. 为 P4 提供合同测试和短期委托接缝；新增文件能力时标记旧实现的退出批次。

**必测**：并发写/CAS、symlink 交换、跨根/保留路径、rename/move/delete、磁盘满、权限拒绝、崩溃时正文/metadata 关系、配额/trash、stream 大文件。
文件与 metadata 不能用“atomic replace”声称同时原子；要定义恢复/对账步骤并故障注入，受管 SQL 引用按第 8 节处理。
**通过标准**：原语只剩一套且不降低既有安全性；P4 前不能宣称所有文件调用者已迁完。

## 6. P3a：Account 与 Schedule 状态迁 SQL

两类数据分开评审、演练和切换；不能因为同属本节而共用一个无法独立恢复的大导入。

### 6.1 Account：从存储到认证链全量接线

**位置**：[Account adapters](../../oc_app/modules/account/adapters/)、[bootstrap authentication](../../oc_app/bootstrap/authentication.py)、[bootstrap services](../../oc_app/bootstrap/services.py)、[OC runtime compose](../../oc_app/runtime/compose.yaml)。

1. 建立 SQL Repository/迁移贡献，逐字段映射用户/邀请/权限、credential digest/吊销状态、device authorization；不重写密码算法或创建不必要的 session DB。
2. 保留 principal/credential ID、hash、时间、权限 revision、`session_epoch`、失效/撤销/唯一性语义；device 短 TTL 在切换时按到期规则处理，不能把过期授权重新激活。
3. 替换 `users`、`credentials`、device authorizations 的模块级持久化依赖，同时接 `session_tokens`、credential verifier、`credentials_configured()` 与 ProjectAPI 读取。
4. 保留 token 协议、session secret 注入和对外端点；库缺失/不可读/版本错误必须视为配置/服务故障，不能误判为“没有账户”而开放匿名或重建 founder。
5. 旧环境 overrides 先纳入一次配置解析并明确优先级；冲突 fail closed。SQL authority 激活后，旧 JSON 存在不能改变正常路由。
6. 新 SQL adapter 完成隔离等价测试后，按第 9 节导入/验证/切换；导入 hash 等敏感字段只在受控环境比较，不写进普通日志/receipt。
7. 验收登录、已有 token、撤销、禁用、权限变更、邀请、device 一次性领取、Project membership，以及原有客户端。

#### Account 独立放行门：只读 architecture

- [oc-architecture 的 Compose 定义](../../oc_app/runtime/compose.yaml) 将 storage root 只读挂载，但使用 Account 认证。
- 使用真实同类挂载权限/UID/GID和 SQLite 版本演练，不用单元测试 mock 代替。覆盖 WAL 存在/不存在、主服务重启、checkpoint、正在写入与只读连接重连。
- 只读认证不得执行 DDL、创建 WAL/SHM、初始化库；不能为了通过测试把挂载改成可写。
- 不用 `immutable=1` 读取正在变化的业务库，不用陈旧导出替代实时撤销检查。
- 若受支持的只读方案无法通过，暂停 Account 切换，明确技术阻塞并评审替代接线；不得偷偷扩大权限或降低认证。

**通过标准**：迁移前后凭证/权限等价、撤销及时生效、只读进程不写业务介质、客户端协议不变。
**回退边界**：新密码/邀请/撤销一旦产生，旧 JSON 已过时；默认前向修复，不能恢复旧 credential ledger 使已撤销凭证复活。

### 6.2 Schedule ownership

**位置**：[ownership.py](../../oc_app/modules/schedule/adapters/ownership.py)、[filesystem.py](../../oc_app/modules/schedule/adapters/filesystem.py)、[adopt_system_jobs.py](../../oc_app/modules/schedule/adapters/adopt_system_jobs.py)。

1. 只迁 OC ownership/link 元数据，不迁 Hermes cron/job authority。
2. 将 facade 与运维脚本接到同一 SQL Repository，保留 owner/resource/job ID 的查询和权限语义。
3. 导入前冻结所有 ownership 写者；缺失引用单列核验，不自动创建/修改第三方 job。
4. 核对数量、ID、owner、边界查询与重复导入；从公开接口验证使用行为，但演练默认不用真实 run-now。
5. 切换后旧文件不再读写；命令缺权限/owner 冲突保持原错误语义。

**通过标准**：正常使用和运维 adoption 消费者均只访问新 authority，provider 数据和配置未变。

## 7. P3b：Team 与 Usage，分状态和事件两个子批

### 7.1 Team 机器状态与可重建投影

**位置**：[Team adapters](../../oc_app/modules/team/adapters/)、[Project suggestions](../../oc_app/modules/project/application/suggestions.py)、[bootstrap operations](../../oc_app/bootstrap/operations.py)。

1. 分类 draft/ops/acquisition/learning/taskset/suggestions：机器状态进 SQL，正文/技能文件保留，人工声明不当运行数据导入。
2. 先确认 active Draft 的手拼路径、旧 layout 映射和唯一内容；不能只按 Catalog 推断真实文件。
3. schema/迁移由 Team owner 提供；保留 revision/CAS、阶段、审批、错误恢复、引用与时间，不能把导入当成重新执行审批或发布。
4. suggestions 明确权威状态还是可重建 projection。若公开产品接口需要 JSON，生成单向导出，写明重建来源，不维持 SQL/JSON 双主。
5. 替换普通请求、CLI、worker、ops/sweep 的接线，逐数据集导入/校验，避免多份进程仍写旧 JSON。
6. 验证读取、编辑、冲突、审批、taskset 引用、acquisition 恢复、learning 状态和 suggestion 重建；隔离 provider 副作用。

**通过标准**：所有权威状态只有一个主写，正文未被误迁/覆盖，失败重试不重复触发业务动作。

### 7.2 Usage event 与 OC collector cursor

**位置**：[usage.py](../../oc_app/modules/team/adapters/usage.py)、[gateway_usage.py](../../oc_app/modules/team/adapters/gateway_usage.py)、[hermes_usage.py](../../oc_app/modules/team/adapters/hermes_usage.py)、[usage_sweep.py](../../oc_app/modules/team/adapters/usage_sweep.py)、[otel_usage.py](../../oc_app/modules/team/adapters/otel_usage.py)。

1. 定义来源身份/事件去重键、事件时间/摄取时间、查询排序和 cursor owner；不能只用全局时间戳或正文 hash 将不同合法事件误合并。
2. 原始历史 JSONL 没有稳定 ID 时，定义可重跑的导入身份（如被冻结源对象摘要与记录位置），与运行采集来源键分开；运行重复数据另作对账，不臆测完全去重。
3. 解析错误、尾部半行、重复/冲突、旧新 ledger 重叠必须出报告，不静默跳过计量。
4. 对 OC 可控制的采集事务，事件与 cursor 同进同退；cursor 不能在持久化失败后仍向前推进。
5. 保留 telemetry fail-soft：计量失败不阻塞核心业务，但要可见地记录失败/缺口。可重放来源保留 cursor 并重试；不可重放的推送若无缓冲，明确缺口，不能宣称不会丢。
6. cursor 与并发采集加 CAS/互斥，使用同一事务或可靠 source 去重。不要修改第三方自己的 cursor/state。
7. 原 JSONL 可作迁移输入或按需导出，停止主写；CLI 查询不触发 sweep/cursor 更新，otel/provider 采集协议不变。
8. 校验按 owner/source/时间桶的事件数和计量总量、失败/重复处理、重启/分页边界，解释每一处差异。

**必测**：写事件后更新 cursor 失败全回滚、重复批幂等、分页边界、并发采集、事件无 ID、坏行、源不可重放、存储失败时 fail-soft 与缺口可见。
**回退边界**：不能把 cursor 单独回退/清零后继续计量；涉及重放时必须用保留的 source identity 对账。

## 8. P4：文件调用方收口与历史路由退出

**前置**：P2c 合同通过，P0 冲突清单和 P1 恢复证据有效。统一实现与物理搬家分开；能原位接入的文件不搬家。

| 调用方 | 接线步骤 | 保持不变的语义 |
| --- | --- | --- |
| [Project context](../../oc_app/modules/project/context_storage.py) | 中央文档经同一 Desk 政策/锁；旧 docs fallback 显式迁移后停止 | 六文种、notes/resources、confirmed project-git 路由 |
| [Goal context](../../oc_app/modules/goal/context_storage.py) | 注入统一文本能力 | Goal 自己的 context 路由，不误指 Project |
| [Task context](../../oc_app/modules/memory/adapters/task_context.py) | 独立 Task tree 接统一机制 | Task ref/权限，不与 Project 文档混为同一条路由 |
| [Memory](../../oc_app/modules/memory/adapters/markdown_repository.py) | append/heading edit/CAS 委托共用能力 | 正文结构、追加/编辑语义、可见性 |
| [Notebook](../../oc_app/modules/notebook/adapters/markdown_git.py) | 显式 native root、共用文件原语、兼容现有 CAS | Git/Obsidian 编辑、move/trash/capture，不强搬 Vault |
| [Desk](../../oc_app/modules/desk/adapters/desk.py) | factory 接线并验证跨入口一致 | founder-only 权限、quota/trash、Desk ref |

执行步骤：

1. 按同一逻辑 ref 比对 old/new：只有旧、只有新、内容相同、内容冲突四类；不能用“更新时间较新”自动裁决全部冲突。
2. 如果目标位置不变，保留内容/mtime/权限，替换访问实现；若确需移动，只迁本批 OC 数据并保存映射/hash/元数据。
3. 旧 root 含唯一文件时先进入受控迁移；没有主写证据不代表可删除。冲突须人工/领域规则解决且有记录。
4. 切换所有 OC 入口到统一能力，验证同一 Desk 文档从 Workspace/Project 修改的 CAS、配额和 trash 一致性。
5. Markdown 仍是正文 authority；SQL 搜索/摘要投影可重建，不在冲突时反向覆盖正文。
6. 对确有 SQL 引用的受管附件，先写 staging/不可变内容并校验/fsync，再事务提交引用；仅已提交引用可见，无引用对象延迟 GC。
7. 未提交临时物、已提交正文/metadata 不一致、引用丢失分别可检测/恢复；GC 只在稳定保留窗口和引用检查后执行，不随迁移清空目录。
8. 明确 native 编辑不遵守 OC 锁，备份按 P1 保证级别标记；不能关掉 native 编辑来假装没有竞争。
9. 验证后禁用旧路由/自动 fallback，观察期旧数据只读隔离；删除需单独批准。

**通过标准**：所有本期文件 writer 共用机制/政策或登记明确 native 契约，唯一内容完整、引用正确、旧 reader/writer 已退役。
**回退边界**：旧 ETag/CAS/metadata 兼容与否必须先证明；切换后新文件/编辑不能丢回旧目录快照。

## 9. 每个数据集通用的导入与切换程序

本节保留原操作合同；现已实现 owner plan/apply/verify/activate、文件 plan/import/verify/activate 和 SQL lifecycle。
准确 CLI/flags 见[最终状态模板](../evidence/oc-owned-storage-final-status-2026-09-10.md)，不能把抽象步骤名当参数。
具体命令必须由相应代码批交付 `--help`、安全默认和隔离测试后，填入获批窗口清单；未填就不得执行生产。

### 9.1 工具合同

| 操作 | 默认/输入要求 | 必须产出的证据 |
| --- | --- | --- |
| 只读 plan | 明确 dataset、源/目标资源、源版本、代码/schema版本；禁止隐式遍历全 root | 待导入数、冲突/缺失、目标预期状态、容量/停写要求、plan digest |
| 冻结源/快照 | 记录所有写者停止/排空和最终源指纹 | source digest、各捕获时点、backup ID、恢复验证等级 |
| 导入 | 显式 apply、锁、已审核 plan；遇到源/目标漂移重新 plan | 每批事务结果、主键映射、格式版本、跳过/冲突原因，不输出 secret |
| 校验 | 不调用真实外部副作用，不仅核对总行数 | ID/revision/time/hash/权限/引用/计量与业务不变量 |
| 激活 | 所需数据已验证，writer 清单与版本锁定 | 本数据集 authority 选择、schema/代码、激活时间、退出旧路由证据 |
| 观察/隔离 | 旧源只读、不参加业务 fallback | 新写入数量/故障、旧写入为零、无隐式旧 reader |

schema migration ledger、数据 import receipt、layout activation、backup receipt 分开记录但互相引用，不能用一个“done”代表所有工作。
导入 ID 绑定 dataset、源指纹和转换版本：同一输入重跑幂等；同 ID 不同内容冲突即停止。
目标非空时只能处理 plan 明确允许的匹配/追加；禁止 `INSERT OR REPLACE` 或全表删除掩盖冲突。
导入按可校验批提交并保存断点，异常可重跑；数据未全部校验前不激活。旧机器状态可在线预拷贝，但停写后必须最终重核。

### 9.2 生产窗口顺序

1. **窗口前**：确认代码/镜像版本、测试/备份证据、容量、审批、准确命令、回退方案及负责人；完成构建和无副作用预检。
2. **维护开始**：按 P0 清单暂停本批 OC 写者、drain 在途请求/事务/消息 claim；native 写者按本批计划处理。只暂停必要范围，不自动停 provider 全栈。
3. **最终保护**：取得最新一致备份/指纹，复核实际源/目标与 plan；确认 schema和旧版本信息可恢复。
4. **升级/导入**：单一 migration 执行者操作；按数据集转换，失败即停止，不使半成品成为业务 authority。
5. **读验证**：在受限状态检查 schema、关键数据、权限、文件引用、只读认证；外部投递和采集仍暂停。
6. **切单主**：切换显式路由/部署配置；启动同代受影响读写者，确认不会重新读/写旧介质。
7. **放量**：先读/受控写 smoke，再业务请求，再后台任务；发送未知状态消息前先对账，不强制重放所有 pending。
8. **观察**：记录新写、锁等待/失败、认证拒绝原因、usage cursor、文件 CAS、旧源写入监控。观察期按风险和实测填写，不硬编码“几小时后安全”。
9. **关闭**：切换后补新格式备份/空目标恢复验证；确认旧入口退出，保留隔离数据直到批准删除。

**必须停止并保留维护状态的情况**：关键恢复缺材料、源漂移、未知写者、权限放宽需求、schema 不符、冲突未解、外键/ID/hash 不一致、只读认证失败、provider 配置被意外更改。
工具不能自动强制跳过、降级匿名、删数据腾空间或回到旧 authority。何时恢复旧服务要按下节判断。

### 9.3 回滚不是恢复旧快照的同义词

| 失败时间点 | 可接受策略 | 禁止策略 |
| --- | --- | --- |
| 尚未切数据/仅代码机制调整 | 证明 schema/metadata 兼容后回退代码，保持原 authority | 未核验就下发旧进程 |
| 导入失败、旧 authority 仍唯一主写 | 保持旧路由；保留失败目标供诊断/幂等重跑 | 删除整个共享库作为“重置导入” |
| 已切单主、尚无新写入 | 先停止新写者，证明无新数据/外部副作用，再按测试过的兼容方案回切 | 仅凭观察时间短就认定没新写 |
| 已有新写入 | 默认前向修复；确需回切则设计/验证增量导出或反向迁移并对账 | 直接覆盖旧快照并宣称无损 |
| 整体灾难恢复 | 空目标恢复，说明可用时点和数据缺口；外部引用/副作用人工或公开接口核对 | 把不同 owner 备份拼接成虚构全局 checkpoint |

凭证撤销/权限更新、Usage cursor、Outbox 投递/外部执行是特殊高风险差异；没有可证明的对账不得自动恢复旧值。
不强制每批写通用 down migration；无法无损逆转的步骤必须在上线前注明“仅前向修复/受控灾备”及所需材料。

## 10. O1：Ops 薄编排与各 owner 独立备份

### 10.1 实施顺序与代码位置

1. 已在 [ops/recovery/](../../ops/recovery/) 交付 plan/run/status/verify/restore 编排，保留 private-file 并新增显式 pinned SSH Git；
	[网络层验证](../evidence/oc-owned-storage-remote-git-2026-09-10.md) 使用真实 loopback SSH，不代表生产 remote/key/window 已验收。
2. 区分“重建功能部署”和“恢复业务数据”；不能直接把现有 clean-rebuild 当本次有状态迁移程序。
3. 复用 [ops/environments/core.yaml](../../ops/environments/core.yaml) 的 owner/unit 身份，按需增加作业选择；不新建第二套 service registry。
4. 先接 OC P1 job，再接已有可用 owner 入口；例如 [Omnigent backup](../../hands/providers/omnigent/operations/omnigent-backup.sh) 只包装调用/回执，不读取私有表或改写其引擎。
5. [Notebook operations](../../oc_app/modules/notebook/operations/) 增加独立灾备流程或 wrapper，保持现有双向 sync 语义；备份不向 live tree pull/rebase。
6. 其他 owner 未具备可靠流程时记录 `not-configured`/人工步骤及覆盖缺口；不能用部分目录快照冒充全量。
7. 手工隔离运行/恢复通过后，才按需接 [reconcile_host_cron.py](../../ops/deploy/reconcile_host_cron.py) 与 [ops/observe/](../../ops/observe/)；核对旧 cron 并停用重叠项。
8. 独立 recovery 入口不要求先改整个 generator/deploy/startup catalog；若必须改部署，从 owner 源声明生成，不手改 [生成栈](../../ops/compose/stack.yml)。

### 10.2 最小合同，不造重型插件系统

job 定义至少有：`job_id`、`owner`、既有 `unit` 引用、启用/required 条件、受信任入口、资源互斥键、超时、secret 引用、产物目录、覆盖说明、verify/restore 引用。
命令来自受信任声明/owner wrapper，不能执行任意不受信任 receipt 中的 shell 字符串；日志必须脱敏。
第三方不必输出统一 JSON，由 OC owner wrapper 转换结果。Ops 不理解产品内部表，不要求上游依赖 OC SDK。

每个 job 的 receipt 至少记录：`run_id`、`job_id`、实际版本、开始/结束和捕获时点、产物摘要/大小、远端 ref、覆盖/排除、一致性等级、验证等级、失败原因及 restore 说明。

| 状态/证据 | 精确含义 |
| --- | --- |
| `not-configured` / `skipped` | 缺配置或按启用规则未执行；required job 缺失不能汇总全成功 |
| `exported` | 本地产物已产生且通过相应本地检查，不等于离机 |
| `published` | 发布阶段完成，不自动代表远端 payload 已可恢复 |
| `verified` | 标明验证等级：本地 checksum、远端实际取回，或隔离恢复；三者不能混为一谈 |
| `failed` / 超时/中断 | 指明失败阶段和已完成产物；不能抹掉失败仅留下上次绿色状态 |

同一资源的导出/恢复/迁移应互斥；超时要记录并控制子进程及已暂停写者状态，不能杀 wrapper 后遗留后台备份/无记录停服。
无依赖 job 可继续，汇总明确 partial/failed/未覆盖；一个 job 成功不能盖过 required job 失败。
整次 `run_id` 仅是执行批次，不是全系统事务时点。

### 10.3 发布、恢复与保留验证

- Git 或 LFS 远端有真实 payload；只推 manifest、外层 gitlink、LFS pointer 不算完成。
- 远端大小/配额不足、密钥不可用、遗漏对象均真实失败，不能跳过后报成功。
- 每个 owner 独立频率/保留期/恢复流程；不强求所有 provider 同时暂停，不因 O1 修改内部行为。
- 恢复默认空目标，先审批再操作；从公开 API/CLI 验证第三方功能。OC 恢复后先暂停自动投递/采集再对账。
- 本地 Git 提交成功、remote HEAD 一致、checksum 正确、可解密、真实恢复分别记证据。
- Git/LFS 历史清理不自动执行；容量/增长先测量，再批准轮转，不通过强推抹历史来假装有稳定保留策略。

**O1 必测**：假 owner 命令的选择/禁用、required 未配置、互斥、超时/孤儿进程、非零退出、无产物、远端缺 payload、错误密钥、部分失败、旧 cron 重叠、恢复拒绝非空目标。
O1 验收以 OC job 真实恢复证据为必需，provider 覆盖率真实列出，不要求本期全部接入。

## 11. 验证矩阵与现有可用入口

### 11.1 运行前提

当前采用脚本式 selftest/check；完整入口为 [verify_owned_storage.py](../../storage/storage-ops/verify_owned_storage.py)。
OC SQL Python >=3.12 且实际 SQLite 支持 setconfig/NO_CKPT_ON_CLOSE；3.11 明确 fail closed。
依赖参考 [pyproject.toml](../../pyproject.toml)，不改变 Contexture/provider 自身兼容范围。
从仓库根运行，设置 `PYTHONPATH` 为根，使用依赖齐备的隔离解释器；Storage/Linux 文件语义测试优先 WSL Ubuntu/Linux，Git 操作在 Windows 下也经 WSL。
[run-selftests.sh](../../storage/storage-ops/run-selftests.sh) 默认使用仓库虚拟环境解释器，可用 `PYTHON` 指向已验证解释器。
脚本中的临时文件/SQLite/mock 不证明生产挂载、远端上传、真实服务恢复已经通过。

### 11.2 已有测试入口（不是本轮执行结果）

| 现有脚本 | 如何运行/覆盖 | 用于阶段 |
| --- | --- | --- |
| [storage/storage-ops/run-selftests.sh](../../storage/storage-ops/run-selftests.sh) | 用 `bash` 执行；layout 校验及全部现有 Storage selftest；包括临时 provider 夹具，不等于迁移真实 provider | P1/P2/P4/P5 |
| [storage/storage-ops/validate_layout.py](../../storage/storage-ops/validate_layout.py) | 用 `python3` 执行；另加 `--selftest` 运行规则红例 | P0/P2/P5 |
| [storage/storage-ops/selftest_object_db_backup.py](../../storage/storage-ops/selftest_object_db_backup.py) | 用 `python3` 执行；临时 SQLite backup/verify/empty-target restore | P1/P2/P3 |
| [storage/storage-ops/selftest_migrate_context_storage.py](../../storage/storage-ops/selftest_migrate_context_storage.py) | 用 `python3` 执行；临时树迁移、相同内容和冲突 | P4 |
| [oc_app/tests/check_information.py](../../oc_app/tests/check_information.py)、[check_information_delivery.py](../../oc_app/tests/check_information_delivery.py) | 用 `python3` 分别执行；事件/消息/投递回归 | P2b |
| [oc_app/tests/check_account_credentials.py](../../oc_app/tests/check_account_credentials.py)、[check_account_permissions.py](../../oc_app/tests/check_account_permissions.py) | 用 `python3` 分别执行；临时账户凭证/权限 | P3a |
| [oc_app/tests/check_account_http_session.py](../../oc_app/tests/check_account_http_session.py)、[check_account_device_authorizations.py](../../oc_app/tests/check_account_device_authorizations.py) | 用 `python3` 分别执行；session/device 对外语义回归，实施时复核夹具隔离 | P3a |
| [oc_app/tests/check_team_drafts.py](../../oc_app/tests/check_team_drafts.py)、[check_team_ops.py](../../oc_app/tests/check_team_ops.py)、[check_team_acquisition.py](../../oc_app/tests/check_team_acquisition.py)、[check_reconciliation_contract.py](../../oc_app/tests/check_reconciliation_contract.py) | 用 `python3` 分别执行；Team 治理与 Agent 来源 Reconciliation 契约 | P3b |
| [oc_app/tests/check_task_join_persistence.py](../../oc_app/tests/check_task_join_persistence.py) | 用 `python3` 执行；OC 自有跨系统引用持久化 | P2b/P5 |
| [oc_app/tests/check_notebook_adapter.py](../../oc_app/tests/check_notebook_adapter.py) | 用 `python3` 执行；临时 native 文本树读写/移动/回收/capture | P2c/P4 |
| [ops/tests/selftest_host_cron.py](../../ops/tests/selftest_host_cron.py)、[selftest_deploy_plan.py](../../ops/tests/selftest_deploy_plan.py)、[selftest_startup_catalog.py](../../ops/tests/selftest_startup_catalog.py) | 用 `python3` 分别执行；调度/部署声明回归；声明扫描依赖 Git 元数据 | O1/P5 |

以上是起点，不是完整验收。真实迁移脚本与 selftest 不是一回事；不能将脚本的 `--apply`、`--activate`、`--adopt` 等写操作加入默认测试串。
执行全部测试前复核当前版本的临时路径和子进程调用，不继承真实服务凭证或开放外部写入。

### 11.3 必须新增/加强的证据

| 编号 | 门禁 | 验证方式 |
| --- | --- | --- |
| V01 | 单一 SQL 实现、唯一 migration 生命周期 | 静态扫描 + 各 host 临时 root 装配 + 缺库/版本不符反例 |
| V02 | 业务/Outbox 原子性与消息 fencing | 每个提交点故障注入，多 worker/过期 claim/重用 worker ID |
| V03 | 读写并发和 schema 安全 | 多进程 CAS、锁冲突、并发 migration、中断恢复、未知 schema 拒绝 |
| V04 | Account 权限和只读认证 | 真实只读挂载/权限/SQLite 版本 + WAL 生命周期 + 撤销实时性 |
| V05 | JSON/JSONL 导入等价和幂等 | 冻结源重复导入、源漂移、坏行、非空目标冲突、业务字段/聚合断言 |
| V06 | 文件安全和中央政策统一 | 路径/符号链接/并发 CAS、磁盘满、metadata 中断、跨入口 Desk 配额/trash |
| V07 | Usage event/cursor 可靠性 | 原子回滚、分页/重复/重启、fail-soft、不可重放来源缺口可见 |
| V08 | 真正可恢复且不误发副作用 | 远端取回/解密/空目标恢复、业务探针、投递/采集默认禁用 |
| V09 | Ops 不虚报成功 | 假命令失败/超时/缺产物、required 未配置、远端对象缺失、分级回执 |
| V10 | Provider 与公开契约不变 | owner 配置/依赖 diff 审查、mock API 契约、受控公开功能 smoke |
| V11 | 旧实现和路由退出 | 消费者扫描、旧根写入为零、缺新数据不 fallback、删除转发后全量回归 |

每项证据标明代码/schema/配置版本、环境、测试数据来源、命令、退出码、时间、失败和未执行项。
文档/静态校验、临时 SQLite 测试、真实挂载演练、远端备份和生产业务验证分层报告，不能互相替代。

## 12. 发布与 P5 防回潮

### 12.1 受影响运行进程必须使用同代实现

- [OC runtime](../../oc_app/runtime/compose.yaml)：API、information-delivery-worker、只读 architecture 全部验证；只改 OC 必需配置，不增加第三方私有 DB 连接。
- [OC 镜像定义](../../distribution/package/oc_app/Dockerfile)：当前源码主要 bind mount，新代码需要重启加载；只有依赖/打包改变才修改镜像定义。
- [Automation 镜像定义](../../automation/runtime/Dockerfile)：包含 Storage/OC/Hands 代码，共用机制改变需重建发布，即使 Dockerfile 文本未变。
- cron/CLI/长期采集器也需切到同代实现；不能只重启 API。维护窗口覆盖 bind-mounted 源码变化与进程内缓存，禁止旧新 writer 无计划混跑。
- 仅从 owner 源 Compose/配置生成运行栈；如果现有部署入口会广泛停止/替换 provider，需交付经评审的 OC 定向发布步骤，不能照搬全栈 clean-rebuild。
- 启动健康检查增加/复用 schema readiness，但请求路径不运行 migration、doctor 或递归备份；缺配置 fail closed。

### 12.2 边界门禁与退役清单

1. SQL 连接/PRAGMA/transaction mechanics 仅出现在认可的 Storage 后端与受控迁移/恢复工具；领域 adapter 允许保留 SQL 行映射，不把全部 SQL 字符串判成违规。
2. 运行 schema DDL 只来自显式迁移注册，不出现在 Repository 构造/普通连接/请求路径。
3. 业务不得自行读取 root env 拼路径；配置解析/部署/隔离测试是有 owner 的明确边界，不用泛目录 allowlist 隐藏新违规。
4. OC 文件写者通过统一能力，native/export/备份/测试例外列 owner、理由和范围；第三方 vendor 不因扫描而改源码。
5. 新增持久化数据需声明 authority、介质/资源、写者、敏感级别、迁移和恢复政策；不能又造“临时 JSON”永久主写。
6. 旧 env、import 转发、connection factory、JSON reader/writer、Project fallback、重复锁逐项记录退出证据；转发有消费者时不能提前删除。
7. 零调用证据、数据已迁移、恢复有效和观察期完成后，移除兼容代码；物理旧数据仍需单独删除批准。
8. 静态扫描要区分原有基线、测试/运维例外和新增违反项。既有 path boundary 曾有 denied/stale 项，逐项处理，不能宣称本轮新增检查已清空历史债务。

### 12.3 验收后的文档归位

实施验收后才更新 [当前 Storage 设计](../design/60-data/storage.md)、[数据权威](../design/60-data/authorities.md)、[storage/README.md](../../storage/README.md)和相关 owner/Ops runbook。
历史 [ADR 0113](../adr/0113-storage-custody-root-central-desk-and-managed-hermes-home.md) 保持决策档案，不重写成“当年已经完成本轮全部能力”。
本执行计划记录各阶段实际状态和证据；调研快照不冒充当前系统，生成索引遵循仓库文档工具，不手改生成区。

## 13. 总完成标准与开工交接

### 13.1 最终 DoD

**本地 DoD（生产目标另列，不能据本地全绿勾选下方生产项）**：

- [x] P0–O1、P5 SQL/FileOps 实现保留；单一机制/显式生命周期/owner 单主/文件政策已接线。
- [x] P5 静态边界与红例、去重串行全验证、source digest invalid 保护已实现。
- [x] 当前 README/设计/authority 与 CLI 模板已归位；未改历史 ADR 或 provider。
- [x] SSH增量前的完整 full 97/97、编辑器、177 Python AST/4 JSON/本地链接/diff 历史验收通过；见[最终状态证据](../evidence/oc-owned-storage-final-status-2026-09-10.md)。SSH新源码须整轮重跑，结果单列[网络证据](../evidence/oc-owned-storage-remote-git-2026-09-10.md)，生产项不据此放行。

**生产 DoD（以下仍全部待获准环境实测；原目标与决策保留）**：

- [ ] B01–B12 无回退：0 新增一级目录，0 本期 provider 内部改造，SQLite/native 路线未被暗中替换。
- [ ] 所有本期 SQL 消费者使用同一机制，schema 迁移显式，UoW 原子性与并发测试通过。
- [ ] Account/Schedule/Team/Usage 迁移等价、单主读写；只读认证/撤销与 cursor 正确。
- [ ] 文件写入复用一套基础实现，Desk 政策不被绕过，native 使用保留，旧新唯一内容完整。
- [ ] 兼容/旧 reader/writer/fallback 有退出证据，没有新增一层后把旧层永久留下。
- [ ] OC 恢复材料在真实远端，可取回/解密/空目标恢复；新格式切换后重新验证。
- [ ] Ops 独立运行/编排/汇总有效，required 缺口和 provider 未覆盖真实呈现，不声称全系统 checkpoint。
- [ ] 受影响 API/worker/CLI/cron/automation/architecture 发布完成，外部 API/客户端契约无意外变化。
- [ ] 回退策略、保留/删除批准、现状文档、门禁与观察证据齐全；未验证项不能写成完成。

### 13.2 第一批交接任务

以下保留原开工交接决策；本地实现已完成，下一步不是重做 P0，而是先获准生产输入并按最终状态中的生产顺序推进：

1. 更新 HEAD 差异，建立 OC 资源/写者/兼容退出清单；先用源码与夹具，生产元数据另获授权。
2. 核实备份覆盖差距，补隔离恢复测试；远端未配置时清楚标阻塞，不请求用户把 secret 发到聊天。
3. 输出 R02 所需最小 SQL/UoW/migration 契约及红例，以现有 Storage 为实现位置，不先创建通用框架。
4. 把 Account 只读挂载、Usage 不可重放来源、native 并发三个高风险验证作为早期 spike，可前移测试，不改变阶段的数据切换门。
5. 每完成一批，更新证据/退役清单，再推进下一批；任何生产写入、远端发布、删除或停服务都按明确授权窗口执行。

**尚待执行前填写**：实际资源/写者、容量与最低剩余空间、RPO/RTO、停写/观察时长、Git/LFS 远端和配额、密钥托管方式、准确版本/命令、回退责任人。
这些是生产放行条件，不影响当前设计成立，也不能由编写文档时编造默认值替代。
