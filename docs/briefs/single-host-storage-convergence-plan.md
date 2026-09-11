---
doc: brief
title: "OC 自有存储统一方案：补齐现有 Storage 与 Ops 备份编排"
status: draft
last_reconciled: "2026-09-10"
source_commit: "107ae63f9d94f3f84bdf40423efed60913d2baca"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# OC 自有存储统一方案

> **local-implemented / production-blocked（2026-09-11）**：P0–P5/O1 本地实现已落盘，
> [最终状态与验证](../evidence/oc-owned-storage-final-status-2026-09-10.md) 是当前执行记录。
> 下文保留原设计决策/生产待办，历史“当前/建议/尚未”按 source_commit 基线阅读，不冒充当前实现缺口。
> 现行事实见 [Storage 设计](../design/60-data/storage.md)与[数据权威](../design/60-data/authorities.md)。

具体会改哪些目录、adapter、装配与测试，见 [代码修改范围与实施批次](oc-owned-storage-change-scope.md)。
逐阶段任务、数据集导入/切换、验证门禁与回退程序，见 [详细执行计划](oc-owned-storage-execution-plan.md)。

**范围修订（2026-09-10）**：按用户最新决定，本期只统一 OC 自行定义和管理的存储。
此前“共享 PG、迁移 provider 数据库、全系统统一 checkpoint”不再是本期目标。
第三方自行管理的存储保持原样；各自备份/恢复流程可以不同，Ops 只组织调用与结果汇总。

**本次补充修订**：完成 [ADR 0113](../adr/0113-storage-custody-root-central-desk-and-managed-hermes-home.md) 已设立的 Storage 边界，
不是另建一套存储体系。**新增一级目录数为 0**；沿用现有 Catalog、Desk、安全文件访问、激活及备份/恢复实现，
把散落在 OC App/Hands 中的共用机制收回现有 [storage/](../../storage/)。下文明确保留其他讨论结论。

## 1. 架构结论

**本期目标：OC 自有 SQL 和文件访问统一实现；开源工具只通过公开使用接口接入；备份流程由各 owner 维护、Ops 集中编排。**

统一不是所有数据都变成 SQL，也不是整个系统只允许一个数据库引擎。
统一的是 OC 能控制的连接、事务、文件原语、配置、迁移与退役规则，不把第三方内部结构变成 OC 的依赖。

| 介质/类别 | 放什么 | 本期处理 |
| --- | --- | --- |
| OC SQL | OC 业务状态、身份权限、关联、计量、Outbox/Inbox | 一套连接/事务/迁移机制；本期建议沿用现有 SQLite 主库 |
| OC 文件 | Notebook、Memory、Project/Goal/Task 正文、Desk、OC 附件 | 一套文件 adapter；中央空间与明确的 native root |
| OC 配置/内容 Git | 人维护的源码、声明、正文版本 | 保留原生格式与同步；不为 Git 将机器状态永久留成多份 JSON |
| 灾备 Git / 可选 LFS | 各组件独立流程产出的真实恢复材料 | Ops 可复用发布/验证能力；不要求同一备份格式、仓库或时点 |
| 第三方存储 | Omnigent/Prefect 的 PG、Hermes SQLite/home、Happy PGlite 等 | 不迁引擎、不合实例、不改 schema/内部行为，不要求调用 OC Storage SDK |
| 缓存/派生数据 | OC 可重建的索引、构建输出、TTL cache | 明确容量和重建来源，通常不备份数据本体 |
| Secret/身份材料 | OC 与各工具的必要恢复凭证 | 既有安全注入不改变；备份按 owner 政策加密或重新签发 |

**本期不引入**：共享 PG 改造、MinIO、Redis、独立向量数据库、存储微服务、数据库 HA、分片、分布式事务。
不要求第三方增加快照接口、统一锁、OC SDK 或针对 OC 的补丁；它们保留原生行为是正常边界，不是待清除的例外。

### 1.1 已确认约束与明确假设

- 已确认：单机优先、OC 自有存储收敛、第三方仅通过最上层公开使用接口交互，不介入内部行为或深度绑定。
- 已确认：数据要备份到 Git；各组件管理/备份流程可不同，希望像启动一样由 Ops 集中组织。
- 合理默认：保留 Notebook/Obsidian、Agent 原生文件、Git/workspace 体验；现有代码已依赖它们。
- 未确认：实际数据规模、备份时长预算、可停写时段、RPO/RTO、Git/LFS 远端配额。
- 这些未知项影响调度/迁移窗口，不阻止确定目标架构；执行前必须测量并确认。
- 单机不等于单进程；API、worker、cron、Agent 仍然并发，事务、CAS、跨进程锁不能省略。

### 1.2 先统一实现，不把“换数据库引擎”作为前提

此前选择 PG 的主要理由之一是合并 provider 已有服务；移除这一范围后，不能继续以它作为 OC 必须迁 PG 的依据。
当前 OC 三套连接机制默认已经可使用同一 SQLite 文件；先集中连接、事务、迁移和机器状态，便能消除主要技术重复。
单机多进程仍要有 busy timeout、锁、CAS 和真正的事务，但这不自动意味着 SQLite 不够用。

因此本期建议 **沿用 SQLite + 本地文件**，不是用户已指定某引擎，也不是永久禁止 PG。
若后续实测容量、写竞争或查询需求需要迁移，再单独决定 OC 后端；不必同时调整任何 provider。
保留领域端口和基础设施边界，为以后替换留接缝，不提前长期维护双后端、双写或万能 SQL 方言层。

### 1.3 保留的决策基线

以下编号供执行和评审引用；不得把“补齐历史统一”解释为重开这些决策。

| 编号 | 保留结论 | 执行约束 |
| --- | --- | --- |
| B01 | 单机优先，不做复杂故障隔离 | 不增加 HA、分片、存储服务或分布式事务；保留多进程正确性 |
| B02 | 本期只统一 OC 自有数据 | OC 外部对象引用/策略纳入；第三方业务真相不复制进来 |
| B03 | 第三方保持内部自治 | 不改引擎、实例、schema、内部文件格式或运行行为；不新增私有耦合 |
| B04 | 本期建议 SQLite + 本地文件 | 原位收口，不以 PG/ORM 为前置；换后端以后按实测单独决定 |
| B05 | 按数据语义选择介质 | 机器业务状态归 SQL；Markdown/附件/人工声明保留适合的文件形态 |
| B06 | 保留 native 使用方式 | Notebook、Git、Obsidian、Agent 原生编辑不取消，明确能力限制 |
| B07 | 统一机制，不吞并领域 | 业务模型、Repository、表与迁移定义仍有领域 owner |
| B08 | 数据备份到 Git，必须有真实 payload | 可独立私有备份仓/可选 LFS；加密、远端取回验证和恢复演练分开 |
| B09 | 各 owner 独立备份/恢复，Ops 集中编排 | 不强制同格式、同仓、同频率或全系统 checkpoint |
| B10 | 先保护数据再切换，终态单主 | 不长期双写/隐式 fallback，不自动删旧数据；新写入后不能靠旧快照无损回滚 |
| B11 | 外围/客户端保持合理生命周期 | budget/spool/离线安装状态不强迫依赖中心库；它们不是可随意丢弃的缓存 |
| B12 | 继承已有 Storage，不增一级目录 | 新能力进入现有基础模块；临时兼容必须有退出条件，不留下第二套实现 |

RPO/RTO、窗口、容量、远端配额仍未确定，执行前核实；本次文档更新不代表已批准生产操作。

## 2. 范围按数据所有权划分，而不是按目录划分

| 数据所有权 | 示例 | 本期边界 |
| --- | --- | --- |
| OC 自定义业务事实 | Goal/Project、Account、Team、Audit、Information、Schedule ownership | 纳入 SQL/文件能力统一与历史迁移 |
| OC 对外部对象的引用/策略 | Task-session binding、Automation policy、Hands host link | 仍是 OC 自有数据；纳入，不复制外部对象的完整生命周期 |
| 用户/OC 的通用内容 | Notebook Markdown、Memory、项目文档、Desk 文件 | 纳入 OC 写入实现和寻址统一；保留公开文件格式、编辑器与 Git 体验 |
| 第三方自己定义和管理的数据 | Prefect run、Kanboard task、Omnigent session、Hermes 原生 home/DB | 不迁移、不重构；日常访问只走公开 API/CLI/产品支持的使用接口 |
| OC 编写的外围运行状态 | resource-agent budget/receipt、inbound spool、connector cursor | 先确认 owner 与部署生命周期；即使是 OC 代码，也不强迫独立进程依赖中心库 |
| 客户端离线状态 | 安装事务、待上传 outbox、client credential index | 保持本地；可复用轻量文件原语，不集中到服务器数据库 |

判断标准是：**谁定义格式和语义、谁负责主写和升级、是否属于公开互操作格式**。
位于 provider 目录不必然归第三方；位于 OC storage root 也不代表允许 OC 读取第三方私有表。
Notebook Markdown 可经公开文件格式交互，不因此接管 Obsidian/SilverBullet 的私有内部状态。

### 2.1 第三方的明确非目标

1. Omnigent 和 Prefect 保持各自现有 PG 服务/连接/版本管理；不为了实例数好看而合并。
2. Kanboard、n8n 不因“支持 PG”就被要求换后端；Hermes/Happy 保留原生 SQLite/PGlite/文件。
3. 不让 OC runtime 直连第三方数据库、不依赖私有表/文件、不插入 trigger、不用双向同步复制业务真相。
4. 不以本次收敛为由改第三方迁移、事务、锁、目录约定或内部运行行为，不维护为此产生的 fork。
5. 不自动迁卷、改内部配置或删除第三方旧数据；已有集成中若发现私有耦合，单列问题，不能借机扩大本期改造。

因此第三方更换内部引擎，只要公开使用接口保持兼容，OC 业务代码不应跟着改变。
运维备份 recipe 可能需要随官方版本更新，但这种有限的运维依赖不得进入 OC 业务读写路径。

### 2.2 允许的管理接入

保持既有官方部署方式与公开健康/使用接口。备份优先调用产品提供的导出/备份命令或官方运维流程。
若没有顶层备份接口，由该组件 owner 定义经过核验的原生备份 runbook，例如数据库原生工具与受支持的卷快照；Ops 只调用，不理解私有表。
无法形成可靠流程的项标记为未覆盖/人工操作，而不是通过修改上游来勉强接入；也不谎称已完整备份。
第三方备份接入可逐项开展，不能成为 OC 自有存储重构必须等待的前置工程。

## 3. 统一封装：扩展已有 storage，而不是再盖一层空壳

历史统一的主实现就在已有 [storage/](../../storage/)，决策来源是 2026-08-11 的 ADR 0113。
它已经具备真实读写与恢复能力，不能把整个包误称为“只有路径的空壳”；尚未完成的是部分调用者和通用机制的收口。
历史 ADR 说明职责来源，现状仍以 [Storage 设计](../design/60-data/storage.md)及当前源码为准，不恢复已变化的旧目录/业务模型。

| 历史已有成果 | 本期继承方式 |
| --- | --- |
| [storage/api.py](../../storage/api.py)、[storage/core/layout.yaml](../../storage/core/layout.yaml)、[storage/model.py](../../storage/model.py) | 保留 store ID、scope、custody、backend/recovery 的正交分类，在其上补实际能力工厂 |
| [storage/adapters/filesystem.py](../../storage/adapters/filesystem.py)、[storage/desk.py](../../storage/desk.py) | 复用安全边界和真实文件能力；让其他 OC 写者遵循同一协议，不从零重写 Desk |
| [storage/activation.py](../../storage/activation.py)、[storage/validation.py](../../storage/validation.py) | 延续显式激活和校验；schema 版本、数据导入 receipt 与 layout 激活各司其职 |
| [storage/sqlite_backup.py](../../storage/sqlite_backup.py)、[storage/snapshot.py](../../storage/snapshot.py) | 复用备份 API、hash 校验、空目标恢复；补 OC 数据覆盖与编排，不另造备份引擎 |
| [storage/storage-ops/](../../storage/storage-ops/) | 扩展已有 OC 校验/迁移/恢复工具；provider migration 不因此重跑 |

代码包 [storage/](../../storage/) 不等于运行数据根 `OC_STORAGE_ROOT`，增加代码能力不要求搬动物理数据。
基础设施集中于现有 Storage 包，领域模型和 Repository 留在各业务模块；公共入口沿用 `storage` / `storage.api`，
禁止新建一个平行 Storage facade、第二套 Catalog 或让底层反向导入业务模块。

### 3.1 依赖结构

OC 业务用例 → 领域 Repository/文本能力端口 → 统一存储运行时 → SQLite / 本地文件 adapter。
OC 对外部能力的调用 → provider adapter → 公开 API/CLI；这条路径不经过 OC 存储层去访问外部数据。
Ops → 各 owner 的备份/恢复入口；这是独立的运维路径。

建议用 `StorageRuntime` 表达每个进程从同一配置构造的装配对象，不是全局可变 singleton，也不是新服务。
它只组合已有 Catalog 与有限 SQL/文件能力，不复制它们的实现，不预先造通用查询 DSL：

| 能力 | 应统一的实现 | 不应吸入的职责 |
| --- | --- | --- |
| Catalog / Resources | OC store ID、数据库/文件根、能力、敏感级别、备份 owner、迁移政策 | 第三方私有 schema、业务真相、secret value |
| Relational | 连接工厂、transaction/UoW、迁移执行、冲突/重试分类、健康 | 各领域 aggregate 模型、provider 私有 schema |
| Files | 安全边界、流式读写、stat/list、内容 hash、条件替换、持久化保证 | Notebook 分类规则、Project 六文种等业务语义 |
| Text facade | 在文件能力之上的文本读取、append、heading edit、统一 CAS | 假装对象存储有任意 POSIX 编辑能力 |
| Messaging 的持久化接缝 | 向现有消息 adapter 提供可加入业务 UoW 的 SQL 能力 | Outbox/Inbox 模型、投递、claim/lease/fencing 仍归 OC messaging；不搬入 Storage 或在事务中发送 HTTP |
| OC Recovery primitives | SQLite backup、OC 文件快照/校验、恢复到空目标 | 全部 provider 的编排与内部备份逻辑；总入口归 Ops |

优先复用现有 SQLite 和文件能力，不因为设计了接口就安装 PG driver 或新 ORM。
表与迁移定义由领域 owner 维护、OC 用一套确定顺序和版本记录的 migration runner 执行。
如实现阶段确需成熟 SQL/migration 工具，按实际复杂度评估 SQLAlchemy Core/Alembic；不是本期预设必选依赖。
当前 contract tests 证明实际 SQLite 语义；未来增加 PG 时须在真实目标后端补测，不能提前宣称已经支持。

具体依赖：Storage 只定义通用机制/契约；领域提供 schema/迁移与行映射；bootstrap 显式注册并排序这些贡献。
现有 Object DB 中集中放置的 DDL 可以先保留声明位置，先拆 mechanics；不为目录整齐同时搬完全部表定义。
已有库先核验 schema，再登记兼容基线；不能仅因 `CREATE TABLE IF NOT EXISTS` 成功就认为历史结构正确。
独立 migration ledger 记录版本/checksum/结果，不盲目改写历史 `user_version`，不删除未知表。

### 3.2 Catalog 与实际访问能力一起收口

当前 [model](../../storage/model.py)只认识 SQLite/filesystem，正好覆盖本期建议介质，但 `Location` 只返回 Path，尚未统一实际操作。
本期应在现有 Catalog 基础上收口 OC 配置与工厂，不建设一套全第三方存储控制面：

- `store_id`：稳定逻辑数据身份；领域引用不存宿主机绝对路径。
- 数据库/文件后端引用：指向 OC 主库、本地文件后端或 external native root，避免各 Repository 自行定位。
- 物理资源身份：一个实际数据库/目录可服务多个 OC store，容量与备份不能重复计。
- `capabilities`：transaction、CAS、native-path、stream 等；不支持就明确拒绝。
- `owner`、`classification`、`secret_policy`、备份/恢复 recipe 引用。
- OC 写者、迁移状态、legacy 退出条件；Ops 作业引用既有部署 unit，不复制第二套服务注册表。

OC SQL 通过连接/UoW 工厂访问，受管文件通过文件能力访问；只有明确的 native 契约直接返回路径。
Notebook 外部 Vault 可以登记但不必搬家。现有 provider custody 声明可以保留为部署记录，不升级成可读其私有数据的访问句柄。
Provider 的备份资源清单由其 owner/运维流程维护，Ops 通过 unit/recipe 引用关联，不强塞进 OC 的业务文件/SQL API。

### 3.3 统一装配与配置

[ApplicationServices](../../oc_app/bootstrap/services.py)只从显式注入的存储运行时构造 Repository。
模块不能同时一半使用注入 Catalog、一半读 module-level environment。
生产配置 fail closed；test override 只在测试构造入口启用，不靠“test-only”注释。
所有 OC host/worker/CLI 使用同一配置解析；第三方配置和部署方式保持不变，不反向依赖 OC 私有表。
冷装配不打开/创建业务 DB、不迁移 schema、不访问业务文件或网络；已有 Catalog 读取布局声明属于允许的配置 I/O，不能声称完全无磁盘 I/O。
这是本期统一后的生命周期合同；现有消息 store 的构造会建表，必须改掉，不能把目标描述成全仓当前已满足。
schema 迁移由显式初始化/升级步骤串行执行；服务启动只校验版本与打开所需能力，缺库/版本不兼容时 fail closed。
只读进程只获取只读连接，不执行 DDL/WAL 模式切换、不创建目录；Account 迁 SQL 必须验证 `oc-architecture` 的只读挂载，不能扩大权限绕过。

### 3.4 事务必须真正覆盖业务用例

优先修复 [Information queue_delivery](../../oc_app/modules/information/application/service.py#L145-L161)：
事件状态变更与 Outbox append 使用同一个 UoW 提交；第二步失败则两者都回滚。
Worker 在事务提交后发送；保持 at-least-once、租约、fencing 和幂等，不承诺外部服务 exactly-once。
usage event 与采集 cursor 也应在同一事务内提交或有可靠去重键。

SQL 与文件不能靠 UoW 名字获得跨介质事务：

- 对受管附件，先写 staging/不可变对象并校验、持久化，再事务提交引用；失败留下的无引用对象延迟清理。
- 业务读取只认已提交引用；替换以新版本切换引用，清理由保留策略和引用检查决定。
- 对人直接编辑的 Markdown，正文仍是文件 authority；SQL 中的搜索/摘要应标为可重建投影，不能制造隐式双主。

### 3.5 一套文件实现，但保留 native 文件契约

合并现有 `atomic_file`、`DirectoryBoundary`、`ContextTree`、Desk、Memory/Notebook 的基础机制，不降低现有路径安全、权限、CAS、fsync 或流式能力。
Desk 配额/trash 可留在高层服务，但所有中央写者遵循同一政策与互斥协议；Project 不再绕一条不同锁路径写同一个 Desk 文档。
先完成新旧 ETag/CAS 兼容与并发测试，再替换各自临时文件写法。

直接编辑器/Agent 不天然遵循 OC 锁：必须明确两种情况。
受管文件的写入走统一接口；允许原生编辑的树按 native contract 暴露，不能承诺“OC 锁能锁住任意外部进程”。
对后者，稳定备份需暂停已知外部写者、使用支持的文件系统快照，或明确标记为降级一致性；不得把不完整快照标为完整灾备。

将来文件迁对象存储，只替换支持对象语义的数据集。Notebook、Git worktree、程序要求的本地目录可能仍需本地 materialization/sync；不能承诺全系统换 S3 只改配置。

### 3.6 收口必须带旧实现退出，不以新增类数量验收

| 当前分散点 | 终态 | 可暂留什么 |
| --- | --- | --- |
| [oc_app/platform/persistence/object_db.py](../../oc_app/platform/persistence/object_db.py) 的连接/事务/初始化 | 连接与事务委托 Storage，初始化进入唯一 migration 生命周期 | schema 声明、短期 import 转发；不得保留独立 connect/PRAGMA/建表分支 |
| [hands/control/adapters/persistence.py](../../hands/control/adapters/persistence.py) | 同一工厂；Hands 保有表与 Repository 所有权 | 表贡献或迁移适配，不保留另一套 mechanics |
| [oc_app/platform/messaging/sqlite_store.py](../../oc_app/platform/messaging/sqlite_store.py) | 消息 adapter 保留，连接/初始化/事务复用 Storage | 消息模型与投递逻辑，不再私自建立不受 UoW 控制的连接 |
| 旧 atomic_file（已退役，见 [FileStore](../../storage/files.py)） | 通用锁/原子持久化收回 Storage | 零消费者转发不再保留 |
| [oc_app/platform/context_storage.py](../../oc_app/platform/context_storage.py) | 文本语义可保留，路径安全/锁/CAS/持久化委托 Storage | 必要的业务兼容 facade，不保留第二套临时文件和锁协议 |
| 各领域 JSON/文本 adapter | SQL 状态或共用文件能力 | 领域序列化/查询/文本语义，不保留历史后端自动 fallback |

每条临时转发/旧环境变量/旧 reader 都登记 owner、消费者、切换批次、删除条件和测试。
新路由缺数据时不得自动读旧路由；唯一内容迁移后旧介质只作只读隔离与恢复材料。
终态保留多个业务 Repository 是正常分工，保留多个通用驱动实现才是未完成；扫描规则必须区分两者。

## 4. 各数据集的明确去向

| 当前数据 | 本期终态 | 迁移注意事项 |
| --- | --- | --- |
| Object DB + Hands + Outbox/Inbox | 统一 OC SQL，建议沿用现有 SQLite 主库 | 不再三套 connection/init；保留 ID、revision、时间和幂等键；legacy 表核实后处理 |
| Account 用户/邀请/权限/credential digest | OC SQL | 不导出明文 token；保留 hash 算法、撤销/权限语义、唯一性 |
| Device authorization | OC SQL 短 TTL 状态 | 仅为复用机制，不要求跨灾难恢复一次性授权 |
| Schedule ownership | OC SQL | 不改变 Hermes cron/job 数据权威或存储 |
| Team draft/ops/acquisition/learning 元数据 | OC SQL | 先识别 active Draft 路径与 legacy 映射，清点唯一数据 |
| Team suggestions/taskset 状态 | 机器状态 SQL；正文/技能文件保留 | provider 必须读 JSON 时生成只读导出，并声明可重建，不维持双主 |
| Usage ledger + OC collectors cursor | OC SQL 事件与 cursor | 去重与游标原子更新；JSONL 只作导出/兼容期输入；不迁第三方自己的游标 |
| Project registry/about/人工声明 | 配置/seed 与正文分类 | SQL runtime 不受旧声明隐式覆盖；单向显式导入，退役无人使用的重复表示 |
| Project/Goal/Task 文档、Memory | 统一文件能力 | 文本原样保留；新旧路径 diff/hash/引用校验后停旧 reader |
| Desk、OC 二进制附件/产物 | 中央文件命名空间/对象区 | 内容与 metadata/引用一致；第三方产物不吸入此区制造第二真相 |
| Notebook、project-git | 登记的 native 文件树 | 保留 Git/Obsidian/Agent；同步与灾备分开，不强行套中央目录 |
| Hermes 原生 home/state | 原样保留，由工具自行管理 | 只通过公开使用接口交互；备份按其 owner recipe |
| OC resource-agent budget/spool | 先保持独立进程的本地格式 | 归属明确后可复用 OC 轻量原语，不为集中存储增加运行依赖 |
| Omnigent/Prefect/Kanboard/n8n/Happy | 各自现有数据库、文件、实例不变 | 无本期存储迁移；备份/恢复独立，可被 Ops 调用 |
| Client installation/outbox/credentials | 客户端本地存储 | 不能让离线安装工具依赖中心 PG；加密归档或可审计重新签发 |
| Cache/index/build output | 有界本地缓存与重建流程 | 事件游标、pending 队列、限额预算不能误分到此类 |

## 5. 物理布局原则：先纳管，再搬家

本期首先统一 OC 资源 ID、配置和 adapter，保持现有实际位置，减少一次变更多个变量。
OC 自有 live storage 可按以下**逻辑分区**治理，具体目录命名在运行态核验后确定：

1. **database data**：OC 主库；仅统一 SQL adapter 访问，不把 live DB/WAL 直接交给 Git 扫描。
2. **documents / objects**：OC 文本与大对象；按内容归属分组，不按调用 API 重复存一份。
3. **external native roots**：Notebook Vault、项目 workspace；客户端仍属本机生命周期，不为目录美观强迁。
4. **cache / derived / temporary / logs**：明确 TTL、容量与重建来源；日志按诊断/审计价值另设保留。
5. **migration quarantine**：OC 只读旧数据、映射表、迁移 receipt；不再参与正常 fallback。

第三方 home、数据卷、数据库位置不因这份布局迁动。部署记录可引用它们，但这不授予 OC 业务代码访问私有数据的能力。
灾备 staging 与备份工作树建议独立于 live root，防止递归收集；统一发布只处理各 job 显式输出的材料，不扫描整台机器。
现有脚本若在 live root 内产备份，先记录并排除递归，不在本期擅自修改第三方的目录约定。
备份仍在同机时不算离机；不得将真实数据/secret 提交到代码 master 或 Ops 源码目录。

## 6. Ops 集中编排，各组件保持自己的备份与恢复

### 6.1 沿用现有 Ops 的 owner-fragment 模式

[Ops 职责](../../ops/README.md)已经明确“是 conductor，不是组件 owner”；
[environment](../../ops/environments/core.yaml)选择各 owner 的运行 fragment，
[generator](../../ops/generate_runtime.py)负责合并和投影，
[recovery 入口](../../ops/recovery/README.md)负责恢复顺序。
备份沿用相同边界，不另建服务注册中心，也不把第三方内部逻辑搬到 OC Storage 包。

目标结构：**各 owner 声明备份/恢复 recipe → Ops 选择环境与作业 → 调用原有流程 → 汇总结果与告警**。
脚本和格式知识仍在各 owner 目录；统一入口/计划/调度/状态查询集中到 Ops 的 recovery 职责。
“集中”是操作入口集中，不是必须把所有脚本、备份数据或数据库搬进同一个目录。
当前只有分散工具与恢复说明，这套 job 编排仍待实现，不能描述为已有 CLI。

| 组件 | 自己负责 | Ops 只负责 |
| --- | --- | --- |
| OC 数据 | SQLite backup、OC 文件/引用、迁移版本、恢复校验 | 选择并调用 OC job，记录覆盖范围与结果 |
| Omnigent | 自己的数据库/附件备份格式和恢复 runbook | 调用其 owner 入口，不读取或转换私有表 |
| Prefect / Kanboard 等 | 官方支持的管理/导出/数据库备份流程 | 按启用状态登记作业；缺流程项显示未接入 |
| Hermes / Happy 等 | 原生数据和所需身份材料的恢复方法 | 调用经过核验的流程，不修改引擎、锁或 schema |
| Notebook / native Git | 内容备份、refs 与未提交内容策略 | 与双向同步区分调度，不把同步成功冒充灾备成功 |

### 6.2 最小 job 合同，不统一内部实现

每个 job 只需描述：稳定 job ID、既有部署 unit/owner、受信任的命令/runbook 引用、启用条件、调度、互斥/超时、secret 引用、产物位置、verify/restore 入口和预期覆盖范围。
不用要求上游返回统一 JSON；必要时由 owner 的薄 wrapper 转换退出码和产物信息，不能为了回执改上游实现。
Ops 不解析备份里的业务表或替 owner 推断哪些私有文件可丢弃。

回执至少区分：`exported`、`published`、`verified`、`failed`、`not-configured`，记录每项自己的捕获时点、格式/版本、验证等级与恢复说明。
`published` 仅代表上传流程成功；只有远端真实 payload 取回并校验后才能标记远端验证通过。真实恢复演练另记结果，不能由上传状态推断。
Checksum 通过、远端 payload 可取回、真实恢复演练是不同等级，不压成一个含糊绿灯。
同次 Ops 运行的 `run_id` 只是执行批次，**不是全系统事务时间点**。
失败项单独报告；无依赖的 job 可以继续，汇总结果明确 partial/failed，不能让一个成功作业遮蔽其余失败。

不强求不同 provider 同时暂停、同一个 checkpoint 或全有全无。
每个 owner 只保证并声明自己流程支持的一致性；需要停服务的 job 必须显式申请维护窗口，Ops 不为凑一致时间点自动停全栈。
OC 自有 DB+文件如果存在必须同点恢复的引用，由 OC job 协调 OC 写者，不把要求传给所有第三方。
保留现有独立调度可渐进接入；切换到 Ops 调度时核对旧 cron，避免两条备份任务重叠执行。

### 6.3 Git 是恢复材料的去向，不决定备份格式

用户“数据备份到 Git”的要求仍保留：各 job 可输出 SQLite 快照、官方 dump、文件归档或 Git bundle，再按自己的政策发布到独立私有备份仓。
可以共用加密/发布/校验能力，也可以保留各自仓库和发布流程；Ops 汇总真实远端位置，不要求所有工具同仓、同格式。
**Git 或其 LFS 远端必须有 payload，不能只在 Git 放 manifest 而将 dump 留在原机器。**

- OC SQLite 用 backup API，不直接 copy 正在写的 DB/WAL；受管文件保存内容、必要权限/空目录/引用与 hash。
- 嵌套 Git repo 要保留需要的 refs/bundle、dirty/untracked 内容及 LFS/submodule 依赖，不能只备份外层 gitlink。
- Notebook 双向同步不变，但灾备流程不能 pull/rebase 回 live 文件树。
- 私密正文、身份材料、数据库 dump 按敏感级别先加密再入 Git；可采用 age 公钥加密，私钥另行保管。
- 大产物可选 Git LFS；它有独立远端对象与配额，不是假装普通 Git 可无限保存大文件。未确定 LFS 前不预设其已可用。
- 超出远端大小/配额时明确失败或待接入，不能静默跳过后标记完整。
- 发布后验证远端实际材料可取得；使用 LFS 时还必须拉取对象再验 hash，不能仅检查 HEAD/pointer。
- 代码仓/Ops 只存 recipe 和脱敏配置，不存真实数据、secret 或个人 home；这与现有 Ops 禁止事项保持一致。

### 6.4 各自恢复，Ops 组织顺序与核验

恢复不是把 backup 命令倒过来执行，也不能默认一键覆盖线上。每个 owner 提供自己的目标版本、前置条件、恢复命令与验收流程。
优先在空目录/新实例中演练；对线上目标的覆盖、停服务和凭证处置必须显式确认。
Ops 只按已声明的依赖组织顺序、收集结果；通过公开 API/CLI 验证第三方能用，不查其私有表来替代产品验收。

独立备份可能处于不同时间点；不能承诺任意拼接即可无损恢复整机。
OC 恢复后先暂停自动投递，经公开接口核对外部 ID、任务/运行状态和在途副作用；悬空引用显示待对账，不自动重建/重放外部操作。
旧 Account 备份可能恢复已撤销的凭证，需检查吊销/轮换；预算、spool、usage cursor 不能按缓存随意丢弃。
若将来确需跨系统同点恢复，另行设计并批准，不由这次 Ops 集中入口暗中扩展范围。

### 6.5 简单、独立的调度与保留

OC 可先评估每日完整备份、升级前备份及定期空环境恢复演练；文本同步可更频繁，其他组件各定频率。
RPO/RTO、保留期与容量在实测后确认，不把统一入口解释为统一频率或统一恢复保证。
Git 删除文件不回收历史，LFS 删除 pointer 也不自动回收对象；清理/轮转不能未经批准强推重写历史。
监控各 job 的产物增长与上传时间；随机加密的大整库归档可能每次都是新对象。
定期实际解密并恢复，不能以 checksum 正确代替密钥可用与业务可恢复证明。

## 7. 实施阶段与验收门槛

| 阶段 | 工作 | 退出条件 |
| --- | --- | --- |
| P0：OC 边界/运行基线 | 核实 OC 数据归属、实际路径、写者、容量、旧新唯一数据；第三方仅记录集成/运维边界 | OC 迁移清单与不迁清单明确，不以 provider schema 审计为前置 |
| P1：OC 可恢复基线 | 复用 OC SQLite/file backup，补必要引用和原生正文覆盖，验证远端材料 | OC 空环境恢复通过；不等待全部 provider 实现同一种备份 |
| P2：原位收口 | 统一 composition、SQLite connection/UoW、文件原语、错误/CAS；修事件+Outbox | OC 数据位置先不变；并发/失败测试通过；第三方运行配置不动 |
| P3：OC 状态归并 | Account、Team、ownership、usage/cursor 等机器状态按批迁入 OC SQL | ID/hash/行数/权限/消息校验通过；单主写，无长期 JSON/SQL 双主 |
| P4：OC 历史退役 | 文本/native 归类与 legacy 唯一数据迁移；移除 OC fallback、旧 env/adapter | 原有能力保持；旧数据只读隔离，批准后才删；不退役第三方实例 |
| O1：Ops 编排，可并行 | 复用部署 unit/owner；先接 OC 和已有可用脚本，再逐项接入其他组件 | 可单独运行各 job、汇总成功/失败/未覆盖、避免重复 cron；不要求统一格式 |
| P5：防回潮 | OC driver/env/path/DDL 边界、契约测试、恢复演练；外部调用遵守公开接口 | 门禁不修改第三方代码；OC 新增持久化有归属、机制和恢复方式 |

本期不安排共享 PG、provider 换库或卷迁移。OC 自有数据按批次“备份 → 必要停写 → 转换 → 校验 → 切单主 → 观察”，不先建 CDC/双写平台。
切换后回退必须处理新写入，不能直接用旧快照承诺无损回滚。
Ops 编排先以最小命令包装和状态汇总落地，不建设重型备份插件平台；如需调整部署仍改源声明，不手改 [生成栈](../../ops/compose/stack.yml)。

### 7.1 不可省略的测试

- UoW 中 event 保存失败不得留下 Outbox；重复发送、lease 到期、旧 worker fencing。
- OC 多进程并发写、CAS 冲突、唯一约束/外键、崩溃中断、时间与排序保持。
- 文件路径越界、symlink、权限、stream 大文件、磁盘满、fsync/replace 中断、配额与 trash。
- Account hash/权限/撤销迁移；OC usage cursor 与事件同进同退；外围 budget/spool 不被误当缓存。
- 新旧文件缺失/重复/冲突、逻辑引用映射、native 编辑并发；不静默挑一个版本覆盖另一个。
- Ops job 互斥、超时、独立失败、缺产物/远端对象、错误密钥、required job 未配置的真实状态。
- OC 空库/空目录恢复 + 业务回归；第三方由 owner 的恢复流程与公开功能探针验收。
- 本次改动不变更第三方引擎/实例/内部配置，不新增 OC runtime 对其私有表/文件的读取。

## 8. 完成的定义与本轮交付边界

本期完成不是“多了一个 StorageRuntime 类”，而是以下结果同时成立：

0. 不新增一级目录，复用历史 Storage 成果；分散 mechanics 和临时兼容按清单退出，没有平行实现。
1. OC 自有关系数据共用连接/UoW/migration，机器状态不再散落多套独立文件 Repository；领域接口仍保留。
2. OC 文件写入共用底层实现和配置，Notebook/native 编辑能力不被破坏；统一不等于全部正文进数据库。
3. 本期范围内 OC 数据可恢复、旧 reader/writer/fallback 正式退役，不永久双写双读。
4. 第三方引擎、实例、schema、迁移与内部行为不因本次重构改变；日常交互只走公开使用接口。
5. Ops 可逐项编排 owner 自有备份流程，准确展示覆盖/失败/恢复验证等级；实际 payload 在所声明远端，而非只保存 manifest。
6. Ops 批次不被误称为全系统一致 checkpoint；各工具独立恢复，跨系统引用通过公开接口对账。
7. 将来换 OC 后端主要影响 OC adapter/配置/迁移，不要求第三方跟着改；本期未实现的后端不宣称已经兼容。

本轮仅更新设计/范围并编写详细执行文档；前几轮的代码/部署声明盘点与隔离自测作为历史依据，不是本轮重新执行的结果。
未修改运行代码，未连接生产实例，未建立备份远端，未执行生产迁移或删除。
下一步从 **P0 + P1** 开始，随后原位统一 OC 基础设施；Ops 备份入口可并行渐进接入，不以第三方内部改造为前提。
历史自测结果不是本次设计修订后的全量测试；执行状态与放行证据按 [详细执行计划](oc-owned-storage-execution-plan.md) 逐批登记。
