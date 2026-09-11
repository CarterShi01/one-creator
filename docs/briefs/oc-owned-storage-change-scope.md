---
doc: brief
title: "OC 自有存储统一：代码修改范围与实施批次"
status: draft
last_reconciled: "2026-09-10"
source_commit: "107ae63f9d94f3f84bdf40423efed60913d2baca"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# OC 自有存储统一：代码修改范围与实施批次

> **local-implemented / production-blocked（2026-09-11）**：P0–P5/O1 本地代码已实施；
> [最终状态](../evidence/oc-owned-storage-final-status-2026-09-10.md) 汇总实际路径、测试与生产阻塞。
> 下文保留原候选范围/设计决策，不把 source_commit 基线当当前 HEAD 或线上状态。
> 未读取真实生产数据/凭证，未部署/commit/push；旧 atomic_file 零消费者残留已退役，领域 facade 保留。

本页说明“改哪里”；[目标方案](single-host-storage-convergence-plan.md)说明“为何这样改”，
[详细执行计划](oc-owned-storage-execution-plan.md)说明“先后顺序、逐步操作、验证与回退”。三者沿用同一 P0–P5/O1 阶段和 B01–B12 决策基线。

## 1. 总体范围

**本期不新增一级目录。** 下列路径都是仓库已存在的位置，不是拟新建的顶层模块。
例如 [storage/adapters/](../../storage/adapters/) 属于现有 Storage，
[oc_app/platform/persistence/](../../oc_app/platform/persistence/) 和 [oc_app/platform/messaging/](../../oc_app/platform/messaging/) 属于 OC App 平台层。
统一实现继续落在已有 [storage/](../../storage/)，旧位置逐步委托/退役，而不是平行保留多套基础设施。
此前独立 Storage 的决策见 [ADR 0113](../adr/0113-storage-custody-root-central-desk-and-managed-hermes-home.md)；该 ADR 是历史记录，具体当前落点以源码为准。

这是一次**横跨多个模块的存储基础设施与适配器重构**，不是全系统重写，也不是仅改一个 Storage facade。
主要代码集中在五个顶层目录：
[storage/](../../storage/)、[oc_app/](../../oc_app/)、[hands/](../../hands/)、[automation/](../../automation/)、[ops/](../../ops/)。
其中 Hands 与 Automation 只有 OC 自有持久化接线参与，第三方代码与存储不动。
测试、迁移和说明文档必须随改造一起交付；不能只统计运行代码。

| 类别 | 修改深度 | 不代表什么 |
| --- | --- | --- |
| 共用 SQL/文件机制与装配 | 必改核心 | 不把业务 Repository 全部合成万能 CRUD |
| OC 机器状态 JSON/JSONL | 新 SQL adapter、导入迁移、旧 writer/reader 退役 | 不是把所有 JSON 配置、Markdown 都进数据库 |
| 已用 SQL 的领域 adapter | 接线/事务参与、契约回归为主 | 不重写 Goal/Project 等业务规则或全表模型 |
| 文本/附件 adapter | 替换底层文件读写，保留语义 | 不搬第三方 home、不取消原生编辑 |
| Ops | 新增薄编排入口、调度/回执接线 | 不改 provider 数据库、不重做启动系统 |
| HTTP/MCP/前端/provider API | 以不变更公开契约为目标 | 不把它们列成必须全量重写的范围 |

“必改”指相关职责必须被收口，未要求一定原地改文件名；实现时可以新增 adapter、原模块短期转发，再明确退役兼容层。
以下列的是候选范围，不是最终逐文件 diff 或工期承诺。

## 2. 核心基础层：必改

### 2.1 Storage 目录

| 现有位置 | 预计改什么 |
| --- | --- |
| [storage/api.py](../../storage/api.py)、[storage/model.py](../../storage/model.py) | 在已有 Catalog 寻址之上接入 OC SQL/文件工厂与统一注入；整个 Storage 已有真实读写能力，不是从零建设；保留 native 边界 |
| [storage/core/layout.yaml](../../storage/core/layout.yaml)、[storage/validation.py](../../storage/validation.py) | 更新 OC 新旧 store 的位置/分类/恢复引用，支持实际注入需求；不是强制新增 PG backend |
| [storage/adapters/filesystem.py](../../storage/adapters/filesystem.py)、[storage/desk.py](../../storage/desk.py) | 统一文件安全、锁、CAS、原子更新的底层实现；Desk 配额/trash 保持高层政策 |
| [storage/activation.py](../../storage/activation.py)、[storage/sqlite_backup.py](../../storage/sqlite_backup.py)、[storage/snapshot.py](../../storage/snapshot.py) | 优先复用已有激活、备份/恢复，不建第二套；布局激活、schema migration 和数据导入回执分开 |
| [storage/paths.py](../../storage/paths.py) | 处理 Team/usage/suggestions 的历史路径映射；迁完后停旧路由，而不是永久保留两套真相 |
| [storage/storage-ops/](../../storage/storage-ops/) | OC 数据导入/比对/恢复工具、布局和路径门禁适配；不顺带重构 provider migration |

建议新增的能力放在现有 [storage/](../../storage/) 边界：关系库连接/事务工厂、统一运行时装配、文件原语。
名称和文件拆分在实现时确定；不建立一个新的平行 storage 包或存储服务。
领域 schema 仍由 OC/Hands/Automation 的业务 owner 定义，公共驱动不能反向 import 全部业务模块。
Outbox/Inbox 模型和投递/租约逻辑继续归 [oc_app/platform/messaging/](../../oc_app/platform/messaging/)；Storage 仅提供 SQL/事务参与能力，不吞并消息系统。
本次范围继承 [目标方案的 B01–B12 决策基线](single-host-storage-convergence-plan.md)，没有重新引入共享 PG、provider 合库或全局 checkpoint。

### 2.2 三套 SQL mechanics 与一个尚未落地的 UoW

明确参与收口：

- [oc_app/platform/persistence/object_db.py](../../oc_app/platform/persistence/object_db.py)：连接、PRAGMA、建表初始化、事务；拆分或委托共用机制，保留 OC schema 所有权。
- [oc_app/platform/persistence/unit_of_work.py](../../oc_app/platform/persistence/unit_of_work.py)：把 Protocol 接成实际可参与的事务上下文，不只换类名。
- [oc_app/platform/messaging/sqlite_store.py](../../oc_app/platform/messaging/sqlite_store.py)：消息连接/初始化复用共用工厂，支持与业务 Repository 同事务。
- [hands/control/adapters/persistence.py](../../hands/control/adapters/persistence.py)：移除第二套连接/PRAGMA/初始化机制，Hands 表定义仍有 owner。
- 旧 atomic_file 已退役，替代为 [FileStore](../../storage/files.py)；[ContextTree](../../oc_app/platform/context_storage.py) 保留上层文本语义。

默认仍使用 OC 现有 SQLite 主库。DDL 初始化不能继续散在每个连接路径中执行；迁移在显式生命周期运行。
旧 import 可以临时转发，最终不得留下两套独立实现。构造阶段不打开业务 DB、不执行 schema 迁移或网络请求；不把已有 Catalog 读取布局文件误描述为完全无文件 I/O。

## 3. 业务代码：两种不同改动规模

### 3.1 已在 SQL 中的业务：主要改 adapter 接线

当前确认以下 15 个业务 Repository 文件使用 OC 自有 SQL（不含三套基础机制文件）。
它们不是 15 个数据库，也不是 15 个必须重写的领域模块：

| 模块 | 现有 Repository |
| --- | --- |
| Goal | [objectdb_repository.py](../../oc_app/modules/goal/adapters/objectdb_repository.py) |
| Project | [主实体](../../oc_app/modules/project/adapters/objectdb_repository.py)、[binding](../../oc_app/modules/project/adapters/objectdb_binding_repository.py)、[workspace](../../oc_app/modules/project/adapters/objectdb_workspace_repository.py)、[knowledge promotion](../../oc_app/modules/project/adapters/objectdb_knowledge_promotion.py) |
| Project Intent / Adoption | [Intent](../../oc_app/modules/project_intent/adapters/objectdb_repository.py)、[Adoption](../../oc_app/modules/project_adoption/adapters/objectdb_repository.py) |
| Audit / Founder Communication | [Audit](../../oc_app/modules/audit/adapters/objectdb_repository.py)、[Founder](../../oc_app/modules/founder_communication/adapters/objectdb_repository.py) |
| Information / Work receipt | [Information](../../oc_app/modules/information/adapters/objectdb_repository.py)、[Work receipt](../../oc_app/modules/work/adapters/objectdb_receipts.py) |
| Hands 自有控制与引用 | [host link](../../hands/control/adapters/objectdb_repository.py)、[Task-session binding](../../hands/task_sessions/repository.py) |
| Automation 自有控制与引用 | [attempt](../../automation/repository.py)、[control policy](../../automation/control/repository.py) |

若保留临时兼容工厂，一部分文件可先不改；最终应显式获得统一连接/事务能力。
模型、ID、revision、查询排序、CAS、幂等与接口返回值尽量保持；外部业务生命周期仍通过 provider API 获取。

**Information 是明确需要改 application 用例的一处**：
[service.py](../../oc_app/modules/information/application/service.py)、
[outbox.py](../../oc_app/modules/information/adapters/outbox.py)必须让 event 更新与 Outbox append 同进同退。
消息 worker 的网络发送仍在事务外。其他 application/domain 以不改业务规则为目标，但构造签名、端口类型和少量事务边界可能调整。

### 3.2 JSON/JSONL 机器状态：改动更实质，包含数据迁移

| 范围 | 当前文件 | 预计改动 |
| --- | --- | --- |
| Account | [users.py](../../oc_app/modules/account/adapters/users.py)、[credentials.py](../../oc_app/modules/account/adapters/credentials.py)、[device_authorizations.py](../../oc_app/modules/account/adapters/device_authorizations.py) | 新 SQL 实现/迁移账本；替换模块级存储函数依赖，保留密码 hash、权限、撤销和 TTL 语义 |
| Schedule ownership | [ownership.py](../../oc_app/modules/schedule/adapters/ownership.py)、[filesystem.py](../../oc_app/modules/schedule/adapters/filesystem.py) | JSON 所有权进 OC SQL；后者只是薄包装，不是第二份数据 |
| Schedule 运维消费者 | [adopt_system_jobs.py](../../oc_app/modules/schedule/adapters/adopt_system_jobs.py) | 当前直接使用 ownership 模块，必须接入同一新存储；不改 Hermes job 格式 |
| Team 核心状态 | [filesystem.py](../../oc_app/modules/team/adapters/filesystem.py)、[ops_filesystem.py](../../oc_app/modules/team/adapters/ops_filesystem.py)、[acquisition_filesystem.py](../../oc_app/modules/team/adapters/acquisition_filesystem.py)、[learning_filesystem.py](../../oc_app/modules/team/adapters/learning_filesystem.py) | draft/ops/acquisition/learning 的机器状态归库；taskset 元数据与正文/技能文件分开 |
| Usage 事件/查询 | [usage.py](../../oc_app/modules/team/adapters/usage.py) | JSONL 主写和读事件聚合转为统一 SQL adapter；保留 telemetry 的 fail-soft 与不采集正文政策 |
| Usage 采集/投影 | [gateway_usage.py](../../oc_app/modules/team/adapters/gateway_usage.py)、[hermes_usage.py](../../oc_app/modules/team/adapters/hermes_usage.py)、[usage_sweep.py](../../oc_app/modules/team/adapters/usage_sweep.py)、[otel_usage.py](../../oc_app/modules/team/adapters/otel_usage.py) | OC cursor 与事件可靠关联提交；采集仍走现有公开接口，不改 gateway/Hermes 内部 |
| Suggestions | [Team projection](../../oc_app/modules/team/adapters/suggestion_projection.py)、[Project writer](../../oc_app/modules/project/application/suggestions.py) | 明确状态或可重建投影，再替换持久化出口；不能把源码声明当运行数据自动搬走 |

**不能只改 Account 三个文件就算完成**：
[session_tokens.py](../../oc_app/modules/account/adapters/session_tokens.py)直接调用 `users.get()`，
[authentication.py](../../oc_app/bootstrap/authentication.py)直接构造 credential/session verifier。
验证链、`credentials_configured()` 的配置/存在性判断都要接入新存储；不改变令牌协议或改用有状态 session 表。
[password.py](../../oc_app/modules/account/adapters/password.py)中的密码算法不属于本期重写目标。

## 4. 文件类业务：正文保留，写入机制统一

| 范围 | 当前文件 | 改造重点 |
| --- | --- | --- |
| Project 文档、notes/resources | [context_storage.py](../../oc_app/modules/project/context_storage.py) | 与 Desk 共用基础协议；legacy docs 回退在比对迁移后退役；project-git 路由语义不变 |
| Goal 上下文 | [context_storage.py](../../oc_app/modules/goal/context_storage.py) | 接入统一文本能力，保留独立 Goal context 路由 |
| Work/Memory Task 上下文 | [task_context.py](../../oc_app/modules/memory/adapters/task_context.py) | 统一文件访问；它不是 ProjectContextStorage 的同一条目录路由 |
| Memory 正文 | [markdown_repository.py](../../oc_app/modules/memory/adapters/markdown_repository.py) | append、按 heading 编辑、锁/CAS 统一，内容不迁 SQL |
| Notebook | [markdown_git.py](../../oc_app/modules/notebook/adapters/markdown_git.py) | 注入 native root 和文件能力，保留 Markdown/mtime-CAS 兼容、移动、trash、capture |
| Workspace / Desk | [desk.py](../../oc_app/modules/workspace/adapters/desk.py)、[Workspace service](../../oc_app/modules/workspace/application/service.py) | 主要是 factory 接线与保证回归；不改变 founder-only 权限规则 |

修改的是 OC 读写这些内容的实现，不要求 Obsidian、SilverBullet 或外部编辑器遵循 OC 私有锁。
原生直接编辑的内容仍有明确的并发/备份边界；不以统一之名关闭这项能力。
目录不必一开始全部搬家，先统一实现；旧新位置冲突、唯一内容与逻辑引用校验要进入迁移工具。

## 5. 装配、worker 与只读进程：不能遗漏的横向改动

| 位置 | 修改/验证事项 |
| --- | --- |
| [oc_app/bootstrap/services.py](../../oc_app/bootstrap/services.py) | 主要必改：统一存储实例传给全部 OC Repository，消除 root/path/global environment 混用 |
| [oc_app/bootstrap/background_workers.py](../../oc_app/bootstrap/background_workers.py) | 投递 worker 独立装配，不能只改请求进程而保留另一套消息连接 |
| [oc_app/bootstrap/operations.py](../../oc_app/bootstrap/operations.py) | Team usage/otel/suggestions 及 Project suggestions 的 CLI/worker 装配 |
| [oc_app/bootstrap/authentication.py](../../oc_app/bootstrap/authentication.py) | 登录/token verifier 依赖接线；启动前校验与应用存储保持一致 |
| [oc_app/hosts/workers/](../../oc_app/hosts/workers/)、[oc_app/hosts/cli/](../../oc_app/hosts/cli/) | 检查构造参数与直接路径消费者；Team usage CLI 查询不能无意触发采集 cursor 更新 |
| [automation/migrate_bindings.py](../../automation/migrate_bindings.py)、[automation/migrate_workspace_runners.py](../../automation/migrate_workspace_runners.py) | 旧迁移脚本也导入 Object DB 工厂，需兼容检查；不无故重写历史迁移或自动重跑 |

已确认一个部署约束：[OC runtime compose](../../oc_app/runtime/compose.yaml)中的 `oc-architecture` 对 storage root 是只读挂载，且配置了 Account 认证。
Account 改 SQL 后必须验证只读认证访问与 SQLite WAL/sidecar 权限、初始化时机；**不能简单扩大成可写挂载来绕过问题**。
统一驱动要区分显式迁移/写入者与只读消费者，部署调整仅在验证证明必要时进行。

## 6. Ops 与备份：可单独推进的配套范围

### 6.1 最小必做

- 在现有 [ops/recovery/](../../ops/recovery/) 增加薄 job plan/run/status/verify/restore 编排能力；目前这里仅有 runbook，不存在可直接使用的统一备份 CLI。
- 复用既有 owner/unit 身份选择作业；owner 脚本、备份格式、恢复知识不搬到 Ops。
- [storage/sqlite_backup.py](../../storage/sqlite_backup.py)、[storage/snapshot.py](../../storage/snapshot.py)复用并按需补 OC 恢复契约；不是从零重写。
- [backup_git.py](../../storage/storage-ops/backup_git.py)、[backup_snapshot.py](../../storage/storage-ops/backup_snapshot.py)及 [doctor.py](../../storage/storage-ops/doctor.py)适配 OC 新状态位置/备份范围，分清导出、上传、远端校验与真实恢复。
- [Notebook operations](../../oc_app/modules/notebook/operations/)明确独立灾备入口或配套 wrapper；现有双向同步脚本不悄悄改成单向工具。

### 6.2 条件性改动，而非整套启动系统必改

| 位置 | 何时需要修改 |
| --- | --- |
| [ops/environments/core.yaml](../../ops/environments/core.yaml) | 选择环境作业/引用现有 unit 时增加必要声明；不复制第二套服务目录 |
| [ops/deploy/reconcile_host_cron.py](../../ops/deploy/reconcile_host_cron.py) | 将备份加入宿主调度时；检查旧 cron，避免双重执行 |
| [ops/observe/](../../ops/observe/) | 接入备份回执汇总/告警时，不让 doctor 自动修复业务数据 |
| [ops/generate_runtime.py](../../ops/generate_runtime.py)、[ops/deploy/oc.py](../../ops/deploy/oc.py) | 仅在备份计划需要进入现有生成/部署阶段时调整；独立 recovery CLI 不要求先改它们 |
| [ops/startup-catalog.yaml](../../ops/startup-catalog.yaml) | 本期没有新增服务时通常无需改；不能为备份作业复制一套启动 registry |
| [Omnigent backup](../../hands/providers/omnigent/operations/omnigent-backup.sh)及 [restore](../../hands/providers/omnigent/operations/omnigent-restore.sh) | 默认仅由 Ops 调用；如补 wrapper 也只在 OC owner 运维层，不改第三方内部 |

接入多个 owner 不要求同格式、同仓或同一时间点；有缺口的 owner 显示未覆盖，不阻塞 OC 自有存储收敛。
Git/LFS 必须保存实际恢复材料，Ops 源码仓不保存真实业务数据/secret；加密/发布可共用，但不是上游必须依赖的新 SDK。

## 7. 配套部署、测试与文档

### 部署是条件改，发布受影响的 OC 进程是必需项

- [oc_app/runtime/compose.yaml](../../oc_app/runtime/compose.yaml)：仅在 OC 配置、只读访问或挂载需求变化时改；不增加 provider 私有库连接。
- [distribution/package/oc_app/Dockerfile](../../distribution/package/oc_app/Dockerfile)：OC 源码当前主要 bind mount；只有新增依赖/打包要求才改镜像定义。
- [automation/runtime/Dockerfile](../../automation/runtime/Dockerfile)：已 COPY storage/oc_app/hands；即使 Dockerfile 文本不用改，共用代码变化也需要重建受影响的 OC automation worker 镜像。
- [automation/runtime/compose.yaml](../../automation/runtime/compose.yaml)：同文件含 OC worker 与第三方服务；如调整仅限 OC worker 接线，不改 Kanboard/Prefect DB。
- [pyproject.toml](../../pyproject.toml)、[ops/requirements.txt](../../ops/requirements.txt)：只有实际引入依赖才修改；不预装 PG/ORM/对象存储客户端。
- [ops/compose/stack.yml](../../ops/compose/stack.yml)不手改，必要时从 owner 源片段重新生成。

### 测试目录与代表性现有入口

| 目录 | 回归/新增覆盖 |
| --- | --- |
| [oc_app/tests/](../../oc_app/tests/) | Account 认证/撤销、Team 状态、Information 原子性、Project/Goal/Memory/Notebook、Hands/Automation 引用；不仅是 adapter happy path |
| [storage/storage-ops/](../../storage/storage-ops/) | 既有 layout/Desk/backup/doctor/migration selftest；新增统一驱动、文件并发、数据导入/冲突与空目标恢复测试 |
| [ops/tests/](../../ops/tests/) | job 选择、互斥/超时、失败隔离、未配置状态、调度去重；用假命令，不触发生产备份或停止 provider |
| [distribution/tests/](../../distribution/tests/) | 仅涉及客户端/安装契约时回归；不因 Account 后端调整改变客户端 token 文件格式 |

可复用示例：[Information delivery](../../oc_app/tests/check_information_delivery.py)、
[Account credentials](../../oc_app/tests/check_account_credentials.py)、
[Task join persistence](../../oc_app/tests/check_task_join_persistence.py)、
[Team drafts](../../oc_app/tests/check_team_drafts.py)、
[Notebook adapter](../../oc_app/tests/check_notebook_adapter.py)、
[SQLite backup](../../storage/storage-ops/selftest_object_db_backup.py)、
[Desk](../../storage/storage-ops/selftest_desk.py)、
[Host cron](../../ops/tests/selftest_host_cron.py)。
Automation 的相关测试当前在 OC 测试目录，不能假定存在独立 automation/tests。
本轮只校验范围文档，没有重新运行这些业务测试。

实施后更新 [现状 Storage 设计](../design/60-data/storage.md)、数据权威、各 owner README/恢复 runbook；未来计划继续放 briefs，不提前把未实现内容写成现状。

## 8. 明确不动和延后

| 范围 | 本期处置 |
| --- | --- |
| [hands/providers/omnigent/](../../hands/providers/omnigent/)、[hermes/providers/](../../hermes/providers/)及外部开源产品 | 不改上游、内部 DB/schema/引擎、默认实例与存储行为；运维 wrapper 是单独受限工作 |
| [hermes/resource_agents/](../../hermes/resource_agents/)、各 instance budget/spool | OC 编写但属独立运行生命周期；本期先保留，不强迫依赖中心 DB |
| [distribution/client/](../../distribution/client/)、[distribution/apply/](../../distribution/apply/) | 客户端离线/安装/凭证存储不集中；轻量原语复用可后续独立处理 |
| [cockpit/](../../cockpit/) | 不改 UI、浏览器存储、panel/gateway 协议；只做端到端兼容回归 |
| [vendor/](../../vendor/) | 第三方源码不改；构建 COPY 引用不等于本地当前已物化所有 vendor 目录 |
| 人维护的 Project/Team/Skill 声明 | 不批量转换为运行 SQL；先区分声明、seed、投影与主写状态 |
| provider API、业务 domain 规则 | 不为存储统一改变产品行为；少量 DI/事务端口调整不等于重写领域 |
| 生产 DB、Vault、home、secret | 不在代码重构时自动改写；按独立备份/迁移窗口执行，不删除未跟踪内容 |

## 9. 五个工作包与详细执行阶段的对应

以下是修改范围分组，不是只有五个提交或五次生产切换。执行顺序沿用目标方案 P0–P5/O1：

1. **基础机制与接线（P2）**：在 P0 盘点/P1 可恢复基线后，拆为 SQL/迁移、UoW/接线、文件原语三个子批；原数据位置不变。P1 前可写隔离测试/代码，不可切生产数据。
2. **Account + Schedule（P3a）**：分别完成 SQL adapter、认证消费者、ownership 导入/校验；Account 只读认证是独立放行门，两个数据集不强制同窗切换。
3. **Team + Usage（P3b）**：先状态/正文分离，再事件与游标可靠提交、CLI/worker/otel 接线及迁移；不影响第三方使用方式。
4. **文件调用方与旧路由退役（P4）**：Project/Goal/Task/Memory/Notebook/Desk 采用 P2 的统一原语；旧新内容核对后移除 fallback，P5 汇总防回潮证据。
5. **Ops 独立编排（O1）**：可与前几批并行，先接 OC 和现有可用 owner 流程；不把第三方改造作为前置，OC 的 P1 不必等待新 Ops CLI。

每批带自己的测试、数据保护与回滚边界；实际数据切换后必须处理新增写入，不能承诺恢复旧快照即可无损回滚。
整体是多个目录的“机制收口 + 接线 + 部分持久化替换”，不是数行配置修改；但范围能限制在 OC 基础设施与 adapter，不应扩散为 provider、前端和全部业务层的大重写。
