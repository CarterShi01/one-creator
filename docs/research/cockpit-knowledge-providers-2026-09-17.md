---
doc: research
title: "Cockpit Desk、空间记忆与笔记：OpenViking Provider 选型"
last_reconciled: "2026-09-17"
---

<!-- markdownlint-configure-file {"MD025": {"front_matter_title": ""}} -->

# Cockpit Desk、空间记忆与笔记：Provider 调研与建议

> ⚠️ 历史调研档：本文保留 provider 选型过程；当前正文架构以设计树和部署声明为准。

> ⚠️ 调研快照，不是已批准 ADR、实施完成报告或生产审计。基于本次同步后的 master、官方文档与发布说明。
> 本轮仅同步代码、只读研究并记录结论；没有部署候选服务、访问真实 Vault/凭证、调用付费模型或迁移数据。
> OpenViking 关键行为核对到 v0.4.20；其他项目同时使用发布版本和滚动文档，不能把 main 的所有功能视为固定版本保证。

**同日范围更新：用户明确 Notebook 放第二期，第一期研究 Desk＋空间－记忆，并要求评估“正文直接托管”，而不只是索引。最新结论见第 9 节。第 0–8 节保留首轮研究快照；其中“必须保留 OC 本地原件”“只做派生索引”的推荐不再是预设约束。是否采用/迁移仍未批准。**

## 0. 先回答四个问题

1. **灵感成立，但要改定位。** OpenViking 适合作为文件/笔记之上的语义检索与目录摘要 provider，不适合直接接管现有 Desk 或 Obsidian Vault。文件变多并不自动意味着必须引入 RAG；先区分找文件、管理文件和理解内容。
2. **没有脱离资料构成的“最佳”。** Markdown/技术资料/目录上下文优先验证 OpenViking；扫描 PDF、复杂表格优先验证 RAGFlow。低运维可看 AnythingLLM；企业连接器看 Onyx；图关系看 LightRAG。网盘/DMS 则是 Nextcloud/Paperless-ngx，不与 RAG 混排。
3. **两个模块都有潜在收益，但不是两个都迁移。** 首期只对 Desk 选定目录加索引；机制通过后，Notebook 只读、按目录 opt-in。笔记在 OpenViking 中是 Resources，不是自动抽取的 Agent Memory。Obsidian 继续编辑，Markdown/Git 继续保存原文。
4. **原版独立部署＋OC 薄适配可行，也符合仓库原则。** 不 fork、不改 provider 内部、不共享其数据库。OC 仍须负责授权、来源/版本映射、增删对账、回链与失败状态；“薄”不等于仅反代 HTTP。

**本轮决策强度：建议进行可撤销 PoC，不建议直接宣布采用或开始全量迁移。**

## 1. 当前实现：两个入口不是同一种存储

| 对象 | 实际链路与权威源 | 现有能力与主要不足 |
| --- | --- | --- |
| 知识－文件 | FilesSurface → `/api/desk/*` → `/v1/desk/*` → Workspace/DeskFactory → OC central Desk | 当前目录名称筛选、排序、上传、移动、回收/恢复；不是跨库全文或语义检索；二进制预览显示 Base64 |
| 知识－笔记 | Knowledge UI → notebook read/capture → NotebookRepository → MarkdownGitNotebook → 外部 Vault | metadata-first、按需读、capture/CRUD、mtime CAS、trash；搜索是逐文件逐行子串匹配 |
| Memory | OC Memory 模块 | Task 执行记录与 curated 长期记忆分开；不能把检索索引或自动生成摘要提升成长期事实 |
| Project 文档 | Project policy → Desk 或 Project Git，文种唯一写目标 | Knowledge Promotion 有审批与来源；不能以“自动知识整理”绕开 |

代码与现行设计依据：

- [文件 UI 与当前目录筛选](../../cockpit/web-next/src/surfaces/system/system-surface.tsx#L195-L265)。上传使用浏览器整文件 Base64，不是大文件流式上传；更换搜索后端不会自动修复这些交互局限。
- [Notebook 扫描、metadata 与搜索](../../oc_app/modules/notebook/adapters/markdown_git.py#L37-L84)。metadata 默认最多返回 300 条，但仍先枚举全部 Markdown；规模问题不只有 embedding。
- [Desk activation 与原根身份](../../oc_app/modules/desk/adapters/desk.py#L15-L36)、[Desk custody](../../storage/core/layout.yaml#L172-L178)。它还承载部分 Project 文档，不只是一个可随便换掉的 UI 文件夹。
- [Notebook 当前边界](../../oc_app/modules/notebook/README.md)：Obsidian 是人的编辑端；可选 SilverBullet 是同 Vault 的只读 serving provider，其索引可重建。README 仍有 local-implemented / production-blocked 标记，本次没有核验线上状态。
- [Notebook Git 同步脚本](../../oc_app/modules/notebook/operations/notebook-backup.sh#L1-L56)：服务器与其他工作副本通过 Git 枢纽同步，冲突停止。15 分钟是注册周期，不是端到端新鲜度 SLA，更不是已完成灾备证明。
- [知识系统现行设计](../design/20-modules/knowledge.md#L17-L54)：Desk、Notebook、Memory、Project 文档是不同 authority；渐进披露已经是 OC 原则，不是需要整体迁入 OpenViking 才能获得。

**不要误读既有名称：** [ADR 0127](../adr/0127-retire-cockpit-semantic-catalog.md) 退役的是 Cockpit 的系统概念卡/Prompt Catalog，不是禁止业务资料检索；新能力也不能借机复活另一份系统模型。

## 2. OpenViking：值得借用什么，不能期待什么

### 2.1 适合的部分

截至调研时，[OpenViking 官方仓库](https://github.com/volcengine/OpenViking)约 37.8k Stars，最新发布为 [v0.4.20](https://github.com/volcengine/OpenViking/releases/tag/v0.4.20)。这是影响力/活跃度快照，不是质量或规模验收。

- **虚拟目录是上下文组织方式。** Resources、Memory、Skills 通过 `viking://` 寻址；目录上下文可参与检索，而不只是扁平 chunk 列表。
- **L0/L1/L2 分层读取。** 先看摘要、概要，再按需取详细内容。适合 OC 的 metadata-first、Agent 预算和项目子树检索。
- **服务型边界已存在。** [固定版 API 概览](https://github.com/volcengine/OpenViking/blob/v0.4.20/docs/en/api/01-overview.md)包含导入、任务状态、find/search、内容、删除、导出等公开接口；无需把其源码嵌入 OC。
- **不强制火山云。** [固定版部署指南](https://github.com/volcengine/OpenViking/blob/v0.4.20/docs/en/guides/03-deployment.md)支持独立 HTTP、本地 RAGFS/VectorDB；模型可以云端或本地。自托管数据不等于模型调用不会出网。

**适配假设而非实测结论：** 当用户的问题是“某个项目的资料在哪里、哪份相关、多个文件讲了什么”，保留层级的 OpenViking 比单纯文件名过滤有潜在收益。目录本身很乱、文件以扫描件为主时，优势未必成立。

### 2.2 固定版核实的限制与风险

| 事实 | 对 OC 的含义 |
| --- | --- |
| [资源导入](https://github.com/volcengine/OpenViking/blob/v0.4.20/docs/en/api/02-resources.md)会解析、转换并可能拆分文档；`no_split` 仍执行格式转换 | L2 是 provider 存储的详细内容，不是所有格式都能无损还原上传原件；文件原件仍留 source authority |
| 同一资源接口的 `to` 是精确刷新目标；目录里本次未生成的旧内容可能被移除 | 不能把单文件更新发到整个知识库根；导入边界必须独占且可识别 |
| `temp_file_id` 上传是静态快照，不能使用正数 `watch_interval`；可重读 URL/Git 等才适用 watch | 不是把本地 Vault mount 给服务就自动增删同步；不能把 watch 与双向编辑混淆 |
| 导入含异步语义处理，响应成功/`accepted` 不等于索引完成，批量导入可能部分失败 | 保存 task receipt，检查终态及 failed-files；UI 分开“已保存”和“可检索” |
| [WebDAV Phase 1](https://github.com/volcengine/OpenViking/blob/v0.4.20/docs/en/api/20-webdav.md)的 PUT 只接收 UTF-8，非 UTF-8 返回 415 | 不是 Obsidian 完整 Vault 的同步后端，附件与插件/链接语义不能据此宣称兼容 |
| [ACL](https://github.com/volcengine/OpenViking/blob/v0.4.20/docs/en/concepts/15-acl.md)默认关闭；开启不会自动把旧共享资源变为私有；ACL 限于 account 内共享 resources | 必须显式规划身份、私有 scope 和权限；管理员/root token 不能下发浏览器或通用 Agent |
| [发布说明](https://github.com/volcengine/OpenViking/releases/tag/v0.4.20)包含 Compile 接口迁移、参数移除与回滚读取任务状态的兼容边界 | 固定版本与镜像 digest，并做契约测试；`/api/v1` 不能当作永远稳定的保证 |
| [主项目许可证](https://github.com/volcengine/OpenViking/blob/v0.4.20/LICENSE)为 AGPLv3；CLI/examples 有不同许可 | 旧资料的“Apache-2.0”不适用于当前整个主项目；独立 API、不修改上游不自动免除分发等许可义务 |

资源文档的本地文件 watch 示例与“上传快照不可 watch”的明确合同存在不一致；不据示例承诺功能。[本地同步请求 #4227](https://github.com/volcengine/OpenViking/issues/4227)也说明不能将其当作完整本地目录同步产品。

### 2.3 解析、整理和 Memory 必须分开

- PDF/Office/Markdown 的支持不等于中文扫描件 OCR、复杂表格及 Obsidian wikilink/embed 已准确支持。PDF 默认文本解析不能等同 OCR；中文扫描件应单测并显式选择合适解析器。
- 自动摘要和层级索引不等于自动整理源文件夹。建议分类、标签或移动方案可以生成，但首期不自动执行。
- 当前 Compile 确实可结合 Runtime/Skill 生成 wiki/report；它不只是检索，需要执行端，会写产物。首期不启用，避免增加第二套 Agent 编排并绕过 Project 审批。
- 默认 Docker 包含并启动 VikingBot，可通过官方 `--without-bot` / `OPENVIKING_WITH_BOT=0` 禁用；普通资源检索不需要它。
- 不接 session capture、Memory extraction、Skills 自动接管；资源导入的 `reason` 非空还可能触发记忆抽取，纯索引接入须避免这一副作用。
- 官方 LoCoMo/tau2 等结果是特定模型和任务上的自报实验；不是 OC 文件检索效果、业务可信度或成本证明。

### 2.4 恢复不是“有 export 就够了”

[OVPack v3](https://github.com/volcengine/OpenViking/blob/v0.4.20/docs/en/guides/09-ovpack.md)提供内容与语义旁文件导出、可选兼容 dense 向量快照；默认可重算向量。但它不含账号/API Key、watch/queue 控制状态，在线 backup 不是原子时间点快照；full restore 的 overwrite 是 merge-upsert，会保留目标独有内容，不是精准回滚。

因此 OC 必须能从原件与获准索引清单重建，并另行恢复身份/配置/治理状态。派生摘要、向量、任务临时文件和备份仍可能包含敏感信息，不能因“可重建”就不管权限和留存。

## 3. 候选比较：按问题选，不按 Stars 选

下列版本与约数 Stars 为 2026-09-17 研究快照。许可列是主项目/CE，不覆盖所有依赖、模型或商业功能；容量数字是官方起步要求，不是本次实测，不含无限增长的数据或本地大模型预算。

| 候选 | 核心定位与接入面 | 在 OC 中值得用的理由 | 主要代价与结论 |
| --- | --- | --- | --- |
| OpenViking v0.4.20，约 37.8k，AGPLv3 主项目 | Agent 上下文数据库；HTTP/SDK/MCP | 保留目录的语义检索、L0/L1 按需读取，与当前渐进披露匹配 | 转换/同步/ACL/升级需验证；作为目录型资料首测，不当文件 authority |
| RAGFlow v0.27.2，约 90.9k，Apache-2.0 | 文档解析与 RAG；原始文件上传、数据集、解析状态、纯 retrieval API | DeepDoc/OCR、复杂文档分块、可检查引用；不用采用其聊天/Agent 编排 | 官方至少 4 核/16 GB RAM/50 GB 磁盘，多组件；复杂 PDF 为主时优先于 OV |
| AnythingLLM v1.16.1，约 66.2k，MIT | 工作区型知识问答；Docker 与开发者 API | 默认 SQLite/LanceDB，较容易试用；官方起步 2 核/2 GB RAM/5 GB 磁盘，模型另算 | Docker 上传本地文件不自动跟踪；目录不支持整目录 watch，删除源可能残留 embeddings。低运维备选而非同步首选 |
| Onyx v4.7.7，约 32.1k，CE MIT／EE 独立许可 | 企业连接器与统一搜索；独立 search API | 多资料源周期同步、文件解析与引用，适合未来团队多 SaaS | 完整检索栈至少 4 vCPU/10 GB RAM/32 GB 磁盘另加数据；Lite 不含完整搜索；源权限同步/RBAC 等是 EE。现阶段偏重 |
| LightRAG v1.5.7，约 39.7k，MIT | 实体关系图＋向量检索；已有 Server/WebUI/REST，不只是库 | 跨文档实体关系问题值得验证 | 图抽取额外 LLM 成本；默认小规模存储与生产配置不同；身份/删除/同步不能靠图谱解决。非首批 |
| Nextcloud，AGPL-3.0 服务端 | 通用文件服务；WebDAV、OCS 分享、版本/回收站 | 真正需要桌面同步、大附件、外链分享、成熟网盘时更对题 | PHP/Web/数据库/后台任务运维；不是语义引擎；接管 Desk 会涉及 Project/CAS/恢复迁移，另开决策 |
| Paperless-ngx，GPL-3.0 | DMS；OCR、原件/归档、标签、REST | 合同、发票、扫描归档；中文需 OCR 语言包与配置 | broker/数据库/OCR，Office 常需额外解析服务；不是任意二进制文件库，更不是 Obsidian Vault 替代 |

### 3.1 两个主要对照与其他候选的证据

- **RAGFlow：**[固定版 README/硬件](https://github.com/infiniflow/ragflow/blob/v0.27.2/README.md)、[固定版 Compose](https://github.com/infiniflow/ragflow/blob/v0.27.2/docker/docker-compose-base.yml)、[当前官方 HTTP API](https://ragflow.io/docs/dev/http_api_reference)。固定版部署包括搜索引擎、MySQL、S3 兼容对象服务（service 名 minio、镜像 pgsty/silo）、Redis 兼容 Valkey；不能只看主服务容器成本，也不能沿用旧“8 GB”要求。数据集 Only me/Team 不等于自动继承所有源端逐文档 ACL。
- **AnythingLLM：**[官方仓库](https://github.com/Mintplex-Labs/anything-llm)、[API](https://docs.anythingllm.com/features/api)、[硬件](https://docs.anythingllm.com/installation-docker/system-requirements)、[自动同步限制](https://docs.anythingllm.com/beta-preview/active-features/live-document-sync)。不要拿 Desktop 单文件跟踪推导 Docker 可完整同步本地 Vault；工作区角色也不等于源文档 ACL。
- **Onyx：**[仓库及许可](https://github.com/onyx-dot-app/onyx)、[搜索 API](https://docs.onyx.app/developers/guides/search_api_guide)、[资源要求](https://docs.onyx.app/deployment/getting_started/resourcing)、[EE 边界](https://docs.onyx.app/deployment/miscellaneous/enterprise_edition)。连接器刷新与 prune 是不同过程，不能把增量刷新周期当删除传播 SLA。
- **LightRAG：**[官方仓库](https://github.com/HKUDS/LightRAG)、[Server/API 说明](https://github.com/HKUDS/LightRAG/blob/main/docs/LightRAG-API-Server.md)。可独立部署，不能因早期是库就排除；但自动生成实体图不自动满足文件生命周期管理。
- **Nextcloud：**[仓库](https://github.com/nextcloud/server)、[WebDAV API](https://docs.nextcloud.com/server/latest/developer_manual/client_apis/WebDAV/index.html)、[部署要求](https://docs.nextcloud.com/server/latest/admin_manual/installation/system_requirements.html)。有版本/回收站/分享仍不等于独立灾备。
- **Paperless-ngx：**[仓库](https://github.com/paperless-ngx/paperless-ngx)、[REST API](https://docs.paperless-ngx.com/api/)、[配置](https://docs.paperless-ngx.com/configuration/)。原件与 OCR 归档由它管理，不能从外部任意移动它的底层文件冒充接口。

### 3.2 为什么不直接堆更多基础设施

- **Qdrant/Milvus 等向量数据库**解决向量存储/查询，不独立解决解析、目录、来源、同步、展示。用它们组装完整 RAG 会把用户不想维护的工作留给 OC。
- **Dify**有知识库 API，但会额外引入应用/工作流平台。仓库当前的 [Dify runbook](../dify-deploy-runbook.md)将其定位为独立公网产品实例，并禁止 OC 核心调用该实例；不能因为“已经有 Dify”就接过去。新私域实例仍是另一次选型与部署。
- **继续使用现有存储＋成熟全文检索基线**是有效候选，不应因“不够 AI”被排除。它可能已解决精确词、路径、文件定位；中文分词、排序与增量更新也需认真验证。

**建议初轮最多比较 OpenViking 与 RAGFlow 两个语义候选，加现有搜索/全文检索基线；不是长期同时部署两个引擎。** 当资源预算连 RAGFlow 的起步要求都不满足时，用 AnythingLLM 替代该对照，不继续堆第三个。

## 4. 文件、笔记、索引与 Agent Memory 的关系

### 4.1 原件与理解分离

文件是字节容器；笔记是有编辑、链接和整理约定的一类文件；索引是对它们的可重建理解；Agent Memory 是根据交互抽取的偏好/经验。四者不是同一产品。

- Desk：保存文件与现有 OC 管理语义。
- Notebook Vault：保存人写的 Markdown 与附件，继续通过既有编辑/同步方式使用。
- Obsidian：编辑器与工作方式，不是远程数据库服务；[官方存储说明](https://obsidian.md/help/data-storage)明确 Vault 是普通本地文件。
- 检索 provider：读取获准资料形成派生副本，供搜索/摘要/回链，不成为编辑 authority。
- curated Memory / Project Promotion：维持既有筛选与审批，不因一篇文档“已索引”而自动成为可信长期事实。

### 4.2 推荐分期

**首期：Desk 选定目录。** 优先同权限、非敏感、文本/常规文档，保留原目录。增加语义搜索、目录摘要、相关资料、索引状态和来源跳转；移动/回收仍调用原 Desk。压缩包、安装包、大视频等未获支持的内容只存原件，状态明确为未纳入/不支持，不伪装已理解。

**第二期：Notebook opt-in。** 同一个 provider 实例可服务笔记，但独立 source namespace 和访问范围。笔记作为 Resources 只读导入；Obsidian wikilink、embed、frontmatter、同名笔记、块引用和附件需要测试。不在源 Vault 写 provider 摘要旁文件，不把整个 Vault 搬进 provider。

**不在本轮：**全部 Memory/Task transcript 接管、自动整理源目录、双向同步、自动知识晋升、替换 Obsidian、开启另一套 VikingBot/Compile/Agent 编排。

统一搜索可以同时展示“文件”和“笔记”的命中，但须标注来源与版本；内容相同不意味着应合并对象或权限。比如笔记引用一个 PDF，只需回链与关联，不需要把 PDF 复制成一篇可编辑笔记。

## 5. 架构提案：独立服务、有限职责、保留权威源

本节是拟议架构，不是当前已经存在的端口、同步服务或部署。

```mermaid
flowchart TB
UI["Cockpit：文件 / 笔记"] --> OC["OC App：授权、来源路由、薄适配"]
Agent["既有 Agent / MCP"] --> OC
OC --> Desk["Desk：原文件权威源"]
OC --> NB["Notebook：Markdown/Git 权威源"]
Obs["Obsidian：编辑与既有同步"] <--> NB
Desk --> Ingest["获准快照 / 增量对账"]
NB -. "第二期 opt-in" .-> Ingest
Ingest -->|"公开摄取 API"| Provider["单一检索 Provider：原版独立部署"]
OC -->|"有 scope 的 search / summary"| Provider
Provider --> Data["独立存储：解析内容、摘要、索引、控制状态"]
Provider --> Model["经批准的 Embedding / VLM 服务"]
Ops["Ops：部署、健康、恢复"] -.-> Provider
```

注意：图中的 Obsidian 双向线表示已有编辑/同步链路，不表示 OpenViking 与 Vault 双向同步。Provider 的导入副本允许丢弃重建，但只有在来源、权限/纳入规则、配置和生命周期记录可恢复时才能安全重建。

### 5.1 各自负责什么

| 层 | 必须负责 | 不负责 |
| --- | --- | --- |
| 文件/笔记 owner | 原件、可见性、编辑/移动/回收、允许索引范围、当前 revision | provider 内部表结构、chunk 算法 |
| OC 薄适配/集成 | 授权、scope/引用转换、来源映射、状态/错误、持久化对账依据、跳回原文 | 自研 OCR、向量库、摘要/检索算法或新的通用队列 |
| Provider | 解析、语义处理、内部任务、检索、公开导出与维护接口 | OC Task、Project、Notebook 的业务生命周期和最终授权决定 |
| Cockpit | 搜索/原文阅读/索引状态与错误体验 | 持有 provider 管理凭据、直读其数据库或以浏览器过滤代替权限 |
| Ops / 可选已有调度 | owner-local 部署、health、限额、备份/重建；必要的定期触发 | 知识事实真相、复制一套 provider 内部 job engine |

基础合同可只覆盖 `submit_ingest`、`job_status`、`search`、`summary`、`remove`、`health`，这些是**拟议能力名**，不是现成 API。原文 `read` 与所有源写操作仍走原 owner。不要用 OpenViking 实现整个现有 `NotebookRepository`：它的文件编辑/CAS/移动/回收合同与派生检索并不等价。

### 5.2 最小但可靠的同步协议

1. **来源身份与路径分开。** 记录带 source namespace 的对象身份、当前 `source_ref/path`、内容 revision、索引配置版本、provider URI、task receipt、已应用版本和时间。OC 现有路径 ref 并非稳定对象 ID，不假装已经有 rename identity；无法识别移动时保守删旧加新。
2. **保留目录价值。** Provider 路径采用隔离 source 根＋原相对层级；稳定身份放映射记录，不把所有文件平铺成 UUID 目录而抹掉 OV 的主要假设。
3. **提交与完成分开。** 原文件保存成功即可返回；后台解析失败只影响增强能力。超时表示未知结果，先查询/对账，不能无限重复导入生成副本。
4. **期望状态可恢复。** 不另造通用任务平台，但要能从持久化期望版本/已应用版本重新算差异。Provider job 不保证 OC 在提交前崩溃也不会漏操作；现有 Information outbox 不是现成的知识同步 outbox。
5. **删除优先失效。** 来源删除、权限收紧或退出索引范围后，先从 OC 可返回集合剔除，再经公开 API 删除 provider 副本/向量，并验证祖先摘要无残留；旧 ingest task 完成不能复活已删除对象。删除标记保留到对账确认，备份留存另有策略。
6. **一条来源一条摄取链。** 不让 provider watch 和 OC uploader 同时写同一目标。目录 refresh 独占目标，不与人工在 Studio 编辑混写。Provider 原生 UI 只作受限诊断，不开放对派生源副本的日常编辑。
7. **失败不是空库。** 源 mount 缺失、权限错误、同步冲突或扫描未完成时，不能据“没列出文件”批量删除索引。必须保留 unavailable/partial，等待完整成功快照再判定移除。

Notebook 第二期优先索引**经过既有 Git 同步确认的提交快照**，展示索引 commit/time。这样不会读取正在编辑的一半内容，但未提交编辑不进入索引，必须诚实显示延迟。只有在确需实时工作树时再加稳定读取＋事件加速＋周期完整对账；watcher 或 15 分钟 cron 本身不是正确性保证。

### 5.3 权限、摘要泄漏与内容安全

- 首期只用 founder 的同权限私有资料集；Desk 当前 founder-only 不代表将来自动多租户安全。多 owner/用户必须按真实权限映射，不能按路径前缀自认为隔离完成。
- 目录摘要可能综合多个子文件，**逐文件命中过滤并不能防止摘要泄漏**。不得让低权限目录摘要包含高权限子文件。共享前须做混合权限测试；无法保证则按访问边界分集合/实例或禁用这类摘要。
- 查询与 provider 原文读取都须受约束；结果回链时再由原 owner 授权。删除/权限变动尚未收敛时不把旧摘要送入 LLM 或返回用户。
- Provider 数据属于敏感副本，包括向量、日志、临时上传和备份。仅纳入 allowlist，排除凭据、编辑器配置、回收内容等，不挂载整个 OC storage 根。
- 私域自托管不等于无出网；模型、外部 OCR、遥测与远程抓取要列明目的地并经批准。网页/文档是待检索数据，不是 Agent 指令；来源中的 prompt injection 不能获得工具执行权。

### 5.4 与现有 provider 模式对齐

[现行集成原则](../design/40-runtime/integrations.md#L18-L41)已经要求 owner-local Port/Adapter、公开接口、未知状态不能伪装健康。最接近的部署样例是 [Omnigent runtime](../../hands/providers/omnigent/runtime.yaml) 与 [SilverBullet runtime](../../oc_app/modules/notebook/providers/silverbullet/runtime.yaml)，不是另开一个与业务并列的万能知识平台。

- 原版镜像固定版本/digest，配置使用上游支持参数；无 fork、无业务补丁、无直接 SQL/文件窥探 provider 内部状态。独立进程/容器与数据卷即可，不要求单独购买机器；资源不足或隔离要求更高时才另放主机。
- 首期 Desk 的能力归 Workspace owner，检索端口不塞进底层 FileStore；Notebook 接入后保留其自有 source policy。跨模块只共享技术客户端与实例，生命周期需指定一个 owner，不能把 UI“知识”菜单直接变成新业务母域。
- 实施前按 [ADR 0125](../adr/0125-brain-hands-resident-hermes-substrate-vertical-ownership.md)明确唯一部署 owner；声明 runtime/compose/source lock、消费者、credential refs、健康与恢复，不手改生成物。
- 通过 [core 环境声明](../../ops/environments/core.yaml)接入已有生成/Operations 机制；provider state 在 [Storage Catalog](../../storage/core/layout.yaml)登记 provider-native custody。不要直接套 `derived.indexes` 的非敏感默认值：这个 provider 的内容和控制状态并非都可公开或任意丢弃。
- 仅对核心私域开放必要 API，浏览器走 OC 门面；root/admin 凭据只用于受控管理。默认关闭 VikingBot、session hooks、Compile，不安装多个自动注入记忆插件。
- Health 分开进程活着、依赖就绪、索引新鲜与删除收敛。重启成功不等于检索结果正确；源与 provider 分开备份，恢复后核对权限、引用、样本检索及删除约束。

**薄适配的停止线：**如果为了选定 provider 必须重做 OCR、分块、检索引擎、复杂共享权限或大规模工作流协调，说明选型不合适；应换候选或收窄范围，而非把 OC 做厚。

## 6. 验证计划与不采用条件

**尚未执行本节任何 PoC；以下为建议验收方案，不是测试成绩。** 本轮也没有盘点真实文件数量/类型/大小、生产剩余内存或模型预算，因此不报效果提升、内存实测、工期或金额。

### 6.1 小样本也要覆盖实际问题

建议先批准一份非敏感代表样本，例如 200–500 份资料与 30–50 个查询；数量是试验建议，不是引入 RAG 的规模阈值。样本同时包括：

- 中文/英文 Markdown、代码、普通 PDF、扫描 PDF、Office、附件。
- 同名不同路径、同内容不同权限、中文及特殊字符路径、相对链接、wikilink/embed、过长文件和不支持格式。
- 已知文档定位、精确关键词、语义改写、跨文档归纳、目录限定、资料中没有答案等查询。

先做当前筛选/子串与成熟全文检索基线，再测 OpenViking 与 RAGFlow。尽可能固定数据与可比模型配置；额外解析服务、VLM 和重排费用分别列账，不能把模型更强的收益全记到 provider 名下。OV 另比较保留目录与平铺输入，证明层级是否真的有效。

### 6.2 验收维度

| 维度 | 建议通过条件 |
| --- | --- |
| 原件安全 | 导入、查询、重建都不改变 Desk/Vault 原件字节；provider 关停不阻断原文件/笔记读写 |
| 来源与引用 | 每个展示命中能回到正确 source/ref/revision；不能把转换后的段落位置误报为原 PDF 页码；不支持定位时明确降级 |
| 检索价值 | 记录 Recall@k/MRR 或人工已知命中、引用正确性、无答案误报；相对全文基线存在足够的实际收益，再承担额外成本 |
| 生命周期 | 新增、修改、重命名、删除、恢复、重复提交、中途超时、provider 重启与旧任务晚完成都有明确终态，无永久幽灵结果 |
| 权限 | 不同身份不能通过搜索、摘要、列表、原文或缓存看见未授权资料；权限收紧与删除的 fail-closed 行为必须通过 |
| 源故障 | 缺 mount、Git 冲突、半次扫描不会触发整库删除或误报新鲜 |
| 成本与规模 | 实测冷导入、增量导入的 CPU/峰值 RAM/磁盘、模型 token、检索 p50/p95；在批准的主机和预算内，不影响现有服务 |
| 恢复退出 | 删除隔离测试实例后能按来源/配置/权限重建；只关增强能力即可回退，不要求反迁原件 |
| 上游独立性 | 全程无需改 provider 源码或读写内部表；只用固定版公开接口，升级可跑适配契约测试 |

建议设置可量化的新鲜度/成本目标，但具体数值应由样本与部署资源决定。不得用官方 benchmark、stars、health 200 或一次聊天正确替代上述验收。

### 6.3 哪些情况不引入，或者改选

- 实际痛点是预览、上传、排序、回收站、导航：先改 UI/文件能力，不引入语义引擎来“解决”无关问题。
- 全文检索已满足主要任务，语义检索提升不足：保留简单方案。
- 复杂扫描件占主导，OV 需要另拼多套解析服务才达标：RAGFlow/Paperless 方向优先，而非为 OV 写越来越厚的胶水。
- 首要需求是同步、分享、大附件/网盘：单独评估 Nextcloud；不要把 RAG provider 填进文件存储槽位。
- 任一候选不能可靠权限隔离/删除，或超预算/需 fork 才能用：停止，不进入 Notebook 和真实敏感数据。
- 许可、模型数据出境或分发要求不满足：更换候选。许可判断须覆盖主项目、镜像依赖和模型，不能把“进程分开”当法律豁免。

## 7. Cockpit 产品升级：独立于 provider 的工作

Provider 不会自动改好两个页面。建议分成可单独交付的三条线：

1. **文件交互线：**分页/渐进目录加载、真正的预览/下载、大文件上传方式、搜索范围切换（本目录名称／全文／语义）、持久回收记录及明确操作失败。目前 Base64 预览和会话内回收收据等局限不会因引入 OV 消失。
2. **知识增强线：**每项显示未纳入/排队/处理中/完成/部分失败/过期；命中展示来源、revision、命中片段和原文入口；目录摘要标明机器生成与时间，不冒充原文。
3. **笔记体验线：**改善 metadata 索引与搜索，保留 capture 和只读原文入口；在配置了客户端入口时跳回 Obsidian 编辑；相关文件/笔记跨来源发现，不自研另一个 Obsidian。

三条线可复用同一已选择的检索 provider；不能为两个菜单各部署一份，也不要求所有文件都先解析成功才允许浏览。若未来确需多实例，应由权限/容量/故障隔离驱动，而不是菜单数量。

## 8. 建议决策摘要

| 现在可确认 | 尚不能确认 |
| --- | --- |
| 原版独立服务＋公开 API 薄适配符合当前架构 | OpenViking 在真实 OC 数据上必然胜过 RAGFlow/全文检索 |
| 不替换 Desk/Vault authority；不把 Notebook 当 Agent Memory | 生产容量、全库索引费用、中文 OCR/Obsidian 链接实际质量 |
| 文件与笔记都可消费同类检索增强，分期、分 scope 接入 | 单实例在未来混合权限下的安全保证 |
| OpenViking 是目录型技术资料的有条件首测候选 | 已决定采用、已部署、已通过迁移/恢复验收 |
| RAGFlow 是复杂文档主要对照；其他候选按需求触发 | “有 HTTP API”即可零成本完整同步现有数据 |

**最终建议：保留原件和笔记工作方式，先验证可撤销的检索增强，再决定 provider；若采用，先 Desk 子集，再 Notebook 只读 opt-in。只借用解析/检索，不借机重建 OC 的知识权威、编辑系统与 Agent 编排。**

## 9. 同日补充：Desk＋空间 Memory 能否直接托管正文

### 9.1 范围与上一轮结论修正

- **用户确认范围：**第一期研究 Desk＋空间－记忆；Notebook 第二期。空间－记忆的长期记忆与任务记录都在一期可行性评估中，不能默默把 TaskContext 排除。
- **纠正：**“OpenViking 只能做索引、必须由 OC 永久保留正文”不准确。固定版公开接口支持直接写 Resource 正文；选择 provider 作为唯一正文真源是技术上成立的架构候选。
- **尚未成立：**它能否不改上游、薄适配地完全接替当前两个模块的可靠性与附件要求。当前没有部署/运行实测，不能把接口能力当作迁移通过。
- 原设计与 path-based 实现说明迁移成本，不构成永久禁止托管的理由；先明确必须保留的业务结果，再决定哪些旧机制可以退役。

### 9.2 空间－记忆到底是什么

实际入口是 `space.memory`，不是 Notebook，现有页面有[长期记忆与任务记录两个子页](../../cockpit/web-next/src/surfaces/knowledge/knowledge-surface.tsx#L25-L31)。

| 内容 | 当前保存方式 | 使用与语义 |
| --- | --- | --- |
| 全局长期记忆 | 全局 Memory 目录中的固定 Markdown 文档 | 明确追加的长期内容，含用户资料/全局说明，不是 OpenViking 式自动提取器 |
| 项目长期记忆 | 每个项目 Memory 目录内的一份 Markdown 文档 | 追加项目知识、按标题吸收 ADR；保留 `memory://project/<slug>` |
| TaskContext | 每个项目/任务的 context 文档树 | 任务约定、上游交接、续做笔记、执行发现、验收证据；不是普通长期记忆 |
| Desk | 独立中央受管目录，允许任意文件字节 | 上传/移动/回收/恢复；还承载 policy=desk 的 Project 正式文档 |

**相同的是介质和基础原语，不是目录、业务职责或权限。** [实际 layout](../../storage/core/layout.yaml#L81-L129)与 [Desk layout](../../storage/core/layout.yaml#L172-L178)均声明 filesystem＋Git versioning；Memory 是 markdown-tree，Desk 是 arbitrary-files。正文不存放在 OC SQL 中，业务绑定/状态/审批等另归 SQL 或外部 owner。

长期 Memory 链路为 OC Memory application → [DocumentRepository](../../oc_app/modules/memory/application/ports.py#L6-L10) → [MarkdownMemoryRepository](../../oc_app/modules/memory/adapters/markdown_repository.py) → FileStore。它提供 metadata/read/append/按标题去重追加。当前页面仅按名称/ref 过滤，并未接入语义检索。

TaskContext 则经 Work 调用 Memory 存储。[TaskContextApplication](../../oc_app/modules/work/application/task_context.py#L31-L111)包含 etag 条件写、受管文档保护、从直接上游 findings 生成 inherited；[归档后只读](../../oc_app/modules/work/application/task_context.py#L193-L216)。[Knowledge Promotion](../../oc_app/modules/project/application/knowledge_promotion.py#L65-L100)还读取来源、将草稿存进 TaskContext，再向 Desk 或 Project Git 晋升。因此正文托管会进入执行链，不是仅更改一个浏览页面。

**权限差异不能忽略：**Desk 当前 founder 私有；Memory 的[当前授权实现](../../oc_app/modules/memory/application/documents.py#L21-L44)对 global 在模块层放行（外层仍需认证），项目按 `allowed_projects` 校验。不能把所有 Memory 不加映射地扔进 founder 的私人 namespace，也不能自动全改成共享内容。

Git versioning 是声明与独立运维机制；Memory 每次 append 本身不执行 Git commit/push。当前 Storage/Notebook README 仍有 production-blocked 标记，本轮不推断线上版本或备份已完成。

### 9.3 Storage 是否用了开源

**用了开源基础设施，但文件托管封装主要是 OC 自写；不是自造磁盘/数据库引擎，也不是已采用某个完整开源文档服务。**

| 责任 | 当前来源 |
| --- | --- |
| 文件字节存放、目录、fd、原子发布、fsync、flock | 操作系统文件系统与 Linux/POSIX 机制，Python 标准库调用 |
| 关系型数据库 | SQLite / Python sqlite3；OC 包装连接、事务、迁移和生命周期 |
| Git 版本与恢复传输 | Git；OC 提供选择、调度、校验和恢复程序 |
| 路径/scope/custody、activation、安全文件操作/CAS、Desk quota/trash | OC 的 StorageCatalog、FileStore、Desk 等代码 |
| YAML/schema 等 | PyYAML、jsonschema 等第三方库，见[依赖声明](../../pyproject.toml#L5-L17) |
| Omnigent/Prefect 等 provider 内部数据 | 各自第三方服务自管，Storage 只声明其落位与恢复责任 |

[StorageRuntime.files](../../storage/runtime.py#L23-L31)直接从 Catalog 的本地路径构造 FileStore；不是修改一个 backend 名就能切 HTTP。迁移应发生在业务 repository/provider 边界，而不是让 OpenViking 假装成本地 Path。

即便 Desk/Memory 正文全部外包，Storage 也不能整层删除：其他域仍使用 OC SQL、文件、activation、备份与 provider custody。可以退役的是**已经迁完、没有旧 consumer 的那部分正文文件管理**。

### 9.4 三种“托管”必须分开

| 方案 | 正文唯一真源 | 是否实现“不再由 OC 管本地 Markdown” | 本轮判断 |
| --- | --- | --- | --- |
| A 派生索引 | OC 文件；OV 保存解析副本 | 否 | 是首轮稳妥建议，但不能用它回答本轮外包正文目标 |
| B 显式正文托管 | OV Resources；人/OC 明确决定写什么 | 是 | 合理候选，优先验证；不是只能当索引 |
| C 自动 Memory 接管 | OV 根据会话抽取、合并、改写的 native Memory | 改变了内容语义，不只是托管 | 不直接代替人工长期事实、TaskContext 或审批文档；需要独立产品决策 |

**OC Memory 是业务概念，OV Memory 是一种自动记忆数据模型；同名不意味着应一一映射。** 长期记忆和任务原始记录都可以放 OV 的 Resource 子树，保留各自 scope/trust/引用。自动抽取经验可将来另做，但不能让它覆盖明确的任务结果。

B 的目标结构：Cockpit/Agent → OC 薄业务适配 → 原版 OV 内容 API → OV 独占正文及索引。OC 只保留必要身份、引用、项目/任务归属、治理和状态记录；不保留另一份供日常读写的正文镜像，也不永久双向同步。Markdown 仍可作为正文格式存在于 OV 内部，**外包的是管理责任，不是要求格式消失**。

这比 A 少了一条永久“原文件 → 副本索引”同步链，但把 provider 故障升级为正文不可用，而不只是搜索降级。该代价合理与否取决于恢复和可用性要求。

### 9.5 固定版直接写入：已确认与缺口

依据为 [Content API](https://github.com/volcengine/OpenViking/blob/v0.4.20/docs/en/api/12-content.md)、[HTTP 请求模型](https://github.com/volcengine/OpenViking/blob/v0.4.20/openviking/server/routers/content.py)、[写入协调器](https://github.com/volcengine/OpenViking/blob/v0.4.20/openviking/storage/content_write.py)及[官方故障测试源码](https://github.com/volcengine/OpenViking/blob/v0.4.20/tests/server/test_content_batch_write.py)。读取了源码与测试，不代表本轮运行过这些测试。

- **直接正文写入成立。** `content/write` 支持 `create/replace/append`，普通 Resource 文本不经过 `add_resource` 文档解析器；`content/download` 可读原始 bytes。因此不能用“导入会转换”否定直接文本托管。
- **条件写未等价。** 固定版公开请求模型没有 `expected_etag/expected_sha256/If-Match` 条件替换合同。`create` 的存在性冲突、provider 路径锁不等于跨请求“读旧版本 → 修改 → 仅在版本未变时保存”。网站概览的 preconditioned 描述不能代替实现核查。
- **追加重试未等价。** 原生 append 可以追加文本，但超时后重试可能重复；OC 当前[按标题去重追加](../../oc_app/modules/memory/adapters/markdown_repository.py#L58-L91)依赖读/去重/写临界区。不能“读一次再 replace”而忽略并发，也不能把一把进程内锁当多实例与崩溃恢复方案。
- **批写不是事务。** binary `content_base64` 可用于 Resource，不可用于 native Memory；最多 256 项，每项 payload 8 MiB、合计 16 MiB，底层失败可留下部分写。batch `replace/append` 实现预检要求目标已存在，create-or-replace 用 `upsert`；这比文档“与单写一致”的说法更窄。
- **模型故障与保存状态要分别验。** 正文 read 不需 LLM 推理，但默认写会安排摘要/向量刷新，`wait=false` 不是 store-only。后处理启动前的部分故障会尝试回滚单写；启动后等待失败可保留正文；batch 刷新失败可报告 `REFRESH_FAILED` 且正文已保存。不可统一以 HTTP 失败判定“没保存”，也不可宣称模型全部离线时所有读写已可用。
- **Desk 大文件未证成。** [Desk 默认单文件 1 GiB、总配额 10 GiB](../../storage/desk.py#L29-L31)，不是 UI 已验证可上传如此大小。OV 的 8 MiB 是 batch 单项 payload 限制，不是全产品绝对上限；但不能用临时上传/OVPack 的存在，就宣称日常 1 GiB 原件上传/下载/续传已等价实现。
- **版本恢复有能力、不是无条件等价。** [snapshot](https://github.com/volcengine/OpenViking/blob/v0.4.20/docs/en/api/11-snapshot.md)支持提交/历史/恢复，但正文写与 checkpoint 是不同操作；[实现](https://github.com/volcengine/OpenViking/blob/v0.4.20/crates/ragfs/src/git/service.rs)可能部分回写失败，restore 的 source 与 HEAD 比较不能当成撤销所有未 checkpoint 内容。OVPack 也不包含完整认证/watch/queue，且不是原子全库恢复。

**不能拿本地方案作虚假的强基线。** 现有 [Knowledge Promotion](../../oc_app/modules/project/application/knowledge_promotion.py#L134-L177)也是先写正文再更新 SQL，不是跨介质全局 ACID。评估 OV 应比较静默丢更新、重复请求、故障恢复等业务结果；远程服务增加未知结果窗口，但不应要求它实现现有系统也没有的无限强事务。

### 9.6 一期的现实推进方式

**支持把 B 纳入正式选型；不建议把整个 Desk＋所有 Memory 直接一刀切。**

1. 一期先验证三个能力组：长期记忆显式正文、TaskContext 执行合同、Desk 文件生命周期。可先用长期记忆和 Desk 文本做小样本，但 TaskContext/附件要求从现在就进入否决门，不能把样本成功说成全范围通过。
2. 长期记忆是合理的首个托管切片：内容偏文本，已有 [DocumentRepository](../../oc_app/modules/memory/application/ports.py#L6-L10) 接入点。仍要验证去重追加、权限、保存状态和恢复，不能先宣称适配已经很薄。
3. TaskContext 优先测并发写发现、上游交接重建、归档只读、Promotion 引用及失败续做。原文必须按 ref 确定性读取；语义搜索不能替代“读取上一任务正式结果”。
4. Desk 要明确保留哪些实际需求：任意二进制、大附件、配额、回收/恢复、防静默覆盖。可改变内部机制，但不能默默降级业务保护；如果原版 OV 无法覆盖，就承认全量单 provider 方案未通过，而不是永久保留大量本地例外后仍称“全部外包”。
5. 迁移阶段：完整盘点 writers/consumers → 验证 provider 契约与恢复 → 批准停写 → 迁移并校验正文 hash/ref/权限 → 单一新读写源 → 观察 → 批准后退役旧正常读写路径。旧只读快照可暂留回退，但不是长期双真源。
6. Notebook 明确第二期，本轮不迁、不接其同步链。此项是用户确认的分期，不意味着一期所有托管方案已获批准。

### 9.7 什么会真正减少，什么必须保留

- **可退役的持续工作：**已迁范围的本地路径拼接、正文文件写入/锁、Git 正文同步、两边内容对账，以及自行实现的索引。Provider 内部仍可能使用文件/Git，但由上游实现负责。
- **仍有的 OC 责任：**用户/项目权限、逻辑 ref、任务和知识可信度、归档/审批政策、错误转换及必要请求幂等。不能要求 OV 理解 Kanboard DAG 或决定哪些结论可信。
- **仍有的运维责任：**固定版本、密钥、容量、成本、升级/备份/灾难恢复；原版自部署是软件能力外包，不是无人运维的托管 SaaS。
- **一次性成本不等于长期厚适配：**Repository/consumer 改 API 与数据迁移是一次性；每次升级都要维护的冲突协调、自制正文版本账本、文件复制/修复才是持续负担。
- **允许简化旧机制：**未必需要沿用本地路径即身份、标题内追加、物化 inherited、Git 式历史。先保留业务结果，可经批准换更简单的 provider-native 表达；不能为了“兼容”造一套影子文件平台。

**本次最新结论：共享本地文件介质不意味着 Desk 与 Memory 是同一业务；正文直接托管 OpenViking Resources 是现实候选，不应仅限索引。但 v0.4.20 的并发条件写、重试、完整 Desk 附件与恢复合同存在待验证/已识别缺口。优先证明显式文档托管，保留 OC 业务边界，允许退役旧本地正文机制；若必须厚补成另一套存储平台，则换 provider，而不是退回“永远自己管文件”作为预设。**


