---
doc: design
title: "身份、授权、团队与审计"
status: current
summary: "Account管身份与私有分享草稿/人工发送，Authorization实时裁决，Team拥有可复用定义及接受治理，Audit保留收据。"
canon_ref: modules
last_reconciled: "2026-11-27"
owns: [account, authorization, team, audit]
---

# 身份、授权、团队与审计

术语索引：[Project](../glossary.md#project)、[Team](../glossary.md#team)。

[principal](../glossary.md#principal) 是请求身份，
[Role](../glossary.md#role) 可指能力树中的责任节点；授权角色和 Team Profile 则有各自的模型，
不能仅因都叫“角色”就混为一张表。
[owner Module](../glossary.md#owner-module) 各自维护对应事实。

## 1. Account

Account 提供账号、外部身份链接、状态、Session epoch、设备授权、Hand 凭据和撤销。
身份来自认证上下文，`AccountActor` 保存 principal、founder 标记及权限事实，
不是某个 Agent 或桌面安装的档案。
人类登录、Client Device、Hand MCP 与 Autopilot 注册具有不同入口和凭据范围。
官方 Home 身份服务与实例 Account 不能因为用户相同就当成同一数据库。

### 用户中心与分享

用户中心是人的账号和Project/Team分享入口，不迁移Automation的Agent工作消息。
实例Account的sharing组件拥有持久草稿、不可变附件副本、revision/CAS、SendIntent、
本实例预览与导入回执；Project/Team分别拥有选择性导出及导入规则，不能由Account互写其表。

草稿及副本编辑不调用官方上传。人类确认的Send绑定草稿revision、收件人和完整包digest；
只有`account_session/app_session`交互身份可最终发送。MCP只发布私有草稿索引和编辑工具，
并复核该Agent凭据的当前源Project/Team范围，不隐式授予旧Agent全平台信箱。
[Contexture](../glossary.md#contexture)发布层使用无参只读索引[Resource](../glossary.md#resource)，单项经`get-draft`读取，正文不写进静态能力图。

官方sharing复用Home的全局账号与已认领实例公钥，在现有身份进程内显式启用。
实例请求签名覆盖method、原始path/query、时间、nonce与body摘要；中心由真实注册关系确定owner。
私有实例先匹配当前已验证issuer/subject和绑定账号，不能按邮箱或管理员标志冒充。
中心按发送者/收件人授权，AES-GCM加密保存正文和包，并实施字节/条目预算；
不回连用户实例、不接收未Send的草稿，不提供Agent或Cookie最终Send旁路。

同一intent重试先查单；响应未知冻结原内容，不生成另一次发送。已接受但私有回执失败会显式返回
`committed`与重试边界。收件、下载、导入不同；当前实例回执留本地SQL，不默认汇报他人，
也不把一个实例已导入当作同账号其他实例已导入。

包内核`oc.resource-package/1`复用有界安全ZIP和摘要。Project默认新建副本，收到的长期文档
先作为未信任资料；Team保留原生Directory定义、精确预览/接受和部署绑定验证，不运行方法或带凭据。
市场与好友共享同一导入通路；已有成员不静默覆盖，稳定Profile业务key不依赖可读显示名。
到期/撤回仅阻止未来下载，受控包清理不等于信封正文删除，也不承诺召回已导入内容。

实现入口：
[Account用例](../../../oc_app/modules/account/application/sharing.py)、
[资源包](../../../oc_app/platform/resource_package.py)、
[Project适配](../../../oc_app/modules/project/application/portability.py)、
[Team适配](../../../oc_app/modules/team/application/portability.py)。

## 2. Authorization

Authorization 提供 Tenant、principal、Membership、Scope、Scope Role 与 capability 的实时裁决，
并为 Project 等 owner 返回可见范围和成员投影。
Account 的账号状态、凭据有效性和 Authorization 的资源权限是两道不同检查。
Tenant 管理权限不产生跨 Project 正文或他人 Message Inbox 的旁路。
用例读取当前裁决，不信任请求体指定的权限。

## 3. Team

Team 组织可复用的职责与方法，不要求每个职责先绑定实际执行者。运行时权威仍是当前授权的
Contexture accepted generation，没有另建 Role / Skill SQL 模型：

- `one-creator:profile` / `oc.profile-metadata/v1` 保留既有可分配 Profile 及其 Hand 声明。
- `one-creator:business-role` / `oc.business-role-metadata/v1` 表达没有 Hand 的业务 Role，包含稳定
  `role_id`、`project`、`tags`、`compatible_harnesses` 和来源 `origin`；同一节点不得同时带两种业务身份。
- `profile_descriptors()`、`placements()` 与 `resolve_assignment()` 只接受 Profile 子集；
  `business_role_descriptors()`、名册和 `resolve_project_types()` 读取所有业务职责。
  名册的 `roles` / `business_roles` 包含全部职责，`profiles` 是可分配子集；逐项有 `assignable`。
  浏览器树的 `assignable: false` 仍表示只读元数据不能证明本机已安装执行能力，另以 `execution_profile`
  区分 Profile 与通用职责。管理 Role、根上的 Tool / Skill 不因此成为业务成员或方法。

[Hand](../glossary.md#hand) 是执行种类描述，不是在线实例。Work 的分配只能冻结 Profile，
通用 Role / Skill 可作为方法输入而不创建分配；机器与会话不写进能力定义。

### 方法目录与有界读取

Team owner 公开 `list_methods(*, query='', limit=32)`、`context_candidates(*, query='', limit=32)` 和
`read_method(ref, *, graph_version=None, byte_budget=262144)`。目录只返回授权职责及其直接 Skill 的卡片、
稳定 `node_id`、版本化 `ref`、`role_ref`、用途与来源，不提前加载正文；查询最长 200 字符，目录 limit 为 1–128，
超出条目以 `truncated` 明示。管理节点不进入目录。

引用使用原生 `ctxg:v1:<graph-id-base64url>:<generation-uuid>:<node-id-base64url>`，不能用显示名拼调用路径。
Role 与 Skill 均返回完整 `graph_version`。读取预算为 0–1048576 UTF-8 bytes，`bytes` 只计算实际返回正文；
截断不切坏 UTF-8 字符，预算 0 可取得精确版本而不返回正文。版本证据不授予权限，每次读取仍核对当前原生授权。
旧 generation 没有安全的历史披露端口时返回 `source_version_unavailable`；当前坐标不匹配返回 `source_changed`，
不换成最新版，也不借管理员 journal 读取旁路。未经既有 typed-instruction review 的旧正文仍返回
`instruction_review_required`，不能为方法页取消原生保护。

Team 的草稿流程提供创建、列表、读取、Graph review、决策和 dispatch/status（review、dispatch、status 只有 MCP Tool，没有 HTTP 路由）。
建草案只有一个入口 `create_draft`（权限 `team.govern`），`source` 为 `cockpit`（人）或 `reconciliation:<run>`（知识同步），
带 `idempotency_key` 时同一来源重复提交返回原草案；正文必填，不再有默认正文或默认项目。
**草稿正文是有界的 typed document**：新 `oc.team-graph-draft/2` 使用非零字符串 `base_revision` 和
1–10 项 `operations`，仅允许 `add_role/update_role/add_skill/update_skill`。`role` 是稳定业务 key；
更新必须带精确原生 `node_id`；给既有职责加 Skill 还必须带 `role_node_id`，同一草案先增加的新职责可省略它。
新增职责不接受 Hand，显示名 `title` 与业务 key 分离；不开放任意删除、退役、拆并或移动。
一份 `/2` 整体编译为**一份**原生事务。正文总预算 262144 bytes，单项文字有界。
旧 `oc.team-graph-draft/1`（add_skill、update_skill、add_profile、update_profile、bind_tool）仍有单操作适配，
没有第二套审批路径；格式规则在 `oc_app/modules/team/domain/graph_draft.py`。
托管团队只能把这些正文翻译成精确的图事务，所以自由文本草稿在创建时（`create_draft`，
包括知识同步的团队落点）就被拒绝并说明原因，不再接受一份永远批不了的草稿；没有托管团队的静态目录和测试端口仍接受任意非空正文。
**批准只有一条路径**：`decide_draft(approve)` 在调用方没带 `reviewed_digest`（或草稿还没有 review）时自己先做
review（propose + review），再按该摘要批准；带了摘要则只批准那一份。页面、手机和 Agent 都调用同一个
`POST /v1/team/draft-decision` / `team/decide-draft`，不需要先单独调 review。
批准后在同一请求内提交到托管运行图并请求发布。
团队名册读取（`GET /v1/team/roster`、`list_roster`）另带 `candidates`：由待决的 add_profile / add_role 草稿在读取时算出的
「培养中」成员（只给有 `team.govern` 权限的人），不建表；每个成员带 `origin`（`builtin`：种子或核心升级带入的节点；
`captured`：本地沉淀；通用职责还保留 `market/shared` 来源）和 `title`（图里现在的名字），`groups` 给出三组计数。
来源不是受保护核心或可信提升的证明。团队集合显示方法查询与职责卡片；打开职责后读授权树，
正文按精确方法引用另行按需读取，而不是把所有方法正文塞进树。
单职责草案批准时变更通知的 scope 带 `profile`，多职责草案带 `profiles`，
团队历史条目（`/v1/space/history?path=team`）对草稿提交带 `profile`、`draft_id`，前端据此把它归到成员的 Activity。托管图的版本历史与回滚接口（`/v1/graph/history`、
`/v1/graph/revert`）保留（`/v1/graph/status`、`/v1/graph/diff` 没有页面使用，已删）；团队页成员对象的「历史版本」用 `/v1/graph/node-history` 列出改过该成员的修订，
并用带 `node_ids` 的 `/v1/graph/revert` 只退回这个成员。
草稿经 MCP（`team/capture`、`team/hire`、`team/organize` 与 `team/create-draft`）、会话归档方案和团队页的「编辑」产生，
在团队页右栏 Review 里决定；页面、手机审阅页和 MCP 走同一条决定路径。
Team 没有外部来源搜索、候选检查或送审流水线，也没有 Skill 评测与演化。
OC 不安装、运行或回读任何 Team 定时任务。主机上由更早版本写入、运行 `python -m skillopt_sleep` 的 crontab 行
（Windows 上是计划任务）不会被自动移除，需要在主机上手工删除（`crontab -l` 查找；Windows 在「任务计划程序」里删除），
否则会继续按时启动并失败。
内置成员保留职责、[Skill](../glossary.md#skill) 与做法，名下没有转发外部服务的 Tool。

团队只是领域专家的名册。团队管理是 `team` 根下的普通 Tool（`team/list-roster`、`team/get-role`、`team/create-draft`、
`team/decide-draft` 等，`oc_app/capabilities/team/management.py`）与两个 Skill `team/inspect-team`、`team/govern-team-change`，
它们不是成员，团队页不把它们列成成员，也不能被草案当作成员修改。

Team 的动作（`oc_app/capabilities/team/actions.py`）：集合上「招新成员」`team/hire`（写一份 add_profile 草稿）、
「沉淀能力」`team/capture`、「问问谁合适」`team/consult`、「组织讨论」`team/discuss`（只读，主持几位成员轮流发言并收敛成纪要）、「整理团队」`team/organize`（职责 /
方法更新草稿）、「盘点缺什么」`team/gaps`（只读）；成员对象上「借用它的做法」`team/assign`（原动作 key 不变；只读，按原生引用使用方法而不创建分配）、「给它沉淀能力」`team/capture-member`（给这一个成员的
add_skill / update_skill 草稿），
以及两个直接执行的动作「编辑」`team.edit`（读取完整精确正文后提交 `/2 update_role` 草稿）和「历史版本」`team.history`（该成员的托管图历史与退回）。
代码存在这些操作不等于任一后端支持全部操作：managed Graph 与目标验证
各有显式合同，失败时应返回不支持或不可用，不能把草稿存在显示成已生效。

### 便携与部署边界

新业务扩展包使用 `metadata.representation: oc.team-package/2`，同时必带
`directory_format: contexture.directory/v1`；正文仍由原生目录 codec 解释。
旧表示 `contexture.directory/v1` 的 Profile 包继续受限导入；旧接收者明确拒绝新 owner 表示，
不能去掉版本闸换取“导入成功但看不见职责”。通用市场包不读取或借用 `goal.hand`；
Codex / Claude Code 专用包保留显式执行 Hand。导入仍检查单一业务身份、唯一 key、已知 Hand、
现有部署 binding、冲突及原生审批，不能静默覆盖。
选择性分享按当前授权 Role 的精确 graph revision 导出原生闭包；生成后的附件仍是固定副本，
不会因后续方法更新而改变 digest。市场、朋友分享和 Space 复用同一 Team directory owner。

该增量不需要 Team SQL 迁移，不批量改写旧 Profile。Team 过程文本和声明的受保护核心更新仍须
经既有 seed / instruction-review / core-upgrade 受控流程，不自动修改生成物或替生产实例迁移。

组合根的页面合同为 `GET /v1/team/methods`（`query/limit`）和 `GET /v1/team/method`
（`ref/graph_version/byte_budget`），必须和现有 Team 查询一样进入 accepted-catalog request scope。
Work 的版本绑定使用 `{"graph_version": <原生完整版本>}`，按 `ctxg:v1:` 识别 Team owner；
不能把原生引用改写成另一种 URI 后猜测最新版。页面的精确方法选择使用 Team URL 的 `method_ref`。
图预览 `evaluation.impacts` 列出 Project Type / Profile allocation / method-input 的职责 key；
可注入 `TeamRoleImpactReader`（`modules/team/application/ports.py`）提供真实跨 owner 的有界使用位置：
`reader(*, role_keys: tuple[str, ...], profile_keys: tuple[str, ...]) -> dict`。
组合根可向 `ManagedTeamDrafts(..., impact_reader=reader)` 注入，或调用其 `set_impact_reader(reader)`。
未注入时仍以 `usage_lookup: owner_integration_required`、`usage.complete: false` 和 owner 缺口明示，
不能把 key 伪装成已经扫描过全部 Project 和 Work。回调只读当前授权元数据；正文、SQL 布局和跨 owner
写入不进入 Team。读数成为精确 proposal/review 摘要的一部分，替换端口会使旧 review fence 失效。

## 4. Agent 不是 Team Profile

`agent` 入口先显示全部 Agent 的卡片墙。集合上有直接执行的「接入 Agent」`agent.connect`，以及两个只读的
全局动作：「看全部 Agent」`agent/overview` 汇总连接、托管和自述异常；「Session 待办」
`agent/review-sessions` 汇总 OC 已记录、仍需人处理的 Session。选中一个 Agent 后才出现对象动作：
「盘点自己」`agent/inventory`、「归档当前对话」`agent/archive-session`、「接着上次干」`agent/resume`、
「扫描 Session」`agent/organize-sessions`。`agent/inventory` 组合读取
Work 的注册、机器、可达性与持有任务，Automation reports 组件的常驻能力与日程报告，
以及 Account 的请求身份。盘点把「会什么」「连着什么」写成这个 Agent 的自述页
（`agent/write-self-description`，见 [portfolio §2.2](portfolio.md)）；定时任务照旧记到常驻上报，
只在 自动化 › 定时 里显示。Agent 的会话记录见 [portfolio §2.1](portfolio.md)。
「归档当前对话」是对话结束时的唯一入口：Agent 把对话的产出分成项目资料、可复用的方法、要做的事三栏，
用户在对话里同意后分别落到项目、团队（草案）和工作，再用 `agent/record-session` 登记；
「扫描 Session」只在用户点名的项目和时间段内列出有限元数据；用户选择一个或一批候选后，Agent 才逐份准备独立方案，并在 Review 中逐项批准。
OC App 不保存通用 Agent 聊天会话；独立 Autopilot 的驱动状态属于其执行进程。

## 5. Audit

Audit 的公开面接纳一般收据和 owner-bound 收据，并提供业务及安全收据查询。
收据记录“谁在何种范围执行了什么”，不替 Project、Work 或 Team 改状态。
审计存在不是操作已完成或外部系统已交付的充分证明，必须结合目标 owner 的 readback。

## 代码证据

- `oc_app/modules/account/api/facade.py:1`：身份、凭据和 Session 合同。
- `oc_app/modules/authorization/api/facade.py:1`：授权公开面。
- `oc_app/modules/team/api/facade.py:1`：业务职责、按需方法、Profile 子集和草稿合同。
- `oc_app/capabilities/agent/actions/inventory.md:1`：实际盘点边界。
- `oc_app/modules/audit/api/facade.py:1`：收据公开面。
