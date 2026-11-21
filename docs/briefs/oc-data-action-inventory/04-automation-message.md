## 4. 自动化与消息（Automation / Message / Information）

说明
- 本文全部取自代码（`oc_app/`、`frontend/`、少量 `deployment/`、`ops/`、`storage/`、`integrations/` 用于确认谁在启动什么），不取自文档。只读，未运行测试或服务。
- 「预计频次」一列全部是按操作性质做的**估计**，不是测量值；下文不再逐格标注。
- 「未核实」表示没有读到足以下结论的代码。
- 路径省略前缀 `/home/kexing/one-creator/`。
- 一个贯穿全文的事实：原生运行时 `deployment/native/services.py:96-157` 只启动 `oc-app` 一个进程（公网形态再加一个 `edge`），环境变量里与本范围有关的只有 `OC_MESSAGE_RECIPIENT_REF=principal://owner`（:92）。下文凡写「原生运行时未启动 / 未配置」均以此为据。

---

### T1 数据对象表

| # | 对象 | 存放位置 | 关键字段与状态取值 | 含义 | 产生途径 | 更新与删除途径 | 谁读它 | 是否仍在用 | 预计频次 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 中控席位 seat | 表 `automation_seat`（每人一行，主键 `principal_ref`）`oc_app/modules/automation/adapters/sql_repository.py:14-22` | `client_id`、`label`、`agent`、`state` ∈ {`on`,`paused`}、`last_check_in_at`、`last_wake_at`、`revision`、`created_at`、`updated_at`（`domain/model.py:197-216`） | 这个人指定哪一个 Agent 连接当「中控」，以及它是开着还是暂停 | HTTP `POST /v1/automation/seat`（人在 自动化›中控 页选择）`application/service.py:278` | 改状态 `POST /v1/automation/seat/state`（:291）；中控自己 `check-in` 更新 `last_check_in_at`（:376）；`RouterWakeGate` 写 `last_wake_at`（`application/wake.py:36`）；删除 `POST /v1/automation/seat/remove`（:304，物理删行） | `overview`、所有 router Tool 的身份校验 `_router()`（:70）、`RouterCeilingVerifier`（`oc_app/bootstrap/authentication.py:78-91`，每次 Agent 请求都查）、`RouterWakeGate` | 活跃 | 写：设置/暂停 每人几次/月；check-in 每几分钟一次（若中控自己定时）；读：每个 Agent 请求一次 |
| 2 | 席位健康（派生） | 不落库，`seat_health()` `domain/model.py:219-230` | `none`（没设）/ `paused` / `waiting`（设了但从未 check-in）/ `on`（30 分钟内 check-in 过）/ `absent`（超过 30 分钟），阈值 `SEAT_LIVENESS_SECONDS=1800`（:30） | 中控现在算不算在岗 | 读时计算 | — | `overview.health`、`waiting_on` 计算（只有 `on` 才把事情先交给中控） | 活跃 | 每次读 attention/overview |
| 3 | 中控定义 definition（带版本） | 表 `automation_definition`（主键 `principal_ref`+`version`，只增不改）`sql_repository.py:24-31`；版本 0 是默认值，不落库（`default_definition` `model.py:148`） | `direction`(≤4000字)、`talk`(≤2000)、`notes`(≤4000)、`autonomy` ∈ {`relay`,`ask`,`auto`}、`types[]`、`version`、`previous`、`saved_at`、`saved_by`、`digest` | 人写给中控的「工作说明书」：方向、怎么跟我说话、备注、放权程度、消息分类 | `POST /v1/automation/definition`（`service.py:324`，带 `base_version` 乐观锁，内容没变则不新增）；`POST /v1/automation/definition/restore`（:345，把旧版本内容另存为新版本） | 无更新、无删除，只追加新版本 | 人：`GET /v1/automation/overview`、`/definition`、`/definitions`；中控：`automation/router/definition`、`check-in`（返回版本号与 autonomy）；`_enrich` 用它给每条消息归类 | 活跃 | 写：每人几次/月；读：每次 attention |
| 4 | 消息分类 type（定义内嵌） | `automation_definition.doc.types[]`；内置 7 类见 `model.py:45-66` | 每类：`id`、`name`、`when`、`sources[]`（哪些 message_type 自动归入）、`handling` ∈ {`record`,`tell`,`ask`,`auto`}、`project`。内置：`waiting` 等我回答(tell)、`blocked` 执行受阻(tell)、`progress` 任务动态(record)、`change` 资料变更(record)、`alert` 系统告警(tell)、`external` 外部消息(tell)、`unclassified` 未分类(tell，不可删 :142-144) | 把到达的消息归成几类，并规定每类「只记录 / 告诉我 / 问我 / 自动办」 | 随定义保存；最多 40 类，一个 source 只能属于一类（:110、:130） | 随定义新版本 | `type_for`（按 source 自动归类 :179）、`type_by_id`（按中控决定里的 type 归类 :191） | 活跃。但服务端只识别两种取值：`record`（`waiting_on` 直接判 done，:287）和 `auto`（允许中控自主开工，`service.py:465`）；`tell` 与 `ask` 在服务端无任何区别 | 同 #3 |
| 5 | 决定记录 decision | 表 `automation_decision`（主键 `decision_id`=`dec_`+内容摘要 24 位）`sql_repository.py:33-47` | `message_ref`(可空)、`task_ref`(可空)、`outcome` ∈ {`relay`,`open_work`,`attach`,`record`,`ignore`}、`type`、`note`(≤200)、`confirm` ∈ {``,`pending`,`confirmed`}、`strength` ∈ {`explicit`,`inferred`}、`quote`(≤1000，explicit 必填)、`actor.kind` ∈ {`router`,`agent`,`person`}、`definition_version`、`created_at`（`model.py:234-271`） | 中控对一条消息/一个任务做了什么、凭什么（引用人的原话） | MCP `automation/router/decide`（批量 1–50 条，`service.py:422`）；`open-work`（:495，outcome=open_work）；`relay-answer`、`control`（各自写一条 outcome=attach、无 message_ref 的记录 :568） | 仅 `POST /v1/automation/work/confirm` 改它：同意→`confirm=confirmed`；拒绝→`confirm=""`、`outcome=ignore`（:354-373）。无删除 | `_enrich`（取每条消息最新一条决定算 waiting_on）、`GET /v1/automation/message`（完整经过）、`GET /v1/automation/task-origin`、`recall`、`count_work_since`（日限额 50，`model.py:34`） | 活跃（前提是有人设了中控；没设则此表恒空） | 有中控时：每条非紧急消息约 1 条 |
| 6 | 消息 Message | 表 `message`（主键 `message_id`=`msg_`+sha256(producer,source_event_key) 24 位；`UNIQUE(producer_id, source_event_key)`）`oc_app/modules/message/adapters/migrations.py:15-37` | `recipient_ref`、`producer_id`、`source_event_key`、`message_type`（13 种，见 T1b）、`kind` ∈ {`action_required`,`update`}、`priority` ∈ {`urgent`,`high`,`normal`,`low`}、`completion_policy` ∈ {`source`,`acknowledge`}、`state` ∈ {`open`,`resolved`,`withdrawn`}、`summary`(≤240)、`instruction`(≤1000)、`subject_refs[]`(≤8)、`evidence_refs[]`(≤8)、`occurred_at`、`received_at`、`resolved_at`、`withdrawn_at`、`withdraw_reason`、`revision`、`payload_digest`；整条 ≤16 KiB（`domain/model.py:106-141`）。kind/priority/completion_policy 不由调用方传，由类型目录决定（`domain/catalog.py:21-63`） | 「这个人该知道或该处理的一件事」；只带摘要和指向别处的引用，不带正文 | 只能由代码里登记过的 producer 写：`MessageApplication.publish`（`application/service.py:49`）。没有任何 MCP Tool 能发消息；HTTP 只有一条内部路由 `POST /internal/v1/message-commands/idea-top3`。全部 producer 见 T1b | 由来源关闭：`resolve`/`withdraw`（:64-89，只有同一 producer 能关）；由人确认关闭：`acknowledge`（仅 `completion_policy=acknowledge`，同一事务里把 state 改成 `resolved`，`adapters/objectdb_repository.py:235-250`）；迁移 `message.v2` 把已退役的 notebook 消息批量 withdraw（`migrations.py:259-272`）。无物理删除 | `/v1/attention`、`/v1/automation/*`（经 `_open_messages`）、`/v1/messages*`、MCP `automation/list-messages`/`get-message`、router 的 `inbox`/`recall`、各 producer 的 `open_for`/`open`（防重复） | 活跃 | 见 T1b；总体 每人每天 几条到几十条 |
| 7 | 处置 disposition | 表 `message_disposition`（主键 `message_id`+`principal_ref`）`migrations.py:39-51` | `read_at`、`snoozed_until`、`acknowledged_at`、`updated_at`、`revision` | 这个人对一条消息做过的标记：已读 / 稍后提醒 / 已确认 | `mark_read`、`snooze`、`acknowledge`（HTTP `/v1/messages/{id}/{read\|snooze\|acknowledge}`、MCP 同名 Tool、`mark_seen` 内部调用）`objectdb_repository.py:184-283` | 同上三种操作累加；带 `expected_revision` 乐观锁；无删除 | 所有消息读取都 LEFT JOIN 它（:167-170） | 活跃 | 每条被人看过的消息 1–2 次 |
| 8 | 有效处置（派生） | 不落库，`effective_disposition()` `domain/model.py:161-169` | `unread` / `read` / `snoozed`（`snoozed_until` 还在未来）/ `acknowledged` | 这条消息现在对这个人算什么状态 | 读时计算；snooze 到期无需任何定时器 | — | 前端、`waiting_on`、`unseen` | 活跃 | 每次读 |
| 9 | 处置回执 receipt | 表 `message_command_receipt`（`UNIQUE(principal_ref, idempotency_key)`）`migrations.py:53-63` | `receipt_ref`、`operation` ∈ {`read`,`snooze`,`acknowledge`}、`request_digest`、`result_doc`（存整份结果用于重放） | 防止同一次点击被执行两次 | 每次处置操作写一行（`objectdb_repository.py:277-282`） | 无更新、无删除、无清理 | 只有同 key 重放时读（:201-210） | 活跃（纯技术对象，用户不可见；只增不减） | 与 #7 相同 |
| 10 | 在等谁 waiting_on（派生） | 不落库，`waiting_on()` `automation/domain/model.py:274-306` | `you` / `router` / `work` / `done`。规则按顺序：①消息非 open 或已 acknowledged→done；②`update` 且类型 handling=`record`→done；③有决定：`confirm=pending`→you；outcome 为 open_work/attach 且任务未关→work；`action_required`→you；outcome=`relay`→已读则 done 否则 you；其余→done；④无决定：`update` 且已读→done；席位健康=`on` 且优先级非 `urgent` 且到达不足 10 分钟（`ROUTER_GRACE_SECONDS=600`）→router；否则→you | 每条消息此刻「等你 / 等中控 / 等任务跑完 / 没事了」，且只有一个答案 | 读时计算；10 分钟宽限靠读时比较时间，没有定时器 | — | `/v1/attention`、`/v1/automation/messages`（filter）、router `inbox`（只给 `router` 的）、`check-in`/`status` 计数 | 活跃 | 每次读 |
| 11 | 未看过的改动 unseen（派生） | 不落库，`service.py:138-139` | 布尔：消息 open 且 kind=`update` 且 `unread` 且 `waiting_on=done` | 「Agent 在这里改过东西，你还没看」的小圆点 | 读时计算 | 靠 `POST /v1/automation/seen`（把同 subject 的消息标已读或确认，:246-264）或来源自己 resolve | `/v1/attention.modules[*].unseen`、导航圆点 `frontend/workspace/src/app/navigation/ApplicationNavigation.tsx:26` | 活跃 | 每次读 |
| 12 | 关注视图 attention（派生） | 不落库，`service.py:166-176`，schema `oc.attention/1` | `items[]`（waiting_on=you 的前 100 条）、`waiting`（总数）、`modules{project,work,team,system,automation}.{waiting,unseen}` | 铃铛里的数字和列表、五个模块上的圆点 | 每次请求全量重算：取最多 600 条 open 消息（`_open_messages` :98-107，含已 snooze 的）→逐条归类→计数 | — | 铃铛 `AttentionBell.tsx:18`、导航、手机首页 `MobileMessagesSurface.tsx:21`、`useSeen` | 活跃 | 高：每个打开的客户端 SSE 推一次就重读一次；SSE 断开时每 15 秒轮询（`frontend/workspace/src/query/hub.queries.ts:6`） |
| 13 | 自动化总览（派生） | 不落库，`service.py:178-191`，schema `oc.automation-overview/1` | `seat`、`health`、`definition`、`counts{you,router,work,unseen}`、`modules`、`candidates[]`（可选作中控的连接：来自账号凭据 + 派发状态里的 agents，:193-221）、`sentence`（固定一句「请用 OC 的 automation/router 开始替我值守。」） | 自动化页面一次要的全部信息 | 读时计算 | — | `router-surface.tsx:124`、`messages-surface.tsx:84` | 活跃 | 打开自动化页时 |
| 14 | 推送订阅 subscription | 表 `notification_subscription` `oc_app/platform/persistence/object_db.py:338-361` | `subscription_id`(`nsub_`+32 hex)、`principal_id`、`endpoint`、`endpoint_digest`(唯一)、`p256dh`、`auth_secret`、`enabled`、`minimum_severity` ∈ {`high`,`critical`}（`modules/notifications/domain/__init__.py:3`）、`quiet_start`/`quiet_end`(HH:MM，默认 22:00–08:00)、`timezone`、`target_path` ∈ {`/`,`/m`}、`last_success_at`、`last_failure_at` | 一台浏览器/手机同意接收系统推送的登记 | `POST /v1/notifications/subscriptions`（`application/service.py:190`，同 endpoint 重复提交=更新） | `PATCH /v1/notifications/subscriptions/{id}`；`DELETE …/{id}`（物理删）；投递后写成功/失败时间；推送服务回 404/410 自动 `enabled=0`（`adapters/push.py:110-122`、`service.py:123-125`） | `NotificationPublisher.publish`（每条新消息扫全表 enabled 行，`service.py:139`）、设置界面 | 代码活跃；**原生运行时未配置**（没有 `OC_WEB_PUSH_VAPID_*`，`capabilities().configured=false`，`publish` 第一行就返回，:133）。只有带 `.env` 的旧部署能用 | 订阅：每设备一次；投递：未配置时为 0 |
| 15 | Agent 唤醒路由（配置，不落库） | 外部文件，由 `OC_AGENT_NOTIFICATION_PLUGIN` + `OC_AGENT_NOTIFICATION_ROUTES` 指定（`modules/notifications/adapters/agent_plugins.py:16-37`）；实现在 `integrations/agent_adapters/routes.py`（provider：`workbuddy`、`grok-bot`、`du-mate`） | 每条路由：`route_id`、`principal_ref`、`provider`、`minimum_priority`（默认 `high`）、`deliver` | 新消息到达时，往某个外部 Agent 的通道「敲一下门」 | 运维手工放配置文件 | 改文件重启 | `AgentNotificationPublisher.publish`（`application/agent_delivery.py:135-155`） | 代码存在；**原生运行时未配置**（两个环境变量都没有→空路由表，:21）。因此原生形态下 OC 不会主动叫任何 Agent | 0（未配置时） |
| 16 | Agent 唤醒事件（瞬时） | 不落库，`AgentNotificationEvent` `agent_delivery.py:28-74` | `notification_id`(`ntf_`+32 hex)、`event_type` 固定 `oc.message.available`、`message_ref`、`priority`、固定英文 `instruction`、`reply{read_tool, disposition_tools, router_tool}`；回执 `state` ∈ {`provider-accepted`,`queued-next-activity`,`rejected`,`unknown`} | 敲门的内容：只说「有一条消息」，不带消息正文 | 每条新消息 × 每条匹配路由 | — | 外部 provider | 同 #15 | 0（未配置时） |
| 17 | 信息事件 information event | 表 `information_event` `object_db.py:320-334` | `event_id`(`info_`+sha256(source,source_event_id) 24 位)、`source`、`source_event_id`、`kind`(默认 `message`)、`stage` ∈ {`received`,`enriched`,`triaged`,`actioned`,`delivered`,`archived`,`failed`}、`priority` ∈ {`p0`,`p1`,`p2`,`p3`}（默认 p2）、`payload`(≤2MB)、`thread_ref`、`enrichment`、`triage{decision ∈ reply/route/digest/archive/discard, summary, action_ref}`、`delivery{delivery_id,state,receipt_ref,error}`、`history[]`、`handled_by` 固定 `info-interaction-officer`（`modules/information/domain/model.py:9-56`；合法流转 :11-19） | 从外部渠道（如飞书）进来的一条东西，以及它被处理到哪一步 | MCP `information/ingest-event` 或 `POST /v1/information/events`（`application/service.py:117`）。OC 自己不去外部拉取，必须有外部「Information processor」Agent 调进来 | `enrich`（:136）、`record_triage`（:147）、`queue_delivery`（:171）、`record_delivery`（:196）逐步推进 stage；以 `updated_at` 做乐观锁；无删除（archive 只是一个 stage） | MCP `information/list-events`/`get-event`、HTTP 同义路由、`recall` 的引用校验（`bootstrap/services.py:944`） | **疑似残留**：前端没有任何地方调用 `/v1/information/*`（见 T3）；组合根里 `processor=None` 写死（`bootstrap/services.py:417`），总览永远返回「External Information processor is not connected」（`service.py:64-67`）；唯一调用方是 `e2e/system/information_turn.py` | 没有外部 processor 时为 0 |
| 18 | 外发队列 outbox | 表 `oc_outbox` `oc_app/platform/messaging/sqlite_store.py:17-28`（+`lease_token` 列 :53） | `message_id`(=`delivery_`+摘要)、`topic`(`information.delivery.{channel}`)、`payload_json`、`attempts`、`state` ∈ {`pending`,`claimed`,`sent`}、`claimed_by`、`claimed_at`、`sent_at`、`last_error` | 等着发到外部渠道的回复 | 只有一个写入方：`queue_delivery`→`ContentOutgressApplication.queue`（`modules/information/application/delivery.py:15-51`），与事件状态同一事务 | `OutboxWorker` claim→`mark_sent` 或 `release`（attempts+1）；claim 超 5 分钟被下一次 claim 收回（`sqlite_store.py:102-105`）；无删除 | 仅 `OutboxWorker`（`platform/messaging/worker.py`） | **残留倾向**：消费它的进程 `oc_app.hosts.workers.information_delivery` 只在 `oc_app/runtime/compose.yaml:79-86`（容器）和 `e2e/system/stack.mjs:643` 里启动，原生运行时不启动→原生形态下入队后永远是 `pending` | 0（原生） |
| 19 | 收件去重 inbox | 表 `oc_inbox` `sqlite_store.py:31-37` | `consumer`、`message_id`、`payload_hash`、`received_at` | 「这条我处理过了」的去重表 | `SqliteMessageStore.record()`（:160） | 无 | 无 | **死对象**：`record()` 在产品代码里没有调用方，只有 `storage/storage-ops/selftest_relational.py:470`、`selftest_transactions.py:281` 两个自测用 | 0 |
| 20 | 信息连接目录（静态） | 文件 `oc_app/modules/information/declaration_data/topology.yaml`；读取 `adapters/connection_catalog.py` | `capabilities[5]`（transport-intake、officer-triage、content-enrichment、cross-domain-action、reliable-delivery）、`connections[2]`（oc-app、lark-outgress），派生 `state` ∈ {`available`,`unavailable`,`connected`,`declared`} | 一张「信息能力与连接」的说明清单 | 随代码发布 | 改文件 | 仅 `GET /v1/information/connections`（`service.py:86-115`） | **残留**：该路由无前端调用；前端「系统›集成」页名叫 InformationConnections 但实际读的是 `/v1/resident/providers` 与 `/v1/resident/connections`（`frontend/workspace/src/query/information.queries.ts:5-9`、`query/views/routes.ts:62-68`） | 0 |
| 21 | 资源变更通知（瞬时） | 进程内存，`ResourceChange` `oc_app/platform/resource_changes.py:90-103`；不落库、不留历史 | `resource` ∈ {`message`,`work`,`project`,`space`,`team`,`account`,`information`,`resident`,`automation`,`system`}（:32-45）、`resource_id`、`ordinal`、`scope` | 「某样东西刚被改了」，让打开着的页面刷新 | 各模块写入成功后 `emit_change`（`oc_app/platform/change_emission.py:11-25`；`changed=False`/`deduped`/`replayed`/`ok=False` 时不发） | 订阅队列满 128 条即要求客户端全量重读（:188、:280-282） | SSE `/v1/changes`（`oc_app/http_api/changes.py`）；同步观察者 `AgentChangeNotices` | 活跃 | 高：每次写入一次 |
| 22 | 引导动作 automation/review | 代码常量 `oc_app/capabilities/automation/actions.py:4-13`，经 `GET /v1/actions` 暴露 | `title`=审阅、`sentence`=「请用 OC 的 automation/review 带我过一遍等我处理的事。」、`uses`=5 个消息 Tool | 一个可复制的句子，让 Agent 带人逐条过待办 | 随代码发布 | — | 前端动作按钮（范围外，未核实具体组件） | 活跃 | 每人每天 0–几次 |
| 23 | 消息处置的审计回执 | 审计模块的 `record` 表（范围外），由 `bootstrap/services.py:853-865` 投影 | `receipt_id`=`message:`+摘要、`type`=`change`、`actor`、`target_refs`=[消息引用]、`evidence_refs`=[回执引用] | 人对消息做的每次标记在审计里留一行（只有元数据） | `MessageApplication._disposition` 成功且非重放时（`message/application/service.py:163-173`，失败静默） | — | 审计列表（范围外） | 活跃 | 与 #7 相同 |
| 24 | founder_signal（前身表） | 定义在 `oc_app/platform/persistence/legacy_message_migration.py:6-29`；迁移 `message.v1` 末尾 `DROP TABLE founder_signal`（`message/adapters/migrations.py:250`） | `signal_type`、`group_name`、`severity`、`blocking`、`state` | 消息功能的上一代表 | 无（运行代码不读不写，文件头注释 :3-5） | 已被迁移后丢弃 | 只有迁移与体检脚本 `message/adapters/migration_report.py`、CLI `oc_app/hosts/cli/message_migration_report.py` | **残留**：当前库里不存在此表；代码只为老库校验和而留 | 0 |
| 25 | message_cutover_intent / message_cutover_guard | 同一迁移内创建并在末尾 DROP（`migrations.py:7-13`、:65-131、:251-252） | 单行临时表 | 迁移过程中的临时护栏 | 迁移 | 迁移结束即丢弃 | 无 | **残留**：当前库里不存在；骨架里出现只因为建表语句在迁移 SQL 里 | 0 |
| 26 | 已退役的自动化表 | `automation_attempt_binding`、`task_session_binding`、`automation_runner`、`automation_lane`、`project_automation_policy`：建表语句仍在 `object_db.py:209-270` 并注册（:387-389），随后被 `retired.drop.v1` 删除（`automation/adapters/sql_repository.py:53-67`） | — | OC 曾经自己跑自动化时的表（Omnigent/Prefect 时代） | 无 | 建了再删 | 无（注释 :50-52） | **残留**：当前库里不存在；与现在的「自动化=中控」同名不同物 | 0 |

---

### T1b 消息类型表

目录是封闭的：`oc_app/modules/message/domain/catalog.py:21-63` 登记 13 种类型，每种绑定唯一 producer；类型不在目录里→`ValueError`，producer 不匹配→`PermissionError`（:71-77）。「发给谁」一列里的「部署指定的人」= 环境变量 `OC_MESSAGE_RECIPIENT_REF`（`bootstrap/message_integrations.py:18-34`；原生运行时固定为 `principal://owner`）。

| # | message_type | producer_id | 由哪段代码在什么事件时产生 | 发给谁 | kind / priority / completion_policy / 所属模块 | 默认归入的内置分类（handling） | 如何结束 | 用户看到的含义 | 现状 | 预计频次 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `work.dispatch.available` | `work.dispatch` | `LeaseMessages.available` `oc_app/modules/work/application/lease_messages.py:54-66`，由 `_refresh_attention`（`leases.py:311`）在某个项目（或无项目的任务）出现可领取任务时调用；每个范围同时只留一条 open | 部署指定的人 | update / normal / source / work | progress 任务动态（record） | 该范围没有可领任务时来源自动 resolve（`leases.py:313`） | 「项目 X 有 N 个任务等待 Agent 领取」。instruction 是写给 Agent 的英文（`WAKE_INSTRUCTION`，`policies/task_lease.py:60-63`） | 活跃 | 每个项目每次从「无可领」变「有可领」一次 |
| 2 | `work.dispatch.unclaimed` | `work.dispatch` | `LeaseMessages.unclaimed` `lease_messages.py:71-86`，由 `_escalate_unclaimed`（`leases.py:449-457`）在任务挂出超过 `unclaimed_seconds`（默认 1800 秒，`task_lease.py:71,93`）仍无人领时调用；触发者是进程内定时线程（见 T4-10）或人工 `POST /v1/work/dispatch/sweep` | 部署指定的人 | action_required / high / source / work | blocked 执行受阻（tell） | 任务被领走或不再挂出时 resolve（`leases.py:309`、:724） | 「Task #N 等待较久，仍没有 Agent 领取」 | 活跃 | 偶发；每个长期无人领的任务一次 |
| 3 | `work.lease.waiting` | `work.dispatch` | `LeaseMessages.waiting` `lease_messages.py:92-103`，Agent 在执行中提问时（`leases.py:892`） | 部署指定的人 | action_required / **urgent** / source / work | waiting 等我回答（tell） | 回答、关闭、收回时 resolve（`leases.py:401,494,946,971,1031,1082`） | 「Task #N 的执行正在等你回答」（不带问题原文，问题要到任务里看） | 活跃 | 每个任务 0–几次 |
| 4 | `work.lease.blocked` | `work.dispatch` | `LeaseMessages.blocked` `lease_messages.py:108-121`；三种原因：`expired` 多次无人完成（`leases.py:403`）、`released` 执行者报告无法继续（:973）、`revoked` 已被人工停止（:1032） | 部署指定的人 | action_required / high / source / work | blocked 执行受阻（tell） | 任务被重新领取或完成时 resolve（`leases.py:723`、:947） | 「Task #N 的执行已阻塞：…」 | 活跃 | 偶发 |
| 5 | `work.lease.completed` | `work.dispatch` | `LeaseMessages.completed` `lease_messages.py:126-136`，Agent 完成任务时（`leases.py:948`） | 部署指定的人 | update / normal / acknowledge / work | progress 任务动态（record） | 人确认；或人打开该任务时前端 `useSeen` 自动确认（`work-surface.tsx:266`） | 「Task #N 已由 Agent 完成」 | 活跃 | 每个由 Agent 完成的任务一次 |
| 6 | `project.knowledge-promotion.pending` | `project.knowledge-promotion` | `ProjectKnowledgeMessageProjection.pending` `oc_app/bootstrap/message_integrations.py:41-56`，任务知识提交待确认时（`oc_app/modules/project/application/knowledge_promotion.py:279-281`） | 部署指定的人 | action_required / high / source / project | waiting 等我回答（tell） | 批准或拒绝后来源 resolve（`knowledge_promotion.py:290-292`） | 「项目 X 有一条 Task 知识等待确认」 | 活跃 | 每条知识提炼一次 |
| 7 | `project.change` | `project.changes` | `AgentChangeNotices` `oc_app/bootstrap/change_notices.py:48-69`：监听资源变更，仅当写入方凭据是 `hand` 或 `oauth_mcp`（即 Agent）且资源是 `project://slug…`；同一项目已有 open 的就不再发 | 那个 Agent 所属的人（`principal://{subject}`） | update / low / acknowledge / project | change 资料变更（record） | 人打开该项目时前端 `useSeen` 自动确认（`space-surface.tsx:399`）；或手动确认 | 「项目「slug」里有 Agent 做的改动」（圆点；显示的是 slug，不是项目名） | 活跃 | 每个项目每次「看过之后又被 Agent 改」一次 |
| 8 | `team.change` | `team.changes` | 同上；整个团队区共用一个主体 `oc-app://team`（`change_notices.py:26,33-34`） | 同上 | update / low / acknowledge / team | change（record） | 人打开团队页时自动确认（`team-surface.tsx:21`） | 「团队里有 Agent 做的改动」 | 活跃 | 同上，全局一条 |
| 9 | `work.change` | `work.changes` | 同上；只认任务本身内容的改动（`scope.origin == "task"`，心跳与进度不算，:35-39） | 同上 | update / low / acknowledge / work | change（record） | 人打开该任务时自动确认（`work-surface.tsx:266`） | 「任务 #N 有 Agent 做的改动」 | 活跃 | 每个任务每次「看过之后又被 Agent 改」一次 |
| 10 | `operations.component.red` | `operations.health` | `OperationsMessages.reconcile_components` `oc_app/modules/operations/messages.py:14-54`，调用方是仓库外层脚本 `ops/observe/doctor.py:196-227`（宿主机每小时 cron，`ops/deploy/reconcile_host_cron.py:69`） | 唯一的活跃 owner（`doctor.py:209-213`，不是环境变量） | action_required / high / source / system | alert 系统告警（tell） | 下一次体检变绿/跳过或组件已不在声明里时 resolve | 「X 的运行健康检查为红」 | **原生运行时不产生**（没有 doctor cron）；只在旧宿主部署链里有 | 0（原生） |
| 11 | `operations.learning_observability.stale` | `operations.host-watchdog` | `LearningObservabilityMessages.reconcile` `oc_app/modules/operations/learning_messages.py:17-38`，经 CLI `python3 -m oc_app.hosts.cli.message_conditions learning --stale/--healthy`，由 `storage/storage-ops/learning_heartbeat.sh:42,51` 调用（宿主 cron；周期未核实） | 部署指定的人 | action_required / **urgent** / source / system | alert（tell） | 心跳恢复时 resolve | 「学习可观测性回执已陈旧或从未产生」 | **原生运行时不产生** | 0（原生） |
| 12 | `information.event.received` | `information.ingress` | `ApplicationServices._information_notice` `oc_app/bootstrap/services.py:753-769`，每条新入库的信息事件一次（`information/application/service.py:121-128`）；摘要取 payload 的 text/title/subject/url 前 160 字 | 调用 ingest 的那个身份（`self.caller().ref`） | update / normal / acknowledge / automation；`external=True` | external 外部消息（tell） | 人确认 | 「飞书：……」或「X 发来一条消息」 | 代码活跃；实际要有外部 processor 调 ingest 才会产生（见 T1-17） | 0（无 processor） |
| 13 | `idea_factory.daily_top3` | `idea_factory.daily` | HTTP `POST /internal/v1/message-commands/idea-top3`（`oc_app/http_api/message_commands.py:49-91`），调用方 `oc_app/hosts/workers/idea_top3.py`（需 `TOP3_URL`/`TOP3_KEY`/`OC_MESSAGE_PRODUCER_TOKEN`）；仓库里现存的定时入口 `hermes/instances/cron/system_jobs/scripts/idea-top3-message.sh` 指向 `hermes.mock_job` | 部署指定的人 | update / normal / acknowledge / automation；`external=True` | external（tell） | 人确认 | 「Idea Factory 2026-xx-xx 的 Top N 已发布」 | **原生运行时不产生**；是创始人个人工作流的专用通道，写死在产品消息目录里 | 0（原生） |

不在目录里、但代码中仍出现的消息类名字：

| 名字 | 出现位置 | 说明 |
|---|---|---|
| `automation.hitl.waiting`、`automation.attempt.blocked`、`automation.attempt.completed`、`automation.dispatch.unroutable`（producer `automation.prefect`） | `message/adapters/migrations.py:86-89` | 只在老库迁移白名单里；Prefect 已删除，目录里没有 |
| `notebook.inbox.backlog`（producer `notebook.metadata`） | `migrations.py:93`、:259-272 | Notebook 已下线，`message.v2` 把残留的 open 行批量 withdraw（原因 `producer-retired`） |
| `oc.message.available` | `notifications/application/agent_delivery.py:130` | 不是 Message 类型，是给外部 Agent 的「敲门」事件类型（T1-16） |
| `information.delivery.{channel}` | `information/application/delivery.py:33` | 不是 Message 类型，是外发队列 `oc_outbox.topic` |

---

### T2 MCP 节点表

身份规则：`automation/router/*` 的每个 Tool 都先过 `_router()`（`service.py:70-80`）——调用方必须是 Agent 凭据且 `client_id` 等于席位登记的那个，否则报「this connection is not the router」。反过来，被指定为中控的那个连接整条 MCP 只能看到 `automation` 这一棵（`ROUTER_SURFACE = ("automation",)`，`bootstrap/authentication.py:47,60-75`），够不到 project / work / team。

| ref | 类型 | 读写 | 实际做什么 | 读写哪些数据对象 | 副作用 | 触发时机 | 预计频次 | 等价 HTTP 路由 |
|---|---|---|---|---|---|---|---|---|
| `automation` | role | — | 容器；说明文字告诉 Agent「消息不是对话；先 get 再去它指向的任务/项目；已读/稍后/Tool 成功都不等于事情办完」（`capabilities/automation/role.py:15-23`） | — | — | Agent 进入该角色时 | — | — |
| `automation/router` | role | — | 中控的工作守则（`router.py:124-147`）：先 check-in 再读 definition，然后循环 inbox→decide；「能自己定时就每几分钟 check-in 一次；OC 从不带着内容来叫你」 | — | — | 人对 Agent 说「请用 OC 的 automation/router 开始替我值守。」 | — | — |
| `automation/router/check-in` | tool | 写 | 记「我在岗」，返回是否被暂停、定义版本、autonomy、四个计数、下一步提示（`service.py:376-393`） | 写 seat（`last_check_in_at`、`label`、`revision+1`）；读 definition、全部 open 消息、decision | 发 `automation` 资源变更；隐含效果：解除唤醒合并闸（T4-2）、把席位健康刷成 `on` | 中控 Agent 巡视（自己定时） | 每几分钟一次（若中控有定时能力） | 无 |
| `automation/router/inbox` | tool | 读 | 返回 `waiting_on=router` 的条目（默认 20，最多 50）：`message_ref`、`suggested_type`、`handling`、`kind`、`priority`、`summary`、`from_outside`、`instruction`(前 400 字)、`refs`(前 8 个)（`service.py:395-420`）；暂停时返回空 | 读 message、disposition、decision、definition、seat | 无 | 中控巡视 | 每次 check-in 后 | 无直接等价；人看同一批用 `GET /v1/automation/messages?filter=router` |
| `automation/router/decide` | tool | 写 | 批量（1–50）记录处理结果；`outcome` 只能是 relay/attach/record/ignore（open_work 被拒，:434-435）；`type` 必须是定义里存在的分类；每条先校验消息属于本人（:437） | 写 decision；读 message、definition | 发 `automation` 变更；间接改变这些消息的 waiting_on | 中控巡视 | 每批 inbox 一次 | 无 |
| `automation/router/open-work` | tool | 写 | 建一个任务并记一条 open_work 决定（`service.py:452-510`）。闸门：暂停时拒绝；`strength=inferred` 只有在定义 `autonomy=auto` 且来源消息的分类 `handling=auto` 时才允许；24 小时内最多 50 个；`acceptance` 必填；来源是外部内容且非自动→任务建成 `manual`、决定 `confirm=pending`，等人确认 | 写 work 任务（经 `work_api.create_task`）、decision；读 message、definition、decision 计数 | 发 `automation` 变更；建任务本身触发 Work 的变更与派发（可能产生 `work.dispatch.available`） | 人对中控说了一件要办的事；或定义允许时中控自主 | 每人每天 0–几次（上限 50） | 无（人自己建任务用 `POST /v1/work/tasks`，不留决定记录） |
| `automation/router/status` | tool | 读 | 汇总在跑的工作：每个被持有的任务的持有者、状态、未答问题、最近进度、静默秒数、`stalled`（active 且静默超过 3 倍汇报间隔）；各项目等待领取数；四个计数（`service.py:512-544`） | 读 work 派发状态、message、decision | 无 | 人问中控「进展如何」；中控巡视 | 每次 check-in 0–1 次 | 近似 `GET /v1/work/dispatch`（数据源相同，形状不同） |
| `automation/router/relay-answer` | tool | 写 | 把人的回答转给正在提问的 worker；`quote`（人的原话）必填（`service.py:546-557`） | 写 work 租约（`answer_question`）、decision（outcome=attach，note「转达了你的回答」） | 发 `automation` 变更；Work 侧会 resolve `work.lease.waiting` | 人回答了中控转述的问题 | 每个提问一次 | `POST /v1/work/lease/answer`（人直接答，不留决定记录） |
| `automation/router/control` | tool | 写 | 按人的话对任务执行 暂停/恢复/改向/停止；`quote` 必填（`service.py:559-566`；action 取值由 Work 校验，未在本范围核实） | 写 work 租约（`control_task`）、decision（outcome=attach） | 发 `automation` 变更；停止会使 Work 发 `work.lease.blocked`(revoked) | 人对中控下令 | 偶发 | `POST /v1/work/lease/control` |
| `automation/router/recall` | tool | 读 | 顺着一个引用看摘要和相邻引用（`service.py:584-613`）：`message://` 自己读；`work://`、`project://` 交给组合根的 reader（`bootstrap/services.py:575`）；其它 scheme 报错；字节预算 200–16000 | 读 message、decision、work 任务、project | 无 | 中控回答前核对事实 | 每次对话 0–几次 | 无 |
| `automation/router/definition` | tool | 读 | 返回定义的 version、autonomy、direction、talk、notes、各分类的 id/name/when/handling/project（不含 sources）（`service.py:615-622`） | 读 definition | 无 | 中控开工时、定义版本变化时 | 每次值守开始一次 | `GET /v1/automation/definition`（人用，返回完整定义） |
| `automation/review` | skill（引导动作） | — | 一段引导：带人逐条过等他处理的事并记录决定；声明使用下面 5 个 Tool（`capabilities/automation/actions.py:4-13`） | — | — | 人复制句子「请用 OC 的 automation/review 带我过一遍等我处理的事。」 | 每人每天 0–几次 | 动作清单 `GET /v1/actions` |
| `automation/list-messages` | tool | 读 | 列出本人收到的消息，按 priority 降序、时间降序分页；参数 state(open/resolved/withdrawn/all)、kind、priority、cursor、limit(≤200)、include_snoozed（`message/application/service.py:103-127`）。**直接走 Message 模块，返回里没有 waiting_on / type / decision** | 读 message、disposition | 无 | 引导动作 review；任意 Agent | 每次 review 1–几次 | `GET /v1/messages`（完全等价）。注意与 `GET /v1/automation/messages` 不等价 |
| `automation/get-message` | tool | 读 | 读本人的一条消息 + 处置（:129-131）；同样不含 waiting_on | 读 message、disposition | 无 | review；被「敲门」后 | 每条一次 | `GET /v1/messages/{id}` |
| `automation/mark-message-read` | tool | 写 | 记已读（幂等键 + 期望版本） | 写 disposition、receipt | 发 `message` 变更；写审计回执 | review | 每条 0–1 次 | `POST /v1/messages/{id}/read` |
| `automation/snooze-message` | tool | 写 | 设 `snoozed_until`（必须是未来时间） | 写 disposition、receipt | 同上 | review | 偶发 | `POST /v1/messages/{id}/snooze` |
| `automation/acknowledge-message` | tool | 写 | 确认并把消息置为 resolved；只允许 `completion_policy=acknowledge` 且 open 的消息，否则报错 | 写 disposition、message（state）、receipt | 同上 | review | 每条 update 类消息 0–1 次 | `POST /v1/messages/{id}/acknowledge` |
| `information` | role | — | 容器；说明「由显式接入的 Information processor 操作；先 ingest，enrich 只加证据，只有 Officer 记录 triage 后才能排队外发」（`capabilities/information/role.py:14-18`） | — | — | 外部 processor Agent | — | — |
| `information/list-events` | tool | 读 | 实际调用 `overview(status, limit)`：返回各 stage 计数 + 事件列表(≤500) + processor 描述（恒为 unavailable） | 读 information_event | 无 | 外部 processor | 0（无 processor） | `GET /v1/information/events` |
| `information/get-event` | tool | 读 | 读一条事件全文与流转历史 | 读 information_event | 无 | 外部 processor | 0 | `GET /v1/information/event` |
| `information/ingest-event` | tool | 写 | 幂等入库一条外部事件（同 source+source_event_id 不同 payload→冲突报错） | 写 information_event；新建时写 message（`information.event.received`） | 发 `information` 变更；经消息再触发推送/唤醒链 | 外部 processor 收到渠道消息时 | 0 | `POST /v1/information/events` |
| `information/enrich-event` | tool | 写 | 调 `MaterialExtractorAdapter` 从 payload 抽文字（截图走 VLM、文章抽正文、视频 ASR、纯文本原样；`adapters/material_extractor.py:1-12`），stage→`enriched` | 写 information_event | 发 `information` 变更；**对外发网络/子进程调用**，VLM 默认地址 `http://cli-proxy-api:8317`（:23，旧容器栈主机名） | 外部 processor | 0 | `POST /v1/information/enrich` |
| `information/triage-event` | tool | 写 | 记录判断：decision ∈ reply/route/digest/archive/discard，可改 priority；archive/discard→stage `archived`，其余→`triaged` | 写 information_event | 发 `information` 变更 | 外部 processor | 0 | `POST /v1/information/triage` |
| `information/queue-delivery` | tool | 写 | 只有 stage=`triaged` 且 decision=`reply` 的事件才能排队；同一事务里写 outbox 并把事件置 `actioned` | 写 oc_outbox、information_event | 发 `information` 变更；之后要靠外部 worker 进程真正发送 | 外部 processor | 0 | `POST /v1/information/deliver` |

注：`information_api.record_delivery`（外发结果回写）没有 MCP Tool，只有 HTTP 路由和 worker 内部调用。

---

### T3 HTTP 路由表

认证：通用路由与 `/v1/messages*`、`/v1/notifications*`、`/v1/changes` 都用 `human` 认证器（`oc_app/http_api/application.py:146-148`），拒绝凭据类型 `bootstrap`、`client`、`oauth_mcp`；其余类型放行（`hand` 凭据未被该认证器拒绝，是否实际可达未核实）。`/v1/changes` 额外要求凭据类型是 `account_session` 或 `app_session`（`changes.py:46-49`）。

| 方法 路径 | 做什么 | 读写哪些对象 | 前端调用方 | 权限要求 |
|---|---|---|---|---|
| GET `/v1/attention` | 铃铛列表 + 五模块计数（T1-12） | 读 message、disposition、decision、definition、seat、work 任务状态 | `hubApi.attention` → `workspace/src/app/chrome/AttentionBell.tsx:18`（Web 顶栏 `web/src/app/chrome/SystemTopBar.tsx:28`、桌面壳 `client/src/app/shell/DesktopWorkspaceShell.tsx:73`）、`app/navigation/ApplicationNavigation.tsx:26`、`surfaces/automation/hub-surface.tsx:14`、`query/hub.seen.ts:17`、`web/src/mobile-next/MobileMessagesSurface.tsx:21` | human；数据按本人过滤 |
| GET `/v1/automation/overview` | 席位、健康、当前定义、计数、候选连接、固定句子（T1-13） | 读 seat、definition、message 等、账号凭据、work 派发状态 | `surfaces/automation/router-surface.tsx:124`、`messages-surface.tsx:84` | human |
| GET `/v1/automation/messages` | 带 waiting_on/type/module/unseen/decision 的消息列表；`filter` ∈ you/router/work/done/open/all，`type`，`limit`≤600（`service.py:223-237`） | 同 attention | `surfaces/automation/messages-surface.tsx:83`（固定 limit=400） | human |
| GET `/v1/automation/message` | 单条消息 + 全部决定历史 | 读 message、disposition、decision | `messages-surface.tsx:30` | human；只能读本人的 |
| POST `/v1/automation/seen` | 清某个主体（项目/任务/团队）的未看圆点：把以它为 subject 的未读 update 消息逐条确认或标已读（`service.py:246-264`） | 写 disposition、message、receipt | `query/hub.seen.ts:22`（`useSeen`），被 `surfaces/work/work-surface.tsx:266`、`surfaces/space/space-surface.tsx:399`、`surfaces/operations/team-surface.tsx:21` 使用 | human |
| POST `/v1/automation/seat` | 指定中控连接（state 置 on） | 写 seat | `router-surface.tsx:129` | human + 服务层 `_person()`：Agent 凭据一律拒绝（`service.py:272-276`） |
| POST `/v1/automation/seat/state` | 暂停/恢复中控 | 写 seat | `router-surface.tsx:132` | 同上 |
| POST `/v1/automation/seat/remove` | 取消中控 | 删 seat | `router-surface.tsx:133` | 同上 |
| GET `/v1/automation/definition` | 读定义（可带 `version`） | 读 definition | **无前端调用**：`hubApi.definition` 已定义（`query/hub.api.ts:38`）但没有任何组件使用；页面用的是 overview 里带的当前定义 | human |
| GET `/v1/automation/definitions` | 定义版本列表（最多 200） | 读 definition | `router-surface.tsx:82`（点开历史时才请求） | human |
| POST `/v1/automation/definition` | 保存新版本（`base_version` 不符→409） | 写 definition | `router-surface.tsx:84` | human + `_person()` |
| POST `/v1/automation/definition/restore` | 以旧版本内容另存新版本 | 写 definition | `router-surface.tsx:85` | human + `_person()`（经 `save_definition`） |
| POST `/v1/automation/work/confirm` | 人放行或否决一个源自外部内容的任务：放行→任务改为 automatic 并可派发；否决→任务归档（`service.py:354-373`） | 写 decision、work 任务 | `messages-surface.tsx:34` | human + `_person()` |
| GET `/v1/automation/task-origin` | 某任务相关的全部决定 | 读 decision | **无前端调用**：`hubQueries.taskOrigin` 已定义（`query/hub.queries.ts:27`）但没有组件使用 | human |
| GET `/v1/messages` | 原始消息分页列表（不含 waiting_on） | 读 message、disposition | **无前端调用**：`messageQueries` 导出（`query/message.queries.ts:6`、`query/index.ts:16`）但没有组件使用 | human；按本人过滤 |
| GET `/v1/messages/{msg_id}` | 原始单条消息 | 读 message、disposition | **无前端调用**（同上）；但服务端 `/v1/changes` 内部用它判断某条消息变更是否对该用户可见（`changes.py:118-120`） | human |
| POST `/v1/messages/{msg_id}/read` | 标已读 | 写 disposition、receipt | `query/message.mutations.ts:21` → `messages-surface.tsx:44,66`、`MobileMessagesSurface.tsx:49-51` | human |
| POST `/v1/messages/{msg_id}/snooze` | 稍后提醒；前端固定为「两小时后」（`message.mutations.ts:23`） | 写 disposition、receipt | `messages-surface.tsx:68`、`MobileMessagesSurface.tsx:54` | human |
| POST `/v1/messages/{msg_id}/acknowledge` | 确认完成（仅 acknowledge 策略） | 写 disposition、message、receipt | `messages-surface.tsx:67`、`MobileMessagesSurface.tsx:49-50` | human |
| POST `/internal/v1/message-commands/idea-top3` | 发一条 `idea_factory.daily_top3` 消息；body 只允许 `date`、`count`(0–3)、`source_version`、`occurred_at` | 写 message | 无前端调用；调用方是 `oc_app/hosts/workers/idea_top3.py:65` | `non_mcp` 认证器 + 凭据必须是 `credential_kind=producer` 且 `producer_id=idea_factory.daily`（`message_commands.py:60-63`） |
| GET `/v1/notifications/capabilities` | 推送是否已配置 + VAPID 公钥 + 可选级别 | 读环境配置 | `query/notification-settings.ts:27` → `surfaces/automation/notification-setup.tsx`、`web/src/mobile-next/MobileNotifications.tsx` | human |
| GET `/v1/notifications/subscriptions` | 本人的订阅列表（不含密钥） | 读 subscription | `notification-settings.ts:28` | human |
| POST `/v1/notifications/subscriptions` | 登记本设备 | 写 subscription | `notification-settings.ts:60` | human；endpoint 必须 https、非 IP、非本地域名（`service.py:42-56`） |
| PATCH `/v1/notifications/subscriptions/{nsub_id}` | 改开关、级别、免打扰时段、时区、打开位置 | 写 subscription | `notification-settings.ts:93` | human；只能改本人的 |
| DELETE `/v1/notifications/subscriptions/{nsub_id}` | 取消登记 | 删 subscription | `notification-settings.ts:63,79` | 同上 |
| POST `/v1/notifications/test` | 立刻发一条测试推送 | 写 subscription 的成功/失败时间 | `notification-settings.ts:100` | 同上 |
| GET `/v1/information/events` | 信息事件总览（计数 + 列表） | 读 information_event | **无前端调用** | human + 租户资源 `information.connector-event-pipeline` 的 read（`bootstrap/services.py:420-422`） |
| GET `/v1/information/connections` | 能力与连接清单（T1-20） | 读 topology.yaml | **无前端调用**（「系统›集成」页读的是 `/v1/resident/*`） | 同上 |
| GET `/v1/information/event` | 单条事件 | 读 information_event | **无前端调用** | 同上 |
| POST `/v1/information/events` | 入库外部事件 | 写 information_event、message | **无前端调用** | human + 该资源的 update + 权限 `information.manage`（提升级，`oc_app/modules/authorization/domain/capabilities.py:47`；`service.py:48-50`） |
| POST `/v1/information/enrich` | 抽取内容 | 写 information_event | **无前端调用** | 同上 |
| POST `/v1/information/triage` | 记录判断 | 写 information_event | **无前端调用** | 同上 |
| POST `/v1/information/deliver` | 排队外发 | 写 oc_outbox、information_event | **无前端调用** | 同上 |
| POST `/v1/information/delivery-result` | 回写外发结果（delivered/failed） | 写 information_event | **无前端调用**；服务端 worker 直接调 Python 方法，不走这条路由 | 同上 |
| GET `/v1/changes`（相邻，`http_api/changes.py`） | SSE：把资源变更按权限过滤后推给浏览器；事件 `ready` / `change{resource,id,sequence}` / `reset{reason}`；15 秒心跳并重验登录 | 读内存里的 ResourceChange；为判断可见性内部回读 `/v1/me`、`/v1/messages/{id}`、`/v1/projects`、`/v1/work/*` 等 | `workspace/src/platform/browser-resource-changes.ts:32`；失效映射 `query/resource-changes.ts:7-18`（`message`→`message`/`hub`/`mobile-next`；`automation`→`hub`；`information`→`information`） | human 且必须是人的会话凭据 |

---

### T4 内部自动过程表

先说结论：**OC 进程内真正按时钟跑的只有一个与本范围有关的线程**——任务派发巡检（#10）。另有 SSE 连接上的 15 秒心跳（#8）。宽限期、在岗判定、稍后提醒到期、日限额全部是「读的时候比一下时间」，没有定时器。OC 不运行任何 Agent，也不带着内容去叫 Agent（`automation/application/service.py:1-7` 文件头、`router.py:130-131`）。

| # | 过程 | 触发条件 | 做什么 |
|---|---|---|---|
| 1 | 新消息的通知扇出 | `MessageApplication.publish` 新建成功时，同一请求内同步执行（`message/application/service.py:55-61`，异常全吞） | `NotificationFanout`（`bootstrap/services.py:431-436`）依次调：①浏览器推送 `NotificationPublisher.publish`；②`RouterWakeGate` 包着的 Agent 唤醒 |
| 2 | 中控唤醒合并闸 RouterWakeGate | 每条新消息（`automation/application/wake.py:23-40`） | 收件人没有中控或中控暂停→照常敲所有路由；中控在岗且上次敲门之后还没 check-in→不敲（返回 `coalesced`）；否则敲一次并把 `last_wake_at` 写回 seat。即「一次值守只敲一次，直到它 check-in」。原生运行时没有路由，这一步永远是空转 |
| 3 | 浏览器推送投递 | #1 触发；只对 `priority=urgent` 或（`action_required` 且 `high`）的消息（`notifications/application/service.py:100-104`） | 未配置 VAPID 直接返回；否则对收件人每个启用的订阅：级别够、不在免打扰时段（urgent 无视免打扰，:108-109）→同步发 Web Push。推送内容是固定文案「One Creator 有事项待处理 / 需要你处理一条关键事项。打开 Cockpit 查看详情。」（:149-150），不带消息摘要。失败记时间；推送服务回 404/410 自动停用该订阅 |
| 4 | Agent 敲门投递 | #2 放行时（`notifications/application/agent_delivery.py:135-155`） | 对每条 `principal_ref` 匹配且消息优先级 ≥ 路由 `minimum_priority`（默认 high）的路由，同步调用外部 provider；内容只有消息引用和固定英文指引。失败记为 `unknown`，不影响消息 |
| 5 | 中控宽限期（10 分钟） | 无定时器；每次读 attention / messages / inbox 时计算（`automation/domain/model.py:302-306`） | 消息到达不足 600 秒、非 urgent、中控健康为 `on`→算「等中控」；一旦超时，下一次读取它就变成「等你」并出现在铃铛里。不会有任何推送补发 |
| 6 | 中控在岗判定（30 分钟） | 无定时器；读时计算（`model.py:219-230`） | 超过 1800 秒没 check-in→`absent`，所有它没处理的消息立刻算「等你」 |
| 7 | 资源变更发布 | 各模块写入提交后调 `emit_change`（`platform/change_emission.py`）；本范围内的发布点：message 新建/关闭/处置、automation 的席位/定义/决定/check-in、information 的每次状态变化 | `ChangePublisher.publish`（`platform/resource_changes.py:159-186`）：给每个 SSE 订阅者入队（满 128 条就让它全量重读），再在写入线程里同步调观察者。发布失败→所有订阅者被要求重读 |
| 8 | SSE 推送 `/v1/changes` | 浏览器保持连接（`http_api/changes.py:184-232`） | 每来一条变更：按该用户权限回读对应资源确认可见，再推 `change`；每 15 秒无事件也醒一次重验登录与权限版本，权限变了就断开让前端重连。前端收到后按映射让相关查询失效重取；流不通时前端退回 15 秒轮询（`frontend/workspace/src/query/hub.queries.ts:6`、`query/resource-changes.ts:24-26`） |
| 9 | Agent 改动→变更消息 | #7 的同步观察者 `AgentChangeNotices`（`bootstrap/change_notices.py:48-69`，注册于 `bootstrap/services.py:453`） | 写入方是 Agent 凭据且资源是 project/team/work 任务内容→若该主体没有 open 的变更消息就发一条（T1b-7/8/9）。人自己在界面上的操作不产生 |
| 10 | 任务派发巡检线程（**进程内定时器**） | `oc_app/hosts/service/main.py:58-59` 启动守护线程 `oc-work-dispatch-sweeper`；周期 `max(30, min(unclaimed_seconds//4, 300))` 秒，默认 300 秒（`hosts/service/dispatch_sweeper.py:19-43`） | 调 `sweep_unattended()`（`work/application/leases.py:429-447`）：让过期租约失效（可能发 `work.lease.blocked`）、对挂出超过 30 分钟无人领的任务发 `work.dispatch.unclaimed`，并顺带同步 `available` 消息。放在 OC App 进程里的理由写在文件头：只有这里发出的消息能走到通知路由 |
| 11 | 租约事件→消息投影 | Work 的每次租约操作内同步调用 `_attend`（`leases.py:196-203`，失败静默） | 发布/关闭 5 种 work.* 消息（T1b-1 至 5） |
| 12 | 知识提炼→消息投影 | 知识提交待确认 / 已决定（`project/application/knowledge_promotion.py:279-292`） | 发布 / resolve `project.knowledge-promotion.pending` |
| 13 | 信息事件→消息 | `information.ingest` 新建成功（`information/application/service.py:121-128`） | 发 `information.event.received` 给调用者本人 |
| 14 | 消息处置→审计 | 每次非重放的处置（`message/application/service.py:163-173`） | 往审计写一条元数据回执（T1-23），失败静默 |
| 15 | 信息外发 worker（**独立进程，带轮询**） | `python -m oc_app.hosts.workers.information_delivery`（`hosts/workers/information_delivery.py`），每 1 秒轮询（`OC_INFORMATION_DELIVERY_POLL_SECONDS`），每批 20 条。启动处只有 `oc_app/runtime/compose.yaml:79-86` 和 `e2e/system/stack.mjs:643`；**原生运行时不启动** | `OutboxWorker.run`（`platform/messaging/worker.py:52-61`）：claim `oc_outbox` 的 pending 行→交给 `FeishuInformationDispatcher`→成功 `mark_sent`，失败 `release`（attempts+1，无上限、无退避、无死信） |
| 16 | outbox 认领超时回收 | 无定时器；每次 `claim` 时顺手做（`platform/messaging/sqlite_store.py:102-105`） | 认领超过 5 分钟未完成的行放回 pending（至少一次投递） |
| 17 | 飞书投递适配器 | #15 调用（`information/adapters/feishu_delivery.py:74-103`） | 只认 channel `feishu`/`lark`；用 `LARK_APP_ID`/`LARK_APP_SECRET` 换租户令牌（内存缓存），在原消息线程回复或向群发文本；成功后直接调 `record_delivery(outcome=delivered)` 把事件置 `delivered`。失败时只是 release 重试，事件不会被置为 `failed` |
| 18 | 中控权限收窄 | 每个带 Agent 凭据的请求（`bootstrap/authentication.py:60-91`） | 查 `automation_seat`：若该连接正是此人的中控，给它加上「只能看到 automation 这一棵」的上限 |
| 19 | 中控每日开工限额 | 无定时器；`open-work` 时数过去 24 小时的 open_work 决定（`service.py:472-474`） | 达到 50 条即拒绝 |
| 20 | 外部工具通道 AgentGatewayChannel（`platform/connectors/agent_gateway/channel.py`） | 框架生命周期打开（`bootstrap/runtime.py:27-33`）；每个声明的外部 MCP 绑定一个常驻 worker 协程 | 维持到 AgentGateway 的 MCP 会话，失败后指数退避重连（:213 起），状态写入 `ExternalToolStatusRegistry` 并发 `system` 变更。它服务于 Team 声明的外部工具与 `GET /v1/system/external-tools`，**与 Information 的「连接器」不是同一回事** |
| 21 | 宿主体检→红灯消息（进程外） | 宿主 cron 每小时跑 `ops/observe/doctor.py`（`ops/deploy/reconcile_host_cron.py:69`）。原生运行时没有 | 直接开数据库，按体检结果发布 / resolve `operations.component.red`（`doctor.py:196-227`） |
| 22 | 学习心跳→陈旧消息（进程外） | 宿主脚本 `storage/storage-ops/learning_heartbeat.sh:42,51` 调 CLI `oc_app.hosts.cli.message_conditions`。原生运行时没有；周期未核实 | 发布 / resolve `operations.learning_observability.stale` |
| 23 | Idea Top3 抓取（进程外） | `python -m oc_app.hosts.workers.idea_top3`（外部定时）。原生运行时没有 | 拉取外部日榜，POST 到 `/internal/v1/message-commands/idea-top3` |
| 24 | 一次性迁移 | 启动时的迁移登记（`bootstrap/storage.py:42-51`） | `message.v1`：把 `founder_signal` 搬进 `message` 后删表；`message.v2`：withdraw notebook 残留；`automation.v1`：建三张表；`retired.drop.v1`：删 5 张旧自动化表；`messaging.v1/v2`：建 outbox/inbox |

`oc_app/platform/workers/__init__.py` 只有一行文档字符串，是空包。`oc_app/platform/connectors/oc_app_client.py` 是给「远端 worker 主机」用的 MCP 小客户端，产品代码无调用方，只有 `e2e/system/information_turn.py:11`、`e2e/system/resident_goal.py:11` 使用。

---

### T5 发现

**A. 行为与界面承诺不一致（会直接让用户困惑）**

1. 「两小时后提醒」对铃铛无效。`_open_messages` 取消息时把 `include_snoozed` 写死为 True（`automation/application/service.py:102`），`waiting_on()` 里没有 `snoozed` 分支（`automation/domain/model.py:274-306`），所以被稍后的 `action_required` 消息仍算「等你」，仍在 `/v1/attention` 的列表和计数里。按钮在 `frontend/workspace/src/surfaces/automation/messages-surface.tsx:68` 和 `frontend/web/src/mobile-next/MobileMessagesSurface.tsx:54`。snooze 只对原始的 `GET /v1/messages` / MCP `list-messages` 生效，而前端并不调用前者。
2. 最需要中控转达的那类消息恰恰绕过中控。`work.lease.waiting`（Agent 在等你回答）是 `urgent`（`message/domain/catalog.py:28-30`），而 urgent 一律不进中控宽限（`model.py:302`），所以它永远不出现在中控的 `inbox` 里；中控只能靠 `status` 看到问题。但中控守则第 3 条要求它「转述 worker 的问题」（`capabilities/automation/router.py:137-138`）。
3. 中控实际上没人叫。原生运行时没有配置 Agent 唤醒路由（T1-15），`RouterWakeGate` 永远空转；中控只有在 Agent 自己能定时 check-in 时才算「在岗」。而消息只在到达后 10 分钟内归中控（T4-5），中控 30 分钟没来就算缺席（T4-6）——对一个不会自己定时的聊天型 Agent，「设了中控」与「没设」对铃铛的唯一区别是每条非紧急消息晚 10 分钟出现。
4. `work.dispatch.available` 点亮的「任务」圆点没有界面动作能清掉。它的主体是 `project://slug`、模块是 work、完成策略是 source（`lease_messages.py:54-66`、`catalog.py:22-24`）；前端清圆点的三处 `useSeen` 分别只发 `work://task/N`、`project://slug`（且只在 project 模块有未看时才发，`query/hub.seen.ts:18-20`）、`oc-app://team`。结果只能等任务被领走后来源自己关闭，或人到消息页手动标已读。
5. 推送文案过时且不含内容：固定写「One Creator 有事项待处理…打开 Cockpit 查看详情」（`notifications/application/service.py:149-150`），与现在的产品名、页面名都对不上。

**B. 定义里的旋钮多于服务端真正识别的**

6. `handling` 四个取值里服务端只区分 `record` 和 `auto`；`tell` 与 `ask` 完全等价（`model.py:287`、`service.py:465`）。`autonomy` 三个取值里服务端只检查 `auto`；`relay` 与 `ask` 等价（`service.py:466`）。其余差别只是给中控 Agent 的文字提示，不受约束。
7. 决定的 `outcome=attach` 被复用成两种意思：中控把一条消息并入已有任务（`decide`），以及中控转达回答 / 控制任务时的操作留痕（`_record_action`，`service.py:555,564`，这类记录没有 `message_ref`）。
8. 消息有两套并行的归类：目录里写死的 `module`（决定圆点落在哪个模块，`catalog.py:14-16`）和定义里可编辑的 `type`（决定 handling）。用户能改后者，改不了前者。

**C. 同一份数据的两个出入口**

9. 人读消息走 `/v1/automation/messages`、`/v1/attention`（带 waiting_on、分类、决定）；引导动作 `automation/review` 用的 MCP Tool `automation/list-messages`、`get-message` 却直连 Message 模块（`capabilities/automation/inbox.py:15-17,25`），拿不到 waiting_on、分类、`confirm=pending`。同一个人在界面上和在 Agent 那里「等我处理的事」可能不是同一份清单。另外动作清单里还有一个 `work/next`「等我处理的」，与 `automation/review`「审阅」措辞几乎相同（骨架 `actions.md`）。
10. 原始路由 `GET /v1/messages`、`GET /v1/messages/{id}` 前端已不调用（`messageQueries` 只导出不使用，`frontend/workspace/src/query/message.queries.ts:6`），但后者被 `/v1/changes` 内部当作可见性判断使用（`http_api/changes.py:118-120`），不能直接删。写操作（read/snooze/acknowledge）仍走 `/v1/messages/{id}/…`，读走 `/v1/automation/…`——一个页面跨两套路径。
11. 无前端调用的路由：`GET /v1/automation/definition`（`hubApi.definition` 未使用，`query/hub.api.ts:38`）、`GET /v1/automation/task-origin`（`hubQueries.taskOrigin` 未使用，`query/hub.queries.ts:27`）、全部 8 条 `/v1/information/*`。

**D. 整块疑似残留**

12. Information 整条管线在原生产品里没有活的两端：入口要靠外部 processor（组合根 `processor=None`，`bootstrap/services.py:417`）；出口的 worker 进程原生运行时不启动（T4-15）；前端零调用；`enrich` 的 VLM 默认指向旧容器主机名（`information/adapters/material_extractor.py:22`）；`InformationAPI` 协议里声明的 `process()` 没有实现（`information/api/facade.py:18` 对照 `application/service.py`）；`outbox.py:11` 的 `LazySqliteOutboxStore` 只是兼容别名；`handled_by`/`decided_by` 写死为 `info-interaction-officer`（`domain/model.py:54`、`application/delivery.py:40`），是旧的角色名。涉及表 `information_event`、`oc_outbox`、`oc_inbox`，其中 `oc_inbox` 在产品代码里没有写入方（T1-19）。
13. 「系统›集成」页组件名叫 `InformationConnections`、查询键叫 `information`，实际读的是 Resident 的接口（`frontend/workspace/src/query/information.queries.ts:5-9`）；真正的 `/v1/information/connections` 与 `topology.yaml` 没有读者。
14. 13 种消息类型里有 3 种在原生运行时没有 producer 在跑：`operations.component.red`、`operations.learning_observability.stale`、`idea_factory.daily_top3`（T1b-10/11/13），第 4 种 `information.event.received` 依赖第 12 条。内置分类 `alert 系统告警`、`external 外部消息`（`model.py:58-63`）因此在原生形态下收不到任何东西。`idea_factory.daily_top3` 连同专用路由 `/internal/v1/message-commands/idea-top3`、专用凭据类型 `producer`、worker `hosts/workers/idea_top3.py` 是一条个人工作流通道，写死在产品目录里。
15. 浏览器推送整套（6 条路由、1 张表、设置组件）在原生运行时没有 VAPID 密钥，`configured=false`；桌面端还主动隐藏设置入口（`frontend/workspace/src/app/workspace/SurfaceWorkspace.tsx:68`）。
16. 迁移遗物仍在代码里：`founder_signal`、`message_cutover_*`（建了即删）、5 张旧自动化表（建了即删，`object_db.py:209-270,387-389` 对照 `automation/adapters/sql_repository.py:53-67`）、迁移体检 `message/adapters/migration_report.py` 与 CLI `hosts/cli/message_migration_report.py`、`ops/deploy/reconcile_host_cron.py:19` 里的 `notebook-backup.sh`/`omnigent-backup.sh` 字样。注释也有旧名：`object_db.py:337`「Message truth remains in Founder Communication」。
17. 仓储里无调用方的方法：`recent_decisions`（`automation/adapters/sql_repository.py:216`、`application/ports.py:21`）。

**E. 名字相撞**

18. 「自动化」在代码里指三样不同的东西：①中控与消息（模块 `automation`，前端特意改叫 `hub` 以免混淆，见 `frontend/workspace/src/query/hub.api.ts:2-5`）；②Agent 上报的定时任务记录（`/v1/resident/automations`，前端查询键 `automation`）；③已退役的 OC 自跑自动化表（`automation_runner` 等）。资源变更的失效映射里 `resident`→查询键 `automation`、`automation`→查询键 `hub`（`query/resource-changes.ts:15-16`）。
19. 「消息」也有三层：给人的 `message` 表；`oc_app/platform/messaging` 的 outbox/inbox（其类名就叫 `SqliteMessageStore`、`OutboxMessage`，与前者无关）；外部进来的 `information_event`（入库后又各生成一条 `message`）。
20. 「通知」有四条互不相同的通道：铃铛与圆点（读时算出来的）、浏览器推送、Agent 敲门、SSE 页面刷新。前两条的筛选条件还不一样：铃铛看 waiting_on，推送只看 priority/kind（`notifications/application/service.py:100-104`），所以「推送来了但铃铛里没有」（消息还在中控宽限期内）和「铃铛里有但没推送」（normal 级的 tell 类消息）都会发生。

**F. 规模与收件人**

21. 关注计数每次全量重算且有硬顶：只取前 600 条 open 消息（`service.py:98-107`），超过后计数与列表会少算；每次还要按决定里的任务引用逐个回查任务状态（:126-127）。`message`、`message_disposition`、`message_command_receipt`、`automation_decision`、`automation_definition` 全部只增不删，代码里没有任何清理过程。
22. 收件人规则有三套：多数 producer 发给环境变量指定的那个人（`bootstrap/message_integrations.py:18-34`）；变更消息发给「写入的那个 Agent 所属的人」（`change_notices.py:67`）；红灯消息发给「唯一活跃 owner」（`ops/observe/doctor.py:209-213`）。在单人单 OC 的前提下三者是同一个人，这三套分支是多人时代的遗留复杂度。

---
