---
doc: design
title: "身份、授权、团队与审计"
status: current
summary: "Account 管身份凭据，Authorization 管实时资源裁决，Team 管可复用能力与审核草稿，Audit 管收据。"
canon_ref: modules
last_reconciled: "2026-11-23"
owns: [account, authorization, team, audit]
---

# 身份、授权、团队与审计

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

## 2. Authorization

Authorization 提供 Tenant、principal、Membership、Scope、Scope Role 与 capability 的实时裁决，
并为 Project 等 owner 返回可见范围和成员投影。
Account 的账号状态、凭据有效性和 Authorization 的资源权限是两道不同检查。
Tenant 管理权限不产生跨 Project 正文或他人 Message Inbox 的旁路。
用例读取当前裁决，不信任请求体指定的权限。

## 3. Team

Team 的 Profile 是可分配的能力声明；[Hand](../glossary.md#hand) 是执行种类描述，不是在线实例。
规划先读取 Profile description，再检查候选结构，最后将 0/1/N Profile 分配写入 Task。
Profile ref、责任和版本由 Work 保存为分配证据；机器与会话不写进能力定义。

Team 的草稿流程提供创建、列表、读取、Graph review、决策和 dispatch/status（review、dispatch、status 只有 MCP Tool，没有 HTTP 路由）。
建草案只有一个入口 `create_draft`（权限 `team.govern`），`source` 为 `cockpit`（人）或 `reconciliation:<run>`（知识同步），
带 `idempotency_key` 时同一来源重复提交返回原草案；正文必填，不再有默认正文或默认项目。
**草稿正文只有一种格式**：一份 `oc.team-graph-draft/1` YAML（`op` 为 add_skill、update_skill、add_profile、
update_profile 或 bind_tool；格式规则在 `oc_app/modules/team/domain/graph_draft.py`，例子在 `team/capture` 过程里）。
托管团队只能把这种正文翻译成精确的图事务，所以自由文本草稿在创建时（`create_draft`，
包括知识同步的团队落点）就被拒绝并说明原因，不再接受一份永远批不了的草稿；没有托管团队的静态目录和测试端口仍接受任意非空正文。
**批准只有一条路径**：`decide_draft(approve)` 在调用方没带 `reviewed_digest`（或草稿还没有 review）时自己先做
review（propose + review），再按该摘要批准；带了摘要则只批准那一份。页面、手机和 Agent 都调用同一个
`POST /v1/team/draft-decision` / `team/decide-draft`，不需要先单独调 review。
批准后在同一请求内提交到托管运行图并请求发布。
团队名册读取（`GET /v1/team/roster`、`list_roster`）另带 `candidates`：由待决的 add_profile 草稿在读取时算出的
「培养中」成员（只给有 `team.govern` 权限的人），不建表；每个成员带 `origin`（`builtin`：种子或核心升级带入的节点；
`captured`：已批准的 add_profile 草稿新建的 `oc.rt.profile.*` 节点）和 `title`（图里现在的名字），`groups` 给出三组计数。
团队页的成员集合只读名册；打开一个成员时才读团队树取正文与能力。草稿批准时变更通知的 scope 带 `profile`，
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
「沉淀能力」`team/capture`、「问问谁合适」`team/consult`、「组织讨论」`team/discuss`（只读，主持几位成员轮流发言并收敛成纪要）、「整理团队」`team/organize`（update_profile /
update_skill 草稿）、「盘点缺什么」`team/gaps`（只读）；成员对象上「让它来做」`team/assign`（只读，打开该成员照它的说明做）、「给它沉淀能力」`team/capture-member`（给这一个成员的
add_skill / update_skill 草稿），
以及两个直接执行的动作「编辑」`team.edit`（提交一份 update_profile 草稿）和「历史版本」`team.history`（该成员的托管图历史与退回）。
代码存在这些操作不等于任一后端支持全部操作：managed Graph 与目标验证
各有显式合同，失败时应返回不支持或不可用，不能把草稿存在显示成已生效。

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
- `oc_app/modules/team/api/facade.py:1`：Profile 和草稿合同。
- `oc_app/capabilities/agent/actions/inventory.md:1`：实际盘点边界。
- `oc_app/modules/audit/api/facade.py:1`：收据公开面。
