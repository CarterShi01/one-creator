---
doc: research
title: "OC 存储完整代码盘点：介质、封装、实例声明与备份覆盖"
status: draft
last_reconciled: "2026-09-10"
source_commit: "107ae63f9d94f3f84bdf40423efed60913d2baca"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# OC 存储完整代码盘点

> 本页是代码与部署声明的审计快照，不是生产实例/容量审计。目标设计另见
> [单机存储收敛方案](../briefs/single-host-storage-convergence-plan.md)。
> [第一轮初审](storage-convergence-audit-2026-09-10.md)保留早期判断和证据。

## 1. 范围、证据与总判断

用户最新约束：单机优先；本期仅统一 OC 自有表/文件存储；第三方自行管理的存储不迁移、不合并，不改变其内部行为，正常使用只走公开接口。
各组件管理/备份流程可以不同；希望 Ops 像启动一样集中组织。数据备份到 Git 的目标保留，暂不设计 HA 或跨系统统一快照。
本页保留全景事实用于边界判断；**盘点范围大于重构范围**。下文“收敛处置”按最新边界更新，不再以 provider 共享 PG 为目标。
本轮没有读取实际凭证、线上环境文件或业务数据，没有连接生产数据库，没有停服务、备份推送、迁移或删除。

证据分三档：**实现**指当前受跟踪源码可见；**装配/声明**指当前配置可以接入，不证明在线；**待核**指必须结合实际环境才能确认。
路径均是源码声明的逻辑/默认位置，环境覆盖和挂载可能改变真实落点。

| 计数对象 | 核实结果 | 不能由此推导的结论 |
| --- | --- | --- |
| OC App 模块目录 | 17 个；Hands、Automation 另在顶层 | 不是 17 个数据库 |
| Catalog store | layout v2 中 32 条 | 不是 32 个独立目录、数据副本或在线服务；父容器与子 store 有重叠 |
| OC SQLite 表声明 | Object DB 23 + Hands 1 + Messaging 2，共 26 | 不是线上真实表数，也不是 3 个主数据库 |
| 核心 Compose 合并结果 | 11 个 unit fragment，19 个不同服务名 | 包含 profile/可选服务；不是实测容器数 |
| 核心 PostgreSQL 声明 | Omnigent、Prefect 各一个，均 PG 16 | 未证实实际只有两个；历史残留实例须在线核验 |

**结论：冗余最明确的是基础设施实现、配置和备份入口；并非所有领域 Repository 或所有文件目录都应合并。**
多个 API 共用数据库是正常复用；业务状态、知识正文、运行产物、外部 provider、缓存和恢复副本必须分开归类。

## 2. OC App：17 个模块逐项盘点

主装配依据：[oc_app/bootstrap/services.py](../../oc_app/bootstrap/services.py)。
它已经有领域端口，但并没有让全部 Repository 从同一个注入的 Catalog/存储运行时取得后端。

| 模块 | 当前持久化与使用场景 | 主写/外部权威边界 | 目标归类 |
| --- | --- | --- | --- |
| Account | Users、邀请、权限、凭证摘要、设备授权各用 JSON；无状态 HMAC 会话令牌 | 用户和凭证账本属 OC；签名 secret 是安全配置，不是另一套 session DB | 机器状态进 OC SQL；临时设备授权可不恢复 |
| Assistant | Hermes adapter 发起/查询助手执行 | 会话/运行状态由 provider 维护，未见本模块另建主库 | 保留 API 边界，登记对应 provider 实例 |
| Audit | Object DB 的 `record`，保存审计与 receipt | OC 审计事实；不能误指为文件型 `ledger.audit` 主写 | OC SQL |
| Distribution | capability manifest 编译后返回内存对象；release 读取与安装控制；服务端审计借 Audit | 编译结果不因名为 manifest 就构成持久化；客户端安装事务在客户端 | 源声明留代码 Git，产物可重建，receipt 按归属保存 |
| Founder Communication | `founder_signal` 等 SQL 状态、条件通知 | OC 信号；外部发送由投递链负责 | OC SQL + Outbox |
| Goal | Area/Goal/Focus 在 SQL，Goal context 为 Markdown | 目标状态与目标正文是不同数据 | SQL + 统一文本树 |
| Information | `information_event` + Outbox/Inbox | 事件与待投递意图属 OC；外部副作用不是 DB 事务的一部分 | OC SQL，共用事务 |
| Memory | 全局/项目 Markdown，task context 文件树 | 人与 Agent 可消费的知识正文 | 文件，保留原生编辑能力 |
| Notebook | 独立 `OC_NOTEBOOK_DIR` Vault；Markdown、trash、capture、移动和编辑 | Notebook 正文；Mac Obsidian 与服务器 Git 双向同步 | 注册外部 native 文件树，不强制搬进 SQL |
| Operations | 组合 Project/Work 等 API 与声明、health 投影 | 不是另建全套业务事实；health 可重建 | 查询既有 authority，投影分开保存 |
| Project | Project/member/binding/workspace/knowledge 等 SQL；六文种、notes/resources/memory 文件 | 人维护 YAML 是声明/seed，不自动等于第二套 runtime 主写 | 运行状态 SQL，正文文件，导入边界显式 |
| Project Adoption | run/checkpoint/receipt SQL；调用方还有本地采集 checkpoint/outbox | 服务端事实与客户端待传数据不是互相可随意替代的缓存 | 服务端 SQL，客户端保留本地持久化 |
| Project Intent | `project_intent_node` 等 SQL | OC intent；不复制 Kanboard 任务生命周期 | OC SQL |
| Schedule | JSON ownership side table；Hermes 保存 cron/job 原生状态 | 所有权属 OC，job 执行生命周期属 Hermes | ownership 进 OC SQL，provider 原生数据仍归 provider |
| Team | draft、ops、taskset、acquisition、learning、suggestions 多个 JSON Repository；usage JSONL 与采集游标 | 机器状态/计量与 skill 文本、taskset 文件需分离 | 状态与计量进 SQL；正文/产物仍文件 |
| Work | Kanboard API 为 Task/DAG/comment/status authority；计划 receipt/change evidence 在 Object DB | 不为统一存储把任务真相复制进 OC 表 | OC receipt 留 SQL；Kanboard 内部存储不动，继续 API 交互 |
| Workspace | workspace 元数据在 SQL；Desk 文件操作；已确认 native workspace 路由 | 当前中央 Desk 为 founder-only、global，不是每 principal 各一目录 | 元数据 SQL，中央文件与 native workspace 分界 |

补充入口：[Account 端口](../../oc_app/modules/account/application/ports.py)、
[Assistant adapter](../../oc_app/modules/assistant/adapters/hermes.py)、
[Distribution manifest](../../oc_app/modules/distribution/adapters/capability_manifest.py)、
[Distribution releases](../../oc_app/modules/distribution/adapters/releases.py)、
[Work Kanboard adapter](../../oc_app/modules/work/adapters/kanboard.py)。

### 2.1 OC SQL 表清单

这些是源码的建表声明，不是线上 schema introspection 的结果。

| 声明所有者 | 表 |
| --- | --- |
| Object DB：Goal | `area`、`goal`、`focus` |
| Object DB：Project 与 Intent | `project`、`project_member`、`project_binding_ticket`、`project_knowledge_promotion`、`project_intent_node` |
| Object DB：Audit 与 Work receipt | `record`、`work_plan_commit_receipt`、`work_plan_change_evidence` |
| Object DB：Adoption | `project_adoption_run`、`project_adoption_checkpoint`、`project_adoption_receipt` |
| Object DB：Automation 与关联 | `task_session_binding`、`automation_attempt_binding`、`automation_runner`、`automation_lane`、`project_automation_policy` |
| Object DB：Workspace | `workspace_instance`、`project_execution_workspace` |
| Object DB：Information 与 Founder | `information_event`、`founder_signal` |
| Hands | `hand_host_link` |
| Messaging | `oc_outbox`、`oc_inbox` |

依据：[Object DB schema](../../oc_app/platform/persistence/object_db.py#L25-L362)、
[Hands persistence](../../hands/control/adapters/persistence.py)、
[Messaging store](../../oc_app/platform/messaging/sqlite_store.py)。
其中 `automation_lane` 保留了 legacy migration 语义，不能仅凭建表声明认定仍是当前业务主写。

### 2.2 已有封装与技术重复

| 能力 | 当前实现 | 审计判断 |
| --- | --- | --- |
| 寻址/custody | `StorageCatalog`、`Location` | 统一了部分路径，不是统一数据库/文件驱动；后端枚举只有 SQLite、filesystem |
| SQL 连接与初始化 | Object DB、Hands、Messaging 各一套 | 默认可共用同一数据库文件，仍重复 timeout、建表、连接与事务机制 |
| 事务 | Repository 各自提交；`UnitOfWork` 仅发现 Protocol 定义/导出 | 尚无已接入的统一工作单元；业务事件与 Outbox 不能保证同事务 |
| 基础原子写 | 平台 `atomic_file` | 已有跨进程锁与临时文件 fsync/replace，值得复用，不应再造平行工具 |
| 文本树 | `ContextTree` | 自己维护 ETag、锁、路径检查、文本写入 |
| 文件边界与 Desk | `DirectoryBoundary`、`Desk` | 目录 fd、安全访问、配额、trash、全局 Desk 锁；不等于所有文件写者均经过它 |
| Memory / Notebook | 各自 append、mtime CAS、temporary replace | 可以统一底层原语，不能丢掉文本编辑和原生文件能力 |
| JSON Repository | Account、Schedule、Team 多份 | 结构化业务状态分散；线程锁、进程锁、异常策略、序列化并不一致 |
| Provider / Client 文件 | home、spool、安装事务、credential registry | 第三方原生数据不改；OC 自写外围/client 状态可复用轻量原语，但不强迫独立进程直连中心库 |

依据：[Catalog API](../../storage/api.py)、[模型](../../storage/model.py)、
[UnitOfWork](../../oc_app/platform/persistence/unit_of_work.py)、
[FileStore（P5 后替代已退役 atomic_file；上述表为盘点时态）](../../storage/files.py)、
[ContextTree](../../oc_app/platform/context_storage.py)、[filesystem boundary](../../storage/adapters/filesystem.py)、
[Desk](../../storage/desk.py)、[Memory](../../oc_app/modules/memory/adapters/markdown_repository.py)、
[Notebook](../../oc_app/modules/notebook/adapters/markdown_git.py)。

## 3. Catalog 的 32 条声明逐项核对

全部默认相对位置、scope、custody 与 recovery 字段见
[storage/core/layout.yaml](../../storage/core/layout.yaml)。下表保留每个逻辑 ID，并区分声明与调用证据；不是删除清单。
`storage.repository` 是包含多个子 store 的父容器，不能把父目录容量和子目录容量再次相加。

| Store ID | 当前介质与调用状态 | 收敛处置建议 |
| --- | --- | --- |
| `storage.repository` | durable Git 工作树父容器；Git 备份入口 | 保留文本版本化用途；与完整灾备仓库职责分开 |
| `storage.activation` | Git 中的激活/迁移状态 JSON | 作为部署恢复元数据保留，纳入 checkpoint |
| `platform.users` | Account 正常读写 JSON | 迁入 OC SQL；用户 hash/权限仍按敏感数据处理 |
| `platform.credentials` | Account 正常读写凭证摘要 JSON | 迁入 OC SQL；备份加密，不因只有摘要就公开 |
| `platform.device-authorizations` | 短期设备授权 JSON，ephemeral | 共享 SQL 实现可简化机制；恢复时丢弃/失效，不恢复过期授权 |
| `platform.ownership` | Schedule 所有权 JSON | 迁入 OC SQL，不搬 Hermes job authority |
| `recovery.legacy-runtime-db` | 按 principal 的旧 SQLite；normal read 禁止 | 与新库比对唯一数据后归档，不回到正常路由 |
| `oc.object-db` | 全局 SQLite，正常业务状态 | 统一 OC SQL 实现；本期建议沿用现有 SQLite，不强制换引擎 |
| `project.registry` | 项目 YAML 声明；检出声明校验器使用，未证明当前主写 | 核验是否 seed/legacy；不能与 SQL Project 自动视为双主 |
| `project.about` | YAML 路径声明；未检出明确直接运行调用 | 核验历史唯一内容；归正文/声明或退役 |
| `project.suggestions` | JSON；通过 paths helper 与 CLI 间接接线 | 机器维护状态进 SQL；如属投影，标出重建源 |
| `project.memory` | 正常 Markdown memory | 保留文件，统一文本写入 |
| `goal.context` | 正常 Goal 文本上下文树 | 保留文件与逻辑引用 |
| `memory.task-context` | 正常 Task 上下文文件树 | 保留文件，与任务状态 SQL/API 分开 |
| `project.docs` | legacy 文档目录；Project 仍保留回退读 | 比对新旧内容与引用后移除 fallback |
| `project.notes` | 通过动态 collection 路由使用 | 保留文件；不能因没有字面量 caller 判死 |
| `project.resources` | 动态 collection 路由；可包含任意文件 | 文件/大对象分策略，不强制纯文本 |
| `memory.global` | 正常全局 Markdown memory | 保留文件 |
| `resource.common` | 目录声明；未检出明确直接运行调用 | 待核历史内容与 owner，再决定归并或退役 |
| `ledger.audit` | 目录声明/自测；当前 Audit 主写证据在 SQL `record` | 核验历史导出；不要产生第二主账本 |
| `ledger.usage` | JSONL 计量与多个 JSON 采集状态 | 事件与游标一起进 OC SQL，可靠关联提交 |
| `team.operations` | 正常 ops/acquisition/learning/suggestions 文件容器 | 状态 SQL；skill/taskset 正文按文件处理 |
| `recovery.record-export` | recovery-only 导出，normal read 禁止 | 保留有期限的恢复材料，不参加业务回退 |
| `recovery.legacy-provider` | 旧 Hermes provider recovery 路径 | 本期不迁动；归 owner 恢复管理，无批准不删除 |
| `desk.files` | 全局 Desk；还被 Project 文档通过另一封装访问 | 共享同一文件写入协议；配额/trash/CAS 不分叉 |
| `provider.hermes.home` | resident home；provider-only | 原样保留；由 owner 定义备份，Ops 可调用 |
| `provider.skillopt-sleep.home` | 经动态 `provider_home` 接入 | 原生文件/技能产物纳入 provider 管理 |
| `provider.omnigent.data` | provider data/artifacts，含敏感数据 | 内部数据不动；由 owner 声明备份覆盖和一致性，不要求全系统同点 |
| `provider.omnigent.postgres` | Catalog 标 filesystem/native，Compose 实际运行 PG | 保持既有实例/配置；声明仅作 custody，不转为 OC 私有表访问入口 |
| `provider.omnigent.agents` | 目录声明/自测；未证实运行主写 | 不与当前生成 Agent bundles 位置混同；单独核验 |
| `cache.local` | 缓存容器 | 排除灾备；必须可安全重建 |
| `derived.indexes` | 索引/健康投影容器 | 备份重建说明与版本，不默认备份全部派生数据 |

补充证据：[paths 兼容映射](../../storage/paths.py)、
[Project 文档路由](../../oc_app/modules/project/context_storage.py)、
[项目声明 loader](../../oc_app/modules/project/adapters/declarations/catalog.py)、
[Operations 装配](../../oc_app/bootstrap/operations.py)、
[Omnigent Agent materialization](../../hands/providers/omnigent/materialize_agents.py)。
文本检索只能提供调用证据，无法证明没有动态/外部调用；“待核”项必须再做运行数据及历史使用核对。

## 4. 部署、外部 provider 与 Catalog 外持久化

### 4.1 核心服务声明去重

来源：[core environment](../../ops/environments/core.yaml)、
[runtime generator](../../ops/generate_runtime.py)、[生成 Compose](../../ops/compose/stack.yml)。
19 个服务名为：`omnigent-postgres`、`omnigent-server`、`oc-kanboard`、`oc-prefect`、
`oc-prefect-postgres`、`oc-work-automation`、`hermes-agent`、`hermes-provider`、`hermes-webui`、
`cron-hermes`、`cli-proxy-api`、`silverbullet`、`playwright-mcp`、`lark-mcp`、`otel-ingest`、
`oc-app`、`information-delivery-worker`、`oc-architecture`、`n8n`。

`oc-work-automation`、`n8n` 有 profile；额外 project 和 optional feature 不混入这个数字。
修改部署时应改源 fragment 与生成器输入，不手改生成文件。

| 系统 | 当前声明的引擎/数据落点 | 是否重复或遗漏 | 收敛方向 |
| --- | --- | --- | --- |
| Omnigent | PG 16、独立 database/user；root 内 provider PGDATA 与 data/artifacts | 与 Prefect 有两个声明，但不再以此认定本期须合并 | 实例/引擎不动；公开 API 使用，owner 自有备份由 Ops 调用 |
| Prefect | PG 16；另有 server home、client results 文件 | Catalog 未完整表达其数据库和附属目录；此处仅提示运维覆盖，不要求扩充 OC 私有访问层 | 既有部署不动；owner 自行管理与备份 |
| Kanboard | v1.2.53；data 挂载；未显式设置 DB driver | 官方默认 SQLite，但实际配置可以覆盖；不是已实测引擎 | 不因支持 PG 就改引擎；任务继续经 API 使用 |
| Hermes resident | agent/provider/webui 共用一个 resident home；provider 挂载只读 | 三个进程不是三份 home；源码 named volume 可重建 | 一个实例资源 ID，多个读写者；native 备份 |
| Hermes cron | 独立 state root，home 为其子目录 | 不在默认 resident home 下；不能漏备份 | 注册 `hermes/cron` |
| Team / Notebook Hermes | 各自 state root、home、run receipt、execution budget | 必需 extra projects；不是 resident 的目录别名 | 保持原生 home；OC 自写外围状态另判 owner，备份流程可独立 |
| Information Hermes | 可选实例 state/home；inbound spool | pending/dispatched 与幂等状态不能当缓存 | 独立备份声明队列/预算/receipt 覆盖，不要求统一引擎 |
| Notebook / SilverBullet | 外部 Vault；应用设置只读浏览 | 共享一份正文，不是第二 Notebook DB；volume 本身未设 OS 只读 | 登记 external native root，保留原生编辑/同步 |
| SkillOpt sleep | provider home、skills/taskset/workspace 文件 | 有动态 Catalog 接入；状态与产物分类仍需细化 | provider 管理 + 文件策略 |
| n8n | 可选；named data volume、加密 key，未配置外部 PG | 此轮未核实固定版本引擎/PG 兼容，不把 volume 当引擎证据 | 内部存储不改；若启用则接入其原生管理/备份流程 |
| Happy relay | 可选 standalone；PGlite、本地 data/files、master secret | 不是另一个完整 PG server；旧 PG/Redis/MinIO 拓扑已废弃 | 正常保留产品边界，不 fork；owner 自行管理恢复材料 |
| LangBot / RSSHub | 可选；LangBot data/plugins；RSSHub 未声明 Redis；poller 保存 seen 去重状态 | 插件数据引擎需核实；seen 游标不是随意可丢的缓存 | provider 不改；OC 自写 connector 游标明确归属与可靠备份 |
| Inference router | repo-relative config/auths/logs 挂载 | auth 是 secret，日志与配置不应同一备份政策 | 配置归配置、身份加密、日志限期 |
| Lark MCP | named volume 保存本地状态/token | 不是无状态工具服务；Catalog 未覆盖 | 身份材料安全恢复或重新授权，策略显式 |
| Telemetry | OTLP HTTP 收集后折叠到 usage ledger | 未声明独立时序库；不能重复计成新数据库 | 统一 usage 事件、去重与采集游标 |
| Cockpit | gateway/panel 无业务 DB mount；两套 Tailscale state | 两个身份不是冗余业务库；构建输出可重建 | 身份安全恢复/重新入网；不把浏览器状态吸进主库 |
| Edge / bridges / browser tool | TLS/tailnet 身份、socket/config；未见其余持久业务卷声明 | 外围宿主机不等于核心单机；证书与临时运行数据不同 | 环境资源登记，外部依赖/重新签发策略 |

主要部署证据：
[Omnigent](../../hands/providers/omnigent/compose.yaml)、[Automation/Kanboard/Prefect](../../automation/runtime/compose.yaml)、
[Cron Hermes](../../hermes/instances/cron/compose.yaml)、[Team Hermes](../../hermes/instances/team/compose.yaml)、
[Notebook Hermes](../../hermes/instances/notebook/compose.yaml)、[Information Hermes](../../hermes/instances/information/compose.yaml)、
[SilverBullet](../../oc_app/modules/notebook/providers/silverbullet/compose.yaml)、
[n8n](../../hermes/providers/n8n/compose.yaml)、[Happy](../../hands/remote_access/happy/docker-compose.yml)、
[Router](../../substrate/inference/router/compose.yaml)、[Lark](../../substrate/tool_access/providers/lark/compose.yaml)、
[Cockpit](../../cockpit/docker-compose.yml)。

Kanboard 官方依据：[默认配置与数据库驱动](https://docs.kanboard.org/v1/admin/config/)、
[PostgreSQL 支持](https://docs.kanboard.org/v1/admin/postgresql/)。
产品支持 PG 不代表当前固定镜像已验证 `pdo_pgsql`，也不代表改连接串就能搬走旧 SQLite 数据。
此兼容性事实仅作为调研记录；按最新范围，Kanboard 换库不属于本期执行计划。

### 4.2 原生文件、客户端和非中心数据

- **Project Git/workspace**：正文可能在已确认的 native workspace；中央引用不是正文备份。代码 remote 也不能覆盖未提交/未跟踪文件。
- **Notebook**：默认 Vault 独立于 storage root；现有同步脚本明确存在 Mac Obsidian、服务器、GitHub 三方副本。默认保留原生文件体验，不等待用户重新说明后才设计。
- **OC Client**：`OC_CLIENT_HOME` 或用户目录中的客户端状态；checkpoint、outbox、binding transaction、migration receipt 必须在本机可用。见 [Client layout](../../distribution/client/state/layout.py)、[安装事务](../../distribution/apply/transaction.py)。
- **客户端凭证**：独立 workload credential 文件与 desired-state index；旧 access-token 仅兼容回退。见 [ConnectionRegistry](../../distribution/client/connection.py)、[撤销流程](../../distribution/client/credential_lifecycle.py)。不能明文吸进中心 Git；可重新签发者默认走重建流程，必要归档必须加密且登记作用域。
- **浏览器**：local/session storage 保存偏好、交互状态；服务器身份与投递不是浏览器的权威。见 [浏览器 KV](../../cockpit/web-next/src/state/persistence/storage.ts)。本机唯一未提交内容需另行识别，不能笼统说全可丢。
- **源码声明/生成物**：人工配置、schema、skill 源文件走代码/内容 Git；编译 release、Agent bundle、health/index 分别按可重建产物处理。
- **文档提及的历史/外部栈**：例如 [Dify 部署 runbook](../dify-deploy-runbook.md)不构成当前 core 在线实例证据，列入后续宿主机核验，不擅自迁入本期核心库。
- **旧顶层目录**：本轮受跟踪文件统计中 brain-mcp、context、workitem、project、project-intent、runner、goal、dumper 为零；这不授权清除本机未跟踪目录。

## 5. 明确的收敛风险，不只是目录数量

| 风险 | 当前证据 | 必须采取的设计约束 |
| --- | --- | --- |
| 同库不共事务 | Information 先提交 Outbox，再单独保存 event | 业务更新与消息意图参加同一 UoW；网络发送在提交后 |
| 同一树多写入协议 | Project 六文种走 ContextTree，Workspace 走 Desk | 共用锁/CAS/安全写原语；备份锁必须覆盖实际写者 |
| 不完全注入 | ApplicationServices 的 Catalog 与默认 SQL 路径有不同配置来源 | 单一生产存储配置，测试显式注入 |
| 隐式路径旁路 | Team Draft 从 root 拼路径，Account 覆盖环境，Notebook 外部根 | 地址登记与 native 边界；不是简单禁止外部目录 |
| Legacy fallback | Project 新目录为空/缺文件时读旧 docs | 先 diff/hash/引用核验，迁移后删除旧读路径 |
| 声明不等于主写 | registry/about/audit 等没有同等运行证据 | 按 owner、读写者、唯一内容确认后退役 |
| 计量重复窗口 | 采集 delta append ledger 后再保存游标，非共同事务 | usage event + cursor 原子提交/去重；游标丢失会重复计量 |
| Provider 状态被误当 cache | budget 限额、inbound spool、run receipt | 按运行语义恢复或显式失效；不能随意删除重建 |
| 寻址未统一实际操作 | Catalog 只有 filesystem/SQLite，provider instance 仅 default | 本期收口 OC 连接/文件工厂；第三方沿用部署身份供 Ops 引用，不扩成私有存储访问层 |
| 自动化门禁覆盖不全 | 当前 path checker 有范围/字面量局限与 stale allowlist | 新规则覆盖所有一方写入根；治理 driver/env/path 旁路 |

事务证据：[queue_delivery](../../oc_app/modules/information/application/service.py#L145-L161)。
Provider 状态证据：[resource service](../../hermes/resource_agents/service.py#L24-L60)、
[InboundSpool](../../hermes/instances/information/inbound.py#L45-L91)。
旧目录证据：[Project fallback](../../oc_app/modules/project/context_storage.py#L65-L85)。

## 6. 现有备份与恢复能力

| 机制 | 确实保存/校验什么 | 当前缺口 |
| --- | --- | --- |
| Storage Git backup | 对 durable Git 工作树 add/commit，扫描 staged secrets，push 后核对远端 HEAD 并写 receipt | 不自动包含所有 SQLite/PG/provider；不冻结业务写者；不是跨介质一致快照；并未普遍禁止大二进制 |
| SQLite backup | SQLite backup API、一致单库拷贝、integrity/version/hash manifest；拒绝覆盖现存恢复目标 | 是可复用单库能力，不是全系统统一调度或离机备份 |
| Desk snapshot | Desk 写锁、文件/目录元数据及 hash，恢复到空位置 | Project 的另一条文件写路径不共用此锁，不能视为覆盖全部写者 |
| Hermes provider snapshot | 要求声明 source stopped；白名单配置、memory、cron、scripts/skills/plugins/workflows | profiles/sessions 仅建空目录；不包含原生 SQLite 状态，不能称完整会话备份 |
| Omnigent backup | PG custom dump + artifacts tar + 校验与 manifest | DB dump 与 tar 先后执行，未停 provider writer；不含所有 provider data/auth/config；默认备份仍在 live storage root 内 |
| Omnigent validation/restore | 格式、checksum、锁定版本、安全 tar 校验；恢复脚本能执行 pg_restore | 自测检查 payload 不等于真的空库恢复演练；本轮未执行破坏性恢复 |
| Notebook backup 脚本 | 本地 commit → pull/rebase/autostash → push，核对远端 HEAD | 实际承担双向同步，不是独立的一向灾备；远端删除也会同步回来 |
| Host cron / heartbeat | Notebook 15 分钟同步、usage sweep 等；heartbeat 检查近期 commit 与 sweep | 未见覆盖全部数据库和 provider 的统一备份 schedule；近期 commit 不证明全部恢复材料已上传 |
| Storage doctor | Object DB、legacy、Desk、Hermes contract、Git receipt/snapshot health | 不覆盖所有 PG、Notebook 完整恢复和外围数据；绿灯不等于全系统可恢复 |

实现依据：
[Git backup](../../storage/storage-ops/backup_git.py)、[SQLite backup](../../storage/sqlite_backup.py)、
[snapshot orchestration](../../storage/storage-ops/backup_snapshot.py)、
[Hermes 原生 SQLite contract](../../storage/provider_home.py#L704-L727)、
[Omnigent backup](../../hands/providers/omnigent/operations/omnigent-backup.sh)、
[Omnigent restore](../../hands/providers/omnigent/operations/omnigent-restore.sh)、
[Notebook 同步](../../oc_app/modules/notebook/operations/notebook-backup.sh)、
[Host cron](../../ops/deploy/reconcile_host_cron.py)、
[Heartbeat](../../storage/storage-ops/learning_heartbeat.sh)、[Doctor](../../storage/storage-ops/doctor.py)。

当前缺口仍需如实展示，但不靠统一第三方内部实现来补。
OC 自有备份补齐必要数据/引用、离机材料与空环境恢复；provider 各自流程声明覆盖范围和一致性，由 owner 按原生方式完善。
Ops 可集中调度与汇总，允许独立时间点、不同格式和逐项接入；同次运行不代表全系统一致快照，未接入项不能伪装成功。
只把 manifest 提交 Git、把 dump 留在原机器，**不满足用户“数据备份到 Git”的要求**。

## 7. 尚需指定环境才能完成的运行态核验

这不是要求用户手工列清单，而是后续只读采集任务；不得用源码推测替代。
OC 自有部分服务于本期迁移；provider 部分仅服务于运维登记/独立备份，不读取私有 schema 来驱动业务，不是本期 OC 重构的全部前置条件。

1. **物理资源去重**：运行/停止容器、Compose project/profile、数据库实例/database、bind/volume 的实际宿主路径；处理 symlink、父子目录及多个容器共挂，不重复计量。
2. **规模和成本**：每逻辑资源 bytes、文件/对象数、表行数、日增长、最大对象、写入频率；PG 版本/扩展/连接数；Git/LFS 远端配额与备份时间。
3. **当前读写者**：API、worker、host cron、Notebook sync、直接写文件的 Agent/编辑器、provider；收集匿名化写者和时段，不采集内容/凭证。
4. **旧新唯一数据**：legacy DB/Project docs/Team draft/catalog-only 条目与现行数据做 hash、ID、引用比较；最后修改时间不能单独证明可删除。
5. **真正备份范围**：宿主机额外 cron/systemd、远端仓库与 LFS payload、现有 archive、密钥保管、最近一次空环境恢复结果。
6. **外部依赖**：Mac/client 唯一工作树、外围 Cockpit 身份、可选 Happy/n8n/LangBot/Dify 是否启用；不能声称核心单机备份自动包含别的机器。

产物应是可机读资源表：`resource_id`、`store_ids`、`owner`、`classification`、`backend_ref`、`instance`、
`database_or_root`、`writers`、`environment`、`size`、`backup_policy`、`restore_recipe`、`migration_state`、`retirement_condition`。
地址可以脱敏登记；连接 secret 只记录引用。

## 8. 本轮验证结果与限制

- WSL Ubuntu 中 master 已同步至本页基线；未提交或推送本轮文档。
- layout 校验：32 stores / v2；隔离 selftest：12 passed。
- SQLite backup 隔离 selftest：6 passed，包含当前 Project aggregate、版本与现存目标拒绝覆盖。
- Omnigent backup validator selftest：passed，覆盖闭合集合、checksum、source lock 与 tar 安全约束。
- 初审 path boundary checker：18 denied、6 explicit exceptions、121 structural allowances、3 stale allowlist；不能把所有命中等同线上违规。
- 未执行全应用测试、真实 PG 恢复、全系统停写快照、真实 Git/LFS 上传/拉取、生产数据/容量审计。
- 交付是重构输入和建议，**不是已经统一完存储、迁完数据或证明备份完整**。
