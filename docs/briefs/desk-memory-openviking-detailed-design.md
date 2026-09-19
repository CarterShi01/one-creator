---
doc: brief
title: "Desk 与 Memory：OpenViking 正文托管详细设计"
status: implementation
last_reconciled: "2026-09-18"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# Desk 与 Memory：OpenViking 正文托管详细设计

用户已授权按步骤实施，要求遵循现有 OC 框架、简化少量数据迁移，Notebook 完全排除。
本页保留设计合同；已实现与验证状态见[执行计划](desk-memory-openviking-execution-plan.md)和
[9/18 退役证据](../evidence/desk-memory-local-retirement-2026-09-18.md)。用户现明确要求实际删除旧代码，
覆盖 9/17 保留本地正文模式的设计；[9/17 证据](../evidence/desk-memory-openviking-2026-09-17.md)
只代表历史版本，不重写。当前为 **implementation / local-verified**，唯一 OV 正文实现已落地；
不声明全仓 PASS。旧实际数据未删除，生产未迁移、未部署，无 commit。

## 1. 范围与不变量

- 将 Desk-owned Workspace 模块、capability、API/Actor/Application 和注入字段改名 Desk；ProjectWorkspace、机器执行目录和已有公开 desk/memory URI 与 HTTP/MCP 名称保持。
- Desk＋全局/项目长期 Memory＋TaskContext 共用一个原版 OpenViking 服务和 content Resource 根，各自分支；不新建 Knowledge 母域，不永久保留正文双写或索引同步。
- Project 既有 Desk 文档目标、Project 对 Memory 的访问必须使用同一正文源；Project Git 目标、Goal、Notebook、Hermes native Home 和 OC SQL 不迁。
- API → Application → Domain / Adapter 不变；授权、archive、managed document、Knowledge Promotion 均由原 owner 解释，Storage 不 import 业务。
- 构造、Contexture compile/inspect 和声明生成不得联网、初始化 DB 或模型；模型与文件访问仅发生于显式操作。
- HTTP 与 MCP 共享同一 composition；provider 密钥不下发浏览器/Agent，调用者不能选择任意 account、provider URI 或存储根。

## 2. Provider 与配置

固定 OpenViking v0.4.20，镜像 digest 为 sha256:b9827753d035f4157b5b318865907fd18f738924ad6398c86feb1182f209825b；仅使用公开 HTTP API，不修改/导入服务内部 Python 或私表。镜像使用官方 without-bot 方式关闭 VikingBot；不接 session capture、native Memory extraction 或 Compile。

Storage-owned provider 客户端、配置、错误与 namespace capability 通过 Storage 公共 API 暴露。
Memory 与 Desk 各自 adapter；TaskContext 有独立文本 adapter。Compose/config/runtime/operations
跟随 provider；OpenViking 是 core required 独立 project，不再依赖正文 feature 开关。

正文唯一支持 OpenViking；真实 `build_service_host` 与 automation 必须读取完整 endpoint、
受限凭据、Resource root、协调状态位置等配置，拒绝 `local`、缺配置报错，并通过显式初始化/激活。
`ApplicationServices` 未注入 content 时仅构造 `OpenVikingStore(config=None)` 冷句柄：
compile/inspect 不初始化 I/O，首次正文操作 not-ready，不创建本地/远端空库冒充成功。
不可达/未激活失败关闭，不保留 local 兼容模式、fallback 或双写；HTTP/MCP 仍共享同一应用图。

## 3. Namespace 与授权

合法 Resource 根下的 content/desk 保存 Desk；content/memory/global 保存全局 Memory；content/memory/projects/项目保存长期正文与 tasks/任务/context。外部稳定业务 ref 不变，映射归 owner adapter，不新增 content:// 公共协议。

一期 provider 只允许 OC 受管调用者访问：一个部署级最小凭据，私网/容器网访问，无浏览器直连编辑与无绕过 OC 的第二 writer。OC 逐请求按原 actor/global/project 权限限定 branch；搜索同样只向获准子树发请求。共同根/混合权限父目录摘要不得向用户或 Agent 返回；受限分支不能跨域 move、trash 或 restore。未来直接多用户访问 provider 须另验 ACL，不能复用本期服务凭据。

Provider 的物理数据与认证/索引按 opaque volume 管理，Storage Catalog 只声明 custody。OC 不把其中内容当 derived cache，也不直接寻址其内部 RAGFS 文件。

## 4. 并发、保存与失败

OV v0.4.20 没有公开内容 If-Match；不伪称原生 CAS。采用当前单机 OC 部署可验证的边界：所有 OC writer 共用一把已初始化的进程间文件锁，只有该入口拥有写凭据；锁内读当前原始字节/hash、核对 expected etag、执行完整正文 replace/create、验证写后 bytes。多主机 writer、provider UI/MCP 直接写不受支持，配置与测试明确拒绝伪装为分布式事务。

复用 Storage 的文件锁/安全发布原语，不另建消息队列或数据库版本平台。协调目录只保存锁与小型未决操作记录，不保存业务正文。网络超时/可能部分提交时记录 unknown，禁止自动重放 append、move、trash；未决结果必须经公开 API 对账，无法确定原请求结束时保持写入阻塞，不让后续 CAS 跨过未知操作。安全可判断的失败与 committed-but-refresh-failed 分开转换。

已实现的有限重试仅限公开 batch write 的写前 `path_busy`：必须同时核对 HTTP 409、
`CONFLICT`、`retryable=true`、匹配 resource 与单 write 路由/操作，保持同一锁和 payload，
受次数及累计 deadline 限制。普通 409、写后/验证阶段 busy、超时、断连或部分提交均不能
借此重放；pending/unknown 继续阻断全部协作 writer，不以重试支持多 writer 绕过协调。

binding 与 pending 绑定 endpoint/root/`credential_sha256`；摘要不保存明文 key，
但只证明配置 key binding，不是远端 tenant/account 身份或 ACL 的认证 proof。
换 key 不自动 rebind，不允许新 coordination 绕过旧 pending。

`reconcile` 默认只读。确认须匹配 pending/identity/receipt/expected outcome，并提供
operator evidence：全 writer 停止、旧请求终止、provider 已重启；锁内重新验证原 receipt
的 known-after 后才 acknowledge。只见 known-before、任意替代正文或不明结果均拒绝；
不是 blind-clear、自动 repair 或新 DB queue。operator attestation 不是远端终止的数学证明，
清 pending 也不等于 owner 的多步骤 trash/restore 已完成。

业务 append 采用锁内读/生成最终正文/完整保存，不盲目重试远端 append；ADR 去重保持原语义。锁不是业务规则：Memory 仍决定标题、去重与格式；TaskContext 仍决定文本大小、受管路径、archive 和引用。

Desk 保留 binary-safe read/write、强 etag、quota 与不覆盖恢复。原生公开传输的容量限制必须显式公开并前置拒绝，不能将原本 1 GiB 默认冒充在 OV 已受支持。v0.4.20 binary batch 的 8 MiB 限制作为首个可验证传输上限；更大附件未通过真实原版传输验证时明确 capability unavailable，不分块重造对象存储。此限制是交付中必须揭示的已知边界，而非静默截断。

回收采用 provider 自己的内容树内专用隔离分支与有界收据，通过公开 API 操作；不把回收正文写到 OC 本地。禁止通用搜索/列表包含回收与内部收据。恢复限制 original path 与所属 Desk/Project 前缀，目标占用则冲突，不覆盖。

目录 move/对账 manifest 当前限制 4096 nodes / 64 MiB（包括 owner 内部收据）。
读取 byte budget 是完整下载不超过 8 MiB 的文件后截取返回正文，不是网络 byte budget；
本期未实现可证明受该 budget 限制的远端 range/stream 读取。

## 5. 文本树、Project 与现有框架

长期 Memory 实现现有 DocumentRepository；TaskContext 实现 list/read/write/append，保持 bare sha256 等已有返回形状。共享文本格式代码仅抽取稳定 DTO/格式原语，不引入 provider 到 Domain；本地 Goal/Notebook 保持原行为。

本地 Desk engine、OC `DeskFactory`、`MarkdownMemoryRepo`、`TaskContextStorage`、
`projectDeskContext` 及本地 Desk 文本实现已删除，不改名藏入 legacy；远程 adapter 不假扮本地路径。
已由 composition 注入项目受限文本树能力：Project 只传已授权 actor/项目/文种，Desk owner 负责范围和 quota/trash。Project Memory 路由复用相同 Memory 正文后端，避免本地第二真源；其他 notes/resources 未批准迁移的集合保持原本地 store。

迁向本地的 context_cutover writer/CLI 和三个专属 tests 一并删除。纯 Desk errors/ref
保留于 [desk_contract](../../storage/desk_contract.py)，共享 inventory 移到
[tree_inventory](../../storage/tree_inventory.py)，[file_recovery](../../storage/file_recovery.py) 保留。
通用 FS/SQL、Notebook、Goal、Project Git 与 notes/resources 不删除；删除实现不等于删除实际数据。
核心 7 个生产文件 + 3 个旧测试已由 WSL 验证删除且无旧 imports；无人使用的
`MemorySearchRepository`、`search_work_memory` 与旧 `unsupported on local` 分支一并移除。
现行正文接缝见 [Desk OV adapter](../../oc_app/modules/desk/adapters/openviking.py) 和
[Memory/Task OV adapter](../../oc_app/modules/memory/adapters/openviking.py)。

命名切片迁移模块、capability、API/Actor/Application、workspace_api；外部 `desk/*` 和 `/v1/desk/*` 不变。storage health 保持原 URL/收据形状，避免改名捆绑新的通用服务框架。所有 ProjectWorkspace 命名保持。

## 6. 模型、搜索与观测

生产模型独立由 OV 原生配置；embedding 与 HY3 类生成模型分开，不假定聊天端点支持 embeddings。模板提供可配置 OpenAI-compatible VLM/embedding；不读取现有凭据到模型上下文，不启动付费调用。测试使用隔离 loopback 模型协议夹具验证 API，真实模型质量/成本不由夹具证明。

默认不用 planner/rerank/native memories/Bot。文本热写测试 vectors_only 与默认派生状态；按 owner scope 的 find/grep 作为增强能力，不以语义检索代替正式 Task ref 读取。基础正文状态、语义处理状态、依赖健康分开，health 200 不代表数据恢复成功。

MCP `desk/search`、`memory/search` 与对应 HTTP GET 已实现；Cockpit 显式提交语义查询。
请求按 ACL 限定非空 target scope，仅接收 L2 资源命中，排除隐藏/回收与共同父目录摘要，
再由原 owner 读取正文。provider 不可用时明确失败，不降级本地搜索冒充 semantic。
新增真实服务搜索测试仍使用 fake embedding/VLM 协议模型，不证明检索质量或真实成本。

## 7. 部署、迁移与验收

部署使用 Ops existing required_projects/startup-catalog 路径，OpenViking 为 core 必需独立 project；
provider-native store 和显式 content 激活范围保留，不更改既有 SQL migration checksum。
模型配置/secret 引用与数据卷按 owner 管理，源代码中不存密钥。
运维模板只追加 required 配置，不修改旧行；Ops 6 artifacts check 与 deployment plan 已 PASS。

数据少可简化为：停止应用/调度与全部 writer → 显示 Desk/Memory 范围清单 → fresh 或 copy
（含显式 initialize/binding 激活）→ public API 逐文件 hash/ref 核对 → 独立批准 OV 应用启动。
`desk.files`、`memory.global`、`project.memory`、`memory.task-context` 均改为 recovery、
`normal_read=false`；OV operations 离线只读这些来源，不写回旧正文、不删实际旧数据。
通用 recovery 与历史 snapshot/doctor 保留冻结来源检查，不代表当前远端正文备份已验收。
工具从固定 allowlist 出发，不枚举/迁移 Notebook、Goal、Project Git、notes/resources 或真实 secrets。
新安装可显式 fresh 初始化，禁止普通 read 偷偷建空远端根。

CLI plan、fresh/copy、verify、status 与 reconcile 已实现。首次 initialize 即写 active binding，
并非 copy 完成后才 active；copy/verify 未完成时应用/调度须保持停服，不再提供本地正文模式。
启动要另行确认无 blocked/pending、完整源校验与目标 root/ACL，统一 endpoint/root/key/coordination。
Catalog 追加两个 provider stores，旧 32-store 历史记录不重写；当前 schema 为 34 stores。
完整 OVPack export/import/restore **尚未全自动实现或完成生产演练**；人工恢复说明不算验收。
生产还需实际私域地址/防火墙、批准模型与 key、UID/卷权限及 clean deploy 环境。

9/18 统一 **109 tests PASS / 85.325s**（48 provider + 34 operations + 16 business + 7 search +
4 retirement）；之后新增 1 项真实 seed 入口/输出走 fake HTTP 的测试，retirement 独立
**5/5 PASS / 3.635s**，不是单次 110，也不是原版 live E2E。
新增测试覆盖旧文件/导出 absent、cold 无网络/DB/FS 初始化且正文拒绝、legacy 地址 runtime 拒绝、
automation 同 store 且拒 local。固定 digest 原版 **18 scenarios / 2 unittest PASS / 111.775s**，
含 no-config HTTP 503；fixtures 零付费，仅证协议、不证质量。

原业务 12 checks、文件/Catalog/备份回归及 contracts/domain/owned boundary、role map checks 均 PASS；
SQL 冷装配 **2 targeted PASS / 48.702s**（Notifications 计数 16→17），不代表 SQL full suite 通过。
Panel build + **8 tests PASS / 193ms**；最终文案修改后 UI **3 tests PASS / 18.7s**。
完整后端架构 **20 modules / 8 edges / 0 legacy paths PASS**；startup catalog 临时 index 验证 **33 项 PASS**，真实 index 未改；
原版 copy/resume/verify **1 unittest PASS / 19.503s**。
全 E2E 被 coverage manifest schema unsupported 阻塞，现有 SQL/registry 合同漂移与前端 full build
handbook props 旧阻塞仍保留。完整分层结果见[9/18 证据](../evidence/desk-memory-local-retirement-2026-09-18.md)。

验收分层：静态依赖与rename边界 → 单元/契约故障夹具 → 真实固定镜像+loopback模型协议 → 既有 Desk/Memory/Task/Project/HTTP/Contexture 编译 → deployment/声明生成 → 生产剩余门报告。生产启用需要目标环境、私域地址与模型凭据；无这些条件时完成可自主完成的代码/镜像验证，并明确生产未启用，不冒充全量上线。
