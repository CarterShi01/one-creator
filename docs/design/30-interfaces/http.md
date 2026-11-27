---
doc: design
title: "Human HTTP：显式业务公开面"
status: current
summary: "HTTP 由闭集路由与专用控制器组成，直接调用模块 API；动作目录只返回 owner-local Skill 的按钮元数据。"
canon_ref: interfaces
last_reconciled: "2026-11-26"
owns: [human-http]
---

# Human HTTP：显式业务公开面

HTTP 和基于 [Contexture](../glossary.md#contexture) 的 MCP 是同一 [Application](../glossary.md#application) 的平级入口。
每个写操作进入 [Module API](../glossary.md#module-api)，
由 [owner Module](../glossary.md#owner-module) 授权并解释结果，没有任意 Tool 名称的 RPC。

## 1. 两种路由机制

`HUMAN_ROUTES` 将 method/path 映射为 channel/operation/status。
`ModuleRouteHttpApplication` 匹配精确路径，认证后解析 GET query 或 POST JSON，
通过 `execute_operation` 绑定请求 [principal](../glossary.md#principal)，再调用模块。

Account、OAuth、Session、Distribution、收件箱（`/v1/messages`）、推送设置（`/v1/notifications/*`）、Space、使用账本（`/v1/usage`）和部分查询
由专用控制器处理，因此 `routes.py` 不是全部 HTTP 路径清单。
`path_owner` 明确 Account、OAuth、Distribution 的路径前缀归属；
公开 gateway 另以 `public_surface.py` 定义准许透传的机器入口。

## 2. 代表性合同

| 路径 | 方法与用途 | 直接目标 |
|---|---|---|
| `/v1/actions` | GET 动作按钮；可按 module、target、kind 筛选 | `actions_api.list_actions`，只读 |
| `/v1/projects` | GET 列项目（一次读完，不分页）；新建项目只经 Agent | `project_api` |
| `/v1/projects/pause`、`resume`、`archive` | POST 页面上的暂停、继续、归档（带 `slug`、`expected_revision`） | `project_api` |
| `/v1/project-resources/*` | 列、读、搜、写（不带 etag 只新建，冲突 409）、追加、上传、建目录、移动、回收（进空间历史） | `project_api` |
| `/v1/work/tasks` | GET 列任务；POST 创建 | `work_api` |
| `/v1/work/task`、`board`、`dag`、`context` | GET 组合视图 | `work_api` |
| `/v1/work/lease`、`/v1/work/dispatch` | GET 当前租约与派发视图 | `work_lease_api` |
| `/v1/work/lease/control`、`answer` | POST 控制意图与回答 | `work_lease_api` |
| `/v1/work/comments` | POST 补充说明（任务无需被领用）；GET 读出，供进展时间线 | `work_api` |
| `/v1/agent/overview`、`session`、`sessions` | GET 会话目标与最近运行、一次会话、会话记录（可按 `client_id` 筛一个 Agent） | `reconciliation_api`（Agent 模块的会话） |
| `/v1/agent/sessions`、`session/decision`、`session/resume` | POST 提交一次会话（正文 ≤ 64 KiB，可带 `summary`、`session_at`，201）、批准归档方案、恢复 | `reconciliation_api` |
| `/v1/reconciliation/*` | 上面六条的别名（`ApiRoute.alias_of`），同一操作、同一返回；客户端仍用这组路径 | `reconciliation_api` |
| `/v1/agent/self` | GET 一个 Agent 的自述页（`client_id`） | `agent_self_api` |
| `/v1/team/drafts`、`/v1/team/draft`、`/v1/team/draft-decision` | 草稿与决定（预览、补发与状态只走 MCP `team/review-draft-graph`、`team/dispatch-draft-graph`、`team/draft-graph-status`） | `team_api` |
| `/v1/team/draft-decision` | POST 批准或拒绝草稿；未带审查摘要的批准由服务端先补做审查 | `team_api` |
| `/v1/team/roster` | GET 成员名册，另带 `candidates`（「培养中」）与 `groups` | `team_api` |
| `/v1/messages` | 个人消息及专用处置子路径 | 收件箱控制器（Automation 的 inbox） |
| `/v1/resident/*` | GET Agent 上报的 Provider、定时定义与运行 | `resident_api`（Automation 的 reports） |
| `/v1/receipts` | GET 业务与安全回执；没有写入路由，回执由 owner 在用例里写 | `audit_api` |
| `/v1/usage`、`/v1/usage/views` | GET 某前缀下对象的使用（1/3/7/30 天读写次数、最后读写时间、排序用衰减分）；POST 页面上报一个人打开了哪些对象（≤ 8 个，带 `X-Contexture-Intent: background` 的不记）。写入路由在 `ROUTE_SUBJECTS` 声明碰到的对象，成功后进同一本账 | 使用账本控制器（`oc_app/platform/usage.py`，[Contexture](../glossary.md#contexture) 的 `contexture.usage`） |

表中通配写法仅概括一组显式路径，不表示服务器接受任意后缀或操作。
完整 method/path 以代码为准。Human [Task Context](../glossary.md#task-context)
的 `limit` 在当前查询中作为字节预算，
不同查询控制器不保证相同的分页/错误约定。

## 3. 动作不是执行 HTTP

`GET /v1/actions` 返回 `ref/module/name/title/sentence/target`，另附功能区字段
`kind/group/hint/command/order/icon/prominent/variants/requires/danger`；不返回过程正文，不创建运行。`target` 为空表示集合，
`project/task/agent/member` 表示选中的对象。不带 `kind` 时只返回 `agent` 动作，
旧客户端看到的按钮不变；功能区用 `kind=all` 同时取得页面自己执行的 `direct` 动作，
它们只有 `command`（如 `project.archive`），由客户端调用对应 owner 的操作。客户端把如 `project/organize` 的短句交给 Agent，
由 Agent 经 MCP 打开所属 [Skill](../glossary.md#skill)。
项目资源写、Task 变更、Team 草稿和消息处置仍分别走各自 owner 的明确操作。

## 4. 错误与门禁

通用模块路由返回：未认证 401、无权 403、缺资源 404、
revision conflict 409、过大请求 413、参数错误 422、
后端不支持 501、来源不可用 503。
专用查询、Account 和 OAuth 有自己的协议错误；不能把这张表套到全部 HTTP。

浏览器跨站策略、凭据 kind、资源授权和可选 Provider readiness 都是独立门。
managed Team 路径存在不保证当前 Graph 后端接受发布；
失败结果不能显示成已生效或空数据。

## 代码证据

- `oc_app/http_api/routes.py:1`：闭集方法、路径与 owner operation。
- `oc_app/http_api/routing.py:1`：通用分派和错误映射。
- `oc_app/http_api/application.py:1`：专用控制器组合。
- `oc_app/http_api/work.py:1`：组合查询和参数语义。
- `oc_app/http_api/public_surface.py:1`：公开路径闭集。
- `oc_app/capabilities/action_catalog.py:1`：动作只读数据。
