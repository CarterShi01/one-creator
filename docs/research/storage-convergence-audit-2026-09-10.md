---
doc: research
title: "OC 存储收敛：代码初审、重构边界与待确认决策"
status: draft
last_reconciled: "2026-09-10"
source_commit: "107ae63f9d94f3f84bdf40423efed60913d2baca"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# OC 存储收敛：代码初审、重构边界与待确认决策

> 调研快照，不是已批准的架构决策，也不是生产实例审计。现行设计仍见
> [数据权威](../design/60-data/authorities.md)与 [Storage 设计](../design/60-data/storage.md)。
> 本次只同步代码、读取实现、执行静态检查和隔离自测；未读取凭证文件、连接线上服务、迁移或删除业务数据。

**后续进展（同日，按最新范围）**：用户已明确单机优先、数据备份到 Git、暂不做复杂故障隔离；本期只统一 OC 自有存储，不迁移/合并第三方自有存储，不改变其内部行为。
各组件保留自己的管理和备份流程，Ops 可集中编排。下文评估 provider 合库等内容仅保留为早期研究，不是本期执行要求。
补充后的 [完整代码盘点](storage-inventory-2026-09-10.md)与
[单机目标方案](../briefs/single-host-storage-convergence-plan.md)是继续阅读入口；本页保留为第一轮初审快照，以下“待确认/建议方向”不代表仍需重复询问已确认约束。

## 1. 目标与判断口径

目标：消除历次升级积累的重复存储实现、重复配置和不必要的服务实例，使以后替换后端主要修改基础设施适配器、装配配置与迁移程序，而不需要逐个改业务用例。

必须分别核算四类数量，不能混为一谈：

1. **业务数据集**：Project、Account、消息、文档等；不同领域 Repository 合理存在。
2. **物理存储**：数据库、目录、bucket、volume；多个 Repository 不等于多份数据。
3. **服务实例**：数据库进程/集群；同一集群可服务多个独立数据库，但共用故障域。
4. **技术实现**：连接、事务、锁、原子写、序列化、重试、备份；这是优先消除重复的对象。

统一入口不等于统一业务模型；共享实例不等于共享表；位于同一根目录不等于同一套可替换存储抽象。

### 已确认的主要发现

- `StorageCatalog` 已经统一了一部分寻址、scope 和 custody 声明，但主要产物仍是本地 `Path`，不是可替换的后端访问句柄。
- 当前 layout v2 有 **32 个 store 声明**，不代表运行了 32 个服务，也不证明每个声明仍被主流程使用。
- Object DB、Hands identity links、Outbox/Inbox 有 **三套 SQLite 连接实现**，正常装配下都可指向 `oc.object-db`。
- 文件型状态的锁、原子替换、错误处理和版本比较分散实现；有些已经共用地址，却没有共用写入协议。
- 存在 Catalog 外路径与旧位置读取回退；因此只收口新写入不能完成历史收敛。
- Compose 声明至少两个独立 PostgreSQL 服务：Omnigent 与 Prefect。是否需要合并，必须再核实实际部署、版本需求和故障隔离要求。

## 2. 当前存储版图

下表中的“使用”指在当前源码/装配中有证据，不代表已经核实线上开启状态。默认物理位置由
[Catalog 声明](../../storage/core/layout.yaml)决定；环境覆盖可能改变实际落点。

| 数据/场景 | 当前介质与封装 | 代码依据与收敛判断 |
| --- | --- | --- |
| Goal、Area、Focus、Project、成员、Intent、Adoption、Workspace、Knowledge promotion | 共享 SQLite，领域 `ObjectDb*Repository` | [装配](../../oc_app/bootstrap/services.py#L145-L173)、[共享 schema](../../oc_app/platform/persistence/object_db.py#L25-L362)。保留领域接口，统一底层驱动与迁移。 |
| Audit receipt、Information timeline、Founder signal | 同一 Object DB 中的记录、事件、通知表 | [装配](../../oc_app/bootstrap/services.py#L244-L283)。属于不同业务事实，不是因为都含 JSON 就能合并为同一业务表。 |
| 自动化策略、Task ↔ Prefect ↔ Session 关联 | 同一 Object DB，Automation 与 TaskSession Repository | [关联表及控制表](../../oc_app/platform/persistence/object_db.py#L208-L318)。只持有 OC 的策略和引用，不复制外部生命周期。 |
| Hands Host ↔ Machine 身份关联 | `hand_host_link`，独立 SQLite mechanics，仍定位 `oc.object-db` | [Hands 持久化](../../hands/control/adapters/persistence.py#L17-L67)。技术重复的明确候选。 |
| 信息投递 Outbox、幂等 Inbox | `SqliteMessageStore` 自建表和连接；默认复用 Object DB 路径 | [惰性适配器](../../oc_app/modules/information/adapters/outbox.py#L12-L26)、[消息实现](../../oc_app/platform/messaging/sqlite_store.py#L13-L149)。需要统一事务参与方式。 |
| 用户、邀请、权限、凭证摘要 | Catalog 中的 `platform.users`、`platform.credentials`；JSON 文件 | [Users](../../oc_app/modules/account/adapters/users.py#L103-L181)、[Credentials](../../oc_app/modules/account/adapters/credentials.py#L52-L101)。当前不是 Object DB 用户表；应评估迁入结构化后端。 |
| 设备授权短期状态 | `platform.device-authorizations`；JSON，业务 TTL 为 10 分钟 | [设备授权](../../oc_app/modules/account/adapters/device_authorizations.py#L28-L107)。有效期与物理清理是不同问题。 |
| Schedule job 所有权 | `platform.ownership`；OC JSON side table | [Ownership](../../oc_app/modules/schedule/adapters/ownership.py#L1-L92)。Job 本身仍归 Hermes，不要把两者误判为重复。 |
| Team 草稿 | `JsonDraftRepository`；在 storage root 下自行拼接 system 子目录 | [Draft](../../oc_app/modules/team/adapters/filesystem.py#L10-L26)。未按 store id 寻址，优先纳管。 |
| Team Ops、acquisition、learning | `team.operations` 下 JSON 文件；多套 Repository | [Ops](../../oc_app/modules/team/adapters/ops_filesystem.py)、[Acquisition](../../oc_app/modules/team/adapters/acquisition_filesystem.py)、[Learning](../../oc_app/modules/team/adapters/learning_filesystem.py)。数据模型不同，但文件事务机制可合并。 |
| Project/Goal/Task 上下文 | Markdown/文本树，`ContextTree`；Task 使用 `memory.task-context` | [Project 路由](../../oc_app/modules/project/context_storage.py#L42-L162)、[ContextTree](../../oc_app/platform/context_storage.py)。需要保留 ETag、append、目录与逻辑引用语义。 |
| 长期 Memory | `memory.global`、`project.memory`；`MarkdownMemoryRepository` | [Memory](../../oc_app/modules/memory/adapters/markdown_repository.py#L16-L99)。追加及去重写有自己的实现。 |
| Desk 文件与 Project 六文种 | 中央文件树；Workspace 走 `Desk`，Project 文档走 `ContextTree` | [Workspace](../../oc_app/modules/workspace/application/service.py#L16-L43)、[DeskFactory](../../oc_app/modules/workspace/adapters/desk.py#L10-L18)。当前 Workspace Desk 为 founder-only，不是每用户独立物理目录。 |
| Notebook | 独立 Markdown Vault，`MarkdownGitNotebook`，由 `OC_NOTEBOOK_DIR` 指定 | [Notebook](../../oc_app/modules/notebook/adapters/markdown_git.py#L17-L38)。不是 Catalog 已覆盖的统一根内存储；是否保留文件直读是重要产品约束。 |
| project-git 文档 | 已确认远端 workspace 的原生 Git 目录 | [原生访问路由](../../oc_app/modules/project/context_storage.py#L93-L127)。OC 只解析目标，不在中央保留第二份正文。 |
| Kanboard | Task/评论/DAG 的外部业务 authority；Compose 挂载 provider data | [Kanboard 部署声明](../../automation/runtime/compose.yaml#L1-L16)。实际引擎/数据库配置需运行态验证，不把 data volume 当作引擎证据。 |
| Prefect | PostgreSQL 服务，外加 Prefect home/client results 文件 | [Prefect 部署](../../automation/runtime/compose.yaml#L18-L60)、[client results](../../automation/runtime/compose.yaml#L86-L91)。同一个 authority 可同时用数据库和文件。 |
| Omnigent | PostgreSQL 服务、artifact/data、AgentSpec 目录 | [生成栈](../../ops/compose/stack.yml#L2-L59)、[Catalog](../../storage/core/layout.yaml)。托管位置与其业务 API authority 分开。 |
| Hermes resident/resource agents | Provider Home 与各实例状态目录，JSON run receipt、budget、inbound spool | [resource state](../../hermes/resource_agents/service.py#L24-L60)、[InboundSpool](../../hermes/instances/information/inbound.py#L45-L91)。需区分 OC 写的外围状态和第三方原生数据。 |
| 派生健康收据 | Storage health 与 Operations health 等 JSON 投影 | [Operations 投影](../../oc_app/modules/operations/adapters/health_projection.py#L23-L49)。不是权威数据；可重建，不应与主库采用完全相同的保留策略。 |
| Cockpit 客户端状态 | `localStorage`、`sessionStorage`、cookie，以及进程内 TTL cache | [浏览器 KV 封装](../../cockpit/web-next/src/state/persistence/storage.ts)。应单独治理 key、版本和清理，不机械迁到服务端主库。 |

另外，layout 中还有 repository/activation、recovery exports、cache、derived indexes、project registry/about/suggestions、audit/usage ledger、common resources 等条目。需要继续逐条标注“生产主写/只读/投影/迁移专用/仅声明”，不能直接把 `custody.role=authority` 当成当前主写证据。

源码范围校验：当前 Git 中 brain-mcp、context、workitem、project、project-intent、runner、goal、dumper 顶层旧目录均无受跟踪文件；founder-ambient 有 5 个 Markdown 文件。工作区里看到目录或缓存，不足以证明旧实现仍在运行。此结论也不意味着可以删除未跟踪内容。

## 3. 重点问题：到底应该合并什么

### 3.1 地址统一尚未达到后端替换性

[StorageCatalog](../../storage/api.py#L42-L191)负责把 store id 解析成 `Location.path`，调用者随后直接使用 `Path`、`sqlite3`、`fcntl` 等。
把 SQLite 换成 PostgreSQL，或者把中央文件换成对象存储，不能只改 layout：返回 `Path` 的契约、SQL 方言、锁和文件操作仍依赖原介质。

**建议**：沿用现有 Storage 的职责，不再平行增加一层空 facade；将底层能力实质收口，并明确哪些场景必须保留原生文件系统能力。

### 3.2 同库三套 mechanics，但不是三份数据

- [Object DB](../../oc_app/platform/persistence/object_db.py#L364-L415)：10 秒 busy timeout、WAL、FULL、foreign keys、初始化缓存、`BEGIN IMMEDIATE`。
- [Hands](../../hands/control/adapters/persistence.py#L28-L67)：基本重复上述机制，单独初始化 `hand_host_link`。
- [消息](../../oc_app/platform/messaging/sqlite_store.py#L38-L49)：30 秒 timeout，自己连接和建表；没有在此连接工厂中显式设置与 Object DB 相同的全部选项。

不能由此推断消息连接一定处于另一种 journal mode，因为 SQLite 的部分设置属于数据库文件级。明确的问题是连接策略、初始化和事务管理未集中，而不是已经证实线上数据损坏。

### 3.3 同库不等于同事务

[Information queue_delivery](../../oc_app/modules/information/application/service.py#L145-L161)先写 Outbox，再保存 Information event；两者各自打开连接提交。
第二步失败时，存在“消息已经入队、业务状态尚未更新”的窗口。这是代码可见的原子性缺口，不是已观测的线上事故。

[UnitOfWork](../../oc_app/platform/persistence/unit_of_work.py)目前是 Protocol；本次受跟踪一方代码搜索仅找到定义和导出，未发现业务实现接入。应先定义真正需要原子提交的用例，再提供共享事务上下文，不能只增加接口名字。

### 3.4 文件重复实现背后有不同保证

- 盘点时平台已有 atomic_file，但 Account、Schedule 仍自行组织序列化和原子写。（后续 P5 已退役零消费者旧模块；当前机制见 [FileStore](../../storage/files.py)，本段保留盘点时态。）
- `JsonTeamOpsRepository` 使用实例内线程锁；Acquisition/Learning 使用跨进程文件锁；Draft 没有等价的跨进程 read-modify-write 协议。
- `ContextTree` 有文件锁和 ETag；Memory 采用追加写/sidecar lock；Notebook 使用 mtime 检查及自己的临时文件替换。
- [Desk](../../storage/desk.py#L123-L137)使用全局 Desk 写锁及 [DirectoryBoundary](../../storage/adapters/filesystem.py#L67-L122) 的目录 fd 安全原语。

**建议**：统一原子写、锁、CAS、序列化版本、错误分类；同时保留语义差异。不能把“rename 原子”误当“整个读改写事务原子”，也不能把线程锁当多进程锁。

### 3.5 同一文件树存在多条写入路径

Project 六文种在 Desk 目录内通过 `ContextTree` 读写，而 Workspace 通过 `Desk` 读写。两者锁文件与安全机制不同。
这要求进一步测试对同一文档并发编辑、配额、ETag、垃圾箱和元数据是否一致；不能在没有测试的情况下宣称这些保证已经共享。

### 3.6 配置旁路与装配不完全一致

- Team Draft 从 `root(required=True)` 自行拼接位置，而不是请求 Catalog store。
- Users/Schedule 支持 `OC_PLATFORM_ROOT`；Credentials/Device authorization 还有专门覆盖变量。注释中的“test-only”不等于运行时禁止生产启用。
- Notebook 有独立根。独立 authority 可以合理存在，但位置登记和生命周期仍可统一管理。
- [ApplicationServices](../../oc_app/bootstrap/services.py#L126-L159)同时接收 `storage_root` 和 `goal_db_path`：部分文件 Repository 用注入 Catalog，SQLite 默认路径另走全局环境；Account、Draft、Notebook 等也不是全部从该 Catalog 实例构造。

**建议**：建立唯一生产配置/装配入口，测试显式注入隔离配置，避免一半读全局环境、一半用实例配置。

### 3.7 历史回退必须纳入退役计划

[ProjectContextStorage](../../oc_app/modules/project/context_storage.py#L65-L85)仍在新位置为空或文件缺失时读取 legacy 文档目录。
迁移前应对旧/新内容做存在性、hash、引用和版本比对；确认唯一数据迁移完成后才能移除回退。长期双读会掩盖迁移不完整。

### 3.8 服务实例合并与业务 authority 解耦

Omnigent 与 Prefect 均声明 PostgreSQL 16，但分别启动实例。可以评估共用 PostgreSQL 集群、保留独立 database/role/schema migration；这**不要求**把两者业务表并入 OC Repository，也不要求 OC 直接操作它们的表。

合并前核实升级节奏、扩展、连接数、资源争抢、备份恢复粒度、故障隔离。共享服务减少运维对象，却扩大共同故障面。第三方不支持的新后端不能靠 OC 包一层就获得支持。

### 3.9 备份能力存在，但不等于统一恢复已经完成

已有 [SQLite backup/verify/restore](../../storage/sqlite_backup.py)、Git push、Desk/Provider snapshot、迁移 activation/journal。这些能力应复用，而不是重做。

[Doctor](../../storage/storage-ops/doctor.py#L208-L285)检查 Object DB 健康、Git 备份、Desk/Provider snapshot 等；当前不能据此认定所有 PostgreSQL、Notebook、外围目录都已具备定时离机备份及恢复演练。同库 Outbox/Hands 可被完整 SQLite backup 包含，但跨 SQL、文件和外部业务系统仍没有天然一致的时间点。

## 4. 除了清单，还必须了解的事项

| 调研问题 | 为什么决定重构方案 | 获取方式 |
| --- | --- | --- |
| 每份数据谁主写、谁消费、谁可重建 | 区分重复主库与正常副本/缓存/备份 | 从 API/worker/CLI/运维脚本追踪，建立读写者矩阵 |
| 线上实际实例、库名、目录、volume、挂载和覆盖配置 | Compose 声明不能证明实际运行；不同路径可能同一挂载，同名路径也可能在不同机器上 | 经确认的只读部署盘点；只记录脱敏资源标识，不收集密码/token |
| 已停用服务与孤儿数据 | 停掉进程不代表可以删数据；当前代码也看不到旧机器上的唯一数据 | 历史部署与迁移记录、最后读写时间、owner 确认 |
| 单机/多机、多进程/多副本、离线需求 | 决定 SQLite/文件锁是否仍适合，是否需要服务端关系库 | 现有部署证据 + 用户对未来 6–12 个月拓扑的判断 |
| 数据规模、增长、QPS、并发写、最大对象、热点与延迟预算 | 决定是否该拆分实例、索引、对象存储、流式接口 | 脱敏统计与负载测试，不能从代码猜数值 |
| 事务、一致性、幂等、CAS、租约、排序与分页语义 | 决定统一层必须提供哪些能力，防止降级成最低公分母 CRUD | 用例和故障路径分析，尤其事件+Outbox、文件+SQL 元数据 |
| 人/Agent 是否直接编辑 Markdown、Git、目录或 SQLite | 直接外部编辑会绕过服务；必须保留或正式取消该产品能力 | 工具、脚本、集成检索 + 用户确认 |
| 权限隔离、secret、保留期、删除及审计要求 | 共用后端不能把账户、项目和 provider 的权限边界抹平 | 领域规则、存储权限和产品要求一起确认 |
| 可停写窗口、不可丢失数据、RPO/RTO、回滚窗口 | 决定停写迁移还是增量迁移，以及切换后如何回滚 | 用户决策 + 存量数据/恢复能力验证 |
| 后端替换的具体目标与边界 | SQLite→PostgreSQL、文件→对象存储、换服务地址是不同级别的替换 | 用户给出优先场景；先证明一种真实替换而不是支持一切 |
| 新增存储的治理规则 | 没有门禁，下次迭代还会重新分叉 | import/配置/schema 检查、例外 owner 与期限、契约测试 |

每条实际存储记录最终至少包含：逻辑 store id、业务 owner、权威/缓存/备份分类、能力需求、adapter、backend instance id、database/schema 或目录、部署环境/机器、读写者、数据规模、迁移状态、备份策略、保留期及退役条件。

## 5. 建议的统一方向（待决策）

保持“业务用例 → 领域 Repository/能力端口 → 统一存储基础设施 → 后端适配器”的依赖方向；统一层内部按能力分组，不强求一个包办一切的 `Store.get/set`。

- **结构化事务能力**：连接/池、事务上下文、迁移 runner、冲突与重试分类、schema 管理。领域拥有模型和迁移定义，基础设施统一执行机制。
- **文档/文件能力**：逻辑 key、流式读写、ETag/CAS、原子更新、列表、配额、删除/恢复。明确哪些操作仅在 native filesystem 上支持；对象存储不能冒充完整 POSIX。
- **可靠消息能力**：Outbox/Inbox 与业务事务协同；claim、租约、幂等和重试是明确契约，不轻率宣称外部投递 exactly-once。
- **资源管理能力**：Catalog 增加 backend instance/连接配置引用，统一注册、健康、备份、恢复与退役；凭证仍由安全配置提供，不写进普通 Catalog。
- **Provider 接入**：统一注册和运维适配，可评估共用基础服务；第三方业务 API、原生格式和迁移权仍由 provider 保有。

暂不预选 Redis、向量库、对象存储或某种 ORM，也不为尚未出现的需求造接口。若选关系型跨库方案，应评估成熟驱动/SQL 工具与迁移工具，避免自造 SQL 方言层。

## 6. 分阶段执行与验收

1. **基线**：代码清单 + 实际部署清单 + 数据权威/读写矩阵。逐项标记已证实与待验证。
2. **语义测试**：先固化现有必要语义；覆盖多 worker 并发、CAS、进程崩溃、重复消息、权限、路径安全与异常数据。
3. **先合并实现，不换数据位置**：共享 SQLite mechanics、文件安全原语、统一装配和配置；业务 Repository 继续保留。先控制一次变更的变量数。
4. **做一个代表性跨后端试点**：包含关系约束、更新冲突、Outbox 和分页的真实用例；同一套契约测试在两个后端通过，业务用例无后端分支。由此验证抽象，而不是只看空接口。
5. **迁移与服务收敛**：按批准窗口备份/恢复演练、停写或增量追平、计数/hash/引用/权限校验、切换、观察。切换后产生新写入时，回滚必须处理这些增量，不能直接恢复旧备份。
6. **真正退役**：移除旧 reader/writer、环境覆盖、fallback、旧 adapter 和部署项；隔离旧数据并明确保留期，取得批准后再删除。新增存储必须过自动检查。

成功标准不是“新增一个 storage facade”，而是：

- 已纳入范围的生产调用不直接导入底层 driver、读私有路径或拼接连接地址；只有基础设施 adapter 和登记过的 native 例外允许。
- 每种能力共享实现，每份业务权威有明确主写者，实例数有合并前后对照和保留理由。
- 更换目标后端不修改领域用例；仍需 adapter、schema/data migration 与配置变更，不承诺跨介质迁移只改一个环境变量。
- 历史数据可校验、可恢复，旧路径不再悄悄兜底；故障测试与真实业务回归通过。
- 不增加新的平行封装来永久兼容旧封装；例外有 owner、原因与退出条件。

## 7. 需要用户确认的最小决策集

1. **目标拓扑与复用范围**：未来以单机为主，还是多机多副本？本次先服务 OC，还是同时要求抽成 Contexture/跨项目公共库？
2. **原生文件体验**：Notebook、Memory、Desk、project-git 中，哪些必须继续让人或 Agent 通过本地目录/Git 直接编辑？
3. **数据与停机约束**：哪些历史数据必须全部保留？是否允许一次停写窗口，大致多久？备份最多允许落后多久、故障后希望多久恢复？
4. **优先取舍**：优先降低实例/运维数量，还是优先多机扩展与故障隔离？是否有必须采用或不能采用的存储服务？

不需要用户手工枚举代码里的存储。代码关系、接口和可疑重复由审计完成；实际部署可以从指定环境只读核实，不应要求用户粘贴连接密码或完整环境文件。

## 8. 本次验证与限制

- 通过 WSL Ubuntu 快进同步 master 到本页记录的提交；已有未跟踪目录未改动。
- Catalog 校验通过：32 stores、layout v2。
- Catalog 隔离自测通过：12 过、0 败。
- 路径边界检查退出码 1：18 denied、6 explicit exceptions、121 structural allowances；另有 3 条 stale allowlist entry。
- 失败命中包括旧环境覆盖、Compose 接线、验证入口和豁免行号漂移，**不能全部等同生产越界**。另一方面，当前扫描目录/规则也不能覆盖一切：例如 root 函数返回值后的手工拼路径不由环境变量字面量规则充分识别。见 [检查器范围与规则](../../storage/storage-ops/check_path_boundary.py#L22-L41)。
- 本次未运行全应用业务测试或全量 Storage selftest，未做数据库/文件内容比对、备份恢复演练或线上实例探测；不能据此认定生产冗余实例数量、可停用清单、数据规模与迁移完成度。
- 本页是重构前的初审与调研范围，不是已完成“彻底重构”的声明。后续新发现应更新清单并在决策通过后同步现行设计。
