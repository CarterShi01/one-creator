# 模块收拢：设计稿

> 状态：已实施（见下方「实施结果」）。日期：2026-11-23。基于 master `d762a8af0`（第二轮合入之后）。产品负责人 2026-11-23 批准 A–E 五项。
> 实施计划：[module-consolidation-plan.md](module-consolidation-plan.md)（附 ADR 0169 草稿）。
> 本文的数字都是在上述提交上从代码量出来的（行数含空行和注释，`find … -name '*.py' | xargs wc -l`）。

## 实施结果（2026-11-23）

P0–P13 已在分支 `feat/module-consolidation` 上实施完（未推送、未合入 master）。各包提交、开发机验证与测试机清单见
[交接](module-consolidation-handoff.md)；逐包记录见[实施日志](module-consolidation-log.md)；决策见
[ADR 0169](../adr/0169-modules-follow-the-entries-ten-modules-six-mcp-roots.md)；现行模块地图见
[`docs/design/20-modules/modules.md`](../design/20-modules/modules.md)。本稿正文保留为实施前的设计，下面是与正文不一样的地方。

**规模（第十节的实际值）**

| 项 | 之前 | 估计 | 实际 |
|---|---|---|---|
| 业务模块目录 | 16 | 10 | 10（另有单文件别名 `oc_app/modules/notifications.py`，不算模块） |
| Runtime MCP 根 | 10 | 6 | 6 |
| Runtime MCP 节点（Role / Skill / Tool） | 256（67 / 76 / 113） | 约 249（58 / 78 / 113） | 249（58 / 79 / 112）：个人助理做成 Skill，不是 Tool（附五点第 1 条） |
| Architecture MCP | 16 / 1 / 5 | 15 / 1 / 5 | 15 / 1 / 5 |
| `HUMAN_ROUTES` | 78 | 83 | 83（其中 6 条 `/v1/reconciliation/*` 带 `alias_of`） |
| 表（含迁移账本） / 迁移 | 51 / 49 | 51 / 49 | 51 / 49；49 条迁移身份逐条比对通过，`RETIRED_DROPS` 只有 `_prelude` 的一个 import 路径变化 |
| 动作（交给 Agent / 直接执行） | 48（27 / 21） | 50（29 / 21） | 50（29 / 21） |
| 团队成员（内置） | 37 | 33 | 34（之前实为 38，−4 正确，估计少数了一个） |
| 资源登记表声明的 SQL 表 | 38 | 43 | 43 |
| 指令程序（`_PINS`） | 143 | — | 137 |
| workspace 单元测试 | 116 | 115 | 116（P1 −1，P5 新增团队页不把根上 Tool 列成成员的测试 +1） |

**与正文做法不同或需要说明的地方**

| 处 | 实际 |
|---|---|
| §3.1 | 没有 `api/types.py`，也没有 `AgentActor`（没有用处）；`AgentModule` 在 `agent/application/module.py`。`sessions.py` 里留了 `ReconciliationApplication = AgentSessions` 一个别名；检查与测试文件名 `check_reconciliation_*` 不改 |
| §3.5 | 会话变更事件的 `read_path` 仍是 `/v1/reconciliation/sessions`（前端照旧读，行为冻结） |
| §4.1 | 草案里写旧路径的绑定（`team/ops/inspect/get-role` 等 12 个）经 `graph_team_drafts.BINDING_ALIASES` 解析：先按原样找，找不到再按别名找，未升级的头版本仍能用旧路径 |
| §4.3 | 「已批准改动优先」没有用 Contexture 的 resolution，而是在 OC 的 `graph_managed.keep_edited_retirements` 里先把旧头改过的退役节点（连同其旧种子子树）放回新种子一侧，再做普通三方合并；Contexture 不改。结果里多一个 `kept_retired` |
| §5.1 | `health` 只有 application 层；`instance` 有 api（Protocol）与 application 两层。一个指向早已删除文件的 `OperationsMessages` 证据 ref 改指 `system/health/application/messages.py`；消息类型 `operations.*` 不变 |
| §6.2 | `graph_admin.compatibility` 的可迁移编译错误分支（如 `binding_not_found`）也带上 `core_nodes_retired` 列表：退役的种子 Tool 会先让编译失败，否则看不到这张列表 |
| §7.2 | `delivery` 保留了 `domain/`（里面有 `SEVERITIES`，并不空）；Agent 唤醒插件的四个类型放在 `delivery/api/agent_notifications.py`（插件只依赖 api） |
| §7.5 | 「模块外不再 import 收件箱内部」按生产代码执行；测试、存储自测与 `e2e/system/seed.py` 为造夹具仍 import 收件箱内部 |
| §7.6 | 个人助理是 Skill `automation/personal-assistant`，挂在 `automation` 根上，不进动作目录（动作仍 50 条）。别名表还包括 `automation/<消息 Tool>` → `automation/inbox/<Tool>` 与会话 6 个 Tool 的改名；按最长整段前缀匹配、余下部分保留；非空列表全部被丢弃时拒绝（不放大到全量）。静态 Host 的请求头经 `AliasedHeaderSurfaceSelector` 同样改写 |
| §7.6 | 旧 Hermes 连新 OC 报「Resident root not uniquely disclosed」：别名把 `resident` 映射到 `automation/reports`，其根名是 `reports`。Hermes 必须与 OC 一起升级（发布说明已写） |
| §7.6 | 唤醒载荷的指令、`reply` 里的 Role 与 Tool 改为 `automation/inbox/...`；中控令牌的 `contexture_select` 从 `automation` 变成三个精确路径。除这两处与下一行外，自动化、推送、信息、常驻的同输出夹具与收拢前逐字节相同 |
| §7.8 | `GET /v1/information/connections` 返回的 `source_ref` 字符串指向新文件路径（4 处，状态不变）：保留旧字符串会指向已删除的文件 |
| §7.10 | `hermes/compat/oc_app/modules/resident/**` 是 Hermes 自己的归档兼容包，不是 OC 的模块，未改 |
| 检查 | `check_oc_app_architecture` 从 `check_domain_layout` 读组件表，按 `<模块>/<组件>` 检查分层；`check_automation` 新增组件 import 方向检查 |

**第六节最终验收（开发机，P13）**：后端全量检查 130 个，失败 5 个，都在基线里（`check_domain_layout` 修好）；
`selftest_relational` 28、`selftest_oc_owned_preflight` 32 通过，`selftest_transactions` 失败 3 个，是基线 4 个的子集；
B0 托管图存储升级（§4.3 四种改动）通过，从已删 Tool 绑出的存储被拒；前端与文档检查全部通过。
**没能在开发机上证明的**：从 `team/get-role` 绑出的工具在升级后的「已认证调用」——夹具里绑出的工具和核心 `team/get-role`
都停在同一个授权错误（`authorization_authority_inactive`，收拢前的提交上也一样），只证明两者走同一个处理函数。留给测试机。

**留到以后**：第十一节 F1–F10 不变；`/v1/reconciliation/*`、`oc_app/modules/notifications.py`、`graph_team_drafts.BINDING_ALIASES`
与选择器别名表在测试机确认后再删；`ApiRoute.adapter == "payload"` 分支已无路由使用，留着。

## 〇、结论先行

1. **16 个业务模块收成 10 个**：`account`、`agent`、`audit`、`authorization`、`automation`、`project`、`space`、`system`、`team`、`work`。
   消失的 8 个目录（`reconciliation`、`message`、`notifications`、`information`、`resident`、`operations`、`distribution`、`plan`）
   的代码全部搬进新的 `agent`、`automation`、`system`，不删除任何行为。
2. **这一批不改行为、不加迁移。** HTTP 路径全部保留（Agent 会话另加 `/v1/agent/*` 新路径，旧路径照旧可用）；
   表名、迁移 id、迁移 owner 字符串、迁移 SQL 原文一个字节都不动；消息类型、`waiting_on` 规则、铃铛与红点不变。
   迁移链不新增任何条目（下一个可用编号仍是 `retired.drop.v10`、`account.v7`、`project.v4`）。
3. **自动化是一个模块、五个内部组件**：`inbox`（消息）、`router`（中控）、`delivery`（推送与唤醒）、`sources`（外部事件）、
   `reports`（Agent 上报的定时与 Provider）。组件之间单向依赖，没有环；对外只有一个门面和一个很窄的生产者端口
   `MessageSink`（publish / resolve / withdraw / open_for / open），模块外的 11 处写消息的地方只依赖这个端口。
4. **MCP 根从 10 个变成 6 个**：`agent`、`project`、`work`、`team`、`automation`、`account`。
   `reconciliation`、`information`、`resident`、`audit` 四个根消失；Runtime 节点估计 256 → 249（Role / Skill / Tool 67/76/113 → 58/78/113）。
   搬家的节点**沿用原来的节点 id**（种子生成器加改名表），这是让已批准的团队改动和 `bind_tool` 绑出来的工具在升级后继续可用的关键。
5. **三处风险最大，各有一个专门的验证**：托管团队图的核心迁移（B，删成员与搬节点不能冲掉已批准的改动）、
   中控连接的可见范围（E，合并后的 `automation` 根不能让中控看到外部事件和上报）、受保护发布里 Plan 的路径（C，原生编译与打戳的路径）。
6. **D 的写入没有调用方**：`POST /v1/receipts` 在前端只经 `retryRecord` 到达，而 `retryRecord` 自 2026 年移植到 views 层起
   只有一个单元测试在调；服务端的回执一直由 owner 自己写（工作租约、消息、账号）。所以这条写入可以删，前端死代码一起删。
7. 规模估计：搬动约 9 100 行 Python（模块 7 700 + 能力 1 400），改动约 120 个文件；新增代码约 600 行（门面、组装、检查、别名）。
   拆成 14 个包，其中 5 个改 MCP 的包串行。

## 一、现状（逐模块，量自代码）

### 1.1 涉及的模块

| 模块 | 文件 / 行 | 表 | MCP 节点 | HTTP | 模块外的引用方（非测试） |
|---|---|---|---|---|---|
| `reconciliation` | 16 / 1 553 | `reconcile_run`、`reconcile_plan`、`reconcile_operation_receipt`（迁移 `reconciliation.v1`，owner `reconciliation`；`retired.drop.v5` 的前置 SQL 也在这里） | 根 `reconciliation` + 6 Tool | 7 条：`/v1/reconciliation/{overview,run,sessions,request,decision,resume}`、`/v1/agent/self` | `bootstrap/services.py`、`bootstrap/storage.py`、`bootstrap/retired_schemas.py`、`bootstrap/graph_managed.py`（`_attach_reconciliation_versions`）、`capabilities/reconciliation`、`capabilities/agent`（自述） |
| `message` | 14 / 1 334 | `message`、`message_disposition`、`message_command_receipt`（`message.v1`、`message.v2`，owner `message`） | 无独立根（5 个 Tool 挂在 `automation` 根下） | 专用控制器 `/v1/messages[/{id}[/read\|snooze\|acknowledge]]`；`/internal/v1/message-commands/idea-top3` | 9 个文件 11 处（见 §1.3） |
| `notifications` | 11 / 752 | `notification_subscription`（`notification.v1`，owner `notification`；SQL 在 `platform/persistence/object_db.py`） | 无 | 专用控制器 `/v1/notifications/{capabilities,subscriptions,subscriptions/{id},test}` | `services.py`、`storage.py`、`http_api/notifications.py`、`integrations/agent_adapters/{routes,providers}.py`、`deployment/product-source-manifest.json`（动态导入白名单） |
| `information` | 14 / 739 | `information_event`（基线 `information.v1`，SQL 在 `object_db.py`）；经 `oc_outbox` 投递 | 根 `information` + 5 Tool | 7 条 `/v1/information/*` | `services.py`、`background_workers.py`、`hosts/workers/information_delivery.py`、`tools/verification/*`（2 个）、`e2e/system/seed.py` |
| `automation` | 11 / 1 374 | `automation_seat`、`automation_definition`、`automation_decision`（`automation.v1`）；`retired.drop.v1` 也在这里 | 根 `automation`：1 子 Role `router`（9 Tool）、1 Skill `review`、5 个消息 Tool | 13 条 `/v1/automation/*` + `/v1/attention` | `services.py`、`storage.py`、`bootstrap/authentication.py`（直接读席位表）、`capabilities/automation` |
| `resident` | 13 / 1 092 | `oc_resident_reporter_binding`、`oc_resident_report`（`resident.v1`） | 根 `resident`：4 子 Role、2 Skill、11 Tool；Resource `resident://manifest` | 8 条 `/v1/resident/*`（只读） | `services.py`、`storage.py`、`hermes/tests/*`（4 个）、`deployment/product-source-manifest.json` |
| `operations` | 6 / 389 | 无 | 无 | `/v1/system/address`、`/v1/system/update`（各 GET/POST） | `services.py`、`bootstrap/condition_reconciliation.py`；`OperationsMessages` 只剩自身检查在用 |
| `distribution` | 12 / 289 | 无 | 无 | 专用控制器：`/oc`、`/oc.ps1`、`/setup`、`/api/setup`、`/v1/bootstrap/*`、`/v1/distribution/*`、`/bundle/*` | `services.py`、`http_api/distribution.py`、`tools/distribution/compile_capability_manifest.py`、`tools/verification/check_product_entrypoints.py`、`storage/core/path-boundary-allowlist.json` |
| `plan` | 9 / 525 | 无（文件租约） | 无 | `GET /v1/plan` | `services.py`、`bootstrap/runtime.py`（`PlanLeaseRefresher`）、`deployment/product-source-manifest.json`（`require_native` 与打戳路径） |
| `audit` | 11 / 231 | `record`（基线 `audit.v1`） | 根 `audit` + Tool `audit/append` | `POST /v1/receipts`、`GET /v1/receipts` | `services.py`（3 个回执写入器）、`architecture/business_roles.py` |
| `space` | 12 / 1 007 | 无（内容树） | 无 | `/v1/space/*` | 不变；只是 `agents/` 区由 Agent 模块写 |
| `platform/storage_health.py` | 1 / — | 无 | 无 | `GET /v1/storage/health` | `services.py` |

能力层（`oc_app/capabilities`）：`agent` 7 文件 227 行、`reconciliation` 2/132、`automation` 7/319、`information` 3/93、
`resident` 5/313、`audit` 2/31、`team` 118/3 698（其中 `ops.py` 145 行，4 个待移走的成员各一对 `.py` + `.md`）。

### 1.2 Team 与 Agent 现状

- `team` 根下 39 个子 Role：37 个成员 + `team/ops`（其下 `inspect` 5 Tool + 1 Skill、`govern` 7 Tool + 1 Skill）。
  `team/ops` 在 `graph_managed.BARRIER_PATHS` 里，是托管图里不可改的屏障；成员（`team/<x>` 的 Profile）可改。
- 7 个团队动作的 `uses` 全部指向 `team/ops/inspect/*`、`team/ops/govern/*`；6 份动作正文、Architecture 的
  `business_roles.py`、`sources.py`、`graph_team_drafts.py` 的示例、`modules/team/domain/graph_draft.py` 的注释也写着这些 ref。
  全仓非文档文件里 `team/ops` 出现在 33 个文件。
- 待移走的 4 个成员：`team-consult`（与动作 `team/consult` 重复）、`team-discuss`（议事主持）、`project-learner`
  （项目组合审查，正文让 Agent 跑本机命令 `python3 -m oc_app.hosts.cli.project_portfolio`）、`personal-assistant`（个人助理口袋角色）。
- Agent 名册的组合散在 `bootstrap/services.py`：`_authorized_agents`（按 OAuth client 汇总有效授权，喂工作租约的 `connections`）、
  `_agent_connections`（中控候选）、`_calling_credential` 与 `_credential_facts`（两份几乎相同的调用方解析）、`_agent_kind_aliases`；
  断开的协调是 `account_api.agent_disconnected = work_lease_api.forget_client`。

### 1.3 模块外写消息的 11 处

| # | 位置 | producer_id | 用法 |
|---|---|---|---|
| 1 | `modules/work/application/lease_messages.py`（`LeaseMessages`） | `work.dispatch` | publish / resolve / withdraw / open_for，经 `BoundMessageSink` |
| 2 | `bootstrap/message_integrations.py`（`ProjectKnowledgeMessageProjection`） | `project.knowledge-promotion` | publish / resolve |
| 3 | `bootstrap/change_notices.py`（`AgentChangeNotices`） | `project.changes`、`team.changes`、`work.changes`、`agent.changes` | 直接用 `MessageApplication.open_for/publish`，收件人是当前调用方 |
| 4 | `bootstrap/services.py::_information_notice` | `information.ingress` | 直接 `message_api.publish`，收件人是当前调用方 |
| 5 | `bootstrap/services.py::idea_top3_message_sink` + `http_api/message_commands.py` | `idea_factory.daily` | 外部进程经内部 HTTP 写入 |
| 6 | `modules/operations/messages.py`（`OperationsMessages`） | `operations.health` | 只有 `check_message_producers` 在用（死代码） |
| 7 | `modules/operations/learning_messages.py` | `operations.host-watchdog` | 经 #8 |
| 8 | `bootstrap/condition_reconciliation.py`（CLI `hosts/cli/message_conditions.py`） | 同上 | **自己 new 了一个 `MessageApplication` 和仓储** |
| 9 | `bootstrap/message_migration.py`（CLI `message_migration_report.py`） | — | 旧收件箱一次性切换 |
| 10 | `bootstrap/services.py` 中 3 处 `BoundMessageSink(...)` 构造 | 1、2、5 的绑定点 | 组合根直接 import `modules.message` 的适配器 |
| 11 | `bootstrap/services.py`：`MessageApplication(notification_observer=…, audit=…)` | — | 消息发布后调推送与中控唤醒、写审计回执 |

公开协议 `MessageSink` 早就存在（`modules/message/api/facade.py`），但 #3、#4、#8 绕过它直接用应用服务。

### 1.4 其他事实

- `tools/verification/check_domain_layout.py` 在基线上就失败：清单里没有 `space`，`operations` 缺 `api/domain/adapters`。
- `storage/core/oc-owned-resources.json` 没有登记 `reconcile_*` 与 `oc_resident_*` 五张表（`selftest_oc_owned_preflight` 扫描的源文件清单里也没有这两个文件），
  `sql.notifications` 的 `owner` 被自测强制等于迁移 owner `notification`。
- 中控连接的上限是 `bootstrap/authentication.py` 的 `ROUTER_SURFACE = ("automation",)`。
- Agent 唤醒载荷（`notifications/application/agent_delivery.py:69-72`）把 `automation/get-message`、`automation/router/inbox`
  等 ref 写死在发给外部插件的消息里。
- Hermes 写死了 MCP 路径：`hermes/mcp_client.py::report_refs` 按名字找根 `resident` 再走 `providers/report-observation`、
  `automations/definitions/report`、`automations/runs/report`；`hermes/instances/information/client.py` 的指令点名
  `information/ingest-event`、`information/queue-delivery`；`hermes/compat/ops/provision_information.py` 签发的凭据
  `contexture_select` 含 `information`（以及早已不存在的 `goal`、`notebook`、`memory`，这份配置本来就已失效）。
  托管助手 `autopilot/` 只用 `work/*`，不受影响；桌面宿主 `frontend/client/host` 没有写死 MCP ref。
- 受保护发布（ADR 0153）：`deployment/product-source-manifest.json` 的 `require_native` 含 `oc_app/modules/plan/**`，
  打戳路径是 `oc_app/modules/plan/application/access.py`；动态导入白名单含 `oc_app/modules/notifications/adapters/agent_plugins.py`。
- 托管图的节点 id 由 `tools/architecture/generate_graph_seed.py` 按 ref 取哈希生成，已知 ref 沿用旧 id；
  原生工具绑定的 `binding_id` 就是节点 id（`graph_native.capture_native_bindings`）。`bind_tool` 草案把一个已部署 Tool 的
  binding 原样复制给成员——**如果被复制的 Tool 换了节点 id，用户绑出来的工具在升级后就是 `binding_unavailable`。**

## 二、目标模块地图

| 之前（16） | 之后（10） | 说明 |
|---|---|---|
| `reconciliation` | `agent` | 会话（运行、方案、回执、上传 → 方案 → 批准 → 应用）、自述、名册组合、断开协调 |
| （`bootstrap/services.py` 的名册函数） | `agent` | |
| `message`、`notifications`、`information`、`automation`、`resident` | `automation` | 五个组件：`inbox`、`router`、`delivery`、`sources`、`reports` |
| `operations`、`distribution`、`plan`、`platform/storage_health.py` | `system` | 四个组件：`instance`、`health`、`distribution`、`plan` |
| `audit` | `audit` | 不再是 MCP 根；只剩读回执与一个内部写端口 |
| `account`、`authorization`、`project`、`space`、`team`、`work` | 不变 | `team` 拍平 `ops`、移走 4 个成员；`project` 多一个动作 |

MCP 根：`agent`、`project`、`work`、`team`、`automation`、`account`（10 → 6）。

### 前端一级入口 ↔ 后端模块（收拢之后）

| 前端入口 | 页面 / 页签 | 拥有数据的后端模块 | 读到的其他模块 |
|---|---|---|---|
| **Agent** | 已连接 · 接入新 Agent；对象上的会话、自述、改名、断开 | `agent`（会话、自述、名册） | `account`（OAuth client、凭据、改名与断开的写入）、`work`（在场与租约）、`system/distribution`（接入说明 `/v1/distribution/setup`） |
| **项目** | 项目列表、一个项目、项目资料 | `project` | `work`（项目的任务）、`agent`（待批准的会话归档方案出现在 Review） |
| **工作** | 看板 · 依赖图、任务、租约 | `work` | `automation`（任务来源 `task-origin`、中控代答） |
| **团队** | 整个团队、一个成员、草案 | `team` | — |
| **自动化** | 中控 · 消息 · 执行 · 定时；通知设置 | `automation`（中控 = `router`，消息 = `inbox`，定时 = `reports`，推送设置 = `delivery`） | `work`（执行页的租约与派发） |
| **系统 › 文件** | 空间文件夹、导入导出、历史 | `space` | `project`、`work`、`agent`、`team` 的只读投影 |
| **系统 › 设置** | 成员与权限、访问地址、版本更新 | 成员与权限：`account` + `authorization`；访问地址与版本更新：`system/instance` | `system/plan`（套餐状态） |
| **系统 › 诊断** | 健康、架构 | `system/health`（存储健康）；架构图：`system`（`/v1/system/role-map`，HTTP 层组合） | `audit`（`GET /v1/receipts` 作为记录来源） |
| **账户与设置**（右上角菜单） | 账户与设置（跳官网）、官网、帮助与文档、设置 · 诊断、桌面设置、退出登录 | 账户本身在官网（不是本实例）；退出登录：`account`（会话撤销） | — |
| **登录** | 浏览器登录、设备授权、OAuth 同意页 | `account`（会话、设备、OAuth） | `authorization`（登录后的授权投影） |
| 页头铃铛与导航红点 | — | `automation/router`（`GET /v1/attention`） | `inbox` |

`space`、`authorization`、`account` 三个没有自己一级入口的模块：`space` 显示在 系统 › 文件；`authorization` 显示在
系统 › 设置 › 成员与权限（以及登录后的权限判定，没有独立页面）；`account` 显示在 登录、Agent › 接入新 Agent 的「已允许」、
系统 › 设置 › 成员，以及右上角菜单的退出登录。

## 三、A：新模块 `agent`

### 3.1 包结构

`agent` 只有约 1 700 行，不再分组件，直接四层：

```text
oc_app/modules/agent/
  __init__.py             # 导出 AgentModule 门面
  api/
    facade.py             # AgentSessionsAPI（原 ReconciliationAPI）、AgentSelfDescriptionAPI、AgentRosterAPI、AgentActor
    types.py
  application/
    sessions.py           # 原 reconciliation/application/service.py（ReconciliationApplication → AgentSessions，类名保留别名）
    redaction.py, versions.py
    self_description.py   # 原 reconciliation/application/self_description.py
    roster.py             # 新：原 services.py 的 _authorized_agents、_agent_connections、_agent_kind_aliases、_calling_credential
    lifecycle.py          # 新：disconnected(owner, client_id) 协调（今天只调工作租约 forget_client）
    ports.py              # SessionRepository、AccountCredentials、WorkPresence、ProjectWriter、TeamDrafts
  domain/
    sessions.py, model.py, self_description.py   # 原样搬
  adapters/
    objectdb_repository.py   # 原样搬
    schema.py                # 原样搬：Migration("reconciliation.v1", "reconciliation", 1, SQL, ("account.v4",))
```

### 3.2 公开面与端口

- 门面 `AgentModule`：`sessions`（list_sessions / overview / get / request / decide / resume）、`self_description`（read / write）、
  `roster`（authorized_agents / router_candidates / kind_aliases）、`disconnected(owner, client_id)`。
- 端口（由 bootstrap 注入，模块不 import 别的模块的内部）：`AccountCredentials`（list_credentials、get_client，来自 `account_api`
  与 `account_oauth`）、`WorkPresence`（forget_client，来自 `work_lease_api`）、`ProjectWriter` 与 `TeamDrafts`（会话应用写入目标，今天就是注入的）、
  `CallingCredential`（读当前请求的 client_id、label、kind）。
- `_credential_facts`（中控用的那份，读 `claims` 时要求是 `dict`，冻结的映射会被当成空——这是已知缺陷，见 §十一 F1）**原样留在
  `bootstrap/services.py`**，只给 `_automation_actor` 用；本批不修。

### 3.3 依赖

`agent → account(api)`、`agent → work(api：presence)`、`agent → project(api：写资料)`、`agent → team(api：草案)`，都经端口；
`account → agent` 只经回调 `agent_disconnected`（组合根把它接到 `agent.disconnected`，后者再调工作租约）。`work` 收到的 `connections`
改为 `agent.roster.authorized_agents`。没有反向 import。

### 3.4 MCP

| 之前 | 之后 |
|---|---|
| 根 `reconciliation`：`list-sources`、`list-sessions`、`get-reconciliation`、`request-reconciliation`、`decide-reconciliation`、`resume-reconciliation` | `agent/list-session-targets`、`agent/list-sessions`、`agent/get-session`、`agent/submit-session`、`agent/decide-session`、`agent/resume-session` |
| `agent`：4 Skill + 2 Tool | `agent`：4 Skill + 8 Tool |

- `agent/archive-session` 已经是动作 Skill 的 ref，所以提交会话的 Tool 叫 `submit-session`。
- 参数与返回完全不变（Tool 的 schema、`read_only` 不变 → 绑定合同摘要不变）；6 个 Tool **沿用原节点 id**。
- `reconciliation` 根的 8 步协议并进 `agent` 根的说明（原文保留，删掉「Session records are under reconciliation」一句）。
- 三份动作正文（`archive-session`、`organize-sessions`、`resume`）改成本模块的 Tool 名；因为现在同模块，动作声明可以加上 `uses`
  （`archive-session` 用 `list-session-targets`、`list-sessions`、`submit-session`；`organize-sessions` 同；`resume` 用 `list-sessions`）。
- Architecture：`one-creator-business/reconciliation` 改名 `one-creator-business/agent`，代表 ref `agent/get-session`。

### 3.5 HTTP

新增 6 条，与旧路径指向同一个操作：

| 新 | 旧（保留，标为别名） |
|---|---|
| `GET /v1/agent/overview` | `GET /v1/reconciliation/overview` |
| `GET /v1/agent/session` | `GET /v1/reconciliation/run` |
| `GET /v1/agent/sessions` | `GET /v1/reconciliation/sessions` |
| `POST /v1/agent/sessions`（201） | `POST /v1/reconciliation/request` |
| `POST /v1/agent/session/decision` | `POST /v1/reconciliation/decision` |
| `POST /v1/agent/session/resume` | `POST /v1/reconciliation/resume` |

`/v1/agent/self` 不变。`ApiRoute` 加一个字段 `alias_of`（只用于文档与检查，路由行为相同），通用路由 78 → 84。
**前端本批不改调用路径**：新客户端连旧服务端会找不到 `/v1/agent/*`；等服务端都升级之后再切（§十一 F7）。

### 3.6 存储

- 三张 `reconcile_*` 表不改名、不加迁移。`schema.py` 原样搬到 `agent/adapters/schema.py`：迁移 id `reconciliation.v1`、
  owner `reconciliation`、版本 1、SQL 原文、依赖 `("account.v4",)` 全部不变，因此 checksum 不变。
- `retired_schemas._prelude` 里名为 `reconciliation:RETIRE_BINDING_AND_COVERAGE_SQL` 的条目只改 import 路径；这个名字不进 checksum，
  也不必改名（改了只会让 selftest 读到的元组字面量变化，没有好处）。
- `storage.py` 的注册顺序不变，只改 import。
- 资源登记表新增 `sql.agent-sessions`（owner `agent`，三张表，读写者 `oc_app/modules/agent/adapters/objectdb_repository.py`，
  `migration_batch` `reconciliation.v1`）；`selftest_oc_owned_preflight` 的扫描清单加 `agent/adapters/schema.py`，声明表数 38 → 41。

### 3.7 调用方改动

`services.py`（构造 `AgentModule`，`reconciliation_api`、`agent_self_api` 两个属性名保留为别名，HTTP 通道名不变）、
`graph_managed._attach_reconciliation_versions`（读 `agent` 的会话服务，属性名不变）、`storage.py`、`retired_schemas.py`、
`capabilities/agent`（并入 `capabilities/reconciliation`，后者删除）、`bootstrap/application.py`（去掉 `ReconciliationRole`）、
`presentation.py`、测试 3 个（`check_agent_records`、`check_reconciliation_contract`、`test_reconciliation_target_versions`）及
`check_reconciliation_saga`、`test_reconciliation_applying_recovery` 的 import。`space` 不改代码：`agents/` 区本来就是只读展示，写者从
`reconciliation` 变成 `agent`。

## 四、B：团队管理变成普通的 Tool 与动作

### 4.1 拍平 `team/ops`

| 之前 | 之后 |
|---|---|
| `team/ops/inspect/{list-roster,get-role,list-resources,scope-roster,list-hands}` | `team/{list-roster,get-role,list-resources,scope-roster,list-hands}` |
| `team/ops/govern/{create-draft,list-drafts,get-draft,decide-draft,review-draft-graph,dispatch-draft-graph,draft-graph-status}` | `team/{同名}` |
| Skill `team/ops/inspect/inspect-team`、`team/ops/govern/govern-team-change` | `team/inspect-team`、`team/govern-team-change` |
| Role `team/ops`、`team/ops/inspect`、`team/ops/govern` | 删除 |

- 14 个节点**沿用原 id**；3 个 Role 退役（`core_nodes_retired`）。
- `BARRIER_PATHS` 去掉 `team/ops`。直接挂在 `team` 下的 Tool 不是 Profile，`seed_mutability` 不给它们开写；7 个团队动作 Skill
  今天就是这样挂的，有先例。实施时用测试确认：对 `team/list-roster` 的 `update_node` 草案被拒。
- `add_profile` 已经会拒绝与现有节点同路径的名字（`identity_conflict`），所以以后不会有成员叫 `list-roster`。
- `graph_team_drafts` 解析 `bind_tool.binding_of` 时加旧路径 → 新路径的别名表（`team/ops/inspect/get-role` → `team/get-role` 等 12 条），
  否则还没批准的旧草案在批准时会报 `reference_not_found`。
- 7 个动作的 `uses`、6 份动作正文、`team` 根说明（去掉「沿 ops 的 inspect/govern 渐进披露」）、`graph_draft.py` 与
  `graph_team_drafts.py` 的示例、Architecture `business_roles.py`（代表 ref `team/list-hands`）与 `sources.py` 跟着改。

### 4.2 移走 4 个成员

| 成员 | 去向 | 新节点 |
|---|---|---|
| `team-consult` | 删除（与动作 `team/consult` 重复） | — |
| `team-discuss` | 团队动作「组织讨论」`team/discuss`（集合上，group `use`，order 20） | Skill `team/discuss`，`uses` `team/list-roster`、`team/get-role`；正文由原成员说明改写：选 panel、轮流发言、收敛成纪要、不派活 |
| `project-learner` | 项目动作「组合审查」`project/review-portfolio`（集合上，group `review`） | Skill `project/review-portfolio`，`uses` `project/list-projects`、`project/get-project`；正文改为读 MCP（不再让 Agent 跑本机命令行），跨到 `work/list-tasks` 写在正文里；只提建议，不改项目 |
| `personal-assistant` | 自动化的 Tool `automation/personal-assistant`（产品负责人定） | 只读 Tool，返回这个角色的用途、边界与做法（原 `.md` 正文）；OC 不替 Agent 连接任何个人工具 |

动作数 48 → 50（交给 Agent 27 → 29）。前端需要给两个新动作配图标（workspace 单元测试会查）。
`hosts/cli/project_portfolio.py` 保留（运维命令，非产品面）。

### 4.3 托管图：不能冲掉已批准的改动

已安装实例升级时，`graph_admin upgrade-core` 用三方合并（旧种子 → 新种子，旧种子 → 旧头）把用户的团队改动搬到新核心上。会出问题的三种情况和处理：

1. **用户改过要删的成员**（`update_profile`、给它 `add_skill`、给它 `bind_tool`）：新种子删、旧头改，合并报冲突，今天的代码会整体回退升级。
   处理：**已批准的改动优先**——这个成员在该实例上保留下来，变成「我沉淀的」成员（从种子节点变成用户节点），其余退役照常。
   实现上在 `migrate_from` 调用合并时，对「新种子删除、旧头修改过」的节点给出 keep-theirs 的 resolution；实施包里先写测试确认
   contexture 的合并支持这种 resolution，不支持就停下报告（不允许静默丢改动）。
2. **用户 `bind_tool` 复制过要搬家的 Tool**（例如 `binding_of: team/ops/inspect/get-role`）：复制的是 binding，其中 `binding_id` 等于原 Tool 的节点 id。
   处理：搬家的 Tool 沿用原节点 id（种子生成器加改名表 `RENAMED_REFS`），binding 仍可解析。
3. **用户 `bind_tool` 复制过要删除的 Tool**（本批只有 `audit/append`）：
   处理：`graph_admin compatibility` 新增检查 `bound_to_retired`，列出 binding 指向已退役 Tool 的用户节点；有则拒绝升级并给出清单，
   由运维决定（删掉那个用户工具再升级）。不会静默留下一个调用必失败的工具。

验证（B 的完成条件）：造一个旧存储，含 (a) 改过 `team/cto` 的说明，(b) 给 `team/team-consult` 加了一个 Skill，(c) 新加一个成员，
(d) 从 `team/ops/inspect/get-role` 绑出一个工具；跑 `upgrade_core`：(a)(c) 原样保留，(b) 的成员作为用户成员保留，(d) 的工具能调用成功；
另造一个含 `audit/append` 绑定的存储，升级被拒且报出该节点。

## 五、C：新模块 `system`

### 5.1 包结构

```text
oc_app/modules/system/
  __init__.py        # 导出各组件门面
  instance/          # 原 operations/application/{instance_address,instance_update}.py（api/application，无 domain/adapters）
  health/            # 原 operations/{messages,learning_messages}.py + platform/storage_health.py
  distribution/      # 原 modules/distribution 四层原样
  plan/              # 原 modules/plan 四层原样（受保护：整个目录原生编译）
```

`system` 是「运维与本实例」的家：访问地址、版本更新、健康消息、存储健康、安装合同与发布、套餐租约。它不持有表。

### 5.2 公开面、端口与依赖

- `health` 的两个消息生产者改依赖 `oc_app.modules.automation.api.MessageSink`（今天依赖 `modules.message.api.MessageSink`，签名相同）。
- `distribution` 对外仍是 `DistributionAPI`；`plan` 仍是 `PlanAPI`、`PlanAccess`、`PlanLeaseRefresher`（`bootstrap/runtime.py` 改 import）。
- 依赖：`system → automation(api)`（消息）、`system/distribution → account`（`dependencies.yaml` 现有的 `AdmissionCredentialCommand` 一行改 source）。
  `system/plan` 不依赖任何模块。
- `OperationsMessages` 是死代码，本批照搬不删，列为 §十一 F6。

### 5.3 HTTP、MCP、存储

HTTP 全部不变（`/v1/plan`、`/v1/system/address`、`/v1/system/update`、`/v1/storage/health`、分发的全部路径），
`ApplicationServices` 的通道属性名不变（`plan_api`、`instance_address_api`、`instance_update_api`、`storage_health_api`、`distribution_api`）。
没有 MCP 节点、没有表。资源登记 `derived.indexes` 的读者路径改为 `oc_app/modules/system/health/application/storage_health.py`。

### 5.4 受保护发布

`deployment/product-source-manifest.json`：`require_native` 的 `oc_app/modules/plan/**` → `oc_app/modules/system/plan/**`，
打戳路径 → `oc_app/modules/system/plan/application/access.py`（打戳行文本不变）。`tools/verification/check_product_entrypoints.py`、
`storage/core/path-boundary-allowlist.json`（`capability_manifest.py` 一行的路径与 owner）、`tools/distribution/compile_capability_manifest.py` 跟着改。
完成条件里必须跑一次原生保护构建的自测（`deployment.native.protect` 能在新路径打戳；Plan 模块仍然是原生库），
Windows / macOS 真机检查列入测试机清单。

## 六、D：`audit` 不再是 MCP 根

### 6.1 现状核实

- `POST /v1/receipts` 的前端调用链：`records.ts::persistRecord` ← `appendRecord` ← `routes.ts::audit` ← `routes.ts::retryRecord`。
  `retryRecord` 没有任何页面调用，只有 `frontend/workspace/tests/views/compositions.test.mjs` 在测它；`git log -S` 显示
  它自 2026 年从 Panel 移植到 views 层起就没有过页面调用方。桌面宿主只在 `client-data.test.cjs` 里拿这条路径测请求转发。
- 服务端的回执今天全部由 owner 写：工作租约（`_audit_work_lease`）、消息处置（`_audit_message`）、账号生命周期（`_audit_account_lifecycle`）。
- `GET /v1/receipts?limit=200` 由 `assemble.ts` 读，作为「记录」来源——保留。

结论：**这条写入不需要**。没有一个用户动作依赖人或 Agent 自报回执；回执应当由改数据的那个模块在同一个用例里写。

### 6.2 设计

- 删除：Tool `audit/append`、Role `audit`、路由 `POST /v1/receipts`、`AuditAPI.append`（只剩 `append_owned` 给内部用）。
- 新增内部写端口 `ReceiptWriter`（`oc_app/modules/audit/api/facade.py`）：`record(owner_ref, payload) -> dict`。
  组合根把 `audit_api.append_owned` 绑成这个端口，按需注入给工作租约、自动化收件箱、账号；今天 `_audit_work_lease` 用
  `audit_api.append`（以调用者为 owner），改成 `record(self.caller().ref, …)`，行为相同。三个回执函数从 `services.py` 移进各自 owner
  的适配器：`work/adapters/lease_receipts.py`、`automation/inbox/adapters/receipts.py`、`account/adapters/lifecycle_receipts.py`。
- `GET /v1/receipts` 与 `list_security_receipts` 不变。
- 前端删除 `retryRecord`、`appendRecord`、`persistRecord` 与对应单测；`@oc/contract/receipt.ts` 里只给它们用的 `RecordAppendRequest`、
  `AuditStatus` 一起删（实施时先 grep 确认没有别的使用方）。`client-data.test.cjs` 换一条仍存在的 POST 路径。
- 已安装的旧客户端：同样没有调用方，删除路由不会让它们的任何页面出错。测试机核对一次旧客户端运行时的访问日志里没有 `POST /v1/receipts`。
- Architecture：`one-creator-business/audit` 没有 Runtime ref 可代表，删除这个业务域节点（Architecture Role 16 → 15）。

### 6.3 托管图

`audit`、`audit/append` 两个节点退役；`bound_to_retired` 检查覆盖用户从 `audit/append` 绑出的工具（§4.3 第 3 条）。

## 七、E：五个自动化模块合成 `automation`

### 7.1 组件与名字

| 组件 | 来自 | 拥有的事实 | 为什么叫这个名字 |
|---|---|---|---|
| `inbox` | `message` | 消息、处置、命令回执、消息类型目录；资料变更消息（原 `bootstrap/change_notices.py`） | 界面叫「消息」，但「message」在代码里同时指消息、推送载荷、outbox 记录；`inbox` 只有一个意思：发给一个人的待办与通知 |
| `router` | `automation` | 中控席位、说明书、处理记录、`waiting_on`、`attention`（铃铛与红点）、唤醒节流 | ADR 0161 的用语；界面「中控」 |
| `delivery` | `notifications` | 浏览器推送订阅与发送、Agent 唤醒通道、插件装配 | 它只负责「把已有的消息送出去」，不产生消息；`notifications` 与 `inbox` 太像 |
| `sources` | `information` | 外部事件、分诊记录、outbox 投递、连接目录；「收到外部事件就发一条消息」（原 `services._information_notice`） | 它是消息的一个来源；「information」在产品里没有意义 |
| `reports` | `resident` | Agent 上报的 Provider、定时定义与运行 | 它保存的是 Agent 报上来的东西；不叫 `schedules` 是因为它还含 Provider 观测；`resident` 一词已有四种意思（第二轮待办 15） |

### 7.2 包结构

```text
oc_app/modules/automation/
  __init__.py                # 导出 AutomationModule、MessageSink、MessageConflict
  api/
    producer.py              # MessageSink（原 message.api.MessageSink，签名不变）、MessageConflict
    facade.py                # AutomationModule：五个组件的 API + message_sink() + is_router_connection()
  assembly.py                # 模块内组装：给定外部端口，造出五个组件并接好内部关系
  inbox/    api/ application/ domain/ adapters/     # 原 message 全部 + change_notices + bound_sink + 回执适配器
  router/   api/ application/ domain/ adapters/     # 原 automation 全部（含 RouterWakeGate、retired.drop.v1 所在文件）
  delivery/ api/ application/ adapters/             # 原 notifications（无 domain：今天就是空的）
  sources/  api/ application/ domain/ adapters/ declaration_data/   # 原 information
  reports/  api/ application/ domain/ adapters/     # 原 resident
```

`assembly.py` 的理由：今天组合根 `services.py` 里有约 120 行在接自动化内部的线（推送扇出、中控唤醒闸、收件箱观察者、信息事件通知、
变更通知订阅）。这些是模块内部的事，搬进模块自己的组装函数，组合根只传入跨模块端口（账号、工作、项目、审计、变更发布器、存储工厂、时钟）。
这与现有架构一致：跨模块的线仍在组合根，模块内的线在模块内。

### 7.3 公开面

**对别的模块，只有两样：**

1. 生产者端口 `MessageSink`（`automation.api.producer`）：`publish`、`resolve`、`withdraw`、`open_for`、`open`，签名与今天完全一样。
   `AutomationModule.message_sink(producer_id, recipient=None)` 返回一个绑定了 producer 的实现；`recipient` 缺省为部署配置的收件人
   （今天的 `configured_message_recipient_ref`），也可以传 `"caller"`，表示发给当前请求的人（今天 #3、#4 的做法）。
2. `AutomationModule.is_router_connection(principal_ref, client_id) -> bool`：给 `bootstrap/authentication.py` 用，取代它直接读席位表。

**对入站适配器（HTTP 控制器、能力层）**：五个组件各自的 API（`InboxAPI` 即原 `MessageAPI`、`RouterAPI` 即原 `AutomationAPI`、
`DeliveryAPI` 即原 `NotificationAPI`、`SourcesAPI` 即原 `InformationAPI`、`ReportsAPI` 即原 `ResidentAPI`），方法签名都不变。
`ApplicationServices` 上的通道属性名本批保留（`message_api`、`notification_api`、`information_api`、`resident_api`、`automation_api`），
所以 `HUMAN_ROUTES` 一个字都不用改；另加一个 `services.automation` 门面。改通道名没有用户价值，留到以后。

**`automation.api` 是叶子**：只含 Protocol 与 dataclass，不 import `oc_app.modules` 下的任何东西。别的模块 import 它不会形成 import 环。

### 7.4 依赖方向

模块内（箭头 = 允许 import 或调用）：

```text
          api (producer, facade)  ← 所有组件、所有外部生产者
inbox   → (无组件依赖；对外只有 on_published 观察者端口)
router  → inbox.api（读收件箱、记处置、消息类型的 module_of / is_external）
router  → delivery.api（实现 delivery 定义的 WakeGate 端口）
delivery→ inbox.api（只用消息视图的形状）
sources → api.producer（像任何外部生产者一样发消息）
reports → （无；结果 ref 校验经注入的 ResultRefCheck 端口）
```

- 今天的推送扇出是：收件箱发布 → `NotificationFanout(浏览器推送, RouterWakeGate(Agent 唤醒))`。合并后：`inbox` 暴露 `on_published` 端口；
  `delivery` 提供 `Fanout`，并定义 `WakeGate` 端口；`router` 的 `RouterWakeGate` 实现它；`assembly.py` 把三者接起来。没有环：
  `delivery` 不 import `router`，`inbox` 不 import 任何组件。
- `reports` 的结果 ref 校验今天读 `information_api.get_event` 与 `project_api.get_project`（`services._authorize_resident_result_ref`）；
  搬成 `assembly.py` 里的一个闭包，`reports` 代码本身不依赖 `sources`。
- 实施加一个检查（并入 `check_automation`）：用 `ast` 扫 import，确认上面的方向，且 `automation/api/**` 不 import `oc_app.modules`。

模块之间：

```text
work    → automation.api（MessageSink：租约消息）
project → automation.api（MessageSink：知识沉淀待确认，经组合根的投影适配器）
system  → automation.api（MessageSink：健康与守望消息）
automation.router → work（建任务、代答、控制，经 router 自己的端口 WorkWriter / LeaseReader）
automation.router → project、work（recall 读摘要，经注入的 readers）
automation.router → account（中控候选连接，经 agent.roster 注入）
automation.inbox  → account（收件人是否存在）、audit（ReceiptWriter）
bootstrap/authentication → automation（is_router_connection）
```

`work → automation.api` 与 `automation.router → work` 看似双向，但前者只 import 一个协议、后者只经 router 自己声明的端口，
两边都没有 import 对方的实现，组合根负责接线——与今天 `work → message.api`、`automation → work` 的关系完全相同。

### 7.5 11 处生产者怎么改

| # | 改成 |
|---|---|
| 1 工作租约 | `LeaseMessages(automation.message_sink("work.dispatch"))`；`lease_messages.py` 只改 import |
| 2 项目知识 | `ProjectKnowledgeMessageProjection(automation.message_sink("project.knowledge-promotion"))`；投影适配器留在 `bootstrap/message_integrations.py` |
| 3 变更通知 | 移进 `automation/inbox/adapters/change_notices.py`，由 `assembly.py` 订阅 `ChangePublisher`；用收件箱内部 API（同组件，允许） |
| 4 外部事件 | 移进 `sources`：事件入库后用 `message_sink("information.ingress", recipient="caller")` 发一条；`services._information_notice` 删除 |
| 5 idea top3 | `automation.message_sink("idea_factory.daily")`；`/internal/v1/message-commands/idea-top3` 控制器不变 |
| 6、7 运维消息 | `system/health` 下，依赖 `automation.api.MessageSink` |
| 8 CLI 守望 | `condition_reconciliation.py` 不再自己 new `MessageApplication`，改调 `automation.assembly.standalone_sink(producer_id, relational, clock, principal_exists)`（只造收件箱，不接推送，与今天一致） |
| 9 旧收件箱切换 | `bootstrap/message_migration.py` 改 import `automation/inbox/adapters/migration_report.py`；行为不变 |
| 10 三处 `BoundMessageSink` 构造 | 全部改为 `automation.message_sink(...)`；`BoundMessageSink` 成为 `inbox/adapters` 的内部类 |
| 11 推送与审计回调 | 进 `assembly.py`（推送）与 `inbox/adapters/receipts.py`（审计，经 `ReceiptWriter`） |

### 7.6 MCP

之前（自动化相关的三个根）：

```text
automation                      5 Tool（消息）+ 1 Skill review
└── router                      9 Tool
information                     5 Tool
resident                        1 Tool（manifest）
├── providers                   3 Tool + 1 Skill
└── automations
    ├── definitions             3 Tool + 1 Skill
    └── runs                    4 Tool
```

之后（一个根）：

```text
automation                      Skill review；Tool personal-assistant
├── inbox                       list-messages、get-message、mark-message-read、snooze-message、acknowledge-message
├── router                      9 Tool（不变）
├── sources                     list-events、get-event、ingest-event、triage-event、queue-delivery
└── reports                     manifest
    ├── providers               list、get、report-observation；Skill diagnose-provider
    ├── definitions             list、get、report；Skill record-automation
    └── runs                    list、get、get-output、report
```

- `resident/automations` 这一层中间 Role 去掉（它没有 Tool，只是把定义和运行包起来）。
- 所有搬家的 Tool 与 Skill **沿用原节点 id**；`information`、`resident` 两个根 Role 也沿用 id（改挂到 `automation` 下，改名 `sources`、`reports`）；
  新节点只有 `automation/inbox`（Role）与 `automation/personal-assistant`（Tool）。
- Resource `resident://manifest` 的 URI 不变（Agent 可能存着它），`opens` 改为 `automation/reports/manifest`。
  ref 方案 `resident-provider://`、`information://event/` 等是存在表里的数据，不变。
- 说明文字要改的地方：`automation` 根说明（加上 inbox、sources、reports、personal-assistant 各一句）、`router` 说明里的路径、
  `review` 动作的 `uses` 与正文、`agent` 根说明（「定时记在 resident 下」→ `automation/reports`）、`agent/inventory` 正文
  （`resident/automations/definitions` → `automation/reports/definitions`）、`resident` 原根说明并进 `reports`、
  `information` 原根说明并进 `sources`、`delivery` 唤醒载荷里的 5 个 ref（`agent_delivery.py:38,69-72`）。
  第二轮已删 `resident/connections`，不再涉及。

**中控的可见范围（必须不变）**：今天 `ROUTER_SURFACE = ("automation",)` 让中控看到消息 Tool、`router` 与 `review`。
合并后若仍用 `("automation",)`，中控会多看到外部事件（含能往外发消息的 `queue-delivery`）、上报和个人助理——这是扩权。
改为 `ROUTER_SURFACE = ("automation/inbox", "automation/router", "automation/review")`，与今天看到的完全相同
（选择器按精确节点路径工作，`graph_selection.anchors` 已支持；实施时测试三条都能解析，且 `automation/sources` 不可见）。

**旧凭据里的选择器**：签发时写进令牌的 `contexture_select` 若含 `information`、`resident`、`reconciliation`、`audit`、`team/ops`，
在新树上会因「未知选择器」整体失败。加一张只读的别名表（`graph_selection.py` 与 `hosts/service/mcp.py` 共用）：
`information` → `automation/sources`，`resident` → `automation/reports`，`reconciliation` → `agent`，`team/ops` → `team`
（`team/ops` 原本就是 `team` 的一部分，收窄程度只会更宽一点点，但仍在 `team` 内；可以接受），`audit` → 丢弃。
别名只作用于令牌声明与 `Contexture-Select` 请求头，不出现在披露树里。今天已知持有这类声明的只有 Hermes 的信息实例配置，
而那份配置本来就含不存在的根（§1.4），所以别名主要是保险。

**Hermes**：同一包内改 `hermes/mcp_client.py::report_refs`（找根 `automation`，路径 `("reports","providers","report-observation")`、
`("reports","definitions","report")`、`("reports","runs","report")`）、`hermes/instances/information/client.py` 与 `info-interaction-officer.md`
的指令、`hermes/tests/test_report_delivery.py` 等。已部署的旧 Hermes 连新 OC 会报「Resident root not uniquely disclosed」——
Hermes 必须与 OC 一起升级，列入风险与测试机清单。

### 7.7 HTTP

全部不变：`/v1/messages*`、`/v1/notifications/*`、`/internal/v1/message-commands/idea-top3`、`/v1/information/*`（7 条）、
`/v1/resident/*`（8 条）、`/v1/automation/*`（13 条）、`/v1/attention`。控制器文件 `http_api/message.py`、`notifications.py`、
`message_commands.py` 只改 import。

### 7.8 存储

| 迁移 | owner | 文件（之后） | 处理 |
|---|---|---|---|
| `message.v1`、`message.v2` | `message` | `automation/inbox/adapters/migrations.py` | 原样搬 |
| `notification.v1` | `notification` | `automation/delivery/adapters/push.py` | 原样搬；SQL 常量仍在 `object_db.py` |
| `information.v1`（基线） | `information` | `platform/persistence/object_db.py` | 不动 |
| `founder.communication.v1`、`messaging.v1/v2` | 同名 | `object_db.py`、`platform/messaging` | 不动 |
| `automation.v1`、`retired.drop.v1` | `automation`、`retired.drop` | `automation/router/adapters/sql_repository.py` | 原样搬 |
| `resident.v1` | `resident` | `automation/reports/adapters/reports.py` | 原样搬 |

- **为什么必须字节不变**：`storage/migrations.py` 的账本校验逐行比较 `(migration_id, owner, version, checksum, dependencies)`，
  checksum 是 `sha256([id, owner, version, sql, dependencies, baseline])`；任何一项变了，已有数据库启动时报
  `migration checksum/identity/result mismatch`。注册顺序由 `storage.py::registered_schemas()` 的元组顺序加拓扑排序决定，
  顺序变了会报 `non-prefix migration ledger`。所以：只搬文件、改 import，不改 `Migration(...)` 的任何参数，不改元组顺序。
- **防线**：第一个包先把当前全部 49 条迁移的 `identity()` 冻结成 `storage/storage-ops/migration-identities.json`，
  `selftest_relational` 新增一个用例逐条比对；之后每个包都必须让它通过。
- **持久表**：`message`、`notification_subscription` 在客户端升级核对清单上；本批不删表、不删行、不加迁移，自然满足。
- **资源登记**（`storage/core/oc-owned-resources.json`）：`owner` 字段改为业务模块——`sql.message`、`sql.notifications`、`sql.information`、
  `sql.automation` 都改为 `automation`；新增 `sql.automation-reports`（`oc_resident_reporter_binding`、`oc_resident_report`，owner `automation`，
  `migration_batch` `resident.v1`）；所有 `readers`/`writers` 路径改到新位置；`sql.messages`（`oc_outbox`、`oc_inbox`，owner `messaging`）只改写者路径。
  迁移账本 owner 与登记表 owner 从此可以不同：`selftest_oc_owned_preflight::test_notification_owner_registration…` 改为比较
  `Migration` 的前三个参数与 `[migration_batch, "notification", 1]`，并按新路径做静态检查；扫描清单加 `reports.py`，声明表数 41 → 43。

### 7.9 外部插件的 import 路径

`integrations/agent_adapters` 与运维另装的通知插件 `import oc_app.modules.notifications`（`AgentNotificationPublisher`、
`AgentNotificationRoute`、`AgentDeliveryReceipt`、`AgentNotificationEvent`）。插件由环境变量 `OC_AGENT_NOTIFICATION_PLUGIN` 加载，
import 失败会让服务启动失败。处理：仓内插件改到 `oc_app.modules.automation.delivery.api`；另留一个单文件别名
`oc_app/modules/notifications.py`（只 re-export 这 4 个类型，不是包，`check_domain_layout` 不把它当模块），注释写明删除条件
（测试机确认没有外部插件仍用旧路径之后）。`product-source-manifest.json` 的动态导入白名单改到 `automation/delivery/adapters/agent_plugins.py`。

### 7.10 各调用方改动汇总

`services.py`（自动化部分改为一次 `assemble_automation(...)`）、`storage.py`、`authentication.py`、`background_workers.py`、
`hosts/workers/{information_delivery,idea_top3}.py`、`hosts/cli/{message_conditions,message_migration_report}.py`、
`bootstrap/{change_notices,message_integrations,condition_reconciliation,message_migration}.py`、`http_api/{message,notifications,message_commands}.py`、
`capabilities/automation`（并入 `capabilities/information`、`capabilities/resident`）、`bootstrap/application.py`（去掉两个根，Resource 改 `opens`）、
`modules/work/application/lease_messages.py`、`system/health/*`、`integrations/agent_adapters/*`、`hermes/*`、
`tools/verification/{check_domain_layout,check_external_agent_core_exit,check_repository_hygiene,check_oc_app_module_contracts}.py`、
`storage/storage-ops/{selftest_relational,selftest_transactions,selftest_oc_owned_preflight,verify_oc_sql_batch}.py`、
`storage/storage-ops/owned-boundary-exceptions.json`、`e2e/coverage-manifest.json`、`e2e/system/seed.py`、`tools/architecture/contracts/oc_app/*.yaml`、
`capabilities/automation/domain.yaml`（`truth.paths` 与 `mutations.implemented_by`）、约 25 个测试的 import。

## 八、风险

| 风险 | 后果 | 防线 |
|---|---|---|
| 迁移 SQL、owner、依赖或注册顺序被无意改动 | 已有实例启动失败 | 冻结的迁移身份清单 + `selftest_relational` 新用例；每个包都跑 |
| 托管图核心迁移冲掉或卡住已批准的团队改动 | 用户沉淀的成员与能力丢失，或实例停在旧版本 | 节点 id 沿用；已批准改动优先的 resolution；`bound_to_retired` 检查；§4.3 的升级测试 |
| 中控可见范围变大 | 一个别人家的 Agent 能读外部事件、往外发消息 | `ROUTER_SURFACE` 改为三个精确路径；测试断言 `automation/sources` 与 `automation/reports` 不可见 |
| Hermes 与 OC 版本不一致 | 常驻上报失败、信息实例找不到 Tool | 同包修改 Hermes；发布说明写明一起升级；测试机验证 |
| 受保护发布路径 | Plan 未原生编译或打戳失败，套餐信任失效 | 改 manifest；跑保护构建自测；测试机 Windows / macOS |
| 外部通知插件 import 旧路径 | 配了插件的实例启动失败 | 别名文件 `oc_app/modules/notifications.py` |
| 唤醒载荷与说明里的旧 ref | Agent 按旧 ref 调用失败 | 同包改载荷与全部说明；`grep` 旧 ref 为 0 作为完成条件 |
| 新客户端连旧服务端 | 若前端改用 `/v1/agent/*` 会读不到 | 本批前端不改路径 |
| 服务端合并期间 `services.py` 冲突 | 并行包互相覆盖 | 改 `services.py` 的包串行（计划第二节） |

## 九、不变的东西

- 全部 HTTP 路径与返回；全部表、列、索引、迁移、账本；消息类型目录、producer 注册、`waiting_on` 的四个值和 10 分钟 / 30 分钟规则、
  铃铛与红点（`GET /v1/attention`）、日限额 50、宿主强制的三条；推送与唤醒的节流；
  Agent 会话的 64 KiB 上限与审批流程；自述的存放位置；`space` 的文件夹布局；授权模型与多成员体系；`OC_AUTHORIZATION_ENFORCED` 测试模式。
- 不修任何自动化缺陷（§十一）。不改 `ApplicationServices` 的通道属性名。不改前端页面与路由（除 D 的死代码与两个新动作的图标）。

## 十、规模估计

| 项 | 之前 | 之后 |
|---|---|---|
| 业务模块目录 | 16 | 10 |
| Runtime MCP 根 | 10 | 6 |
| Runtime MCP 节点（Role / Skill / Tool） | 256（67 / 76 / 113） | 约 249（58 / 78 / 113） |
| Architecture MCP（Role / Skill / Tool） | 16 / 1 / 5 | 15 / 1 / 5 |
| 通用 HTTP 路由（`HUMAN_ROUTES`） | 78 | 83（+6 Agent 新路径，−1 `POST /v1/receipts`） |
| 表（含迁移账本） / 迁移 | 51 / 49 | 51 / 49 |
| 动作（交给 Agent / 直接执行） | 48（27 / 21） | 50（29 / 21） |
| 团队成员 | 37 | 33 |
| 资源登记表声明的 SQL 表 | 38 | 43（补登 5 张） |

Role 的变化：−1 `reconciliation`、−3 `team/ops*`、−4 成员、−1 `audit`、−1 `resident/automations`、+1 `automation/inbox`；
`information`、`resident` 及其子 Role 改挂不增减。Skill +2（`team/discuss`、`project/review-portfolio`）。Tool −1 `audit/append`、+1 `automation/personal-assistant`。
代码量：搬动约 9 100 行，新增约 600 行，删除约 250 行（`audit` 根、成员 `.py`/`.md`、前端死代码、`services.py` 里移走的函数）。

## 十一、已知但本批不修（后续）

| # | 事项 | 出处 |
|---|---|---|
| F1 | `_automation_actor` 用 `_credential_facts`，冻结的 `claims` 不是 `dict` 时读成空，中控认不出调用方 | 第二轮交接六.4 |
| F2 | 「稍后提醒」无效：推迟的消息仍算等你；有任务可领的圆点和自动化、系统页签的红点清不掉 | 第二轮待办十一.3（04-1、04-4、08-D8） |
| F3 | 托管「移除机器」时客户端吞掉错误；自动化的 `autopilotSetup` 在桌面客户端读不到接入合同 | 第二轮交接六.4 |
| F4 | 定时页在默认安装里恒空；Provider 来源 | 第二轮待办十一.4–5 |
| F5 | 「等我处理的」五个出口、`automation/review` 与页面读的不是同一份；中控定位与说明书中服务端不认的选项 | 第二轮待办十一.6–7 |
| F6 | `OperationsMessages` 死代码（只剩自身检查）；4 种没有来源的消息类型 | 第二轮交接七、待办十一.14 |
| F7 | 前端改用 `/v1/agent/*`，之后删除 `/v1/reconciliation/*` 别名 | 本文 §3.5 |
| F8 | `ApplicationServices` 通道名改为组件名（`inbox_api` 等）；`oc_app/modules/notifications.py` 别名删除 | 本文 §7.3、§7.9 |
| F9 | Hermes 信息实例配置里不存在的选择器（`goal`、`notebook`、`memory`） | 本文 §1.4 |
| F10 | 「一个东西一个名字」：`resident`、`information` 在 ref 方案、类型名、表名里的残留 | 第二轮待办十一.15 |

## 十二、对 `docs/design/20-modules/modules.md` 模块地图的修改建议

第一节的表改为：

| 事实 | 业务 owner | 边界 |
|---|---|---|
| 项目树、类型、标签、状态、内容政策；项目动作（含组合审查） | Project | 项目不是机器目录 |
| Task、依赖、分配、Context、租约与 presence | Work | Task 可以没有 Project |
| 成员（领域专家）、它们的能力与团队草案 | Team | 成员不是运行中的 Agent；团队管理是普通 Tool 与动作 |
| 接入的 Agent：名册、会话（上传 → 方案 → 批准 → 应用）、自述、断开协调 | Agent | 登记与在场仍归 Work，身份与凭据仍归 Account；会话只存概括与提炼 |
| 账号、身份链接、凭据与 Session | Account | 不以账号状态替代资源授权 |
| Tenant、Membership、Scope、Role、capability | Authorization | 是业务实时授权边界 |
| 收件箱、中控、推送与唤醒、外部事件、Agent 上报的定时 | Automation（inbox / router / delivery / sources / reports） | 不带模型、不跑循环；执行归 Work；别的模块只经 `MessageSink` 写消息 |
| 业务与安全收据 | Audit | 只由 owner 在用例里写；对外只读 |
| 访问地址、版本更新、健康、安装合同与发布、套餐租约 | System（instance / health / distribution / plan） | 不凭投影取代现场；生成 manifest 不等于正式发布 |
| 文件树、版本、导入导出 | Space | 项目、团队写入回 owner；`agents/` 由 Agent 写 |
| 机器声明与查询 | substrate Machines | 与 Agent、项目执行目录分开 |

表下一段改为：「`agent` 根是 Agent 模块的入口，会话与自述都在这里。`automation` 根下按组件分子 Role；中控连接只能看到
`automation/inbox`、`automation/router` 与 `automation/review`。」第二节加一句：「较大的模块（Automation、System）按组件分子包，
每个组件内部再分四层；组件之间单向依赖，模块对外只有一个门面。」代码证据改为 `oc_app/modules/agent/api/facade.py`、
`oc_app/modules/automation/api/producer.py`、`oc_app/modules/automation/assembly.py`。
同步要改的现行文档：`10-application/application.md`（根的清单）、`10-application/capabilities.md`（动作表加两条、`team` 不再有 `ops`）、
`10-application/composition.md`（对象图列表）、`30-interfaces/mcp.md`（六个根）、`30-interfaces/http.md`（`/v1/agent/*`、删 `POST /v1/receipts`）、
`20-modules/automation.md`、`message.md`、`information.md`（后两页并入前者或改为指向它）、`glossary.md`（Resident、Information 条目指向新组件）。

## 附：实施前定下的五点（2026-11-23）

设计稿留给产品负责人的五个问题，按「不改变行为、与现有架构一致」的原则定下：

1. **个人助理做成 Skill**（`automation/personal-assistant`），不做成只返回说明文字的 Tool。动作和做法在 OC 里都是 Skill，和其他模块一致。
2. **被用户编辑过的成员**：退役或移动时以已批准的改动为准，保留为用户成员；P6 先确认 Contexture 的合并支持这种处理。
3. **收件箱的 Tool 放在 `automation/inbox` 下**，中控的权限范围据此精确限定；旧路径通过别名表继续可用。
4. **前端这一批仍用 `/v1/reconciliation/*`**，服务端新旧路径并存，保证新客户端连旧服务端不坏；切换与删除别名记入后续待办。
5. **已签发凭证里的旧根名做别名映射**，不要求重新签发。
