## 1. 项目（Project / Space / Intent）

说明：

- 本清单逐项取自代码（`oc_app/modules/project`、`project_intent`、`space`、`oc_app/capabilities/project*`、`oc_app/http_api/{project,space,changes,routes,routing,query,application}.py`、`oc_app/platform/{file_history,context_storage}.py`、`oc_app/platform/persistence/object_db.py`、`oc_app/bootstrap/{services,space,project_navigation,project_tree_cutover,change_notices,message_integrations,runtime,service,operations}.py`），未参考文档。
- 「预计频次」一列全部是**按操作性质做的估计**，不是实测数据。
- 「未核实」表示我没有读到对应代码，不做猜测。
- 权限通则（后面表格不再重复）：
  - 所有 `/v1/...` 人用路由走 `human` 认证器：拒绝 `bootstrap`、`client`、`oauth_mcp` 三类凭证（`oc_app/http_api/application.py:146-148`），即 Agent 的 MCP 令牌不能调这些 HTTP 路由。
  - 项目级授权 `_authorize_project_access(slug, action)` 只在 `OC_AUTHORIZATION_ENFORCED` 开启时生效（`oc_app/bootstrap/services.py:916-930`；正式运行默认开启，`oc_app/bootstrap/runtime.py:42-46`），动作取值：`read` / `update` / `create` / `administer` / `approve`。拒绝时统一报 `project_not_found`。
  - MCP Tool 与 HTTP 路由调用的是同一批 Application Service 方法，授权逻辑相同。
- 三个名字指同一批文件：代码里叫 Context（存储协议）、Resource（产品名）、Document（六类长期文档）、Space file（文件夹视图）。对应关系见 T5 第 5 条。

---

### T1 数据对象表

| 对象 | 存放位置 | 关键字段与状态取值 | 含义 | 产生途径 | 更新与删除途径 | 谁读它 | 是否仍在用 | 预计频次（估计） |
|---|---|---|---|---|---|---|---|---|
| 项目 Project | 表 `project`（`object_db.py:56-67`）；实体 `modules/project/domain/entities.py:35-76` | 列：`slug`(主键，小写字母数字及 `._-`，≤32 字符，保留字 `none`)、`owner_ref`、`status`、`exposure`、`revision`、`created_at`、`updated_at`、`doc`(JSON)。`doc` 内：`title`(1–80 字)、`parent`、`types[]`(≤16)、`tags[]`(≤64)、`description`、`document_policy`。`status`：`active` / `paused` / `archived`。`exposure`：`private` / `public` | 一个项目：名字、说明、挂在哪个上级下、当前是否在做 | MCP `project/create-project`；HTTP `POST /v1/projects`（不带 `expected_revision`）；空间导入 `POST /v1/space/import/commit`（按 `project.md` 建项目，`space/application/service.py:384-399`）；一次性迁移 CLI `oc_app/hosts/cli/project_tree_cutover.py apply` | 改：MCP `project/update-project`、`pause-project`、`resume-project`、`archive-project`、`project/resource/update-document-policy`；HTTP `POST /v1/projects`（带 `expected_revision`）、`POST /v1/project-documents/policy`。删：**没有删除途径**，只能归档；`archived` 是终态，不能再转出（`domain/policies.py:55-59`） | MCP `project/list-projects`、`get-project`、`types/resolve`；HTTP `GET /v1/projects`、`/v1/space/tree`、`/v1/space/file`(project.md)；Work、Space、Intent、Knowledge、Account（`account/adapters/project_view.py`）等模块内部读 | 活跃 | 新建：每周；读取：每次对话 |
| 项目树（上下级） | `project.doc.parent` | 单个上级 slug；写入时校验上级存在、不成环、上级未归档（`application/commands.py:35-48`） | 项目之间的父子层级 | 同「项目」的新建/修改途径 | 同上（改 `parent`） | 同上；导航快照 `application/navigation.py` | 活跃 | 几乎不用（建好后很少改） |
| 项目类型 Project Type | `project.doc.types[]` | 小写名，≤32 字符，按字典序去重。每个类型必须能解析到同名的 Team Role（`team/application/service.py:73-101`）；解析不到则该项目的任何写操作都被拒（`application/service.py:397-410`） | 给项目打的「行为类型」，决定 Agent 干活前必须先打开哪些团队角色 | `create-project` / `update-project` 的 `types` 参数；`POST /v1/projects`；导入 `project.md` | 同上 | MCP `project/types/resolve`；所有项目写操作内部校验；`portfolio` CLI 过滤 | 活跃（但代码里已知只有 `area`、`goal` 两个历史类型来源，`adapters/objectdb_repository.py:23`） | 几乎不用 |
| 标签 Tag | `project.doc.tags[]` | 形如 `name` 或 `key:value`，≤64 字符，字典序去重；纯元数据，不触发行为 | 给项目贴的分类标签 | `create-project` / `update-project` 的 `tags`；`POST /v1/projects`；导入 `project.md`；旧数据读出时自动把 `category`/`division`/`goals` 转成 `category:x`、`division:x`、`goal:x`（`objectdb_repository.py:105-109`） | 同上 | `project/resource/search` 的 `tag` 过滤；`portfolio` CLI；前端项目索引按 tag 过滤（`query/space.api.ts:20`） | 活跃 | 几乎不用 |
| 文档存放策略 Document Policy | `project.doc.document_policy`；`domain/document_policy.py` | `version`=1；`enabled`(总开关)；六类 `product`/`design`/`adr`/`research`/`runbook`/`reference`，每类 `{enabled, location}`；`location`：`project-resource`(存 OC) / `project-git`(存项目自己的 Git 仓库)；旧值 `desk` 读入时改写为 `project-resource` | 每类长期文档放 OC 里还是放项目代码仓库里 | 建项目时默认全部 `project-resource` | MCP `project/resource/update-document-policy`；HTTP `POST /v1/project-documents/policy`（整体替换，项目 revision +1） | MCP `document-policy`、`resolve-document`；HTTP `GET /v1/project-documents/policy`、`/target`；资源读写路由内部判断走向 | 活跃（`project-git` 分支依赖已停用的目录绑定，见 T5 第 1 条） | 几乎不用 |
| 项目成员 | 表 `project_member`（`object_db.py:68-74`） | `project`、`principal_ref` | 旧的「谁属于哪个项目」名单 | **无写入代码**（非测试代码里没有 INSERT） | 无 | 仅 `account/adapters/project_view.py:29` 读 | 残留：只读不写；授权已改由 authorization 模块的 scope 负责（`services.py:994-1000`） | 不产生 |
| 知识沉淀候选 Knowledge Promotion | 表 `project_knowledge_promotion`（`object_db.py:100-116`）；实体 `domain/knowledge_promotion.py` | `promotion_id`(`kpr_`+32 位十六进制)、`project`、`task_id`、`idempotency_key`、`state`、`genre`、`doc`。`state`：`pending` / `rejected` / `approved` / `applied`。`genre`：六类之一。`doc` 另含 `title`、`path`、`draft_ref`、`source_refs`、`target_ref`、`target_location`(`project-resource`/`project-git`)、`expected_target_etag`、`decided_by`、`decision_note`、`application_manifest`、`receipt` | 任务做完后，Agent 提议把某条结论写进项目长期文档，等人批准的一条申请 | MCP `work/root-task-execution/root-task-result/project-knowledge/propose-knowledge`（只有根任务可提，`knowledge_promotion.py:73-76`）；HTTP `POST /v1/project-knowledge/promotions` | 批/拒：MCP `project/resource/decide-knowledge-promotion`、HTTP `POST /v1/project-knowledge/decision`（批准且目标为 `project-resource` 时直接写入文档并变 `applied`；目标为 `project-git` 时停在 `approved` 并生成 manifest）。回执：MCP `record-knowledge-receipt`、HTTP `POST /v1/project-knowledge/receipt`（`approved`→`applied`）。无删除 | MCP `list-knowledge-promotions`、`get-knowledge-promotion`；HTTP `GET /v1/project-knowledge/promotions`、`/promotion`；前端「待沉淀」页 | 活跃 | 每个根任务结束时至多几条；每周 |
| 沉淀草稿文件 | 任务 Context 下 `promotions/<promotion_id>.md`（经 `work.write_context` 写入，`knowledge_promotion.py:91-93`；物理位置 `content/work/<task>/context/`，`work/adapters/task_context_storage.py:43-54`） | Markdown 正文 | 候选申请对应的文档草稿全文 | `propose-knowledge` 时自动写 | 不更新、不删除（本域内） | `get-knowledge-promotion`（`include_draft=true`）；批准时读出并追加出处段落（`policies/knowledge_promotion.py:52-64`） | 活跃 | 同上 |
| 意图节点 Intent Node | 表 `project_intent_node`（`object_db.py:120-129`）；实体 `project_intent/domain/entities.py` | 主键 `(project, id)`；`id` 形如 `I-`/`C-`/`A-`/`D-`/`E-`+12 位。`kind`：`intent` / `constraint` / `assumption` / `decision` / `evidence`。`state`：`proposed` / `accepted` / `rejected` / `superseded` / `archived`。`truth`(仅 assumption)：`unknown` / `supported` / `refuted`。`refinement_mode`(仅 intent)：`all` / `any`。五种连线：`refined_by`、`constrained_by`、`supported_by`、`conflicts_with`、`supersedes`。另有 `title`(≤160)、`body`(≤20000)、`ordinal`、`revision` | 项目里一条「目标 / 约束 / 假设 / 决定 / 证据」，以及它们之间的关系 | MCP `project-intent/create-intent-node`（**无 HTTP 写入途径**） | MCP `patch-intent-node`（仅 `proposed` 状态可改语义）、`replace-intent-links`、`accept` / `reject` / `archive` / `supersede-intent-node`。无删除 | MCP 六个读 Tool；HTTP `GET /v1/project-intent/read`、`/graph`；前端项目页意图区 | 活跃但孤立：14 个引导动作和所有 Skill 都不引用它（见 T5 第 7 条） | 几乎不用 |
| 观察到的工作目录 Workspace Instance | 表 `workspace_instance`（`object_db.py:287-302`）；实体 `domain/workspace.py:26-63` | `workspace_ref`(`workspace://`+32 位，由机器+路径哈希得出)、`machine_ref`、`project`(可空)、`root_fingerprint`、`revision`、`last_seen_at`、`doc`。`verification`：`observed` / `bound`。`lifecycle_state`：`active` / `revoked`。`observed_by`：`oc-agent` / `project-binding` / `operator`。读出时派生 `availability`：`available` / `stale`(30 天未见) / `revoked`，及 `eligible` | 某台电脑上某个文件夹曾被登记为「在这里干活」 | HTTP `POST /v1/workspaces/observe`（客户端凭证，由 `oc workspace observe` 命令触发，`distribution/client/workspace_observation.py:69`）；`confirm_workspace` 时若不存在则补建 | 每次 observe 刷新 `last_seen_at`；`revoke_workspace` 置 `revoked`；`confirm_workspace` 置 `bound`。无删除 | MCP `project/list-project-workspaces`；HTTP `GET /v1/workspaces` | 残留倾向：新登记的目录只能是 `observed`，无法变成 `bound`（见 T5 第 1 条）；前端无调用 | 几乎不用 |
| 项目执行目录 Project Workspace | 表 `project_execution_workspace`（`object_db.py:303-313`）；实体 `domain/workspace.py:66-104` | 主键 `project`（每项目至多一条）；`machine_ref`、`workspace`(绝对路径)、`workspace_ref`、`root_fingerprint`、`revision`。`verification`：`unverified` / `confirmed`。`lifecycle_state`：`active` / `retired` | 这个项目默认在哪台机器哪个文件夹里执行 | HTTP `POST /v1/project-workspace`（手工设，`unverified`）；MCP `project/select-project-workspace` / HTTP `POST /v1/project-workspace/select`（`confirmed`）；observe 时首个已绑定目录自动选中（`workspace.py:163-167`） | HTTP `POST /v1/project-workspace/confirm`；撤销时置 `retired`（`workspace.py:434-446`）。无删除 | HTTP `GET /v1/project-workspace`、`/v1/project-workspaces`；文档路由解析 `project-git` 目标时读（`services.py:206-209`） | 残留倾向：同上；前端无调用 | 几乎不用 |
| 目录绑定票据 Binding Ticket | 表 `project_binding_ticket`（`object_db.py:75-85`）；DTO `domain/binding.py` | `ticket_id`(`pbt_`+32 位)、`ticket_hash`、`owner_ref`、`expires_at`、`doc`(manifest + receipt)。`state`：`issued` / `applied` / `expired` / `revoked` | 旧的「把项目绑定到本机目录」流程留下的凭据 | **无写入代码**：文件头注明该流程已于 2026-11-12 移除，不再签发（`adapters/objectdb_binding_repository.py:1-6`） | 仅 `revoke_applied_receipts` 把 `applied` 改成 `revoked`（撤销工作目录时） | `applied_receipt`（判断目录是否「已绑定」） | 残留：只读旧数据 | 不产生 |
| 项目树迁移标记 | 表 `project_tree_cutover`（`object_db.py:89-96`） | 单行 `id=1`；`state` 只写 `active`；`source_digest`、`format_version`、`applied_at`、`doc`(回执) | 「已把旧的 Area/Goal 合并成项目树」的一次性记号 | CLI `project_tree_cutover apply`（`bootstrap/project_tree_cutover.py:505-517`） | 同一 CLI 重跑时更新 | 同一 CLI 的 `status` / `verify` | 一次性迁移遗留；服务启动不调用（文件头 `:3`） | 一次性 |
| 项目接管记录（3 张表） | 表 `project_adoption_run`、`project_adoption_checkpoint`、`project_adoption_receipt`（`object_db.py:172-205`） | run：`run_id`、`owner_ref`、`source_id`、`state`、`revision`；checkpoint：`owner_ref`、`source_id`、`cursor_digest`、`project_ref`；receipt：`run_id`、`operation_id`、`outcome`。状态取值：未核实（无任何代码读写） | 未核实（只有建表语句） | 无 | 无 | 无 | 残留：全仓库除建表语句外无引用 | 不产生 |
| 项目自动化策略 | 表 `project_automation_policy`（`object_db.py:274-283`） | `project`、`enabled`、`revision`、`updated_at`、`doc` | 旧的「这个项目是否允许 OC 自动派活」开关 | 无 | 后续迁移直接 `DROP TABLE`（`automation/adapters/sql_repository.py:49-57`） | 无 | 残留：基线建表、后续迁移删除 | 不产生 |
| 项目资料文件：笔记 | `content/projects/<slug>/notes/**`（`adapters/project_files.py:64`、`content_storage.py:52`） | 文本文件，后缀限 `.md` `.txt` `.yaml` `.yml` `.json`（`platform/context_storage.py:18`）；整页写入 ≤1 MiB，追加后 ≤4 MiB；etag = 内容 SHA-256 | 项目里随手记的页面 | MCP `project/resource/write`、`append`；HTTP `POST /v1/project-resources/write`、`append`；空间导入 | 同上覆盖；HTTP `move`、`trash`、`restore`；`POST /v1/space/restore`。MCP 无删除/移动 | MCP `list`、`read`、`search`；HTTP `project-resources/list|read|search`、`project-context/list|read`、`/v1/space/tree|file` | 活跃 | 每次「存入/整理」动作多次；每天 |
| 项目资料文件：资源 | `content/projects/<slug>/resources/**` | 任意文件；二进制经 base64 上传，≤8 MiB（`context_storage.py:127`）；可建目录 | 项目的附件和一般资料（唯一允许二进制和目录操作的集合） | 文本：同「笔记」；二进制：HTTP `POST /v1/project-resources/upload`；目录：`mkdir`；前端意图提交默认追加到 `resources/notes.md`（`query/views/routes.ts:116-119`） | 同上，另有 `move`、`trash`、`restore` | 同上（读取时自动判断文本/二进制，`context_storage.py:88-94`） | 活跃 | 每天 |
| ADR 汇总页 | `content/projects/<slug>/resources/memory/memory.md` | 每条一行：`- ADR <id> [<status>] <title> — <Y-statement>`；首次建文件时加标题「## ADRs(从 repo 吸收)」（`application/service.py:337-369`） | 把代码仓库里的架构决策记录摘成一行存进项目 | MCP `project/resource/ingest-adr`；HTTP `POST /v1/project-resources/ingest-adr` | 重复的条目跳过（`deduped`）；其余同「资源」 | 同「资源」 | 活跃度低：没有引导动作引用，前端没有界面调用 | 几乎不用 |
| 项目资料文件：六类长期文档 | `content/projects/<slug>/documents/<genre>/**`（对外路径是 `project://<slug>/context/<genre>/...`，物理多一层 `documents/`，`content_storage.py:52`） | `genre`：`product` / `design` / `adr` / `research` / `runbook` / `reference`；仅文本后缀；若该类策略为 `project-git` 则 OC 内不可读写，返回外部目标 | 项目的正式文档，按六类分目录 | 知识沉淀被批准时自动写入（`knowledge_promotion.py:224-245`）；MCP `write`/`append`；HTTP `write`/`append`；空间导入 | 同上 | 同「笔记」 | 活跃 | 每周 |
| 项目回收站 | `content/projects/<slug>/.oc-meta/trash/<trash_id>/meta.json` + `payload`（`project_files.py:279-306`） | `meta.json`：`version`=1、`trash_id`、`project`、`deleted_by`、`original_path`、`deleted_at`、`etag`、`kind`(`file`/`directory`)、`state`(`prepared` / `restoring` / `restored`) | 被删掉的文件或目录暂存处，可按编号恢复 | HTTP `POST /v1/project-resources/trash` | HTTP `POST /v1/project-resources/restore`（恢复后回执标 `restored`，目录仍留着）；**无清空途径** | 仅恢复时读；计入项目 10 GiB 配额（`project_files.py:215-228`） | 活跃（仅 HTTP；MCP 无） | 每周 |
| 项目卡片 project.md | **不落盘**：浏览与导出时由项目行即时生成（`space/domain/paths.py:96-103`、`service.py:126-129`） | 头部字段：`slug`、`title`、`parent`、`types`、`tags`、`status`、`exposure`；正文 = `description` | 让人在文件夹里能读到「这个项目是什么」的一页 | 读 `/v1/space/tree`、`/v1/space/file`、导出时生成 | 不可编辑（`editable: False`）；导入时只对**不存在的**项目用它建项目，对已有项目不更新（`service.py:331-339`） | `/v1/space/tree`、`/file`、`/export` | 活跃 | 每天 |
| 文件改动历史：日志 | `content/.oc/history/log/<YYYY-MM-DD>.jsonl`（`platform/file_history.py:24`） | 每行：`id`(`<日期>.<行号>`)、`at`、`actor`、`op`、`path`、可选 `target`、`size`、`before`、`after`(内容摘要)。`op` 取值：`write`、`mkdir`、`move`、`trash`、`restore`（`project_files.py`）、`import`（`space/adapters/content.py:98`，由 `service.py:410` 传入）、`external`（`space/application/service.py:199`）。单日文件上限 8 MiB | 谁在什么时候改了哪个文件 | 每次项目文件写操作自动追加；导入写文件时；查看历史时发现文件被 OC 之外改过则补记一条 `external` | 只追加，无删除 | HTTP `GET /v1/space/history`、`/history/version`、`POST /v1/space/restore`；导出（带历史时） | 活跃 | 每次文件写入一条 |
| 文件改动历史：内容库 | `content/.oc/history/objects/<前两位>/<sha256>` | 按内容摘要去重保存的文件原文 | 每个历史版本的文件内容，供查看和恢复 | 同上（写前存旧版、写后存新版） | 无删除 | 同上 | 活跃 | 同上 |
| 空间导出包 | 不落盘：流式 zip，文件名 `oc-space-<时间>.zip`（`http_api/space.py:86-87`） | 含 `.oc/manifest.json`(`format`=`oc.space/v1`、`exported_at`、`oc_version`、`projects[]`、`includes_history`、`team_files`)、`projects/<slug>/project.md` 及全部文件、`team/**`、`work/<task>/task.md` 及任务文件、可选 `.oc/history/**` | 整个空间打成一个压缩包带走 | HTTP `GET /v1/space/export[?history=1]` | — | 人下载 | 活跃 | 几乎不用 |
| 导入暂存 | **仅进程内存**（`space/application/service.py:88,361-367`） | `import_id` → (过期时间, 操作人, 计划)；最多 3 份，30 分钟过期；重启即丢 | 导入前先预览、再确认的中间结果 | HTTP `POST /v1/space/import/preview` | `POST /v1/space/import/commit` 取走；超时或超过 3 份被挤掉 | commit | 活跃 | 几乎不用 |
| 文档类型登记表 | 仓库文件 `oc_app/modules/project/context_genres.yaml` | 六条固定记录：`id`、`path`、`purpose`、`mode`（`authoritative-document` / `append-record` / `evidence-document` / `procedure-document` / `reference-document`）；启动时校验必须正好是这六类（`context_storage.py:18-34`） | 六类文档各自的用途说明 | 随代码发布 | 改代码 | 资源根目录列表时附在每个集合条目上（`context_storage.py:200-209`） | 活跃 | 不变 |
| 项目声明 YAML（仓库内第二份项目清单） | `oc_app/modules/project/adapters/declarations/data/*.yaml`：`algorithm_practice`、`algorithmic-fluency`、`amplifier`、`explain-every-layer`、`first-3-users`、`growth`、`health`、`idea-factory`、`learning`、`monge-ai`、`network`、`oc-e2e-demo`、`one-creator`、`runway`、`venture`、`weekly-intake`（16 个）+ `labels.yaml` | 每个文件：`slug`、`title`、`parent`、`types`、`tags`、`exposure`、`description`、`status`；`labels.yaml` 登记 `category`(os/venture/knowledge/growth/ops/lab)、`exposure`(private/public)、`division`(空，取自 Team) | 手写在代码仓库里的一份项目清单（作者本人的项目） | 手写 | 手写 | `adapters/declarations/catalog.py`；校验脚本 `tools/project/validate_declarations.py`（经 `adapters/declaration_validator.py`）；`bootstrap/declarations.py` | 与数据库里的 `project` 表是两套来源；运行时 API 不读它。是否仍被 CI 使用：未核实 | 不变 |
| 项目导航快照（派生视图） | 不落本域表；作为名为 `project-navigation` 的 Contexture 图写入图存储（`bootstrap/project_navigation.py`、`bootstrap/graph_managed.py:650-690`） | `schema`=`oc.project-navigation-source/1`；每个可见项目的 `slug`、`title`、`description`、`revision`、`types`、`tags`、`status`、`parent`、`restricted_parent` 及其全部资料条目的元数据；上限 1000 项目 / 10000 条目（`application/navigation.py`） | 「有哪些项目、每个项目下有哪些文件」的一份目录快照 | Founder 在图管理入口手动刷新（`graph_managed.py:650` 附近） | 重新刷新 | 触发入口的具体路由：未核实（不在本域文件内） | 活跃度未核实 | 几乎不用 |
| 意图图派生视图 | 不落盘，读时计算（`project_intent/domain/graph.py`） | `graph_view`：`nodes`、`edges`、`backlinks`、`root_intents`、`errors`、`fingerprint`；`ask_context`：已接受节点、未决/被证伪假设、冲突；`dream_packet`：`findings` 类型 `orphan`、`assumption-unknown`、`assumption-refuted`、`evidence-gap`、`stale-refined_by`、`stale-constrained_by`、`stale-supported_by`、`explicit-conflict`、`graph-error` | 把意图节点连成图、并指出图里哪里有问题 | 读时生成 | — | MCP `read-intent-graph`、`query-intent-graph`、`validate-intent-graph`、`ask-intent-context`、`dream-intent-graph`；HTTP `GET /v1/project-intent/graph` | 活跃 | 几乎不用 |
| 项目组合汇总（派生视图） | 不落盘（`application/portfolio.py`） | 每项目的任务状态计数；过滤条件 `project` / `type` / `tag` | 各项目手头任务数量的一览 | CLI `oc_app/hosts/cli/project_portfolio.py` | — | 仅该 CLI | 仅命令行；无 MCP、无 HTTP、无前端 | 几乎不用 |
| 变更通知事件（瞬时） | 不落盘；`ChangePublisher` 内存广播 | `resource`(`project` / `space` / `work` 等)、`id`(`project://<slug>` 或空间路径)、`sequence` | 「某项目或某文件刚变了」的信号，让打开的页面自动刷新 | 本域每个写操作成功后 `emit_change`；文件夹监视器（T4） | — | HTTP `GET /v1/changes`（SSE）；`AgentChangeNotices`（T4） | 活跃 | 每次写入一条 |
| 工作目录审计记录 | 表 `record`（经 `audit_api.append`，`services.py:688-699`；该表属审计域） | `receipt_id`=`workspace:`+哈希；动作：`workspace-observed`、`project-workspace-created`、`project-workspace-moved`、`project-workspace-selected`、`project-workspace-confirmed`、`project-workspace-retired`、`workspace-revoked` | 工作目录登记/选择/撤销的留痕 | 工作目录各写操作自动写 | — | 审计域 `GET /v1/receipts` | 随工作目录功能；见 T5 第 1 条 | 几乎不用 |

---

### T2 MCP 节点表

骨架 `mcp-project.md` 32 行 + `mcp-project-intent.md` 14 行，共 46 行，全部列出。副作用一栏里，「变更通知」指 `emit_change(... "project", "project://<slug>")`；凡是由 Agent 凭证触发的项目变更通知，还会由 `AgentChangeNotices` 给本人发一条低优先级消息「项目「slug」里有 Agent 做的改动」（同一项目未读时不重复发，`bootstrap/change_notices.py:44-70`）——下表简写为「+Agent 改动消息」。

| ref | 类型 | 读写 | 实际做什么 | 读写哪些数据对象 | 副作用 | 触发时机 | 预计频次（估计） | 等价 HTTP 路由 |
|---|---|---|---|---|---|---|---|---|
| `project` | role | — | 项目域入口：说明项目是一棵树、类型是强制契约、标签是纯元数据，写之前先读 revision | — | 无 | Agent 进入项目相关工作时打开 | 每次对话 | 无 |
| `project/types` | role | — | 说明「先把项目的全部类型解析成团队角色，解析不全就不要做判断和写入」 | — | 无 | 处理带类型的项目前 | 几乎不用 | 无 |
| `project/types/resolve` | tool | 读 | 给一个现有项目或一组类型名，返回每个类型对应的团队角色（名字、说明、技能）；二者必须只给一个 | 读 `project`；读 Team 角色目录 | 无 | 引导动作 `project/create` 第 3 步；`team/area/manage-area-project`、`team/goal/manage-goal-project` | 几乎不用 | 无 |
| `project/resource` | role | — | 资料子入口：读写资料、看/改存放策略、审沉淀候选、回填 Git 回执 | — | 无 | 做任何资料读写前打开 | 每次对话 | 无 |
| `project/resource/document-policy` | tool | 读 | 读某项目的六类文档存放策略和项目 revision | 读 `project.document_policy` | 无 | 改策略前；任务收尾提沉淀前 | 几乎不用 | `GET /v1/project-documents/policy` |
| `project/resource/resolve-document` | tool | 读 | 给「类型+路径」，回答这份文档实际该写到 OC 里还是项目 Git 的哪个相对路径，以及 Git 目标当前是否可用 | 读 `project.document_policy`、`project_execution_workspace` | 无 | 任务收尾提沉淀前 | 几乎不用 | `GET /v1/project-documents/target` |
| `project/resource/update-document-policy` | tool | 写 | 用一份完整的新策略替换旧策略（需带项目 revision） | 写 `project`（revision +1） | 变更通知 +Agent 改动消息 | 用户一句话（如「把 ADR 放回代码仓库」） | 几乎不用 | `POST /v1/project-documents/policy` |
| `project/resource/list-knowledge-promotions` | tool | 读 | 分页列出某项目的沉淀候选，可按状态、任务过滤 | 读 `project_knowledge_promotion` | 无 | 用户一句话；任务收尾流程 | 每周 | `GET /v1/project-knowledge/promotions` |
| `project/resource/get-knowledge-promotion` | tool | 读 | 读一条候选；可附带草稿全文，已批准的还附带最终要写入的正文 | 读 `project_knowledge_promotion`、任务 Context 草稿 | 无 | 同上 | 每周 | `GET /v1/project-knowledge/promotion` |
| `project/resource/decide-knowledge-promotion` | tool | 写 | 批准或拒绝一条待定候选。批准且目标在 OC 内：直接把正文（加出处）写进文档，状态变 `applied`；目标在 Git：只生成写入清单，状态 `approved`。需项目 `administer` 权限（未开启强制授权时要求 Founder） | 写 `project_knowledge_promotion`；可能写 `documents/<genre>/<path>`；文件历史 | 变更通知；把对应的「待确认」消息标为已解决；文件历史一条 `write` | 用户一句话（「批准这条」） | 每周 | `POST /v1/project-knowledge/decision` |
| `project/resource/record-knowledge-receipt` | tool | 写 | 对已批准、目标在 Git 的候选，登记 Agent 提交后的 commit 回执（须与清单摘要一致），状态变 `applied` | 写 `project_knowledge_promotion` | 变更通知 +Agent 改动消息 | Agent 在项目仓库提交文档后自动 | 几乎不用（依赖已停用的目录绑定，见 T5 第 1 条） | `POST /v1/project-knowledge/receipt` |
| `project/resource/search` | tool | 读 | 在可见项目（可限定一个项目或一个标签）的资料正文里做语义搜索，返回命中片段和引用 | 读 `content/projects/<slug>/**` 的检索索引 | 无 | 引导动作 `project/organize`、`project/merge`、`project/distill` | 每个动作多次 | `GET /v1/project-resources/search` |
| `project/resource/ingest-adr` | tool | 写 | 从一份 ADR 的 Markdown 里抽出编号/标题/状态/一句话结论，往 `resources/memory/memory.md` 追加一行；已有则跳过 | 写 `resources/memory/memory.md`；文件历史 | 变更通知 +Agent 改动消息；文件历史 | 用户一句话；无引导动作引用 | 几乎不用 | `POST /v1/project-resources/ingest-adr` |
| `project/resource/list` | tool | 读 | 列出项目资料某一层目录（根目录固定返回八个集合：六类文档 + `notes` + `resources`），不读正文 | 读项目文件元数据 | 无 | 引导动作 `save`、`organize`、`merge`、`distill` 的第 1–3 步 | 每个动作多次 | `GET /v1/project-resources/list`（另有 `GET /v1/project-context/list` 同实现） |
| `project/resource/read` | tool | 读 | 读一个资料文件；默认最多 256 KiB，可只读末尾 N 字节 | 读项目文件 | 无 | 同上 | 每个动作多次 | `GET /v1/project-resources/read`（`/v1/project-context/read` 类似但无 `tail_bytes`） |
| `project/resource/write` | tool | 写 | 新建或整页替换一个文本资料。带 etag 则比对；**不带 etag 也会直接覆盖已有文件**（见 T5 第 8 条） | 写项目文件；文件历史 | 变更通知 +Agent 改动消息；文件历史 `write` | 引导动作 `save` 第 5 步、`organize` 第 4 步、`merge` 第 5 步、`distill` 第 5 步 | 每个动作多次 | `POST /v1/project-resources/write` |
| `project/resource/append` | tool | 写 | 往一个文本资料末尾追加一段（可带小标题）；文件不存在则新建 | 写项目文件；文件历史 | 同上 | 同上 | 每个动作多次 | `POST /v1/project-resources/append` |
| `project/save` | skill（引导动作） | — | 「存入」：确认项目 → 只挑这次对话里以后用得上的内容 → 看现有结构 → 列计划给用户 → 同意后写 → 回读确认 | 经 `get-project`、`resource/list`、`read`、`write`、`append` | 同被调 Tool | 用户点「存入」按钮复制一句话 | 每天 | 无 |
| `project/organize` | skill（引导动作） | — | 「整理」：逐层列目录 → 找出过时/重复/放错/缺总览 → 给方案 → 同意后改写或加说明；不能删除，只建议用户自己删 | 经 `get-project`、`resource/list`、`read`、`search`、`write`、`append` | 同被调 Tool | 用户点「整理」 | 每周 | 无 |
| `project/merge` | skill（引导动作） | — | 「合并」：找出讲同一件事的页面 → 分清相同/互补/矛盾 → 矛盾交用户裁决 → 写入现行页，其余页追加「已合并到……」 | 经 `resource/list`、`read`、`search`、`write`、`append` | 同被调 Tool | 用户点「合并」 | 每周 | 无 |
| `project/distill` | skill（引导动作） | — | 「提炼」：读资料和已完成任务 → 抽出能复用的做法 → 给草稿 → 同意后写；跨项目通用的只提示用户去用 `team/capture` | 经 `resource/list`、`read`、`search`、`write`、`append`，另读 Work 的 `list-tasks`、`get-task` | 同被调 Tool | 用户点「提炼」 | 每周 | 无 |
| `project/create` | skill（引导动作） | — | 「新建项目」：问清目的 → 查重 → 拟名称/slug/说明/上级 → 用户确认 → 创建 | 经 `list-projects`、`types/resolve`、`create-project` | 同被调 Tool | 用户点「新建项目」 | 每周 | 无 |
| `project/list-projects` | tool | 读 | 列出调用者可见的全部项目（完整字段） | 读 `project` | 无 | `project/create` 第 2 步；`project/save` 找不到项目时；area/goal 管理技能 | 每次对话 | `GET /v1/projects` |
| `project/get-project` | tool | 读 | 读一个项目的完整字段 | 读 `project` | 无 | `save`、`organize` 第 1 步；area/goal 管理技能 | 每次对话 | 无（HTTP 只有列表） |
| `project/create-project` | tool | 写 | 新建一个项目（slug 必填，其余可选；没给说明时写入占位文字 `TODO(founder): describe this project`）；slug 已存在则报错 | 写 `project`；开启强制授权时另建项目授权范围 | 变更通知 +Agent 改动消息 | `project/create` 第 5 步；area/goal 管理技能 | 每周 | `POST /v1/projects`（不带 `expected_revision`） |
| `project/update-project` | tool | 写 | 修改项目的名称/说明/上级/类型/标签（需带 revision；不能改 `exposure`、`status`） | 写 `project` | 变更通知 +Agent 改动消息 | 用户一句话；area/goal 管理技能 | 几乎不用 | `POST /v1/projects`（带 `expected_revision`） |
| `project/pause-project` | tool | 写 | 把 `active` 项目置为 `paused` | 写 `project.status` | 变更通知 +Agent 改动消息 | 用户一句话；area/goal 管理技能 | 几乎不用 | **无** |
| `project/resume-project` | tool | 写 | 把 `paused` 项目恢复为 `active` | 写 `project.status` | 同上 | 同上 | 几乎不用 | **无** |
| `project/archive-project` | tool | 写 | 把 `active` 或 `paused` 项目归档；归档后资料只读，且不能恢复 | 写 `project.status` | 同上 | 同上 | 几乎不用 | **无** |
| `project/list-project-workspaces` | tool | 读 | 分页列出某项目名下登记过的工作目录（含观察到的、已绑定的、过期的、已撤销的） | 读 `workspace_instance`、`project_execution_workspace`、`project_binding_ticket` | 无 | 用户一句话；无 Skill 引用 | 几乎不用 | `GET /v1/workspaces?project=`（注意不是 `/v1/project-workspaces`） |
| `project/select-project-workspace` | tool | 写 | 把一个「已绑定且可用」的工作目录设为项目的默认执行位置；需 `runtime.infrastructure` 权限、项目 `administer`、机器归本人 | 写 `project_execution_workspace` | 变更通知；审计 `project-workspace-selected` | 用户一句话；observe 返回的 `proposal` 建议（`workspace.py:205-210`） | 几乎不用 | `POST /v1/project-workspace/select` |
| `project/revoke-project-workspace` | tool | 写 | 撤销一个工作目录与项目的绑定：目录置 `revoked`，若它是默认执行位置则置 `retired`，并把旧绑定票据置 `revoked`；必须给理由 | 写 `workspace_instance`、`project_execution_workspace`、`project_binding_ticket` | 变更通知；审计 `workspace-revoked`、`project-workspace-retired` | 用户一句话 | 几乎不用 | `POST /v1/project-workspace/revoke` |
| `project-intent` | role | — | 意图图入口：图里的错误只报告不自动修；写入需批准并带 revision | — | 无 | 无 Skill、无引导动作引用；仅用户明确要求时 | 几乎不用 | 无 |
| `project-intent/get-intent-node` | tool | 读 | 按引用读一个意图节点 | 读 `project_intent_node` | 无 | 用户一句话 | 几乎不用 | `GET /v1/project-intent/read` |
| `project-intent/read-intent-graph` | tool | 读 | 读某项目的整张意图图（节点、连线、反向连线、根目标、错误、指纹） | 读 `project_intent_node` | 无 | 用户一句话 | 几乎不用 | `GET /v1/project-intent/graph` |
| `project-intent/query-intent-graph` | tool | 读 | 从若干起点出发取 0–8 跳以内的邻域，可按种类、状态过滤 | 读 `project_intent_node` | 无 | 用户一句话 | 几乎不用 | 无 |
| `project-intent/validate-intent-graph` | tool | 读 | 只返回图的错误清单（悬空连线、连线种类不对、成环等） | 读 `project_intent_node` | 无 | 用户一句话 | 几乎不用 | 无 |
| `project-intent/ask-intent-context` | tool | 读 | 返回「已接受的节点、未决或被证伪的假设、冲突、根目标、图错误」，供 Agent 提问前参考 | 读 `project_intent_node` | 无 | 用户一句话 | 几乎不用 | 无 |
| `project-intent/dream-intent-graph` | tool | 读 | 返回图上的问题发现（孤儿节点、缺证据、连到已拒绝节点等）和一份空的提案模板；只提议不写入 | 读 `project_intent_node` | 无 | 用户一句话 | 几乎不用 | 无 |
| `project-intent/create-intent-node` | tool | 写 | 新建一个意图节点，初始状态 `proposed`；同一 `request_id` 重试返回同一节点 | 写 `project_intent_node` | 变更通知 +Agent 改动消息 | 用户一句话 | 几乎不用 | **无** |
| `project-intent/patch-intent-node` | tool | 写 | 改节点的标题/正文/真假/细化方式/排序；只有 `proposed` 状态可改语义 | 写 `project_intent_node` | 同上 | 用户一句话 | 几乎不用 | **无** |
| `project-intent/replace-intent-links` | tool | 写 | 整体替换某节点的某几类连线；若引入新的图错误则拒绝 | 写 `project_intent_node` | 同上 | 用户一句话 | 几乎不用 | **无** |
| `project-intent/accept-intent-node` | tool | 写 | 把 `proposed` 节点置为 `accepted`（该节点相关的图错误须为零）；需 `approve` 权限 | 写 `project_intent_node` | 同上 | 用户一句话 | 几乎不用 | **无** |
| `project-intent/reject-intent-node` | tool | 写 | 把 `proposed` 节点置为 `rejected` | 写 `project_intent_node` | 同上 | 用户一句话 | 几乎不用 | **无** |
| `project-intent/archive-intent-node` | tool | 写 | 把 `proposed` / `accepted` / `rejected` / `superseded` 节点置为 `archived` | 写 `project_intent_node` | 同上 | 用户一句话 | 几乎不用 | **无** |
| `project-intent/supersede-intent-node` | tool | 写 | 把 `accepted` 节点置为 `superseded`；必须指明一个同种类、已接受、且其 `supersedes` 指向旧节点的替代节点 | 写 `project_intent_node` | 同上 | 用户一句话 | 几乎不用 | **无** |

跨域补充（骨架 `mcp-work.md` 第 31–37 行，Tool 定义在本域 `capabilities/project/publication.py` 和 `knowledge_tools.py`，挂在 Work 的根任务收尾流程下；以另一份清单为准，这里只为说明知识沉淀的入口）：

| ref | 类型 | 读写 | 实际做什么 | 触发时机 |
|---|---|---|---|---|
| `work/root-task-execution/root-task-result/project-knowledge` | role（PostProcess） | — | 根任务收尾后的「要不要把结论沉淀成项目长期文档」环节 | Agent 执行任务流程中自动 |
| `.../project-knowledge/document-policy` | tool | 读 | 同 `project/resource/document-policy` | 同上 |
| `.../project-knowledge/resolve-document` | tool | 读 | 同 `project/resource/resolve-document` | 同上 |
| `.../project-knowledge/propose-knowledge` | tool | 写 | 提交一条沉淀候选：校验任务是根任务且属于该项目、来源必须引用该任务的 `findings.md`、把草稿写进任务 Context、建 `pending` 记录、给人发「待确认」消息。**这是 MCP 上唯一的提交入口**，`project/resource` 角色下没有 | 同上 |
| `.../project-knowledge/list-knowledge-promotions` | tool | 读 | 同 `project/resource/list-knowledge-promotions` | 同上 |
| `.../project-knowledge/get-knowledge-promotion` | tool | 读 | 同 `project/resource/get-knowledge-promotion` | 同上 |
| `.../project-knowledge/record-knowledge-receipt` | tool | 写 | 同 `project/resource/record-knowledge-receipt` | 同上 |

---

### T3 HTTP 路由表

通用路由 32 条（`oc_app/http_api/routes.py`）+ 专用控制器 10 条（`project.py` 1、`space.py` 8、`changes.py` 1），共 42 条。前端检索范围：`frontend/workspace/src`、`frontend/client/src`、`frontend/web/src`、`frontend/frontend-core`、`frontend/contract`（排除测试文件）；命中全部在 `frontend/workspace/src`。

| 方法 路径 | 做什么 | 读写哪些对象 | 前端调用方 | 权限要求 |
|---|---|---|---|---|
| `GET /v1/projects` | 列出可见项目（专用控制器 `http_api/project.py`；权限错误也返回 404） | 读 `project` | `query/views/assemble.ts:91`（全站「权威读集」的 projects 来源，供项目索引、项目页、任务页等）；`http_api/changes.py:123` 内部用它判断项目变更是否可见 | 登录的人；只返回可见项目 |
| `POST /v1/projects` | 新建项目，或带 `expected_revision` 修改项目（可传 `title`、`parent`、`types`、`tags`、`description`、`exposure`） | 写 `project` | 无前端调用（`query/views/routes.ts:153-154` 明确拒绝界面建项目，报 `agent_only_project_creation`） | 新建：租户级 `create`；修改：项目 `update` |
| `GET /v1/project-documents/policy` | 读文档存放策略 | 读 `project.document_policy` | `query/views/work.ts:213` → `spaceApi.documentPolicy` → `surfaces/space/space-surface.tsx:237` | 项目 `read` |
| `POST /v1/project-documents/policy` | 整体替换存放策略 | 写 `project` | `query/views/work.ts:221` → `spaceApi.updateDocumentPolicy` → `space-surface.tsx:241` | 项目 `update` |
| `GET /v1/project-documents/target` | 解析某类文档的实际存放目标 | 读 `project`、`project_execution_workspace` | 仅有封装 `query/views/work.ts:230` / `spaceApi.documentTarget`（`space.api.ts:28`），无界面使用 | 项目 `read` |
| `GET /v1/project-context/list` | 列资料目录（与 `/v1/project-resources/list` 同实现） | 读项目文件元数据 | 仅有封装 `query/views/work.ts:237` / `spaceQueries.documents`（`space.queries.ts:20`），无界面使用 | 项目 `read` |
| `GET /v1/project-context/read` | 读一个资料文件（无 `tail_bytes`） | 读项目文件 | 仅有封装 `query/views/work.ts:244` / `spaceQueries.document`（`space.queries.ts:23`），无界面使用 | 项目 `read` |
| `GET /v1/project-resources/list` | 列资料目录 | 读项目文件元数据 | `query/views/work.ts:105` → `spaceQueries.resources` → `space-surface.tsx:264,274` | 项目 `read` |
| `GET /v1/project-resources/read` | 读一个资料文件 | 读项目文件 | `query/views/work.ts:113` → `spaceQueries.resourceBody` → `space-surface.tsx:266`、`surfaces/work/work-surface.tsx:310`；另 `query/views/assemble.ts:93` 固定读 `project://focus/context/resources/focus.json` | 项目 `read` |
| `GET /v1/project-resources/search` | 语义搜索资料（参数不得重复，最多 3 个） | 读检索索引 | `query/views/work.ts:122` → `space-surface.tsx:268`（项目内搜索）、`query/command-search.ts:22`（全局搜索） | 登录的人；指定项目时项目 `read` |
| `POST /v1/project-resources/write` | 新建或整页替换文本资料 | 写项目文件、文件历史 | `query/views/work.ts:201` → `spaceApi.writeResource` → `space-surface.tsx:299`、`surfaces/system/files-surface.tsx:109`、`surfaces/work/work-surface.tsx:315` | 项目 `update`；归档项目拒绝 |
| `POST /v1/project-resources/upload` | 上传二进制文件（仅 `resources/` 下，base64，≤8 MiB） | 写项目文件、文件历史 | `query/views/work.ts:156` → `space-surface.tsx:311` | 同上 |
| `POST /v1/project-resources/append` | 追加一段文本 | 写项目文件、文件历史 | `query/views/routes.ts:116`（界面「提交意图」目标为 resource 时，默认追加到 `resources/notes.md`）；`work.ts:201` 的封装支持 append 但 `spaceApi` 未导出 | 同上 |
| `POST /v1/project-resources/mkdir` | 建目录 | 写项目目录、文件历史 | `query/views/work.ts:164` → `space-surface.tsx:298`（前端限制只在 `resources/` 下） | 同上 |
| `POST /v1/project-resources/move` | 在同一集合内移动/改名（需 etag） | 写项目文件、文件历史 | `query/views/work.ts:174` → `space-surface.tsx:313`（前端限制 `resources/`） | 同上 |
| `POST /v1/project-resources/trash` | 移入项目回收站（需 etag） | 写项目文件、回收站、文件历史 | `query/views/work.ts:183` → `space-surface.tsx:314`（前端限制 `resources/`） | 同上 |
| `POST /v1/project-resources/restore` | 按回收站编号恢复（服务端允许 8 个集合，`service.py:305-307`） | 写项目文件、回收站、文件历史 | `query/views/work.ts:191` → `space-surface.tsx:315`（前端只传 `collection: "resources"`） | 同上 |
| `POST /v1/project-resources/ingest-adr` | 把一份 ADR 摘成一行追加到 `resources/memory/memory.md` | 写项目文件、文件历史 | 仅有封装 `query/views/work.ts:143`，`spaceApi` 未导出，无界面使用 | 同上 |
| `GET /v1/project-knowledge/promotions` | 分页列沉淀候选 | 读 `project_knowledge_promotion` | `query/views/work.ts:259` → `space-surface.tsx:372`（「项目内容 · 待沉淀」） | 项目 `read` |
| `GET /v1/project-knowledge/promotion` | 读一条候选（前端固定带草稿） | 读 `project_knowledge_promotion`、任务 Context 草稿 | `query/views/work.ts:265` → `space-surface.tsx:376` | 项目 `read` |
| `POST /v1/project-knowledge/promotions` | 提交一条沉淀候选 | 写 `project_knowledge_promotion`、任务 Context 草稿、消息 | 无前端调用（且 Agent 的 MCP 令牌不能调 HTTP，故此路由实际无调用方） | 项目 `update`；须为根任务 |
| `POST /v1/project-knowledge/decision` | 批准/拒绝 | 写 `project_knowledge_promotion`，可能写文档 | `query/views/work.ts:274` → `space-surface.tsx:379` | 项目 `update` + `administer`（`project.knowledge-promotion`）；未强制授权时须 Founder |
| `POST /v1/project-knowledge/receipt` | 登记 Git 提交回执 | 写 `project_knowledge_promotion` | 无前端调用 | 项目 `update` |
| `GET /v1/project-intent/read` | 读一个意图节点 | 读 `project_intent_node` | `query/views/work.ts:294` → `spaceQueries.intent` → `space-surface.tsx:178` | 项目 `read` |
| `GET /v1/project-intent/graph` | 读整张意图图 | 读 `project_intent_node` | `query/views/space.ts:104`（项目页，连同任务计数一起取） | 项目 `read` |
| `GET /v1/project-workspaces` | 列出可见项目各自的默认执行目录 | 读 `project_execution_workspace` | 无前端调用 | 登录的人；非本人机器的路径被隐去 |
| `GET /v1/workspaces` | 分页列出登记过的工作目录（可按机器、项目过滤） | 读 `workspace_instance` | 无前端调用 | 指定项目时项目 `read`；未关联项目的只看本人机器 |
| `GET /v1/project-workspace` | 读某项目的默认执行目录 | 读 `project_execution_workspace` | 无前端调用（`project-directory.tsx:184` 只是同名 CSS 类） | 项目 `read` |
| `POST /v1/project-workspace` | 手工指定项目的执行机器和路径（状态 `unverified`） | 写 `project_execution_workspace`；审计 | 无前端调用；MCP 也无对应 Tool | `runtime.infrastructure` + 项目 `administer` + 机器归本人 |
| `POST /v1/project-workspace/select` | 选一个已绑定目录为默认执行位置 | 写 `project_execution_workspace`；审计 | 无前端调用 | 同上 |
| `POST /v1/project-workspace/confirm` | 凭绑定回执把执行目录标为 `confirmed` | 写 `project_execution_workspace`、`workspace_instance`；审计 | 无前端调用；MCP 也无对应 Tool | 同上；且须有已生效的绑定票据 |
| `POST /v1/project-workspace/revoke` | 撤销工作目录绑定 | 写 `workspace_instance`、`project_execution_workspace`、`project_binding_ticket`；审计 | 无前端调用 | 同上 |
| `POST /v1/workspaces/observe` | 客户端机器上报「我在这个目录」（`CLIENT_ROUTES`，对公网网关开放） | 写 `workspace_instance`，可能写 `project_execution_workspace`；审计 | 无前端调用；调用方是命令行 `oc workspace observe`（`distribution/cli/oc:1419-1433` → `distribution/client/workspace_observation.py:69`） | `client` 认证器（拒绝 `bootstrap`、`oauth_mcp`）；`runtime.infrastructure`；机器归本人 |
| `GET /v1/space/tree?path=` | 浏览空间文件夹：根下固定三个目录 `projects`、`team`、`work`；项目目录里首项是虚拟的 `project.md` | 读 `project`、`content/**`、Team 图 | `query/views/space-files.ts:302` → `surfaces/system/files-surface.tsx:235-242`；`changes.py:144` 内部用于可见性判断 | 登录的人；`projects` 只见可见项目；`work` 区须 Founder |
| `GET /v1/space/file?path=` | 读一个文件（≤2 MiB 预览；文本或 base64） | 同上 | `space-files.ts:308` → `files-surface.tsx:240` | 同上 |
| `GET /v1/space/history?path=&limit=&cursor=` | 列改动历史（新→旧）；根路径首页会并入 Team 历史；顺带检测外部改动并补记 | 读（可能写）`.oc/history/**` | `space-files.ts:320` → `files-surface.tsx:150` | 项目路径：项目 `read`；`team`：登录即可；其余（根、`work`）：Founder |
| `GET /v1/space/history/version?id=` | 读某条历史对应的文件内容 | 读 `.oc/history/**` | `space-files.ts:325` → `files-surface.tsx:135` | 同上（按该条历史的路径判断） |
| `POST /v1/space/restore` | 把项目文件恢复到某条历史的内容（只支持项目文件；内容相同则不动） | 经 Project 写项目文件；文件历史 | `space-files.ts:330` → `files-surface.tsx:155` | 项目 `update`；非 `resources/` 下只能恢复文本 |
| `GET /v1/space/export?history=0|1` | 整个空间导出为 zip | 读全部 | `space-files.ts:335` → `files-surface.tsx:251` | Founder |
| `POST /v1/space/import/preview` | 上传 zip（base64，请求体 ≤192 MiB），返回将新建哪些项目、更新多少文件、哪些被拒；`work/` 一律跳过 | 读；写内存暂存 | `space-files.ts:340` → `files-surface.tsx:263` | Founder |
| `POST /v1/space/import/commit` | 按预览执行：建项目、写文件、提交 Team 变更；提交 Team 后发布新图版本 | 写 `project`、项目文件、文件历史、Team 图 | `space-files.ts:345` → `files-surface.tsx:268` | Founder；须是预览的同一人 |
| `GET /v1/changes` | SSE 变更流：事件 `ready`、`change`、`reset`；每条变更按当前人是否可读逐条过滤；每 15 秒心跳并复核授权 | 读 `ChangePublisher` | `platform/browser-resource-changes.ts:32` | 人的会话凭证（`HUMAN_SESSION_KINDS`） |

---

### T4 内部自动过程表

| 过程 | 触发条件 | 做什么 |
|---|---|---|
| 变更通知发布 `emit_change`（`platform/change_emission.py`） | 本域每个写操作成功后（结果为 `changed: False` / `deduped` / `replayed` / `ok: False` 时跳过） | 向 `ChangePublisher` 广播 `project` 或 `space` 变更；发布失败则要求所有订阅者重新同步 |
| Agent 改动消息 `AgentChangeNotices`（`bootstrap/change_notices.py`，在 `services.py:453` 挂到 `ChangePublisher`） | 一条 `project` 变更发生，且当前调用凭证是 `hand` 或 `oauth_mcp` | 给本人发一条低优先级消息「项目「slug」里有 Agent 做的改动」；同一项目已有未读消息则不再发 |
| 空间文件夹监视器 `SpaceChangeWatcher`（`space/application/watcher.py`；`bootstrap/runtime.py:52-67` 启动） | 服务启动后常驻，监视 `<存储根>/content/` 下 `projects/`、`team/`、`work/` 的文件变化（去抖 100ms；忽略隐藏文件和符号链接） | 发 `space` 变更（Team 文件统一用 `team` 作标识）；`work/<任务号>/` 下变化另发 `work` 变更；出错按 1→30 秒退避重试，期间把 `space` 源标为不可用 |
| 外部改动补记（`space/application/service.py:186-200`） | 有人请求 `GET /v1/space/history` 且路径是项目内某个文件 | 比较磁盘内容与最后一条历史的 `after`；不同则补一条 `actor: external`、`op: external` 的历史并保存内容 |
| 文件历史记录（`adapters/project_files.py:92-108`） | 每次项目文件 `write` / `mkdir` / `move` / `trash` / `restore` | 写前把旧内容存进内容库，写后追加一条日志；日志写失败时抛「已提交但历史失败」 |
| 知识沉淀消息投影 `ProjectKnowledgeMessageProjection`（`bootstrap/message_integrations.py:38-62`） | 新候选提交（含幂等重试）；候选被批/拒 | 提交时发「<项目> 有一条 Task 知识等待确认」消息；决定后把该消息标为已解决 |
| 沉淀批准后写文档（`application/knowledge_promotion.py:167-181,224-245`） | `decide` 为 `approve` 且目标为 `project-resource` | 读草稿、追加「OC provenance」出处段，写入 `documents/<genre>/<path>`；若上次已写成功但状态没推进，则识别为同一内容直接补状态 |
| 项目类型强制校验（`application/service.py:397-418`） | 项目的任何写操作（建/改/转状态/改策略/写资料/提沉淀/批沉淀） | 把项目类型（修改时取改前改后并集）解析成团队角色，有解析不到的就拒绝 |
| 新建项目时建授权范围（`services.py:994-1000`） | `upsert_project` 新建成功且强制授权开启 | 在 authorization 模块为该项目建 scope，并把创建者设为所有者 |
| observe 时自动选默认目录（`application/workspace.py:161-167`） | `POST /v1/workspaces/observe` 上报的目录已绑定、可用，且该项目尚无默认执行目录 | 自动调用 `select_workspace` 设为默认；已有默认目录时绝不切换，只在返回里给出 `route` 报告和切换建议 |
| 工作目录过期判定（`workspace.py:49,516-532`） | 每次读取工作目录时计算 | `last_seen_at` 超过 30 天视为 `stale`，不可被选为默认 |
| 导入暂存清理（`space/application/service.py:361-367`） | 每次 `import/preview` | 清掉过期暂存；超过 3 份时挤掉最早的 |
| Team 图发布（`bootstrap/service.py:78-81`、`http_api/space.py:129-130`） | `import/commit` 提交了 Team 变更 | 调 `managed_graph.publish_head` 让新的团队图生效 |
| 旧项目行读出兼容（`adapters/objectdb_repository.py:82-113`） | 每次从 `project` 表读行 | 丢弃旧字段 `members`、`components`、`board`；把 `area` 当作 `parent`；把标签里的 `area`/`goal` 挪进类型；把 `category`/`division`/`goals` 转成标签。下次写入时只落新格式 |
| 旧值 `desk` 改写（`domain/document_policy.py:19-22`、`domain/knowledge_promotion.py:42-45`） | 读出文档策略或沉淀候选时 | `location: desk` 读成 `project-resource` |
| 文档类型登记表启动校验（`modules/project/context_storage.py:18-37`） | 模块导入时 | 校验 `context_genres.yaml` 正好是固定六类，否则启动失败 |
| 数据库建表迁移（`object_db.py:378-409`） | 存储初始化 | 基线迁移 `project.v1`、`project.knowledge.v1`、`project.intent.v1`、`project.workspace.v1`、`project.adoption.v1`、`automation.control.v1` 建表；`project.v2` 追加 `project_tree_cutover` |
| 项目树一次性迁移（`bootstrap/project_tree_cutover.py`，CLI `hosts/cli/project_tree_cutover.py`） | 人工执行 `status` / `plan` / `apply --approved-digest` / `verify`；服务启动不调用 | 把旧的 Area、Goal、Focus 行转成项目（Focus 变成 slug 为 `focus` 的项目），迁移资料文件和授权，写迁移标记 |
| 项目导航刷新（`bootstrap/graph_managed.py:650-690`、`bootstrap/project_navigation.py`） | Founder 手动触发（入口路由未核实） | 取导航快照，生成/更新 `project-navigation` 图，经一次评审事务提交 |
| 项目声明一致性校验（`adapters/declaration_validator.py`） | 运行 `tools/project/validate_declarations.py`（是否在 CI 中：未核实） | 对仓库内项目 YAML 做 11 项检查（文件名=slug、标签闭集、类型能解析、上级存在、无环等） |
| 意图图 Dream 命令行（`project_intent/application/dream.py`） | `bootstrap/operations.py` 的 `build_project_intent_dream_command`（调用它的 CLI 入口未核实） | 从 JSON 文件生成 Dream 包或校验一份 Dream 结果 |

---

### T5 发现

1. **「目录绑定」已停用，但依赖它的整套「执行工作目录」仍在。** `adapters/objectdb_binding_repository.py:1-6` 写明绑定流程于 2026-11-12 移除、不再签发票据；非测试代码中也没有任何 `INSERT INTO project_binding_ticket`。而工作目录要成为 `bound` 必须有票据回执（`application/workspace.py:129-133,145`），选为默认必须是 `bound`（`workspace.py:287-291`），`confirm` 也必须有回执（`workspace.py:323-331`）。结果：新登记的目录永远停在 `observed`，`project/select-project-workspace`、`POST /v1/project-workspace/select|confirm` 对新目录必然失败。受牵连的还有：两张表（`workspace_instance`、`project_execution_workspace`）、3 个 MCP Tool、8 条 HTTP 路由（前端零调用）、`domain/binding.py` 里两个无人使用的类（`ProjectBindingManifest`、`ProjectBindingReceipt`）、文档策略的 `project-git` 分支、`record-knowledge-receipt`。命令行 `oc workspace observe` 仍存在（`distribution/cli/oc:1419-1433`）。
2. **无读写或只读不写的表。** `project_adoption_run` / `_checkpoint` / `_receipt`：仅建表（`object_db.py:172-205`）。`project_member`：仅一处 SELECT（`account/adapters/project_view.py:29`），无写入。`project_automation_policy`：基线建表（`object_db.py:274`），后续迁移删表（`automation/adapters/sql_repository.py:49-57`）。`project_tree_cutover`：一次性迁移标记。
3. **无调用方的代码。** `adapters/documents.py`（`ProjectDocuments`）和 `adapters/resources.py`（`ProjectResources`）只被 `adapters/__init__.py` 懒加载导出，无使用者；`capabilities/context.py` 的 `ContextRole` 无人实例化；`application/workspace.py:219` `workspace_for_root`、`:234` `resolve_confirmed` 无调用；`application/service.py:44-55` `review_navigation` / `commit_navigation` 依赖的 `navigation_producer` 从未被赋值，调用必报错；`domain/policies.py:70` `_replace` 无调用；`capabilities/project/domain.yaml:18` 引用了不存在的表 `project_workspace`。
4. **HTTP 路由无调用方。** 前端零调用：`POST /v1/projects`、`GET /v1/project-workspaces`、`GET /v1/workspaces`、`GET|POST /v1/project-workspace`、`/select`、`/confirm`、`/revoke`、`POST /v1/project-knowledge/promotions`、`POST /v1/project-knowledge/receipt`。只有封装没有界面：`GET /v1/project-documents/target`（`space.api.ts:28`）、`GET /v1/project-context/list|read`（`space.queries.ts:20-25`）、`POST /v1/project-resources/ingest-adr`（`query/views/work.ts:143`）。由于 Agent 的 MCP 令牌被 HTTP 人用路由拒绝（`http_api/application.py:146-148`），这些路由除了手工调用外没有使用者。
5. **同一批文件有四条读路径、四个名字。** (a) MCP `project/resource/list|read`；(b) HTTP `/v1/project-resources/list|read`；(c) HTTP `/v1/project-context/list|read`——`list_resources` 直接转调 `list_context`（`application/service.py:208-209`），`read` 只差一个 `tail_bytes`；(d) HTTP `/v1/space/tree|file` 直接读物理文件夹，不经文档策略。路径写法也不同：对外引用是 `project://<slug>/context/<genre>/x`，物理位置是 `content/projects/<slug>/documents/<genre>/x`（`adapters/content_storage.py:52`），空间路径是 `projects/<slug>/documents/<genre>/x`（`space/domain/paths.py:62-71`）。代码注释自己承认 Context 是「短期兼容名」（`service.py:206-207`）。
6. **MCP 与 HTTP 能力不对称。**
   - 删除、移动、建目录、上传二进制、回收站恢复：只有 HTTP，MCP 没有；`actions/organize.md:13` 因此写「OC 的工具不能删除」。
   - 暂停、恢复、归档项目，读单个项目：只有 MCP，HTTP 没有——界面上无法归档项目。
   - 新建项目：HTTP 路由存在，但前端主动拒绝（`query/views/routes.ts:153-154`），提示语仍是「必须由 Agent 在目标机器确认并绑定目录后创建」，而绑定已停用。
   - 提交沉淀候选：MCP 只在 Work 的任务收尾流程下有，`project/resource` 角色下没有；HTTP 有路由但无调用方。
   - 意图图：MCP 13 个 Tool（7 个写），HTTP 只有 2 个读路由，界面只读。
   - `exposure`（`private`/`public`）：`POST /v1/projects` 和导入可设，MCP 的 `create-project` / `update-project` 不传该参数（`capabilities/project/role.py:47-72`）。
   - 命名错位：MCP `project/list-project-workspaces` 对应的是 `GET /v1/workspaces`，而 `GET /v1/project-workspaces` 是另一个东西（各项目的默认目录）。
7. **意图图是一座孤岛。** 一张表、14 个 MCP 节点、2 条路由、前端一个只读区块；但 14 个引导动作和所有 Skill 的 `uses` 列表里都没有它（`capabilities/project/actions.py:4-39`；骨架 `mcp-project-intent.md` 的「被哪些 Skill 引用」列全空）。它和「六类文档里的 `adr`」「`resources/memory/memory.md` 的 ADR 汇总」「知识沉淀」同样在回答「项目做过什么决定」，共四处。
8. **`write` 不带 etag 会静默覆盖。** Tool 描述是「optional etag CAS」，技能文档要求「带 etag」，但实现里不带 etag 时取当前 etag 当作期望值直接覆盖（`adapters/project_files.py:397-413`，`platform/context_storage.py:101-113` 未设 `create_only`）。而二进制上传不带 etag 时是「仅新建」（`context_storage.py:133`）。两种写法语义相反。
9. **两套「删除后找回」。** 项目回收站（`.oc-meta/trash/<id>/`，`POST /v1/project-resources/restore`，按回收站编号）和空间历史（`.oc/history/`，`POST /v1/space/restore`，按历史条目编号）并存；删除一个文件会同时进两处（`project_files.py:279-306`）。回收站没有清空途径，且计入项目配额。
10. **可编辑范围三处定义不一致。** 空间视图认为只有 `notes`、`resources` 可编辑（`space/domain/paths.py:17`）；前端把建目录/移动/删除/上传/恢复限制在 `resources/`（`query/views/work.ts:162-193`）；服务端 `restore_resource` 接受全部 8 个集合（`application/service.py:305-307`），`write` 对 8 个集合都放行。
11. **文件写操作没有审计记录。** `ProjectFiles._emit` 需要注入 `audit`，但组装处只传了 `history`（`adapters/content_storage.py:44`），所以文件改动只进文件历史，不进审计表；工作目录操作则进审计表（`services.py:688-699`）。两类留痕去向不同。
12. **导入暂存只在内存。** 预览结果存在进程内字典（`space/application/service.py:88,361-367`），最多 3 份、30 分钟；服务重启或多进程部署下 `commit` 会报「预览已过期」。导入对已存在的项目不更新其 `project.md` 内容（只用于新建），`work/` 下内容一律跳过（`service.py:303-305,331-339`）。
13. **仓库里有第二份项目清单，且是作者个人数据。** `adapters/declarations/data/` 下 16 个项目 YAML（如 `health`、`runway`、`idea-factory`）和 `labels.yaml`，由 `catalog.py` 读取、`declaration_validator.py` 校验，与数据库 `project` 表互不相通。`catalog.py` 文件头描述的来源路径 `project/core/<slug>.yaml` 与实际目录不符（`catalog.py:4`、`:26`）。
14. **前端依赖一个魔法项目 `focus`。** `query/views/assemble.ts:93` 固定读取 `project://focus/context/resources/focus.json`；这个项目只由一次性迁移创建（`bootstrap/project_tree_cutover.py:109-112`），新装的 OC 没有它（读不到时按空处理）。
15. **旧概念的兼容层仍在读路径上。** `objectdb_repository.py:82-113` 每次读项目都处理 `area`、`category`、`division`、`goals`、`members`、`components`、`board` 七个旧字段；`_LEGACY_TYPE_TAGS = {"area", "goal"}`（`:23`）是代码里唯一能看到的项目类型来源。
16. **默认值带旧称谓和占位文字。** 新建项目未给说明时写入 `TODO(founder): describe this project`（`domain/policies.py:34`），默认所有者 `principal://founder`（`:14`）；沉淀策略 `approval: founder-required`（`policies/knowledge_promotion.py:15`）；消息文案「Task 知识等待确认」（`bootstrap/message_integrations.py:47`）。
17. **`ingest-adr` 是开发者专用功能。** 解析 ADR frontmatter 和 `Y-statement`（`application/service.py:420-438`），写入固定路径 `resources/memory/memory.md`；有 MCP Tool 和 HTTP 路由，无引导动作、无界面。
18. **`GET /v1/projects` 的错误码与其它路由不同。** 专用查询控制器把权限错误也映射成 404（`http_api/query.py:36-37`），通用路由是 403（`http_api/routing.py:122-123`）。
19. **状态机数量。** 本域共 7 套带状态的对象：项目（3 态）、知识沉淀（4 态）、意图节点（5 态 + `truth` 3 值）、工作目录（`verification` 2 × `lifecycle_state` 2 + 派生 `availability` 3）、执行目录（2 × 2）、绑定票据（4 态）、回收站回执（3 态）。其中后四套属于第 1 条所述的停用链路或纯内部机制。

---
