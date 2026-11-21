## 5. Agent、常驻上报、知识同步与托管

说明：
- 全部内容取自代码（master 37e73a45e），不取自文档。未亲自读到的写「未核实」。
- 「预计频次」一律是按操作性质做的**估计**，不是测量值；以「单人使用一个 OC」为前提。
- 范围外但被本范围直接依赖的东西（`work/claim/register-agent`、`work/dispatch-status`、`oc_account_credential`）只在需要解释「Agent 已接入」时提到，不展开租约细节。
- 路径均相对 `/home/kexing/one-creator`。

### 先给结论：「一个 Agent 已接入」在数据上由什么构成

代码里没有一张「Agent 表」。页面上的一行 Agent 是下面几处拼出来的：

| 层 | 数据在哪 | 谁写 | 没有它时页面怎样 |
|---|---|---|---|
| 1 授权凭据 | `oc_account_credential`（Account 模块；`kind` 为 `oauth_mcp` 或 `hand`，未 `revoked`） | 人在浏览器同意一次 MCP OAuth；或人/托管签发 hand 凭据 | 名单里完全没有这一行 |
| 2 自报登记 | `work_agent_presence` 一行 | Agent 自己调 `work/claim/register-agent`（也会被 `next-task`、`claim-task`、`check-lease` 顺带创建/刷新） | 行存在但标 `registered:false`、种类显示为 `mcp`（「尚未登记」） |
| 3 可达性 | 不存储，读时由 presence 算出 | — | 只有两种值：`on_call`（托管且 90 秒内出现过）/ `needs_reminder`（其余全部） |
| 4 托管机器 | 不存储，读时由 presence 中 `machine` + `wake_level=resident` 的行聚合 | 托管进程每 10 分钟 `register-agent` 一次 | 「托管中的电脑」为空 |
| 5 定时任务/外部连接/Provider | `oc_resident_report` | Agent 调 `resident/**/report*` | 「外部 Agent」「定时」页为空；且默认部署下**写不进去**（见发现 F1） |

---

### T1 数据对象表

| # | 对象 | 存放位置 | 关键字段与状态取值 | 含义 | 产生途径 | 更新与删除途径 | 谁读它 | 是否仍在用 | 预计频次(估计) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Agent 登记（presence 行） | 表 `work_agent_presence`（`agent_key` PK, `principal`, `last_seen_at`, `doc` JSON）；`oc_app/modules/work/adapters/objectdb_leases.py:78` | doc 字段：`agent_key`、`principal`、`client_id`、`agent`（种类 id）、`label`、`wake_level`（`resident` / `human`，旧值一律折叠成 `human`）、`created_at`、`last_seen_at`、`projects`（它服务的项目列表，可无）、托管才有：`machine`（`machine://…`）、`machine_label`、`runner="autopilot"`、`capacity`(1–8)、`version`、`schedules`（≤20 条，仅展示）。键：普通 Agent = sha256(principal, client_id, agent)；托管 = 再加 machine（不含槽位） | 「某个凭据下的某种 Agent 说过自己是谁、最后一次出现在什么时候」 | MCP `work/claim/register-agent`（Agent 自报或托管自动）；`next-task`、`claim-task`、`check-lease` 内部 `_touch_presence` 也会创建/刷新（`leases.py:497-520, 584, 635, 838`） | 每次上述调用覆盖写；托管的高频调用 30 秒内不重写（`_PRESENCE_TOUCH_SECONDS`）。删除只有一条路：`POST /v1/work/machines/remove`（只删带 machine 的行）。**普通 Agent 的 presence 行没有任何删除途径** | `dispatch_status`（名单、机器）、`next_task`（读 `projects` 决定发哪些项目的任务） | 活跃 | 普通 Agent：每次领任务/登记 1 次，日几次；托管：约每 30 秒 1 次写 |
| 2 | 名单行（已登记） | 派生，不存储；`leases.py:1123 _agent_view` | `registered:true`、`agent_key`、`agent`、`client_id`、`last_seen_at`、`label`、`projects`、`state`、`wake_level`、`idle_seconds`、可选 `machine`/`machine_label` | 页面「Agent 与连接」里的一张卡片 | 读 `GET /v1/work/dispatch` 或 MCP `work/dispatch-status` 时即时生成 | — | Workspace `agent-connections.tsx`、`running-surface.tsx`、`work-surface.tsx`、`machines.tsx`；Agent 的 `agent/overview` 动作 | 活跃 | 页面打开/刷新时，日几十次 |
| 3 | 名单行（未登记，只有授权） | 派生，不存储；`leases.py:1087 _connected_only` ← `bootstrap/services.py:785 _agent_connections` ← `account_api.list_credentials` | `registered:false`、`agent="mcp"`（固定值，不猜种类）、`agent_key="connection-"+sha256(client_id)[:24]`、`client_id`（`oauth_mcp` 用 `oauth_client_id`；`hand` 用 `oc-hand-<label>`）、`label`（缺省 "MCP Agent"）、`projects:[]`、`state="needs_reminder"`、`connected_at`（**来源行里没有这个键，恒为 null**，见 F9） | 「人已经同意它连上来了，但它还没告诉 OC 自己是什么」 | 凭据存在且未吊销、且没有任何 presence 行用同一个 `client_id` 时出现 | 吊销凭据即消失；该 `client_id` 一旦有 presence 行即被已登记行取代 | 同上 | 活跃 | 同上 |
| 4 | 可达性 | 派生；`policies/task_lease.py:236 reachability` | `state`：`on_call`（wake_level=resident 且带 machine 且 90 秒内出现过，常量 `SPRITE_ONLINE_SECONDS=90`）/ `needs_reminder`（其余）；`wake_level`：`resident` / `human`；`last_seen_at`；`idle_seconds` | 「它会不会自己来领任务」 | 读名单时计算 | — | 前端 `reachabilityLabel`：`on_call`→「自动领取 · 托管中」，否则「由你提醒」 | 活跃 | 随名单 |
| 5 | 托管机器 | 派生；`leases.py:1140 _machines` | `machine`、`label`、`online`(bool, 90 秒)、`last_seen_at`、`version`、`agents[]`、`projects[]`、`capacity`、`schedules[]`、`held[]`（该机当前持有的租约摘要） | 「一台开着托管的电脑」 | 同一 principal 下所有 `wake_level=resident` 且带 `machine` 的 presence 行按 machine 合并 | 机器所有 presence 行被 `forget_machine` 删掉后消失；否则离线后永久留在列表里显示「离线」 | `machines.tsx`（托管中的电脑）、`work-surface.tsx`（建任务时可选机器） | 活跃 | 随名单 |
| 6 | Agent 凭据 | `oc_account_credential`（Account 模块所有；本范围只读它） | 列表返回字段：`label`、`engine`、`kind`（本范围相关：`oauth_mcp`、`hand`、`bootstrap`、`client`）、`issued_at`、`expires_at`、`last_seen`、`revoked`、`machine_ref`、`oauth_client_id`（`credentials.py:188`） | 「谁被允许以这个人的身份调 OC」 | `oauth_mcp`：MCP OAuth 同意（范围外）；`hand`：`POST /v1/account/hands`、`POST /v1/account/autopilot/register`；`bootstrap`：`POST /v1/account/autopilot/registrations`、`POST /v1/bootstrap/sessions` | `DELETE /v1/account/hands/{label}`、`DELETE /v1/account/credentials/{kind}/{label}` 置 `revoked` | 名单（对象 3）、客户端引导页统计已接入数、系统页「程序访问」 | 活跃 | 接入一个 Agent 写 1 次；读随名单 |
| 7 | 托管安装码 | 同上表，`kind="bootstrap"`，`label="autopilot-reg-<12 hex>"`，`engine="client"`，TTL 3600 秒（`account.py:23`） | 一次性；用掉即吊销 | 「允许某台电脑登记为托管机器的一次性码」 | `POST /v1/account/autopilot/registrations`（桌面客户端点「开启托管」时自动；或网页「生成安装命令」） | `POST /v1/account/autopilot/register` 先吊销它再发机器凭据；否则 1 小时过期 | 仅 register 路由 | 活跃 | 每台电脑首次开启 1 次 |
| 8 | 托管机器凭据 | 同上表，`kind="hand"`，`engine="mcp"`，`label="<机器名>-autopilot"` | — | 「这台托管电脑上所有 Agent 共用的一把 MCP 钥匙」 | `POST /v1/account/autopilot/register`；CLI 兜底路径 `pairing.finish` 用 `POST /v1/account/hands` | 移除机器时由调用方吊销（见 F2：实际路径写错） | 托管进程自己、它启动的每个 Agent 会话 | 活跃 | 每台电脑 1 次 |
| 9 | Provider 声明 | 环境变量 `OC_RESIDENT_REPORTED_PROVIDERS_JSON`（进程启动时解析一次，不入库）；`modules/resident/adapters/configuration.py` | 每项：`id`、`display_name`(≤160)、`offers[]`(≤100)、`ttl_seconds`(60–86400，默认 86400)、`reporter_principal_ids[]`(1–32)；最多 32 个 | 「部署者预先登记：有一个长期运行的外部 Agent 平台叫什么、最多能报哪些能力、谁有权替它上报」 | 运维改环境变量并重启 | 同左 | Resident 全部读写（没有声明就没有 Provider） | **残留倾向**：默认值 `[]`（`oc_app/runtime/compose.yaml:48`、`ops/compose/stack.yml:193`）；本机原生部署（`deployment/`、`desktop/`）不设置它 → 默认安装里 Provider 数为 0 | 部署时 0–1 次 |
| 10 | 上报人绑定 | 表 `oc_resident_reporter_binding`（`provider_ref`, `principal_id`, `created_at`）；`adapters/reports.py:14` | — | 「哪个账号可以替哪个 Provider 上报」 | 仓库方法 `bind()`（`reports.py:73`）——**全仓库无调用方** | 无 | `append()`、`bound()` 在环境变量绑定未命中时回查 | **残留**：表永远为空，实际绑定全走环境变量里的 `reporter_principal_ids` | 0 |
| 11 | 上报记录：Provider 观察 | 表 `oc_resident_report`，`kind='provider'`，`target_ref=provider_ref` | 列：`kind`、`provider_ref`、`target_ref`、`sequence`、`state`、`observed_at`、`payload`(JSON ≤64KiB)、`payload_digest`、`reporter_principal_id`、`idempotency_key`、`created_at`。`state`：`declared` / `probing` / `ready` / `degraded` / `unavailable` / `stale`。payload：`offers[]`（不得超出声明上限）、`evidence_digest` | 「这个外部 Agent 平台现在健不健康、能做什么」 | MCP `resident/providers/report-observation`（Agent 自报） | 只追加：`sequence` 必须从 1 开始逐一递增；同 sequence 同内容视为重放。**无删除** | `providers/list|get`、`/v1/resident/providers|provider`、manifest | 代码活跃；默认部署下无法写入（F1） | 设计上日 1 次/Provider |
| 12 | 上报记录：自动化定义 | 同表，`kind='definition'`，`target_ref=resident-automation://<provider>/<id>` | `state`：`enabled` / `paused` / `degraded` / `unavailable`。payload：`name`(≤160)、`instruction`(≤32000)、`instruction_available`、`trigger{type,expression,timezone,event_ref}`、`context_refs[]`、`output_policy{mode,target,format}`、`revision`(=generation)、`control_mode="agent-reported"`、`supported_actions=["read"]` | 「Agent 在它自己那边有一个定时/自动任务，长这样」——OC 只记录不执行 | MCP `resident/automations/definitions/report`（由 `agent/inventory` 动作或 Agent 自己调） | 只追加新 generation；删除/暂停只能再报一条 `state` 变化。**无删除** | `definitions/list|get`、`/v1/resident/automations|automation`、Workspace「定时」页 `schedules-surface.tsx` | 同上 | 设计上每个定时任务变更时 1 次 |
| 13 | 上报记录：自动化运行 | 同表，`kind='run'`，`target_ref=resident-run://<provider>/<automation>/<run>` | `state`：`queued` / `running` / `succeeded` / `failed` / `cancelled` / `unknown`；终态（后三个除 unknown 外：`succeeded`/`failed`/`cancelled`）后不可再转。payload：`summary`(≤2000)、`result_refs[]`(≤100，只认 `project://`、`project-intent://`、`information://event/`)、`usage{input_tokens,output_tokens,total_tokens,cost_usd,duration_ms}`、`output_available=false`（恒为 false） | 「那个定时任务某一次跑得怎样」 | MCP `resident/automations/runs/report` | 只追加状态迁移；无删除 | `runs/list|get`、`/v1/resident/automation-runs|automation-run`、`schedules-surface.tsx` | 同上 | 设计上每次运行 2–3 次 |
| 14 | 上报记录：外部连接 | 同表，`kind='connection'`，`target_ref=resident-connection://<provider>/<id>` | `state`：`declared` / `authorization-required` / `connected` / `degraded` / `unavailable` / `disabled` / `stale`。payload：`name`、`kind`(默认 `connector`)、`direction`(默认 `internal`)、`description`、`detail_code` | 「Agent 那边连着哪个外部服务（邮箱、表格…），通不通」 | MCP `resident/connections/report-observation` | 只追加；无删除 | `connections/list|get`、`/v1/resident/connections|connection`、Workspace「外部 Agent」`provider-surface.tsx`、系统页 `information-connections.tsx`、移动端 `MobileAgentSurface.tsx` | 同上 | 设计上连接变化时 1 次 |
| 15 | 新鲜度 | 派生；`adapters/reported.py:31 _freshness` | `state`：`fresh`（年龄 ≤ 该 Provider 的 `ttl_seconds`）/ `stale` / `unknown`（时间无法解析或在未来）；`ttl_seconds`；`age_seconds`。Provider 行额外规则：有记录但已过期 → Provider `state` 强制显示 `stale`；从未上报 → `declared` | 「这条上报是不是太旧了」 | 每次读取时计算 | — | 所有 resident 读接口 | 活跃（随读） | 随读 |
| 16 | Resident 清单 | 派生；`application/service.py:513 manifest` | `providers[]`、`counts{automations,connections}`、`sources[]`、`partial`、`freshness{state: fresh/partial, ttl_seconds: 60（写死）}` | 「所有外部 Agent 平台 + 数量的一页摘要」 | 读时聚合三个 list | — | MCP `resident/manifest`、MCP 资源 `resident://manifest`、`GET /v1/resident/manifest`（无前端调用） | 活跃但无前端使用 | 很低 |
| 17 | 同步运行 | 表 `reconcile_run`（`run_ref` PK `rrun_<32hex>`, `owner_ref`, `binding_ref`, `idempotency_key`, `state`, `revision`, `created_at`, `updated_at`, `doc`）；`UNIQUE(owner_ref, idempotency_key)` | `state`：`collecting`（正在读上传内容）/ `awaiting_review`（计划已生成，等人决定）/ `applying`（正在写）/ `failed_retriable`（中途失败可重试）/ `finalized`（已写完或无新内容）/ `dismissed`（人说不要，但内容标记为已看过）/ `aborted`（中止，不标记）/ `needs_rebase`（**只在类型里声明，代码从不写入**）。doc 另含：`selector{kind,upload_ref…}`、`scope{coverage: uncovered/all_available, max_sessions, max_items_per_session, kinds[]}`、`target_policy{project_ref, team_candidate, schedule_candidate}`、`source_summary[]`、`candidate_coverage{}`、`plan_digest`、`allowed_decisions[]`（`approve_exact`/`dismiss`/`request_changes`/`abort`）、`receipts[]` | 「一次把上传的会话内容整理进 OC 的过程」 | MCP `reconciliation/request-reconciliation`、`POST /v1/reconciliation/request`（Workspace「知识同步」页粘贴上传）、`POST /v1/reconciliation/binding/trigger` | `decide`、`resume`、同 key 重试。无删除（表定义了级联但无删除代码） | `list-sources`/`get-reconciliation`、`/v1/reconciliation/overview|run`、`agent-knowledge.tsx`、移动端 `MobileReviewsSurface.tsx` | 活跃 | 人手动同步时，周几次 |
| 18 | 同步计划 | 表 `reconcile_plan`（`run_ref`, `plan_digest` 联合 PK, `created_at`, `doc`） | doc：`plan_ref`(`rplan_…`)、`operations[]`（1–100 条，每条 `operation_id`(`rop_…`)、`owner`: `project`/`team`/`schedule`/`reconciliation`、`action`: `write_project_context`/`create_team_draft`/`create_schedule`(已退役，执行即报错)/`skip_evidence`、`target_ref`、`payload`、`evidence_refs[]`、`reason`）、`candidate_coverage`、`plan_digest`。**payload 里含整理后的正文**（每条摘录 ≤800 字，最多 100 条） | 「这次同步打算写哪些东西，一字不差的清单」 | `request` 内部 `_compile` 后 `put_plan` | 不可变（`INSERT OR IGNORE`）；无删除 | `get`、`decide` | 活跃 | 每次运行 1 条 |
| 19 | 操作回执 | 表 `reconcile_operation_receipt`（`run_ref`, `operation_id` 联合 PK, `outcome`, `updated_at`, `doc`） | `outcome`：`started` / `ok`；doc：`action`、`plan_digest`、`result` | 「计划里的每一步写成功了没有」，用于失败后从断点续做 | `decide(approve_exact)` 逐步写 | `complete_operation` 把 started 改 ok；无删除 | `decide`/`resume`；也复制进 run.receipts | 活跃 | 每次批准 1–2 条 |
| 20 | 覆盖记录 | 表 `reconcile_coverage`（`owner_ref`, `source_ref` 联合 PK, `source_epoch`, `revision`, `updated_at`, `doc`） | doc：`committed_item_refs[]`（最多保留最近 2000 条）、`head_ref`、`source_epoch`（恒为 `provider-current`）、`last_receipt_ref`。`source_ref` 恒为 `upload://<内容 sha256>` | 「这份来源里哪些条目已经处理过，下次跳过」 | `finalize`（批准或 dismiss 之后） | 累加；无删除 | `_collect_upload` 去重。**任何读接口都不返回它**（F6） | 活跃但意义很弱：来源键是整份内容的哈希，只对「一模一样的内容再传一遍」起作用 | 每次完成 1 条 |
| 21 | 同步绑定 | 表 `reconcile_binding`（`binding_ref` PK `rbind_…`, `owner_ref`, `state`, `revision`, `updated_at`, `doc`） | `state`：`active` / `paused` / `revoked`（revoked 不可恢复）；doc：`selector`（只接受 `upload`）、`scope_policy`、`target_policy`、`authorization_ref`、`trigger{kind}`（只接受 `manual`）、`trigger_ref` | 原意「持续同步某个来源」；现在 OC 不读任何会话、不排程 | MCP `reconciliation/put-sync-binding`、`POST /v1/reconciliation/binding`（无前端调用） | `set-sync-binding-state`、`POST /v1/reconciliation/binding/state`（前端有暂停/撤销按钮） | `list-sync-bindings`、`overview`、`request(binding_ref=…)` | **残留**：能建，但用它触发运行必然失败（F5） | 0 |
| 22 | 上传内容 | 不存储，仅在请求内存中；≤2 MiB | 解析成条目：ChatGPT 导出 JSON 的 `mapping` 消息，或纯文本按 800 字切块；丢弃 system/developer/tool/reasoning；按正则抹掉密钥 | 「人或 Agent 交上来的一段对话」 | `request` 的 `upload.content` | — | `_collect_upload` | 活跃 | 随运行 |
| 23 | 机器声明 | YAML 文件：`substrate/machines/adapters/declaration_data/core/machines.yaml`（5 台：core-host、windows-dev、windows-vps、l3-host、beijing-public-host）；personal 档读 `oc_app/modules/operations/adapters/declaration_data/personal/machines.yaml`（1 台 personal-instance） | 必填 `name`、`platform`、`layer`；另有 `title`、`description`、`machine_type`、`area`、`trust_zone`、`declared_in`、`critical`、`doctor`、`recovery`、`presence` | 「部署者手写的、这套系统有哪几台服务器」——和托管电脑**不是一回事** | 改仓库文件 | 同左 | MCP `infrastructure/machines/*`、`GET /v1/infrastructure/machines/validate`、Operations 声明校验 | 活跃但与产品用户无关；core 档内容是开发者自己的机房清单 | 接近 0 |
| 24 | Agent 种类目录 | `hands/adapters/agents.json`（schema `oc.agent-adapters/2`）；4 项：`pi`、`codex`、`claude-code`(名 `claude`，别名 `cc`)、`copilot` | 每项 `id`、`name`、`label`、`aliases`、`binary`、`harnesses`、`supports`、`description` | 「OC 认得名字的 Agent 种类」 | 改仓库文件 | 同左 | `services.py:831 _agent_kind_aliases`（任务要求某种 Agent 时做别名匹配）、Team 的 Hand 描述、`distribution/client/*`、`desktop/bundle_check.py` | 活跃 | 随领任务 |
| 25 | 领任务约定 | 代码常量 `hands/adapters/entrypoints.py dispatch_contract()`，schema `oc.agent-dispatch/2` | `role="work/claim"`、6 个 Tool 引用、`when`、`instruction` | 「Agent 连上后怎样领任务」的机器可读说明 | 代码 | — | `distribution/bundle/setup.py:216`（`GET /api/setup` 的 `dispatch` 段） | 活跃 | 接入时 1 次 |
| 26 | 厂商通知路由 | 运维提供的 JSON 文件（schema `oc.agent-notification-routes/1`，≤64 条），由环境变量 `OC_AGENT_NOTIFICATION_PLUGIN` + `OC_AGENT_NOTIFICATION_ROUTES` 指定；适配器在 `integrations/agent_adapters/` | 每条：`route_id`、`principal_ref`、`provider`（`workbuddy` / `grok-bot` / `du-mate`）、`minimum_priority`（默认 `high`）、`credential_env`、`settings`。投递结果 `state`：`provider-accepted` / `queued-next-activity` / `unknown` | 「有新消息时，顺手调一下某个厂商的接口叫醒那个 Agent」 | 运维配置 | 同左 | `services.py:428-434`（中控唤醒门 `RouterWakeGate`） | 可选插件，默认两个环境变量都不设 → 空发布器；仓库内只有测试引用 `routes_from_file` | 默认 0 |
| 27 | 引导动作声明 | 代码 `oc_app/capabilities/agent/actions.py` + `actions/inventory.md`、`actions/overview.md` | `agent/inventory`（按钮「盘点」）、`agent/overview`（按钮「看全部」）；各含一句复制用的话 | 「页面上一个按钮 + 复制给 Agent 的一句话 + Agent 打开后照做的步骤」 | 代码 | — | `GET /v1/actions`（前端 `actions.api.ts`）、MCP Skill | 活跃 | 人偶尔点，周几次 |
| 28 | 托管本地配置 | 托管电脑上的文件 `config/config.json`（schema `oc.autopilot-config/1`）；桌面客户端下根目录为 `<客户端数据>/hosting/`，CLI 下为 `~/.config/oc-autopilot/` | `oc_url`、`machine_label`、`machine_ref`、`principal_ref`、`agents[]`（允许的种类，空=全部就绪的）、`projects{项目→文件夹}`、`concurrency`(1–8)、`max_rounds`(1–50, 默认 8)、`stall_minutes`(2–240, 默认 20)、`max_restarts`(0–10, 默认 2)、`max_task_minutes`(10–1440, 默认 180)、`max_tasks_per_day`(1–100, 默认 8)、`min_free_disk_gb`(默认 5)、`poll_seconds`(2–60, 默认 5)、`claim_seconds`(5–300, 默认 10)、`worktrees`(`auto`/`always`/`off`)、`schedules[]`、`omnigent_url`、`full_access` | 「这台电脑允许托管做什么」——只在本机，OC 改不了 | 客户端托管面板各按钮；或 `oc-autopilot` 命令行 | 同左 | 托管进程 | 活跃 | 设置时偶尔 |
| 29 | 托管本地凭据 | 文件 `config/credentials/machine`（另有 CLI 兜底路径写的 `client`） | 明文 token，0600 | 对象 8 的本机副本 | `pairing.register` / `pairing.finish` | `hosting disable`、`oc-autopilot disconnect` 清空目录 | 托管进程 | 活跃 | 1 次 |
| 30 | 托管本地状态 | 文件 `state/state.json`（schema `oc.autopilot-state/1`） | `holds[]`（每条：`agent`、`slot`、`lease_id`、`token`、`project`、`task_id`、`task_ref`、`title`、`workspace`、`work`、`session`、`round`、`restarts`、`activity`、`control_revision`、`note`、`waiting`、`answer_nudged`…）、`schedule_runs{}`、`budget_day`、`tasks_started`、`task_started_at{}` | 「这台电脑现在手上拿着哪些任务、今天开了几个、定时上次跑的时间」 | 托管进程每轮（默认 5 秒）写 | 同左 | 托管进程重启恢复；客户端面板读 `holds`、`tasksToday` | 活跃 | 每 5 秒 |
| 31 | 待完成的设备授权 | 文件 `config/pending-link.json` | `oc_url`、`user_code`、`verification_url`、`verifier`、`machine_ref`、`machine_label`、`expires_at` | CLI 不带安装码时走的「去浏览器批准再粘贴授权码」流程的中间态 | `oc-autopilot connect <地址>`（无 `--token`） | 完成后删除 | `connect --code` | 兜底路径；客户端一键托管不经过它 | 接近 0 |
| 32 | 托管意图 | 客户端文件 `<数据根>/hosting/application.json` | `wanted`(bool)、`origin` | 「上次关应用时托管是不是开着、对的是哪个 OC」，用于开机自动恢复 | `hosting.cjs remember()`：开启/关闭/移除/反复崩溃时 | 同左 | `resume()`、子进程退出处理 | 活跃 | 开关时 |
| 33 | 托管组件清单 | 安装包内 `resources/hosting/hosting.json`（schema `oc.client-hosting/1`） | `file`、`args`、`env` | 「应用里带的托管程序怎么启动」 | 发布构建 `scripts/stage-hosting.cjs` | — | `hostingCommand()`；没有它 → 托管显示「不可用 / not_bundled」 | 活跃 | 启动时 1 次 |
| 34 | 托管面板状态 | 派生，Electron 主进程内存；`hosting.cjs view()` | `available`、`reason`、`phase`：`unavailable` / `off` / `starting` / `on` / `stopping` / `error`；`enabled`、`running`、`machineLabel`、`projects`、`allowedAgents`、`fullAccess`、`concurrency`、`holds`、`tasksToday`、`taskLimit`、`agents`（每项 `state`：`ready` / `binary-missing` / `needs-auth` / `version-too-low` / `unavailable` / `unknown`）、`engineReady`、`error`（`not_bundled`/`not_connected`/`registration_refused`/`registration_failed`/`component_failed`/`start_failed`/`keeps_stopping`/`invalid_project`/`invalid_request`/`busy`） | 「这台电脑」面板显示的全部内容 | IPC `oc:hosting`，变更时推 `oc:hosting-state` | — | `machines.tsx LocalHosting` | 活跃 | 面板打开时 |
| 35 | 本机引擎数据 | 托管电脑 `state/omnigent/`（Omnigent 0.14.0 精简版的数据目录）；会话在 Omnigent 自己的库里 | 会话标签 `oc.lease`、`oc.task`；Host 的 `configured_harnesses` | 「真正启动并盯着 Agent 会话的本地引擎」 | 托管进程启动 `omnigent server` + `omnigent start` | Omnigent 自管 | `engine/omnigent.py` | 活跃 | 随任务 |
| 36 | 桌面外壳状态里的 `agents` | 文件 `<状态根>/state.json`（schema `oc.desktop-state/1`），`desktop/runtime.py:785` | `agents[]`，取值只允许 `mcp` / `claude` / `claude-code` / `codex` | 旧的「由安装器替你把 Agent 接上」记录 | `connect-agent` 动作 | `disconnect` | `_snapshot` | **残留**：Electron 主进程的白名单不含 `connect-agent`/`join`/`disconnect`（`host/lib/policy.cjs:5-9`），应用里触发不到 | 0 |
| 37 | 已退役表 | `hand_host_link`（`bootstrap/retired_schemas.py:23`）；`task_session_binding`、`automation_attempt_binding`（`platform/persistence/object_db.py:209, 233` 建表，`modules/automation/adapters/sql_repository.py:53-65` 再 DROP） | — | Omnigent 主机配对、任务↔会话、Prefect 运行的旧关联 | 无 | 无 | 无 | **残留**：只为保持迁移序列；后两张先建后删 | 0 |

---

### T2 MCP 节点表

「等价 HTTP」指同一个模块方法是否另有 `/v1` 路由。

| ref | 类型 | 读写 | 实际做什么 | 读写哪些数据对象 | 副作用 | 触发时机 | 预计频次(估计) | 等价 HTTP |
|---|---|---|---|---|---|---|---|---|
| `agent` | role | — | 纯说明性入口，自己不持有数据；说明文字把人指到 `work/dispatch-status`、`work/claim/register-agent`、`resident` | 无 | 无 | Agent 浏览能力树时 | 低 | 无 |
| `agent/inventory` | skill(引导动作) | 间接写 | 让当前 Agent 盘点自己（种类、版本、机器、技能、定时任务），列给人看，同意后：调 `work/claim/register-agent` 登记；对每个定时任务走 `resident/automations/definitions/record-automation`。步骤文本自己承认「技能和工具连接 OC 还没有保存的地方」 | 写对象 1；意图写对象 12 | 默认部署下第二步会失败（无 Provider，F1） | 人点「盘点」按钮复制一句话给 Agent | 每个 Agent 接入后 1 次，之后偶尔 | 无（按钮清单来自 `GET /v1/actions`） |
| `agent/overview` | skill(引导动作) | 读 | 让 Agent 依次读 `work/dispatch-status`、`resident/providers/list`、`resident/automations/definitions/list`、`resident/connections/list`，然后按 Agent 逐个讲给人听 | 读对象 2–5、11、12、14 | 无 | 人点「看全部」按钮 | 周几次 | 无 |
| `resident` | role | — | Resident 根入口，三个子角色 + manifest | 无 | 无 | 浏览 | 低 | — |
| `resident/providers` | role | — | 子入口 | 无 | 无 | 浏览 | 低 | — |
| `resident/providers/diagnose-provider` | skill | 读 | 5 步诊断流程文本：list → get → 对比 offers → 过期视为未知 → 只报告不改 | 读对象 9、11、15 | 无 | Agent 自行判断或人让它查 | 很低 | 无 |
| `resident/providers/list` | tool | 读 | 遍历环境变量里声明的全部 Provider，各取最新一条 provider 上报并算新鲜度；可按 `state`、`offer` 过滤；某个出错不影响其它（`partial`） | 读对象 9、11、15 | 无 | `agent/overview`；Agent 自行 | 低 | `GET /v1/resident/providers` |
| `resident/providers/get` | tool | 读 | 读一个 Provider 的声明 + 最新观察 | 同上 | 无 | 诊断 | 很低 | `GET /v1/resident/provider` |
| `resident/providers/report-observation` | tool | 写 | 校验：Provider 必须已声明且为 agent-reported；state 在 6 值内；offers 不得超出声明上限；调用者 principal 必须在该 Provider 的上报人名单里；然后追加一条 `kind=provider` 记录 | 写对象 11；读 9、10 | 新记录时发一条 `resident` 变更事件（前端据此刷新） | Agent 自报 | 设计上日 1 次；默认部署 0 | **无**（HTTP 只有读） |
| `resident/automations` | role | — | 子入口 | 无 | 无 | 浏览 | 低 | — |
| `resident/automations/definitions` | role | — | 子入口 | 无 | 无 | 浏览 | 低 | — |
| `resident/automations/definitions/record-automation` | skill | 间接写 | 3 步：在自己平台改好定时任务 → 用下一个 generation 调 `report` → `get` 回读确认 | 写对象 12 | 同 report | `agent/inventory` 里逐个调用；Agent 改了自己的定时任务后 | 每个定时任务变更 1 次 | 无 |
| `resident/automations/definitions/list` | tool | 读 | 汇总各 Provider 最新的定义（去掉 `instruction` 正文），按 `state`、`provider_ref` 过滤，偏移分页（≤500） | 读对象 12、15 | 无 | `agent/overview`、`agent/inventory` 去重 | 低 | `GET /v1/resident/automations` |
| `resident/automations/definitions/get` | tool | 读 | 读一个定义的最新版本（含 instruction） | 读对象 12 | 无 | 回读确认 | 低 | `GET /v1/resident/automation` |
| `resident/automations/definitions/report` | tool | 写 | 校验字段闭集（`name/state/instruction/trigger/context_refs/output_policy`）、拒绝含密钥字段名、引用必须属于该 Provider；追加 `kind=definition` | 写对象 12 | 变更事件 | Agent 自报 | 同 record-automation | **无** |
| `resident/automations/runs` | role | — | 子入口 | 无 | 无 | 浏览 | 低 | — |
| `resident/automations/runs/list` | tool | 读 | 取该 Provider 全部 run 的最新一条，再筛出属于指定 automation 的；偏移分页 | 读对象 13 | 无 | Agent 自行 | 很低 | `GET /v1/resident/automation-runs` |
| `resident/automations/runs/get` | tool | 读 | 读一条 run 的最新状态 | 读对象 13 | 无 | Agent 自行 | 很低 | `GET /v1/resident/automation-run` |
| `resident/automations/runs/get-output` | tool | 读 | **恒返回** `{ok:false, error: resident-action-unsupported}`（`adapters/reported.py:102-104`）；`output_ref` 只接受空或 `primary` | 无 | 无 | — | 0 | `GET /v1/resident/automation-run-output` |
| `resident/automations/runs/report` | tool | 写 | 校验 state 在 6 值内、run 属于该 automation、`usage` 字段闭集且非负、每个 `result_ref` 调用者有权读；终态后拒绝；追加 `kind=run` | 写对象 13；读项目/信息事件做授权 | 变更事件 | Agent 的定时任务每次运行自报 | 设计上每次运行 2–3 次 | **无** |
| `resident/connections` | role | — | 子入口 | 无 | 无 | 浏览 | 低 | — |
| `resident/connections/diagnose-connection` | skill | 读 | 5 步诊断流程文本 | 读对象 11、14 | 无 | Agent 自行 | 很低 | 无 |
| `resident/connections/list` | tool | 读 | 汇总各 Provider 最新连接记录，按 `provider_ref`/`kind`/`direction`/`state` 过滤 | 读对象 14、15 | 无 | `agent/overview` | 低 | `GET /v1/resident/connections` |
| `resident/connections/get` | tool | 读 | 读一条连接 | 读对象 14 | 无 | 诊断 | 很低 | `GET /v1/resident/connection` |
| `resident/connections/report-observation` | tool | 写 | 校验 state 在 7 值内、`declaration` 闭集（`name/kind/direction/description`）、拒密钥；追加 `kind=connection` | 写对象 14 | 变更事件 | Agent 自报 | 设计上连接变化时 | **无** |
| `resident/manifest` | tool | 读 | 一次调 providers/automations/connections 三个 list，返回 Provider 列表 + 两个计数 | 读对象 9、11、12、14 | 无 | Agent 自行；也挂为 MCP 资源 `resident://manifest`（`bootstrap/application.py:29`） | 很低 | `GET /v1/resident/manifest` |
| `reconciliation` | role | — | 根入口；说明文字是 8 条必须严格执行的协议 | 无 | 无 | 浏览 | 低 | — |
| `reconciliation/list-sources` | tool | 读 | 返回：全部项目、调用者的绑定、最近 50 条运行（不含计划）。`agents`、`sources` **恒为空数组**，`availability="upload-only"`；参数 `agent_ref`、`limit` **被忽略**；描述里说的 Coverage **不返回** | 读对象 17、21、项目列表 | 无 | Agent 开始同步前 | 周几次 | `GET /v1/reconciliation/overview` |
| `reconciliation/get-reconciliation` | tool | 读 | 读一条运行 + 它当前的计划全文 | 读对象 17、18 | 无 | 审阅时 | 周几次 | `GET /v1/reconciliation/run` |
| `reconciliation/request-reconciliation` | tool | 写 | 同 key 已有运行则直接返回（或重试收集）；否则建运行 → 解析上传内容 → 去重 → 生成计划并冻结摘要；无新内容直接 `finalized`，否则 `awaiting_review`。只接受 `selector.kind="upload"` | 写对象 17、18；读 20、21、22 | 发 `work` 域变更事件；**此步不写项目/团队** | Agent 把一段对话存进 OC 时；人说「同步一下」 | 周几次 | `POST /v1/reconciliation/request` |
| `reconciliation/decide-reconciliation` | tool | 写 | 必须带当前 `plan_digest`。`approve_exact`：逐条执行计划（写项目资料 `project://<slug>/context/resources/agent-context/<hash>.md`，或提交 Team 草稿），记回执，最后写覆盖并 `finalized`；`dismiss`：不写任何东西但把内容标记为已覆盖 → `dismissed`；`abort`：`aborted`（已有回执时拒绝）；`request_changes`：**对上传来源恒拒绝**（`service.py:237-241`），而上传是唯一来源 | 写对象 17、19、20；写项目资料、Team 草稿 | 变更事件；项目文件/Team 草稿真实落盘 | 人看完计划后让 Agent 批准或放弃 | 周几次 | `POST /v1/reconciliation/decision` |
| `reconciliation/resume-reconciliation` | tool | 写 | 运行处于 `failed_retriable`/`applying` 时，等同再次 `approve_exact`，跳过已有 ok 回执的步骤；其它状态原样返回 | 同上 | 同上 | 批准中途失败后 | 很低 | `POST /v1/reconciliation/resume` |
| `reconciliation/list-sync-bindings` | tool | 读 | 列出调用者的绑定 | 读对象 21 | 无 | 少有 | 接近 0 | `GET /v1/reconciliation/bindings` |
| `reconciliation/put-sync-binding` | tool | 写 | 新建或按 revision 修订绑定；只接受 `upload` 选择器和 `manual` 触发；已撤销的不可改 | 写对象 21 | 变更事件 | 角色说明第 7 条写「已有绑定只能列出、暂停、撤销」，与此 Tool 的存在相矛盾 | 0 | `POST /v1/reconciliation/binding` |
| `reconciliation/set-sync-binding-state` | tool | 写 | 按 revision 把绑定置为 `active`/`paused`/`revoked` | 写对象 21 | 变更事件 | 少有 | 接近 0 | `POST /v1/reconciliation/binding/state` |
| `infrastructure` | role | — | 根入口，说明「OC 不跟踪任何在线主机或 Agent 会话」 | 无 | 无 | 浏览 | 接近 0 | — |
| `infrastructure/machines` | role | — | 子入口 | 无 | 无 | 浏览 | 接近 0 | — |
| `infrastructure/machines/list` | tool | 读 | 读 YAML，返回机器声明列表 + 数量 | 读对象 23 | 无 | 运维/架构类 Agent | 接近 0 | **无** |
| `infrastructure/machines/get` | tool | 读 | 按 `machine://<name>` 读一条 | 读对象 23 | 无 | 同上 | 接近 0 | **无** |
| `infrastructure/machines/validate` | tool | 读 | 检查重名、必填字段，返回 `{ok, errors[]}` | 读对象 23 | 无 | 同上 | 接近 0 | `GET /v1/infrastructure/machines/validate` |

范围外但构成「Agent 已接入」的两个节点（细节归 Work 清单）：`work/claim/register-agent`（写对象 1；参数 `agent, wake, projects, machine, machine_label, capacity, version, schedules`）、`work/dispatch-status`（读对象 1–5，等价 `GET /v1/work/dispatch`）。

---

### T3 HTTP 路由表

通用路由（`oc_app/http_api/routes.py HUMAN_ROUTES`）的权限：须带可验证的 Bearer，否则 401；其余由模块方法自己决定。它接受哪几类凭据（人的会话 / Agent 凭据）**未核实**。

| 方法 路径 | 做什么 | 读写哪些对象 | 前端调用方 | 权限要求 |
|---|---|---|---|---|
| GET `/v1/resident/manifest` | 同 MCP `resident/manifest` | 读 9、11、12、14 | 无前端调用 | 已认证；模块内无额外检查 |
| GET `/v1/resident/providers` | Provider 列表 | 读 9、11、15 | `workspace/src/query/views/routes.ts:32,64` → 「定时」`surfaces/automation/schedules-surface.tsx`、「外部 Agent」`surfaces/agent/provider-surface.tsx`（也嵌在 `surfaces/operations/team-acquisition.tsx`）、`surfaces/system/information-connections.tsx`、`web/src/mobile-next/MobileAgentSurface.tsx` | 同上 |
| GET `/v1/resident/provider` | 单个 Provider | 读 9、11 | 无前端调用 | 同上 |
| GET `/v1/resident/automations` | 定时任务定义列表（`?limit=500`） | 读 12 | `routes.ts:33` → `schedules-surface.tsx:108` | 同上 |
| GET `/v1/resident/automation` | 单个定义 | 读 12 | `routes.ts:41` → `schedules-surface.tsx:110` | 同上 |
| GET `/v1/resident/automation-runs` | 某定义的运行列表 | 读 13 | `routes.ts:49` → `schedules-surface.tsx:87` | 同上 |
| GET `/v1/resident/automation-run` | 单条运行 | 读 13 | 无前端调用 | 同上 |
| GET `/v1/resident/automation-run-output` | 恒返回「不支持」 | 无 | `routes.ts:57` → `schedules-surface.tsx:90`（查询存在；是否会被启用取决于 `output_available`，后端恒为 false） | 同上 |
| GET `/v1/resident/connections` | 外部连接列表（`?limit=500`） | 读 14 | `routes.ts:65` → `provider-surface.tsx`、`information-connections.tsx:65`、`MobileAgentSurface.tsx` | 同上 |
| GET `/v1/resident/connection` | 单条连接 | 读 14 | 无前端调用 | 同上 |
| GET `/v1/reconciliation/overview` | 项目 + 绑定 + 最近 50 条运行 | 读 17、21 | `workspace/src/query/agent-knowledge.api.ts:20` → 「知识同步」`surfaces/agent/agent-knowledge.tsx`、`web/src/mobile-next/MobileReviewsSurface.tsx` | 已认证；按调用者 `actor_ref` 只看自己的 |
| GET `/v1/reconciliation/run` | 单条运行 + 计划 | 读 17、18 | `agent-knowledge.api.ts:24` → 同上两处 | 同上 |
| POST `/v1/reconciliation/request` (201) | 上传内容并生成计划 | 写 17、18 | `agent-knowledge.api.ts:27` → `agent-knowledge.tsx:121`（粘贴/上传表单） | 同上 |
| POST `/v1/reconciliation/decision` | 批准 / 放弃 / 中止 | 写 17、19、20 + 项目资料 / Team 草稿 | `agent-knowledge.api.ts:30` → `agent-knowledge.tsx:126`、`MobileReviewsSurface.tsx:28` | 同上；写项目时再过项目权限 |
| POST `/v1/reconciliation/resume` | 失败后续做 | 同上 | `agent-knowledge.api.ts:34` → `agent-knowledge.tsx:131`、`MobileReviewsSurface.tsx:37` | 同上 |
| GET `/v1/reconciliation/bindings` | 绑定列表 | 读 21 | 无前端调用（页面从 overview 里拿） | 同上 |
| POST `/v1/reconciliation/binding` | 建/改绑定 | 写 21 | 无前端调用 | 同上 |
| POST `/v1/reconciliation/binding/state` | 暂停/恢复/撤销绑定 | 写 21 | `agent-knowledge.api.ts:38` → `agent-knowledge.tsx:136` | 同上 |
| POST `/v1/reconciliation/binding/trigger` (201) | 用绑定发起一次运行；**没有对应 MCP Tool**；对上传型绑定必然失败（F5） | 写 17 | 无前端调用 | 同上 |
| GET `/v1/infrastructure/machines/validate` | 校验机器声明 | 读 23 | 无前端调用 | 已认证；模块内无额外检查 |
| GET `/v1/work/dispatch` | 名单来源：返回 `agents[]`（已登记 + 未登记）、`machines[]`、暂停状态、持有中的租约、各项目等待数。读的同时会过期到期租约、给久等任务升级提醒 | 读 1、6；派生 2–5 | `workspace/src/query/views/dispatch.ts:38` → `agent-connections.tsx:102`、`automation/running-surface.tsx:68-69`、`automation/machines.tsx:163,193`、`work/work-surface.tsx:110,308`、`query/views/mobile-next.ts:60` | 已认证；presence 只取调用者 principal 的；项目范围按可写项目 |
| POST `/v1/work/machines/remove` | 删除该机器的全部 presence 行，返回它用过的凭据标签让调用方去吊销；仍持有的租约任其过期 | 删 1 | `dispatch.ts:213` → `machines.tsx:197`（「移除」）；`client/host/main.cjs:379`（面板「从 OC 移除这台电脑」） | 已认证；只动调用者自己的 |
| POST `/v1/account/autopilot/registrations` (201) | 发一次性安装码（1 小时） | 写 7 | `dispatch.ts:208` → `machines.tsx:162`（「生成安装命令」）；`client/host/main.cjs:377`（开启托管时自动） | 必须是人的登录会话（`account_session_required`） |
| POST `/v1/account/autopilot/register` (201) | 用安装码换机器凭据：先吊销安装码，再发 `<机器>-autopilot` 的 hand 凭据；返回 `token`、`principal_ref`、`machine_ref` | 改 7、写 8 | 无前端调用；由托管程序 `autopilot/oc_autopilot/pairing.py:105` 调 | 凭据必须是 `bootstrap` 且标签以 `autopilot-reg-` 开头 |
| GET `/v1/account/hands` | 列出调用者名下全部凭据（不止 hand） | 读 6 | `routes.ts:198` → 系统页 `surfaces/system/system-surface.tsx:195`；`client/src/connection/ConnectionApplication.tsx:255`（引导页数已接入 Agent）；`desktop/runtime.py:404`（判断设备是否已授权） | 人的会话，或带 `client:manage` 的客户端凭据 |
| POST `/v1/account/hands` (201) | 签发一个 hand 凭据（明文 token 只返回这一次） | 写 6 | `routes.ts:217` → `system-surface.tsx:203`；`autopilot/oc_autopilot/pairing.py:140`（CLI 兜底） | 同上 |
| DELETE `/v1/account/hands/{label}` | 吊销一个 hand 凭据 | 改 6 | `routes.ts:235` → `system-surface.tsx:207`（正确）；`query/agent.api.ts:25` 与 `client/host/main.cjs:381` 用的是 `/v1/account/hands/hand/{label}`（**多了一段 `hand/`**，见 F2） | 同上 |
| GET `/v1/operations/resident-status` | 与本范围的 Resident **无关**：按部署单元 id 返回它拥有/依赖的运行单元健康（`modules/operations/application/service.py:57`）；列出只为提示重名 | Operations 声明 | 无前端调用 | 需 `operations.deployed-unit-health` 的租户权限 |

托管相关但归别处的两条：`GET /api/setup`（`distribution/bundle/setup.py:117 autopilot_section`，给无桌面电脑的安装命令模板；前端 `dispatch.ts:189 autopilotSetup` → `machines.tsx`、`work-surface.tsx:111`）；`POST /v1/account/device-authorizations` 与 `/exchange`（`pairing.py:71,128`，CLI 兜底）。

---

### T4 托管与本机过程表

运行位置三类：**【服务器】** OC App 进程内；**【客户端】** Electron 桌面应用主进程；**【托管程序】** 独立的 `oc_autopilot` Python 程序（随客户端安装包带在 `resources/hosting/`，或在无桌面服务器上单独安装），它再启动 **【本机引擎】** Omnigent。

| # | 过程 | 运行位置 | 触发条件 | 做什么 | 代码位置 |
|---|---|---|---|---|---|
| 1 | 判断托管是否可用 | 客户端 | 应用启动 | 找 `resources/hosting/hosting.json`（开发模式读环境变量 `OC_DESKTOP_HOSTING_COMMAND`）；没有 → 面板显示「这个版本还不能托管」 | `frontend/client/host/lib/hosting.cjs:68-99`、`main.cjs:372-373` |
| 2 | 读托管状态 | 客户端 → 托管程序（一次性子进程） | 面板打开、每次操作后 | 启动 `<托管程序> hosting`，stdin 送 `{action:"status"}`，读回一份 JSON（60 秒超时，输出上限 1 MiB） | `hosting.cjs:144-179, 206-212`；`autopilot/oc_autopilot/hosting.py:44-63` |
| 3 | 开启托管（首次含登记） | 客户端 → 服务器 → 托管程序 | 人点「在这台电脑上开启托管」 | ① 确认已连接且已登录；② 若本机尚未对这个 OC 登记：客户端用人的会话调 `POST /v1/account/autopilot/registrations` 拿一次性码 → 交给托管程序 `{action:"enable", oc_url, token, label}` → 托管程序调 `POST /v1/account/autopilot/register` 换机器凭据，写 `credentials/machine` 和 `config.json`（若之前连的是另一个 OC，先清空项目映射和允许列表）；③ 写 `application.json {wanted:true}`；④ 启动常驻子进程（见 5） | `hosting.cjs:298-320`；`main.cjs:377`；`hosting.py:102-119`；`pairing.py:101-119`；`oc_app/http_api/account.py:316-358` |
| 4 | 发安装码 / 换凭据 | 服务器 | 上一步的两次 HTTP | 发 `bootstrap` 凭据（1 小时）；register 时先吊销它，再发 `hand` 凭据 | `account.py:316-358` |
| 5 | 启动常驻托管进程 | 客户端启动；进程本身是托管程序 | 开启托管；应用启动时恢复；崩溃后重启 | `spawn(<托管程序> run --owned)`，stdin 保持打开作为「主人还在」的信号；1.5 秒后仍在即视为 `on` | `hosting.cjs:219-261`；`cli.py:323-337` |
| 6 | 崩溃自动重启 | 客户端 | 常驻进程意外退出且意图仍为开启 | 按 2s/5s/15s/60s 递增延迟重启；10 分钟内超过 4 次 → 停止重启，面板报 `keeps_stopping`，意图改为关闭 | `hosting.cjs:240-259` |
| 7 | 准备本机引擎 | 托管程序 → 本机引擎 | 常驻进程每轮开头（失败后 60 秒重试） | 发现或启动 `omnigent server --host 127.0.0.1 --background`，等健康；再 `omnigent start --server <url> --non-interactive` 把本机登记为 Host | `driver.py:145-157`；`engine/omnigent.py:177-222` |
| 8 | 向 OC 登记在岗 | 托管程序 → 服务器（MCP） | 启动时 1 次，之后每 600 秒 | 问引擎哪些 Agent 种类 `ready`，与本机允许列表取交集；对每个种类调 `work/claim/register-agent`（`wake="resident"`、`machine`、`machine_label`、`capacity`、`version`、`projects`、`schedules` 摘要） | `driver.py:112-142, 174-176`；`oc.py:224-231` |
| 9 | 领任务 | 托管程序 → 服务器（MCP） | 每 `claim_seconds`（默认 10 秒），且今日额度未满、有空槽位 | 对每个空槽位、每个可用种类调 `work/claim/next-task {agent, machine, slot}`；服务器只给标了「无人值守」且（若指定）机器和种类匹配的任务，并顺带刷新 presence（30 秒内不重写） | `driver.py:235-260`；`leases.py:572-627` |
| 10 | 开工 | 托管程序 → 本机引擎 | 领到任务 | 检查：项目有无本机文件夹映射、磁盘余量；按设置建独立 git worktree 分支 `oc/<项目>-<任务>-a<次数>`；让引擎开一个该种类的会话，会话里只注入一个指向本 OC `/mcp` 的工具并带机器凭据，发首条消息；记入 `state.json`，今日计数 +1；向 OC `report-progress`「开工」。任何一步不行就 `release-task` 交回并退避 300 秒 | `driver.py:370-446`；`prompts.py:22` |
| 11 | 看护 | 托管程序 | 每 `poll_seconds`（默认 5 秒），对每个在手任务 | 调 `work/claim/check-lease`（续租 + 取人的指令）；租约没了 → 停会话；超过单任务时长预算 → 交回并标阻塞；人改了指示 → 转发给会话；在等人回答 → 不动；人已回答而会话闲着 → 提醒一次；人要求暂停 → 不动；会话挂了/没了 → 重开（计次，超过上限交回）；一轮结束没提交 → 发「继续」并轮次 +1（超过上限交回）；超过 `stall_minutes` 没动静 → 重开 | `driver.py:449-550` |
| 12 | 本机定时 | 托管程序 → 服务器（MCP） | 每轮；仅当 `config.json` 里配了 `schedules`（只能用命令行 `oc-autopilot schedule` 配，客户端面板没有入口） | 到点调 `work/create-task` 建一张「自动、无人值守、指定本机」的任务，幂等键含时间槽；摘要随登记上报，仅供展示 | `schedules.py:65-103`；`cli.py:212` |
| 13 | 机器在线判定 | 服务器 | 读 `GET /v1/work/dispatch` 时 | 某机器任一 presence 行 90 秒内出现过 → `online`；Agent 行同时 `wake_level=resident` → `on_call` | `leases.py:54, 1123-1176, 1285-1287` |
| 14 | 久等任务提醒 | 服务器（后台线程 `oc-work-dispatch-sweeper`） | 每 30–300 秒（= 未认领阈值的 1/4，阈值默认 1800 秒） | 过期到期租约；对久未被领的任务发提醒消息。**服务器里唯一与 Agent 接入相关的定时过程**；不启动、不唤醒任何 Agent | `oc_app/hosts/service/dispatch_sweeper.py`；`hosts/service/main.py:58-59`；`leases.py:429-447` |
| 15 | 关闭托管 | 客户端 → 托管程序 | 人点关闭 | 意图置关闭；关闭常驻进程的 stdin → 托管程序停掉所有会话、对每个在手任务 `release-task`、退出；20 秒不退则强杀。本机登记和凭据保留，再开即用 | `hosting.cjs:264-277, 323-331`；`cli.py:300-320`；`driver.py:193-204` |
| 16 | 从 OC 移除这台电脑 | 客户端 → 服务器 → 托管程序 | 人点「从 OC 移除这台电脑」并确认 | 停止（同 15）→ `POST /v1/work/machines/remove` 删 presence → 按返回的标签逐个 `DELETE` 凭据（路径有误且错误被吞，见 F2）→ 托管程序 `{action:"disable"}` 清空本机凭据并把 `oc_url` 置空 | `hosting.cjs:334-349`；`main.cjs:378-383`；`hosting.py:121-125`；`leases.py:1255-1282` |
| 17 | 应用启动恢复 | 客户端 | 应用启动；连接变化后 | 读状态；若意图开启、当前已登录且连接的正是登记的那个 OC → 启动常驻进程 | `hosting.cjs:409-417`；`main.cjs:1103-1104, 261, 330` |
| 18 | 换了 OC 或退出登录 | 客户端 | 连接地址变化 / 登出 | 若正在托管且对象不再匹配 → 意图置关闭并停止 | `hosting.cjs:420-428` |
| 19 | 关窗 / 退出 | 客户端 | 关窗口；退出应用 | 托管运行中关窗 → 应用留在托盘继续托管；真正退出 → 先停止托管交回任务 | `main.cjs:648-657, 858` |
| 20 | 添加/移除项目文件夹 | 客户端 → 托管程序 | 面板选项目并点添加 | 主进程弹系统文件夹选择框 → `{action:"project-add"}`；拒绝磁盘根目录和主目录。只改本机 `config.json`，**不通知 OC**（OC 要等下次登记才知道 `projects` 变了，最长 10 分钟，除非重启） | `main.cjs:1034-1042`；`hosting.cjs:351-370`；`config.py:197-206` |
| 21 | 改设置（并发 / 完全放开 / 允许的 Agent） | 客户端 → 托管程序 | 面板操作 | 写 `config.json`；正在运行则重启常驻进程使之生效（在手任务会被交回） | `hosting.cjs:372-396`；`hosting.py:142-163` |
| 22 | 检测本机 Agent | 客户端 → 托管程序 → 本机引擎 | 面板点检测 | `{action:"agents"}`（180 秒超时，可能顺带把引擎启动起来）；返回 11 个种类各自 `ready/binary-missing/needs-auth/version-too-low/unavailable/unknown` | `hosting.cjs:399-406`；`hosting.py:66-84, 97-100` |
| 23 | 无桌面电脑安装 | 托管程序（独立安装，systemd / launchd 用户服务） | 人在网页点「生成安装命令」并到服务器终端粘贴 | 安装脚本带 `--oc <地址> --token <安装码>` → `oc-autopilot connect` → 同 3 的登记 → 装后台服务跑 `oc_autopilot run`（不带 `--owned`）。仓库内 `autopilot/install.sh` 已是「只报错退出」的空壳，真正安装器由 `deployment/official` 产出（**未核实其内容**） | `machines.tsx AddMachine`；`cli.py:52-103`；`service.py`；`autopilot/install.sh` |
| 24 | 不带安装码的兜底接入 | 托管程序 | `oc-autopilot connect <地址>` 无 `--token` | 设备授权：申请接入码 → 人在浏览器批准 → 粘贴授权码 → 换客户端凭据 → 用它 `POST /v1/account/hands` 发机器凭据 | `pairing.py:66-150` |
| 25 | 普通 Agent 接入（非托管，对照用） | Agent 自己 + 服务器 | 人把 MCP 地址加给 Agent 并在浏览器同意一次 | 产生 `oauth_mcp` 凭据 → 名单出现「未登记」行；Agent 调 `register-agent` 后变已登记。服务器没有任何后台过程参与，也不会去探测 Agent 在不在线 | `agent-connections.tsx`；`query/views/dispatch.ts:122-140`；`leases.py:1087-1121` |

---

### T5 发现

**F1 盘点动作的后半段在默认安装里做不成。** `agent/inventory` 要求把定时任务记到 `resident/automations/definitions`（`oc_app/capabilities/agent/actions/inventory.md:13-14`）。但 Resident 的 Provider 只来自环境变量 `OC_RESIDENT_REPORTED_PROVIDERS_JSON`（`modules/resident/adapters/configuration.py:19`），默认是 `[]`（`oc_app/runtime/compose.yaml:48`、`ops/compose/stack.yml:193`），原生部署和桌面客户端不设置它；`report_*` 第一步 `_require_reported` → `_registration` 直接抛「Resident provider not found」（`application/service.py:144-150, 180-185`）。结果：三张页面（外部 Agent、定时、系统页的连接）加 23 个 MCP 节点、10 条 HTTP 路由、一张表，在普通用户那里恒为空。另外上报权限按「账号」绑定而不是按「哪个 Agent」绑定；单人单账号下它区分不了是哪一个 Agent 报的（调用者 principal 与 Agent 凭据的对应关系未核实）。

**F2 移除托管电脑时吊销凭据的路径写错。** 服务器只认 `DELETE /v1/account/hands/{label}`（`http_api/account.py:428-436`，直接取前缀后的全部作为 label）或 `/v1/account/credentials/{kind}/{label}`。`frontend/workspace/src/query/agent.api.ts:25` 和 `frontend/client/host/main.cjs:381` 调的是 `/v1/account/hands/hand/<label>`，label 被当成 `hand/<label>` → 查无此凭据 → 404。网页端会提示「部分访问授权未能撤销」，客户端端 `.catch(() => {})` 直接吞掉。后果：机器从名单消失，但它的 MCP 凭据仍然有效，并且会作为一条「未登记」Agent 重新出现在名单里（因为对象 3 就是从未吊销凭据推出来的）。（按代码推断，未实际运行验证。）

**F3 「一个 Agent」没有单一身份，同一份事实在四处出现。** 名单行由凭据（Account）+ presence（Work）拼成，键是 sha256(principal, client_id, 种类[, 机器])：同一把凭据报两个种类就是两行；换一把凭据就是新的一行，旧 presence 行永远留着——普通 Agent 的 presence **没有删除途径**（唯一的 `delete_presence` 调用在 `leases.py:1274`，只删带 machine 的）。同一批 Agent 又分别显示在：「Agent 与连接」（`agent-connections.tsx`，读 dispatch）、「外部 Agent」（`provider-surface.tsx`，读 resident）、系统页「程序访问」（`system-surface.tsx:195`，读 `/v1/account/hands`）、「托管中的电脑」（`machines.tsx`，读 dispatch.machines）、客户端引导页的已接入计数（`ConnectionApplication.tsx:255`）。`agent` 角色自己的说明也承认它「不持有数据，只指路」（`capabilities/agent/role.py:3-7`）。

**F4 「定时任务」有两套互不相通的记录。** (a) Agent 自报的 `oc_resident_report kind=definition`，显示在「定时」页（`schedules-surface.tsx`）；(b) 托管程序本机 `config.json` 的 `schedules`，随 `register-agent` 塞进 presence 的 `schedules` 字段（`leases.py:1290-1310`），显示在机器卡片上。(b) 只能用命令行配，客户端面板没有入口。

**F5 同步绑定是空转的。** `put_binding` 只接受 `upload` 选择器和 `manual` 触发（`modules/reconciliation/application/service.py:362-369`）；用绑定发起运行时不带上传内容，`_collect_upload` 必然抛「upload selector requires request-scoped content」（`service.py:448-449`），运行落到 `failed_retriable`。于是 `reconcile_binding` 表、`POST /v1/reconciliation/binding`、`/binding/trigger`（无前端调用、无 MCP Tool）、MCP `put-sync-binding`、`list-sync-bindings`、`set-sync-binding-state`、页面上的暂停/撤销按钮，都服务于一个建得出来但用不了的对象。角色说明第 7 条说「已有绑定只能列出、暂停、撤销」（`capabilities/reconciliation/role.py:140`），与 `put-sync-binding` 的存在自相矛盾。

**F6 知识同步里的其它残留。**
- 状态 `needs_rebase` 只在类型里（`domain/model.py:171`），没有任何代码写它。
- `request_changes` 决定对上传来源恒拒绝（`service.py:237-241`），而上传是唯一来源；却仍在 `allowed_decisions` 里发给调用方（`service.py:208`）。
- 排程落点已退役但到处都在：`ScheduleCandidatePolicy`、`create_schedule`、owner `schedule`（`domain/model.py:96, 110, 137, 139`），后端新请求一律报 `schedule-retired`（`service.py:66-71, 733-735`）；前端表单仍有「创建定时任务 / Cron」并会发送 `schedule_candidate`（`frontend/workspace/src/surfaces/agent/agent-knowledge.tsx:109-112, 145, 158-160, 189`）→ 勾了就必然失败。
- `list-sources` 描述写「List Coverage…」，实际不返回覆盖记录；`agents`、`sources` 恒为空，`agent_ref`、`limit` 被忽略（`service.py:98-117`）。`reconcile_coverage` 没有任何读接口。
- `ReconcileScope.max_sessions` 无人读取；选择器的 `session`、`agent`、`all` 三种 kind 定义了但一律被拒（`service.py:162-163`）。
- 覆盖记录以「整份上传内容的哈希」为来源键（`service.py:160, 454-457`），所以「只处理新内容」只在重传一模一样的内容时生效，稍有不同就是全新来源。
- 同步的变更事件发在 `work` 域而不是自己的域（`service.py:91-92`）。
- 默认 Team 草稿的项目名写死 `one-creator`（`domain/model.py:93`、`service.py:729`、前端 `agent-knowledge.tsx:156`）。

**F7 Resident 里的其它残留。**
- `oc_resident_reporter_binding` 表永远为空：写入方法 `bind()`（`adapters/reports.py:73`）无调用方。
- `runs/get-output` + `GET /v1/resident/automation-run-output` + 前端输出查询（`schedules-surface.tsx:90`）：后端恒返回「不支持」（`adapters/reported.py:102-104`），上报里的 `output_available` 写死 false（`application/service.py:467`）。
- 「受管 Provider」分支（`service.py:148-149`）没有任何实现类；`control_mode` 只有 `agent-reported` 一种。
- `domain/model.py:28, 33, 40` 的 `normalized_provider_state`、`normalized_connection_state`、`bounded_text` 无调用方。
- `capabilities/resident/domain.yaml:10` 声明数据来源含 `api://information.connections`，服务代码并不读它。
- 上报是只追加、要求 sequence 连续递增、还要调用方自己算 `evidence_digest` 和 `idempotency_key`：对「记一条定时任务」来说，一个写 Tool 有 7–11 个必填参数。
- 没有任何删除：Agent 删了定时任务，OC 里只能再报一条状态变化，记录永远留在列表里。
- 读接口不按调用者过滤（单人场景无碍，但与同步「只看自己的」不一致）。

**F8 唤醒阶梯的残留。** `WAKE_LEVELS=("resident","human")` 与把旧值折叠成 `human` 的 `wake_level()`（`modules/work/policies/task_lease.py:32, 137-145`）；`reachability` 实际只是一个布尔值却返回 4 个字段；常量仍叫 `SPRITE_ONLINE_SECONDS`（`leases.py:54`，Sprite 是托管的旧名）；`integrations/desktop-agents/README.md:33-47` 仍在讲 `provider/heartbeat/human` 三种唤醒、`OC_WORK_PULL_DISPATCH`、以及不存在的文件 `hands/adapters/entrypoints.json`；`autopilot/oc_autopilot/oc.py:230` 向 `register-agent` 多传一个 `detail` 参数，而 Tool 签名里没有它（`capabilities/work/claim.py:17-20`；是否被拒绝未核实）。

**F9 未登记行的 `connected_at` 恒为空。** `_connected_only` 读 `row.get("connected_at")`（`leases.py:1118`），但来源 `_agent_connections` 只给 `client_id/label/agent/last_seen_at`（`bootstrap/services.py:795-797`）。同处还丢弃了来源里的 `agent`（凭据的 engine），未登记行种类固定写成 `mcp`。

**F10 Omnigent / Prefect / 旧安装器的残留。**
- 表：`hand_host_link`（`bootstrap/retired_schemas.py:21-31`）、`oc_assistant_session_binding`、`oc_schedule_authority/ownership`（同文件）；`task_session_binding`、`automation_attempt_binding` 先建（`platform/persistence/object_db.py:209, 233, 387-388`）后删（`modules/automation/adapters/sql_repository.py:51-65`）。
- `desktop/runtime.py` 仍有 `connect-agent`、`join`、`disconnect` 三个动作及 `agents` 状态字段（`:44-47, 575-604, 1055-1094`）和丢弃旧 Omnigent 键的兼容代码（`:795-799`）；Electron 白名单不含它们（`frontend/client/host/lib/policy.cjs:5-9`），应用内触发不到（无界面安装器是否还用，未核实）。
- `hands/adapters/catalog.py:35` 仍给每个种类生成 `oc enroll --agent …` 命令；`autopilot/install.sh` 是只会报错退出的空壳；`hands/control`、`hands/providers`、`hands/task_sessions` 目录里只剩 `__pycache__`（未入库）；`hands/remote_access/`（happy、bridges）是 docker compose 文件，与「不用 Docker」的现状不符（是否仍被引用未核实）。
- `oc_app/platform/local_tools/` 只有一行文档字符串的 `__init__.py`，无任何引用。
- Omnigent 并没有离开产品：它作为托管程序的本机引擎被固定版本带着（`autopilot/omnigent/upstream.json`，0.14.0 + 2 个补丁），只是从服务器侧移到了托管电脑侧。

**F11 同一个词多种意思。**
- `resident`：① Resident 模块（外部 Agent 平台的上报）；② 唤醒级别 `resident` = 托管；③ 自动化中控被称为 resident Agent（`capabilities/automation/router.py:1`、`bootstrap/authentication.py:55`）；④ `GET /v1/operations/resident-status` 指部署单元。
- `machine://`：① 基础设施机器声明（YAML）；② 托管电脑（presence，名字取自主机名，`autopilot/oc_autopilot/config.py:87-88, 151-153`）；③ 账号设备（`oc_account_device.machine_ref`）；④ 项目工作区绑定（`modules/project/domain/workspace.py:33`）。四者互不校验；`infrastructure/machines/list` 列不出任何一台托管电脑。
- `hands` / `hand`：凭据种类（`kind=hand`）、Agent 种类目录（`hands/`）、Team 的 Hand、路由名 `/v1/account/hands`（实际返回全部凭据种类）。前端自己注释为「legacy OC API credentials」（`frontend/workspace/src/query/views/routes.ts:189`）。
- 托管有四个名字：托管 / hosting、OC Autopilot / 自动驾驶、Sprite、`wake=resident`、`runner="autopilot"`。

**F12 托管的状态分散在三处且不同步。** 本机 `config.json`（项目映射、并发、允许的 Agent）是唯一权威；OC 侧只在每 600 秒一次的 `register-agent` 里收到快照；面板显示的是客户端主进程缓存的最近一次 `status` 回答。改完项目映射后 OC 最长 10 分钟才知道（`driver.py:39 REGISTER_EVERY`、`cli.py:123` 的提示文字也这样说）。一台机器上每个就绪的 Agent 种类各有一条 presence 行，却共用同一把机器凭据。

**F13 厂商通知适配器实际未接线。** `integrations/agent_adapters/`（WorkBuddy、Grok Bot、DuMate、QwenWork）只有在运维同时设置 `OC_AGENT_NOTIFICATION_PLUGIN` 和 `OC_AGENT_NOTIFICATION_ROUTES` 时才加载（`modules/notifications/adapters/agent_plugins.py:16-21`）；仓库内没有任何部署配置设置它们，`routes_from_file` 的唯一引用在测试脚本里。`QwenWorkHookAdapter` 连投递方法都没有，只有一个渲染函数（`integrations/agent_adapters/providers.py:149-164`）。

**F14 基础设施机器声明对产品用户没有意义。** core 档的 5 台机器是开发者自己的环境（`substrate/machines/adapters/declaration_data/core/machines.yaml`），personal 档只有 1 条固定的 `personal-instance` 且 `platform` 写死 `linux`；3 个 MCP Tool + 1 条 HTTP 路由，无任何前端调用。

---
