---
doc: design
title: "Project 与来源核对"
status: current
summary: "Project 组织长期上下文；Agent 模块的会话把有授权的来源证据转换为可审阅 owner 操作。"
canon_ref: modules
last_reconciled: "2026-11-27"
owns: [project, reconciliation]
---

# Project 与来源核对

术语索引：[Project](../glossary.md#project)、[Team](../glossary.md#team)。

Project 是业务组织容器，不是执行目录；
[authority](../glossary.md#authority) 由模块而不是文件或外部 Agent 决定。
[principal](../glossary.md#principal) 的当前授权决定可见项目及可写目标。

## 1. Project 的实际模型

`Project` 含 slug、title、description、parent、types、tags、exposure、status、
owner_ref、revision 和时间字段。
status 是 `active/paused/archived`，exposure 是 `private/public`；
parent 不能指向自己，types 和 tags 要唯一且排序稳定。
这些声明不绕过模块对父树、类型责任与权限的进一步校验。

`parent` 表达结构，Type 关联项目的行为责任，Tag 用于筛选。
创建或移除 Type 都要解析相应 Team Type [Role](../glossary.md#role)，
不能靠删标签式修改绕开项目操作规则。
Team 的影响分析经 `ProjectAPI.type_role_impacts` 取得带 Project revision 的可读 Type 引用；
可见权限或条目预算不完整时明确返回不完整，不泄露隐藏 Project 的 ID/标题。
新建项目的负责人是当前用户（缺省 `principal://owner`），描述缺省为空；项目行里的旧字段由迁移 `project.v3` 一次改写到现字段，读路径没有兼容层。

Project 内容和知识提升通过同一公开面访问；OC 不登记 Agent 在哪个目录为某个 Project 工作。

暂停、恢复、归档在 Agent 一侧是 MCP `project/pause-project`、`resume-project`、`archive-project`，
在页面一侧是 `POST /v1/projects/pause`、`resume`、`archive`（带 `slug` 与 `expected_revision`；
修订号过期返回 409，非法转换返回 422）。资料变更始终回 Project owner；新增 Resource Tool 的对外可用性以 capability 登记为准。

项目资源只有一个名字 [Resource](../glossary.md#resource)，路径接受 `notes/a.md`、`projects/<slug>/notes/a.md` 与 `project://<slug>/context/...` 三种写法，
返回的 ref 仍是 `project://<slug>/context/...`。文本写入不带 etag 时只新建，同名已存在返回 409；覆盖必须带 etag。
Project owner 接受任意合法相对路径，包括根目录文件、普通目录和附件，不再由六文种或 `notes/resources` 决定写权。
根列表报告 `writable`，条目报告 `editable`；归档、当前授权、Type 校验、配额与正文 CAS 不减。
隐藏路径、根控制文件、`documents` 物理命名空间和 `project-resources.json` 元数据证据名不可当普通材料写入。
回收先保留每个文件的历史版本，回执同时给出文件历史 id 与目录结构；恢复先重建目录再经 owner 恢复正文。
分类与来源随移动、回收和恢复保留，不另建项目回收站。
Project 的交给 Agent 的动作：集合上「新建项目」`project/create`、「整理全部」`project/organize-all`；
项目上「记下对话」`project/save`、「新建子项目」`project/create-sub`、「带上开工」`project/use`、
「拆成任务」`project/plan`（过程转入 Work 的规划）、「整理」「合并」「提炼」。

项目的决策、约束和依据写在项目内容（资料与长期文档）里，没有单独的规范图对象。

### 1.1 通用内容与版本

空 Project 合法；创建只需名称及明确父级，不制造目标说明、六文种、Task 或 Role。
`types[]` 仍是强制解析的 Team 行为契约，`tags[]` 是项目筛选；Resource 的 `doc_type/tags` 只是内容分类。

公开 owner 增量：

- `read_resource_version(subject_ref, *, ref, expected_etag=None, byte_budget=262144)`：
  实时授权，读取当前或被本资源历史证明的精确正文；历史缺失抛 `source_version_unavailable`，
  不替换成最新版。正文预算上限 1048576 UTF-8 bytes，文本截断不切坏字符。
- `context_candidates(subject_ref, *, query='', limit=32)`：只读目录/分类元数据；无问题时只列当前层，
  有查询时有界扫描名称、类别和标签，不遍历正文，不伪造语义排序。
- `read_resource_metadata` / `update_resource_metadata`：元数据有独立 `expected_revision` CAS。
  普通更新不接受 curation；外来来源不能通过普通编辑抹成本地来源。
- `resource_recovery_status` / `repair_resource_mutation`：对账同一个持久化中断键，不重新执行正文移动或删除。

元数据由 Project 在同一 Store 的 `.oc-meta/resources.json` 保管，正文不入该索引；本批没有新增 SQL 迁移。
元数据变更复用 Operation prepare/applied/recorded 和不可变历史对象，证据是资源路径之下的
`project-resources.json` 虚拟结构化 facet，不是可写文件。移动/回收先持久化对账计划，
正文已写、分类或证据未完成时明确阻断后续写入并提供原键修复，不能假称跨文件原子事务。
绑定既有 Operation 时保持其文件/目录作用域，不擅自扩大到整个项目。

旧 `documents/<genre>` 的正文仍以同一个 `project://<slug>/context/<genre>/...` 访问，
仅在旧物理根存在且无冲突时使用它作为唯一写位置。显式旧 Space 链接只作读取翻译；
新写入使用 Project 规范引用。物理转换必须经过
`preview_resource_layout_migration` / `apply_resource_layout_migration` 的精确摘要预演，
碰撞、未知布局和容量超限阻断；这不是启动时自动迁移，生产备份与维护窗口验收仍需单独完成。

Project 资源包继续使用通用 `oc.resource-package/1` 封套，新 owner 声明为
`oc.project-declaration/2`，布局为 `oc.project-layout/2`；普通目录、空目录、分类和来源均进入包。
导入材料保留外来来源，原提升收据只作来源证据，不自动成为本地可信提升。
旧 owner 解码器严格拒绝新声明；旧包保留受限导入。Account 已生成草稿的 bytes/digest 不因目录转换改变。
官网只读解析器、Space 全量 ZIP 和最终发送/接收的跨进程发布门，不能用 owner 单测往返替代。

## 2. Agent 会话：上传、方案、批准、应用

来源只接受上传（selector `upload`）：OC 不读取 Agent 会话，范围有条目预算。
运行保存有界摘要、plan_digest、审阅决定和 owner 操作回执，
不建立第二份完整外部会话库，也不记录「哪些内容已处理过」；同一内容再传一次会得到相同的确定性操作，
批准时目标已存在相同内容即视为完成。

计划中的每项 operation 指向目标 owner；decide/resume 按精确计划应用，
而不是让来源文本直接修改项目或团队。
没有持续同步，也没有同步绑定、覆盖记录或定时落点；需要定期更新时由 Agent 自己排程，
每次上传都生成一份待审计划。上传、受审计划和目标应用有各自门禁。
决定只有批准、驳回、中止三种：要换目标就带着上传内容和新的 target_policy 重新提交一次（没有「要求修改」）。
`overview`（`GET /v1/agent/overview`、MCP `agent/list-session-targets`）只返回目标项目和最近的运行，不带参数；
会话列表是 `list-sessions`。运行的每次变化发 `agent` 资源变更（有上传它的 Agent 时，`agent://<agent_key>`，
只刷新页面、不留消息）或目标项目的 `project` 变更（人上传时），不再发 `work`。
团队落点（`team_candidate`）的 `body` 必填（`oc.team-graph-draft/1`），经 `team_api.create_draft` 以
`reconciliation:<run>` 来源建草案。

### 2.1 会话记录

对用户来说，一次运行就是一段「会话」，不另建存储。运行在创建时记下上传它的 Agent 连接
（`requested_by`：凭据的 client_id、名称、种类）、会话时间 `session_at` 和一句概括 `summary`（≤ 280 字）；
标题取上传的 `name`，归属项目取 `target_policy.project_ref`，产出取计划里的写页面与团队草案操作及其回执。
状态由运行状态换算：待审（含收集中、应用中、可重试失败）为「待你批准」，`finalized` 且有写入回执为「已归档」，
其余终态（驳回、中止、无可写内容）为「不归档」；原始 `state` 一并返回。
读接口：`GET /v1/agent/sessions?client_id=&limit=` 与 MCP `agent/list-sessions`
（Agent 不带 client_id 时列自己的；按 Agent 筛选在仓储里做，更早的会话也能翻到）。OC 只保存概括和提炼结果：单次上传正文上限 64 KiB，原文不落库。
会话被批准归档时发一条 `agent` 资源变更（`agent://<agent_key>`），由 Agent 凭据完成的归档另留一条
`agent.change` 消息。用户看到的词是「会话」「归档」。会话属于 Agent 模块（`oc_app/modules/agent`，`AgentSessions`）；
表仍是 `reconcile_*`，`/v1/reconciliation/*` 是 `/v1/agent/*` 的别名，客户端仍用前者。

#### 当场登记的会话

上面的上传、方案、批准只用于补录用户不在场的旧会话（`agent/organize-sessions`）。用户正在对话时，
同意发生在对话里：Agent 用所属模块的工具直接写入（项目资料、团队草案、任务），再调用 MCP `agent/record-session`
登记这次会话。登记只保存标题、一句概括、归属项目和产出指向（`outputs`：`page`、`team_draft`、`task` 各带 ref 与标题），
不保存对话内容，不生成方案，也不向别的模块写入。它是一条 selector 为 `record` 的运行，创建即 `finalized`，
状态显示为「已归档」，产出存在运行文档的 `outputs` 字段里（没有新表和迁移；团队草案仍在团队页待决定）。
同一个 `session_key` 再次登记时产出并入同一条记录（按种类与 ref 去重，最多 200 项），所以一次对话里先后用了几个动作，
会话列表上仍是一段会话；这个 key 已属于一份待审上传时拒绝。登记只发 `agent` 资源变更刷新页面，不留消息；没有对应的 HTTP 写入口。
哪些动作会登记、同意在哪里取得，见[动作写作规范 §6](../30-interfaces/action-writing.md)。

### 2.2 Agent 自述

Agent 盘点后自己报告的「会什么」「连着什么」存成空间文件夹里的一页：
`content/agents/<agent_key>/self.md`（`agent_key` = `connection-` + client_id 的 SHA-256 前 24 位，
与 Agent 名册里未自报连接的 key 相同）。只有该 Agent 连接本身能写（MCP `agent/write-self-description`，
身份取自调用凭据，可带 `expected_etag` 防覆盖，密钥类文本会被遮蔽）；
读：MCP `agent/read-self-description`，页面 `GET /v1/agent/self?client_id=`。定时任务不写在这里，
仍走常驻上报，只在自动化 › 定时里显示。每次写入发一条 `agent` 资源变更与 `agent.change` 消息。
这一页是空间的 `agents/` 区域里的文件：出现在 系统 › 文件 的树里（只读），每次写入在空间历史里记一条
（作者是该 Agent 的名称，前后版本都保留），整体导出包含 `agents/`；导入时跳过 `agents/`（预览里计数），
由每个 Agent 连上后自己重写。

## 代码证据

- `oc_app/modules/project/domain/entities.py:1`：项目模型。
- `oc_app/modules/project/application/service.py:1`：授权、Type 和导航用例。
- `oc_app/modules/project/api/facade.py:1`：项目公开面。
- `oc_app/modules/agent/domain/model.py:1`：来源、范围、计划和运行。
- `oc_app/modules/agent/application/sessions.py:1`：审阅与应用。
- `oc_app/modules/agent/domain/sessions.py:1`：会话记录与状态换算。
- `oc_app/modules/agent/application/self_description.py:1`：Agent 自述页。
