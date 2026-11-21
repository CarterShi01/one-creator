## 2. 工作（Work）

说明
- 依据：全部取自代码（`oc_app/modules/work/**`、`oc_app/capabilities/work/**`、`oc_app/http_api/{work,query,routes,routing,changes}.py`、`oc_app/bootstrap/{services,storage,space}.py`、`oc_app/hosts/service/dispatch_sweeper.py`、`oc_app/modules/automation/**` 中触达 Work 的部分、`autopilot/oc_autopilot/oc.py`、`frontend/**`），没有引用设计文档。
- 「预计频次」一列全部是**按操作性质做的估计**，不是实测数据。
- 没有读到实现的格子写「未核实」。
- 默认参数（来自 `policies/task_lease.py:66-76`，可用环境变量改）：租约有效期 900 秒；要求每 300 秒汇报一次；等人回答最长 7 天；连续过期 3 次判为卡住；任务挂出 1800 秒无人领取就提醒；每个 Agent 同时最多持有 1 个任务。

---

### T1 数据对象表

#### T1-A 数据库表（OC 的 SQLite「Object DB」）

| 对象 | 存放位置 | 关键字段与状态取值 | 含义 | 产生途径 | 更新与删除途径 | 谁读它 | 是否仍在用 | 预计频次 |
|---|---|---|---|---|---|---|---|---|
| 任务 | 表 `work_task`（`adapters/objectdb_store.py:22-40`，v2 后 `project` 可为空） | `task_id` 全局自增整数；`project` 可空；`title`；`description`；`status` 存储值只有 4 个：`todo`、`running`、`blocked`、`done`；`active` 0/1（0 = 已归档）；`revision`（全库单调递增，兼作并发校验和「最近改动」排序）；`idempotency_key`；`metadata`（JSON，见下一行）；`created_at`；`updated_at` | 一件要做的事 | MCP `work/create-task`；MCP `work/planning/commit-plan`（逐个调用 create_task）；HTTP `POST /v1/work/tasks`；自动化模块 `automation/router/open-work`（`modules/automation/application/service.py:483`） | 改内容：`work/update-task`、`POST /v1/work/tasks/update`、`POST /v1/work/tasks/upgrade-profiles`、自动化 `confirm_work`；改状态：`work/move-task`、`POST /v1/work/tasks/move`、租约流程内部 `lease_transition` / `complete_leased_task`；归档：`work/archive-task`、`POST /v1/work/tasks/archive`（只把 `active` 置 0）。**没有物理删除，也没有取消归档** | 所有任务读取 Tool 和 `/v1/work/*` GET 路由；租约流程；自动化模块；项目组合视图（`modules/project/application/portfolio.py:45`）；空间导出（`bootstrap/space.py:58`）；团队用量统计（`bootstrap/operations.py:95`） | 活跃 | 每个任务多次 |
| 任务元数据 | `work_task.metadata` JSON，只写入白名单键（`adapters/projection.py:15-25`） | `oc_execution_mode`：`manual` / `automatic`；`oc_allocation_json`（分配：`state` 取 `assigned` / `unresolved` / `no_team_required`；`assignments[]` 每项 `profile_ref`、`responsibility`、`participation` 取 `lead` / `contributor` / `reviewer`、可选 `graph_version`；`alternatives[]`；`rationale`；`capability_gaps[]`）；`oc_allocation_digest`；`oc_assignee`（由 lead 推出，仅自动任务）；`oc_hand`（由 lead 的团队档案推出的 Agent 种类）；`oc_dispatchable` `1`/`0`；`oc_materials_committed` `1`/`0`；`oc_plan_receipt_ref`；`oc_idempotency_key`；`oc_unattended` `1`/空；`oc_machine`（`machine://名字`）；`oc_agent`；已退役但仍写空串的 `oc_lane_ref`、`oc_hand_ref`、`oc_host_selector` | 任务「谁来做、怎么做」的全部设置 | 同上（创建/更新任务时由 `_execution_metadata`、`_unattended_metadata` 生成，`service.py:1654-1724`） | 同上；`_publish_materials` 在规划提交后把 `oc_materials_committed` 置 1（`service.py:1770-1786`） | 任务投影 `task_document`（`projection.py:55-111`）；领取判定 `claim_refusal` / `unattended_refusal` / `hand_matches`（`policies/task_lease.py:148-215`） | 活跃；其中 3 个 `oc_*_ref/selector` 键是残留（见 T5） | 每个任务多次 |
| 任务依赖 | 表 `work_task_dependency`（`objectdb_store.py:44-48`） | `task_id`、`depends_on`（联合主键） | 「这个任务要等那个任务先完成」的一条边；可以跨项目 | 创建任务时带 `dependencies`；`work/add-dependency`；`POST /v1/work/dependencies/add`；`commit-plan` | `work/remove-dependency`、`POST /v1/work/dependencies/remove`；实现是整组替换（`replace_dependencies`，`objectdb_store.py:352-370`） | 每次读任务都会全表读出来，用于推导「可开始」和 Root 归属（`service.py:1735-1743`） | 活跃 | 每个任务一两次 |
| 任务评论 | 表 `work_task_comment`（`objectdb_store.py:50-57`） | `comment_id` 自增；`task_id`；`author`（调用者的 principal id）；`body`；`created_at` | 写在任务下的一句话留言 | `work/add-comment`；`POST /v1/work/comments` | 不能改，不能删 | `work/list-comments`；`GET /v1/work/comments` | 活跃（仅 MCP 侧；前端没有任何界面读或写评论，见 T5） | 每个任务零到几次 |
| 项目锚点 | 表 `work_board`（`objectdb_store.py:23-26`） | `project`、`created_at` | 只是一行「这个项目出现过任务」的占位，供外键引用 | 创建带项目的任务时 `INSERT OR IGNORE`（`objectdb_store.py:284-287`） | 无更新、无删除 | **没有任何代码读它**（全仓只此一处写入） | 残留性质：只当外键目标，不承载信息 | 每个项目一次 |
| 租约 | 表 `work_task_lease`（v1 定义 `adapters/objectdb_leases.py:25-46`；v2 重建 `objectdb_store.py:100-121`） | `lease_id`（`wl_`+32 位十六进制）；`project`；`task_id`；`attempt_no`（第几次尝试）；`state` 6 个取值：`active`、`waiting_human`（开放）与 `succeeded`、`released`、`expired`、`revoked`（关闭）；`is_open` 1/NULL（唯一约束保证一个任务同时只有一个开放租约）；`unsettled` 1/NULL（租约已关但任务还没退回看板）；`token_hash`（令牌的 SHA-256，令牌本身不存）；`holder_key`；`expires_at`；`revision`；`doc` JSON 内含：`holder{principal, client_id, agent, label, key, machine?, slot?, machine_label?}`、`task_revision`、`execution`（执行描述符）、`control{desired, note, pause_reason}`、`control_revision`、`acked_control_revision`、`question{id, text, options, asked_at}`、`answer{question_id, text, answered_by, answered_at, answered_via, delivered}`、`last_progress{summary, at, percent?}`、`close{reason, detail, at, exhausted?}`（`reason` 取值：`submitted`、`released`、`expired`、`revoked`、`task-closed`、`task-changed`）、`give_back{state: pending/done, blocked}` | 某个 Agent 对某个任务的一次「独占执行权」，也记录这次尝试中的提问、回答、最近进展、人的指令 | `work/claim/next-task`、`work/claim/claim-task`（`application/leases.py:689-727`） | 续期/进展：`report-progress`、`check-lease`；提问：`ask-human`；回答：`work/answer-task-question`、`POST /v1/work/lease/answer`、`automation/router/relay-answer`；指令：`work/control-task`、`POST /v1/work/lease/control`、`automation/router/control`；结束：`submit-task`、`release-task`、过期清扫、任务被关闭。**行从不删除** | `work/task-lease`、`GET /v1/work/lease`、`work/dispatch-status`、`GET /v1/work/dispatch`、自动化 `status`（`automation/.../service.py:515`）、`services.py:807`（给中控 Agent 回忆任务） | 活跃 | 每个自动任务 1 行起，每次重试多 1 行 |
| 租约时间线事件 | 表 `work_task_lease_event`（`objectdb_leases.py:48-60`） | `event_id` 自增；`lease_id`；`project`；`task_id`；`kind` 11 个取值：`claimed`、`progress`、`asked`、`answered`、`control`、`control_acked`、`rejected`、`submitted`、`released`、`expired`、`revoked`；`actor`（principal id 或 `system`）；`summary`（≤500 字）；`doc`（细节 JSON）；`created_at` | 任务执行过程的流水账，一行一件事 | 上一行的每个租约操作内部 `_event`（`leases.py:230-241`）；写失败被吞掉，不影响主流程 | 只追加，不改不删 | `work/task-lease`、`GET /v1/work/lease` 的 `timeline`（最多最近 500 行） | 活跃 | 每个任务多次（每次汇报 1 行） |
| 挂出记录 | 表 `work_task_offer`（`objectdb_leases.py:62-67`；v2 主键改为 `task_id`） | `task_id`、`project`、`offered_at` | 记住「这个任务从什么时候起在等 Agent 领取」，用来判断是否等太久 | 内部 `_refresh_attention` → `sync_offers`（`leases.py:295-314`、`objectdb_leases.py:264-291`） | 任务不再可领时由同一过程删除 | 仅内部 `_escalate_unclaimed`（`leases.py:449-457`）；无 Tool 无路由直接读 | 活跃（纯内部） | 每个自动任务一次 |
| 派发暂停开关 | 表 `work_dispatch_control`（`objectdb_leases.py:69-76`） | `scope`：`tenant`（全局）或 `project://{slug}`；`paused` 0/1；`revision`；`note`；`updated_by`；`updated_at` | 「先别把任务发给 Agent」的开关，可全局、可按项目 | `work/set-dispatch-pause`；`POST /v1/work/dispatch/pause`（`leases.py:1217-1253`） | 同一操作覆盖写；无删除 | `next-task`、`claim-task`、`report-progress`、`check-lease`、`dispatch-status` / `GET /v1/work/dispatch` | 活跃 | 每周或更少 |
| Agent 在场记录 | 表 `work_agent_presence`（`objectdb_leases.py:78-85`） | `agent_key`；`principal`；`last_seen_at`；`doc` JSON：`client_id`、`agent`（种类，如 claude）、`label`、`wake_level` 取 `resident`（托管）/ `human`（等人叫）、`projects[]`、`created_at`，托管机器另有 `machine`、`machine_label`、`runner: autopilot`、`capacity`（1–8）、`version`、`schedules[]`（仅展示：`id, project, title, agent, every, last_run_at, next_run_at`） | 「哪个 Agent（在哪台机器上）跟 OC 打过招呼、最后一次是什么时候」 | `work/claim/register-agent`；`next-task`、`claim-task`、`check-lease` 顺带刷新（`_touch_presence`，`leases.py:497-520`） | 同上覆盖写；删除只有 `POST /v1/work/machines/remove`（只删带机器的行）。**不带机器的行没有任何删除途径** | `dispatch-status` / `GET /v1/work/dispatch` 的 `agents` 和 `machines`；自动化 `service.py:202` | 活跃 | 托管机器每 30 秒最多写 1 次；其它 Agent 每次领任务 1 次 |
| 规划提交回执 | 表 `work_plan_commit_receipt`（v1 `platform/persistence/object_db.py:149-158`；v2 `adapters/objectdb_receipts.py:13-22` 把 `project` 改为可空、`plan_digest` 全局唯一） | `receipt_id`（`plan:{digest}`）；`project`；`plan_digest`；`committed_at`；`doc`：`committed_by`、`root_key`、`root_task_ref`、`inspection`、`advisors`、`spec`、`tasks[]`（含各自 `task_id`）、`edges[]` | 一次规划被用户同意并落库后的「存根」，不可改 | `work/planning/commit-plan` 末尾（`service.py:823-850`） | 只追加；同一 digest 重复提交返回已有行 | `work/planning/plan-receipt` | 活跃（只有 MCP 读；无 HTTP、无前端） | 每次规划一次 |
| 任务变更证据 | 表 `work_plan_change_evidence`（v1 `object_db.py:159-169`；v2 `objectdb_receipts.py:24-33`） | `seq` 自增；`event_id`（内容哈希）；`project`；`task_id`；`kind` 4 个取值：`allocation_changed`、`dependency_added`、`dependency_removed`、`task_archived`；`occurred_at`；`doc`（`actor`、`facts`） | 任务在规划之后被改了分配、依赖或被归档的流水账 | `update_task`（分配摘要变了才记）、`add_dependency`、`remove_dependency`、`archive_task` 内部 `_record_change`（`service.py:1803-1815`） | 只追加 | `work/planning/task-change-evidence` | 活跃（只有 MCP 读；无 HTTP、无前端） | 每个任务零到几次 |
| 迁移用临时表 `work_task_next` | `objectdb_store.py:67-81` | 与 `work_task` 相同，仅 `project` 去掉 NOT NULL | 不是独立对象：迁移 `work.tasks.v2` 中途建的临时表，复制完数据后改名为 `work_task` | 迁移 `work.tasks.v2` 一次性 | 同一迁移内 `ALTER TABLE … RENAME`（`objectdb_store.py:157`） | 无 | **迁移后不存在**；只在迁移 SQL 文本里出现 | 一次性 |
| 迁移用临时表 `work_task_dependency_next` | `objectdb_store.py:83-88` | 同 `work_task_dependency` | 同上，改名为 `work_task_dependency` | 同上 | 同上（`:158`） | 无 | 迁移后不存在 | 一次性 |
| 迁移用临时表 `work_task_comment_next` | `objectdb_store.py:90-98` | 同 `work_task_comment` | 同上，改名为 `work_task_comment` | 同上 | 同上（`:159`） | 无 | 迁移后不存在 | 一次性 |
| 迁移用临时表 `work_task_lease_next` | `objectdb_store.py:100-121` | 同 `work_task_lease`，`project` 可空，唯一约束改为 `(task_id, attempt_no)` | 同上，改名为 `work_task_lease` | 同上 | 同上（`:160`） | 无 | 迁移后不存在 | 一次性 |
| 迁移用临时表 `work_task_lease_event_next` | `objectdb_store.py:123-135` | 同 `work_task_lease_event`，`project` 可空 | 同上，改名为 `work_task_lease_event` | 同上 | 同上（`:161`） | 无 | 迁移后不存在 | 一次性 |
| 迁移用临时表 `work_task_offer_next` | `objectdb_store.py:137-142` | 主键只剩 `task_id` | 同上，改名为 `work_task_offer` | 同上 | 同上（`:162`） | 无 | 迁移后不存在 | 一次性 |
| 迁移用临时表 `work_plan_commit_receipt_next` | `objectdb_receipts.py:14-22` | `project` 可空 | 迁移 `work.planning.v2` 的临时表，改名为 `work_plan_commit_receipt` | 迁移 `work.planning.v2` | 同一迁移内改名（`objectdb_receipts.py:42`） | 无 | 迁移后不存在 | 一次性 |
| 迁移用临时表 `work_plan_change_evidence_next` | `objectdb_receipts.py:24-33` | `project` 可空 | 同上，改名为 `work_plan_change_evidence` | 同上 | 同上（`:43`） | 无 | 迁移后不存在 | 一次性 |
| 旧：任务会话绑定 | 表 `task_session_binding`（`object_db.py:210-227`） | `binding_id, project, task_id, provider, provider_session_ref, provider_agent_ref, idempotency_key, created_by, created_at, released_at, doc` | 以前把任务连到 Omnigent 会话的对照表 | 无（没有任何代码写） | 被迁移 `retired.drop.v1` 整表删除（`modules/automation/adapters/sql_repository.py:50-67`） | 无 | **残留**：建表 SQL 仍在基线迁移里（`object_db.py:387`），随后被删表迁移删掉；运行中的库里没有这张表 | 不用 |
| 旧：自动化尝试绑定 | 表 `automation_attempt_binding`（`object_db.py:234-249`） | `attempt_id, project, task_id, task_revision, prefect_flow_run_ref, task_session_binding_id, idempotency_key, created_at, updated_at, doc` | 以前把任务连到 Prefect 运行的对照表 | 无 | 同上，被 `retired.drop.v1` 删除 | 无 | **残留**（同上，`object_db.py:388`） | 不用 |
| 旧：执行器 | 表 `automation_runner`（`object_db.py:255-263`） | `runner_ref, status, revision, updated_at, doc` | 以前的执行器登记 | 无 | 同上，被删除 | 无 | **残留**（`object_db.py:389`） | 不用 |
| 旧：通道 | 表 `automation_lane`（`object_db.py:265-273`） | `lane_ref, status, revision, updated_at, doc` | 以前的执行通道登记 | 无 | 同上，被删除 | 无 | **残留**（同上） | 不用 |

#### T1-B 内容树里的文件（每个任务一个目录 `content/work/{task_id}/context/`，`adapters/task_context_storage.py:42-55`）

| 对象 | 存放位置 | 关键字段与取值 | 含义 | 产生途径 | 更新与删除途径 | 谁读它 | 是否仍在用 | 预计频次 |
|---|---|---|---|---|---|---|---|---|
| 整件事说明 | `content/work/{id}/context/spec.md` | 固定小节：Objective、Desired outcomes、Success criteria、In scope、Out of scope、Constraints、Assumptions、Source refs（`service.py:1355-1377`）；系统托管，Agent 不能改 | 只有 Root 任务才有：整件事要达成什么 | `commit-plan`（只给 Root）；`create-task` 带 `spec` 参数 | 重复提交同一规划时保留已有文件；无删除 | `read-context`；`GET /v1/work/context`（仅 Root 才列出）；`planning/context` 带 `task_id` 时 | 活跃 | 每件事一次 |
| 任务简报 | `…/brief.md` | 固定小节：Outcome、Acceptance、Required capabilities、Depends on plan keys、可选 Working notes（`service.py:1521-1539`）；系统托管 | 这个任务要交什么、怎样算完成 | `commit-plan`；`create-task` 只要带了 `acceptance` / `required_capabilities` / `brief` 之一就写 | 同上；Tool 写入会被拒绝（`task_context.py:59-60`） | `read-context`；`GET /v1/work/context` | 活跃 | 每个任务一次 |
| 上游结论汇编 | `…/inherited.md` | 由系统把**直接**上游任务的 `findings.md` 拼成一份；系统托管 | 前面任务交过来的结论 | 领取任务成功后自动生成（`leases.py:713-717` → `task_context.py:79-124`） | 每次领取时整份重写 | `read-context`；`GET /v1/work/context`；领取返回里的 `inherited` 摘要 | 活跃 | 每次领取一次 |
| 执行笔记 | `…/notes.md` | 自由追加；可带标题；etag 并发校验 | Agent 给「下一次接着干的自己」留的备忘 | `…/append-notes` | 只追加（Tool 层只暴露追加） | `read-context`；`GET /v1/work/context` | 活跃 | 每个任务零到几次 |
| 执行发现 | `…/findings.md` | 自由文本；非空即视为「已发布结论」 | 这个任务做成了什么、依据是什么；也是下游任务的输入 | `…/task-result/write-result`、`…/append-result`（`document=findings.md`） | 同两个 Tool 覆盖或追加；已归档任务只读 | `read-context`；`GET /v1/work/context`；`inherited.md` 生成；完成闸门 | 活跃 | 每个任务一两次 |
| 验收证据 | `…/acceptance.md` | 自由文本；必须有独立一行 `OC-ACCEPTANCE: PASS` 才算通过（`policies/task_collaboration.py:39`） | 逐条对照验收标准的证据和通过结论 | 同上（`document=acceptance.md`） | 同上 | `read-context`；`GET /v1/work/context`；完成闸门 | 活跃 | 每个任务一两次 |
| 任务卡片（导出用） | 空间目录里的 `work/{id}/task.md`（`modules/space/application/service.py:278-280`、`bootstrap/space.py:50-66`） | 文件头：`id, title, project, status, assignee, dependencies`；正文是描述 | 把任务以只读文件的形式放进「空间文件夹」 | 每次读空间树 / 导出时现算，不落库 | 只读 | 空间树、导出 | 活跃（派生） | 每次打开空间 |

#### T1-C 重要派生视图（都不落库，每次读现算）

| 对象 | 存放位置 | 关键字段与取值 | 含义 | 产生途径 | 更新与删除途径 | 谁读它 | 是否仍在用 | 预计频次 |
|---|---|---|---|---|---|---|---|---|
| 对外任务状态 | `projection.py:55-111` + `service.py:1727-1733` | 对外 6 个取值：`todo`（还有上游没完成）、`ready`（存储为 todo 且全部上游已 done）、`running`、`blocked`、`done`、`archived`（`active=0`） | 用户和 Agent 实际看到的状态 | 每次读任务时推导 | 不可直接写；`move-task` 传 `ready` 会被当成 `todo` | 所有读取 | 活跃 | 每次读 |
| Root 归属 | 任务上的 `dag` 字段（`domain/graph.py:62-117`） | `root_id`；`root_ids[]`；`role` 取 `root`（没有任何下游）、`task`（恰好通向一个 Root）、`shared`（通向多个 Root，属异常）；`size` | 这个任务属于哪「一整件事」，以及它是不是那件事的收口任务 | 每次读时从全部依赖边推导，从不保存 | 改依赖边就会变 | 看板（默认只显示 Root）、`task-graph`、`/v1/work/dag`、执行描述符 | 活跃 | 每次读 |
| 看板列 | `service.py:150-194`，`schema_version: oc.task-board-column/2` | 入参 `status`（`todo`/`ready`/`running`/`blocked`/`done`）、`level`（`root` 默认 / `all`）、`query`、`cursor`、`limit`≤50；按 revision 倒序分页 | 看板上的一列卡片，一张卡 = 一整件事 | `GET /v1/work/board` | — | 前端看板、命令面板搜索、项目页计数 | 活跃（**只有 HTTP，没有对应 MCP Tool**） | 每次打开看板 5 次（每列 1 次） |
| 任务记录页 | `service.py:196-226`，`oc.task-record-page/1` | Root 任务含已归档，分页 | 用来翻找历史事情 | `GET /v1/work/records` | — | 无前端调用 | 疑似残留（见 T5） | 几乎不用 |
| 一件事的完整图 | `service.py:228-252`，`oc.task-dag/2` | `cards[]`（带 `depth`）、`links[]`、`root_id`、`selected_id`；超过 100 个任务直接报错 | 选中任务所在那一整件事的全部任务和连线 | `GET /v1/work/dag` | — | 前端任务详情、手机端 | 活跃（只有 HTTP） | 每次打开任务 |
| 任务图 | `service.py:139-148` + `graph.py:151-187` | `cards[]`、`links[]`、`truncated`；可全量、按项目或按某个任务的闭包 | 同上，但可跨多件事，可截断 | `work/task-graph`；`GET /v1/work/graph` | — | Agent（`work/explain`、`work/tidy`）；无前端调用 | 活跃（MCP 侧） | 每次对话 |
| 执行描述符 | `policies/task_collaboration.py:64-114`，存入租约 `doc.execution` | `execution_ref`：`work/task-execution` 或 `work/root-task-execution`；`publication_ref`；Root 且有项目时另有 `project_publication_ref`；`dag_role`；`root_task_id`；`profile_versions[]` | 告诉 Agent 该进哪个执行角色去做这个任务 | 领取时现算 | — | 领取返回 | 活跃 | 每次领取 |
| 完成闸门判定 | `task_collaboration.py:117-141` | `checks.findings_published`、`checks.acceptance_passed`、`missing[]`（「执行发现」「验收通过结论」）、`allowed` | 判断任务能不能算完成 | `submit-task` 内部；手动改 done 时的一个分支（该分支实际走不到，见 T5） | — | `submit-task` 返回 | 活跃 | 每次提交 |
| 规划预览 | `service.py:358-581`，`schema: oc.task-plan/3` | 规范化后的 `tasks[]`（`key, title, outcome, acceptance, required_capabilities, depends_on, allocation, execution_mode, hand, dispatchable`）、`root_key`、`spec`、`advisors`、`inspection`、`problems[]`、`plan_digest`、`summary` | 提交前给用户看的方案；不写任何状态 | `work/planning/validate-plan` | — | Agent 展示给用户 | 活跃 | 每次规划一到几次 |
| 派发总览 | `leases.py:1178-1215` | `paused`、`control`（全局开关）、`projects[]`（`project, paused, accepting, waiting, oldest_waiting_task`）、`held[]`（开放租约的公开视图）、`agents[]`（见下）、`machines[]`（见下）、`settings`、`observed_at` | 现在什么被暂停了、谁在做什么、多少任务在等、有哪些 Agent | `work/dispatch-status`；`GET /v1/work/dispatch` | — | 前端 Agent 页、工作页、自动化页；自动化模块 | 活跃。**名义上是读，实际会顺带让过期租约过期、同步挂出记录、发提醒消息**（`leases.py:1182, 1189`） | 页面打开期间反复 |
| Agent 名册 | `leases.py:1087-1137` | 已自报的：`registered: true, agent_key, agent, client_id, label, projects, last_seen_at, state`（`on_call` = 托管且 90 秒内在线 / `needs_reminder` = 要人去叫）、`wake_level`、`idle_seconds`、可选 `machine`；只授权未自报的：`registered: false, agent: "mcp", connected_at` | 连着 OC 的 Agent 列表 | 由 `work_agent_presence` + 账号模块的授权凭据合并 | — | 同上 | 活跃 | 同上 |
| 机器列表 | `leases.py:1139-1176` | `machine, label, online, last_seen_at, version, agents[], projects[], capacity, schedules[], held[]` | 装了托管程序的机器及其上正在跑的任务 | 从在场记录中 `wake_level=resident` 的行归并 | 移除机器 = 删对应在场记录 | 前端机器页 | 活跃 | 同上 |
| 提醒消息 | 存在消息模块（不在 Work 表里）；`application/lease_messages.py` | 5 种 `message_type`：`work.dispatch.available`、`work.dispatch.unclaimed`、`work.lease.waiting`、`work.lease.blocked`、`work.lease.completed`；生产者 `work.dispatch` | 给人看的「有任务等领取 / 等太久 / 等你回答 / 卡住了 / 做完了」 | 租约流程内部 `_attend`（发失败不影响租约） | 条件消失时由同一流程标记已解决 | 消息收件箱 | 活跃 | 每个任务零到几条 |
| 审计回执 | 审计模块（`bootstrap/services.py:839-851`） | `action` 8 个取值：`lease-claimed`、`lease-submitted`、`lease-released`、`lease-revoked`、`lease-control`、`lease-answered`、`dispatch-pause`、`autopilot-machine-removed` | 谁在什么时候对租约/派发做了什么 | 租约流程内部 `_record` / `audit` | 只追加 | 审计查询 | 活跃 | 每个任务几条 |
| 看板缓存 | 进程内存（`service.py:1750-1768`） | 全部任务的带状态快照，15 秒有效 | 让同时到达的 5 个列请求只读一次库 | `task_board` | 任何任务写入即清空 | `task_board` | 活跃 | — |

跨域引用：Root 任务的收尾角色里挂了项目域的「知识晋升」，数据在表 `project_knowledge_promotion`（`object_db.py`，归项目域清单），本域只是在 MCP 树上重复暴露它的 6 个 Tool。

---

### T2 MCP 节点表（骨架 66 行，全部保留）

「等价 HTTP」一列：有 = 调用同一个应用方法的路由；无 = 只有 MCP。

| ref | 类型 | 读写 | 实际做什么 | 读写哪些数据对象 | 副作用 | 触发时机 | 预计频次 | 等价 HTTP |
|---|---|---|---|---|---|---|---|---|
| `work` | role | — | 任务域总入口，说明文字 + 4 个子角色 + 4 个引导动作 + 17 个 Tool（`capabilities/work/role.py:218-242`） | — | — | Agent 打开时 | 每次对话 | — |
| `work/planning` | role | — | 规划子角色：5 个技能 + 5 个 Tool（`planning_role.py:199-217`） | — | — | 引导动作 `work/plan` 的一步 | 每次规划 | — |
| `work/planning/plan-work` | skill | — | 规划的总流程说明：读上下文 → 定目标 → 拆分 → 找团队档案 → 自查 → 预览 → 用户同意后提交 | — | — | `work/plan` 第 2 步 | 每次规划 | — |
| `work/planning/frame-outcome` | skill | — | 一段指导语：先把目标写成可观察的结果，并选 L0–L3 的规划深度 | — | — | plan-work 引用 | 每次规划 | — |
| `work/planning/compose-team` | skill | — | 一段指导语：按能力挑团队档案，给每个任务一个明确的「分配」 | — | — | plan-work 引用 | 每次规划 | — |
| `work/planning/design-task-dag` | skill | — | 一段指导语：怎么拆任务、只加真实依赖、最后加一个 Root 收口任务 | — | — | plan-work 引用 | 每次规划 | — |
| `work/planning/critique-plan` | skill | — | 一段指导语：提交前自查遗漏、假依赖、过度拆分 | — | — | plan-work 引用 | 每次规划 | — |
| `work/planning/context` | tool | 读 | 返回该范围已有任务 + 可用团队档案（名字、描述）+ 可选的目标任务及其上下文文件 + 项目上下文闭包（`service.py:289-338`） | 读 `work_task`、依赖、任务上下文文件、团队名册 | 无 | plan-work 第 1 步 | 每次规划 | 无 |
| `work/planning/validate-plan` | tool | 读 | 校验并规范化一份方案（键唯一、无环、恰好一个 Root、分配合法），算出 `plan_digest`，不写任何东西 | 读团队档案 | 无 | plan-work 第 8 步，可反复 | 每次规划一到几次 | 无 |
| `work/planning/commit-plan` | tool | 写 | 重新校验 → 核对 digest → 按拓扑序逐个建任务和依赖 → 写 `brief.md`、Root 的 `spec.md` → 把自动任务标记为材料齐备 → 写一条提交回执（`service.py:750-861`） | 写 `work_task`、`work_task_dependency`、`work_board`、`brief.md`、`spec.md`、`work_plan_commit_receipt` | 每个任务发 `work` 变更通知；不是一个事务，中途失败靠同一 digest 重试去重 | 用户明确同意预览之后 | 每次规划一次 | 无 |
| `work/planning/plan-receipt` | tool | 读 | 按 digest 读回那条提交回执 | 读 `work_plan_commit_receipt` | 无 | 骨架显示没有任何技能引用它 | 几乎不用 | 无 |
| `work/planning/task-change-evidence` | tool | 读 | 列出某任务规划后的分配/依赖/归档变更记录 | 读 `work_plan_change_evidence` | 无 | 骨架显示没有任何技能引用它 | 几乎不用 | 无 |
| `work/task-execution` | role | — | 普通任务的执行角色：说明「先列上下文，读 brief.md、inherited.md，用 notes.md 记续做状态」；带 3 个 Tool 和一个收尾子角色（`execution.py:9-30`） | — | — | Agent 领取任务后按返回的 `execution_ref` 进入 | 每个任务一次 | — |
| `work/task-execution/task-result` | role（收尾） | — | 发布结果的说明：写 findings.md、在 acceptance.md 里逐条给证据，全部通过才写 `OC-ACCEPTANCE: PASS`（`publication.py:10-32`） | — | — | 任务做完时 | 每个任务一次 | — |
| `work/task-execution/task-result/read-context` | tool | 读 | 读任务上下文目录里的一个文件（`tools.py:22-35`） | 读上下文文件 | 无 | 领取后流程中 | 每个任务多次 | 无（HTTP 只有整包的 `/v1/work/context`） |
| `work/task-execution/task-result/write-result` | tool | 写 | 整份写入 findings.md 或 acceptance.md，可带 etag 校验（`tools.py:62-76`） | 写 `findings.md` / `acceptance.md` | `work` 变更通知 | 领取后流程中 | 每个任务一两次 | 无 |
| `work/task-execution/task-result/append-result` | tool | 写 | 向 findings.md 或 acceptance.md 追加一段（`tools.py:79-93`） | 同上 | `work` 变更通知 | 领取后流程中 | 每个任务零到几次 | 无 |
| `work/task-execution/list-context` | tool | 读 | 列出任务上下文目录里的文件，不读正文（`tools.py:10-19`） | 读上下文目录 | 无 | 领取后第一步 | 每个任务一次 | 无 |
| `work/task-execution/read-context` | tool | 读 | 与上面的 read-context 是同一个类的另一个挂载点 | 读上下文文件 | 无 | 领取后流程中 | 每个任务多次 | 无 |
| `work/task-execution/append-notes` | tool | 写 | 向 notes.md 追加一段（`tools.py:38-52`） | 写 `notes.md` | `work` 变更通知 | 被要求暂停时、阶段结束时 | 每个任务零到几次 | 无 |
| `work/root-task-execution` | role | — | Root 任务的执行角色：先读 spec.md，对照整件事做最终验收（`execution.py:33-49`）；Tool 与普通执行角色相同 | — | — | 领取到 Root 任务时进入 | 每件事一次 | — |
| `work/root-task-execution/root-task-result` | role（收尾） | — | Root 的收尾说明：先发布 Root 的汇总结论，再考虑哪些值得沉淀为项目知识（`publication.py:35-53`） | — | — | Root 任务做完时 | 每件事一次 | — |
| `work/root-task-execution/root-task-result/task-result` | role（收尾） | — | 与 `work/task-execution/task-result` 同一个类 | — | — | 同上 | 每件事一次 | — |
| `work/root-task-execution/root-task-result/task-result/read-context` | tool | 读 | 同一个 read-context（第 3 个挂载点） | 读上下文文件 | 无 | 领取后流程中 | 每件事多次 | 无 |
| `work/root-task-execution/root-task-result/task-result/write-result` | tool | 写 | 同一个 write-result（第 2 个挂载点） | 写 `findings.md` / `acceptance.md` | `work` 变更通知 | 领取后流程中 | 每件事一两次 | 无 |
| `work/root-task-execution/root-task-result/task-result/append-result` | tool | 写 | 同一个 append-result（第 2 个挂载点） | 同上 | `work` 变更通知 | 领取后流程中 | 每件事零到几次 | 无 |
| `work/root-task-execution/root-task-result/project-knowledge` | role（收尾） | — | 项目域的「知识晋升」说明：只挑长期有用的结论，提交给负责人审（`capabilities/project/publication.py:15-39`） | — | — | Root 结果发布之后；任务没有项目时不适用 | 每件事零或一次 | — |
| `…/project-knowledge/document-policy` | tool | 读 | 读项目的文档存放规则（调用 `project_api.get_document_policy`） | 项目域对象 | 未核实 | 同上 | 每件事零或一次 | 有（项目域路由，见项目域清单） |
| `…/project-knowledge/resolve-document` | tool | 读 | 把「体裁 + 路径」解析成具体存放位置（`project_api.resolve_document_target`） | 项目域对象 | 未核实 | 同上 | 同上 | 有（项目域） |
| `…/project-knowledge/propose-knowledge` | tool | 写 | 提交一条知识晋升候选，引用本 Root 的 findings（`project_api.propose_knowledge`） | 写 `project_knowledge_promotion` | 未核实 | 同上 | 同上 | 有：`POST /v1/project-knowledge/promotions` |
| `…/project-knowledge/list-knowledge-promotions` | tool | 读 | 列出晋升候选的摘要 | 读 `project_knowledge_promotion` | 无 | 同上 | 几乎不用 | 有：`GET /v1/project-knowledge/promotions` |
| `…/project-knowledge/get-knowledge-promotion` | tool | 读 | 读一条晋升候选，可带草稿 | 同上 | 无 | 同上 | 几乎不用 | 有：`GET /v1/project-knowledge/promotion` |
| `…/project-knowledge/record-knowledge-receipt` | tool | 写 | 为已批准的晋升记下 Git 提交回执 | 写 `project_knowledge_promotion` | 未核实 | 负责人批准之后 | 几乎不用 | 有：`POST /v1/project-knowledge/receipt` |
| `work/root-task-execution/list-context` | tool | 读 | 同一个 list-context（第 2 个挂载点） | 读上下文目录 | 无 | 领取后第一步 | 每件事一次 | 无 |
| `work/root-task-execution/read-context` | tool | 读 | 同一个 read-context（第 4 个挂载点） | 读上下文文件 | 无 | 领取后流程中 | 每件事多次 | 无 |
| `work/root-task-execution/append-notes` | tool | 写 | 同一个 append-notes（第 2 个挂载点） | 写 `notes.md` | `work` 变更通知 | 领取后流程中 | 每件事零到几次 | 无 |
| `work/claim` | role | — | 领取协议的说明：调 next-task 拿任务和令牌，按间隔汇报，听从 `control`，做完 submit，做不下去 release（`claim.py:113-135`） | — | — | 用户说「去 OC 领任务」或托管程序自动 | 每次领取 | — |
| `work/claim/register-agent` | tool | 写 | Agent 自报种类、服务哪些项目；托管程序另报机器、并发数、版本、本地定时表（`leases.py:523-570`） | 写 `work_agent_presence` | `work` 变更通知（`principal://…`） | 引导动作 `agent/inventory` 的一步；托管程序启动时（`autopilot/oc_autopilot/oc.py:226`） | 一次性，托管程序每次启动 | 无 |
| `work/claim/next-task` | tool | 写 | 先清理过期租约，再按「全局没暂停 → 没超过持有上限 → 遍历可写范围里的可领自动任务 → 排除托管专属 / 机器不符 / Agent 种类不符」找到第一个并领取；没有就返回原因 `paused` / `busy` / `none` 和被跳过的清单（`leases.py:572-627`） | 写 `work_task_lease`、`work_task_lease_event`、`work_task`（→running）、`inherited.md`、`work_task_offer`、`work_agent_presence` | 变更通知；解决「卡住」「久未领取」消息；审计 `lease-claimed`；非托管调用时还会触发「久未领取」提醒检查 | 用户一句话；托管程序每隔几秒（`oc.py:233`） | 托管：持续；其它：每次对话 | 无 |
| `work/claim/claim-task` | tool | 写 | 指名领取一个「可开始」的任务，手动任务也可以；暂停、种类不符、托管专属、已到上限都会拒绝（`leases.py:629-652`） | 同上 | 同上 | 用户指名让 Agent 做某个任务 | 每个手动任务一次 | 无 |
| `work/claim/report-progress` | tool | 写 | 记一句进展，续期租约，把未送达的回答标成已送达，确认已收到的指令版本，返回当前指令（范围被暂停时会把 continue 改成 pause）（`leases.py:758-810`） | 写 `work_task_lease`、事件 `progress`、可能 `control_acked` | `work` 变更通知 | 领取后流程中，至少每 300 秒 | 每个任务多次 | 无 |
| `work/claim/check-lease` | tool | 写 | 读当前指令并保活，不写时间线；续期最多每个汇报间隔写一次（`leases.py:812-854`） | 写 `work_task_lease`（偶尔）、`work_agent_presence`（节流） | `work` 变更通知（续期时） | 托管程序每隔几秒（`oc.py:238`） | 托管：持续 | 无 |
| `work/claim/ask-human` | tool | 写 | 把租约停在一个问题上（状态改 `waiting_human`，有效期延到 7 天）；若有未读回答则先返回那个回答而不提问（`leases.py:856-898`） | 写 `work_task_lease`、事件 `asked` | 发消息 `work.lease.waiting`；变更通知 | 领取后流程中 Agent 需要人决定时 | 每个任务零到几次 | 无 |
| `work/claim/submit-task` | tool | 写 | 等人或被暂停时拒绝；过完成闸门（findings 非空 + acceptance 有 PASS 行）；通过则任务置 done、租约置 `succeeded`；不通过记 `rejected` 并返回缺什么（`leases.py:900-957`） | 写 `work_task`（→done）、`work_task_lease`、事件 `submitted` / `rejected` | 发消息 `work.lease.completed`，解决 waiting / blocked 消息；审计 `lease-submitted`；返回被解锁的下游任务 | 领取后流程末尾 | 每个任务一次起 | 无 |
| `work/claim/release-task` | tool | 写 | 交还任务：租约置 `released`，任务回到 todo；`blocked=true` 则任务置 blocked 并发「卡住」消息（`leases.py:959-978`） | 写 `work_task_lease`、`work_task`、事件 `released` | 可能发 `work.lease.blocked`；审计 `lease-released` | Agent 做不下去时；托管程序中止会话时（`oc.py:244`） | 偶尔 | 无 |
| `work/plan` | skill（引导动作） | — | 按钮「规划」：问清目标 → 打开 plan-work → 给用户看预览 → 同意后提交 → 报告建了什么（`actions/plan.md`） | 间接：同 commit-plan | 同 commit-plan | 用户点按钮复制一句话 | 每周几次 | — |
| `work/next` | skill（引导动作） | — | 按钮「等我处理的」：只读；列出卡住的、该用户自己动手的、Agent 在等回答的（`actions/next.md`） | 读任务、评论、租约 | 调 `task-lease` 会顺带清理过期租约 | 用户点按钮 | 每天 | — |
| `work/explain` | skill（引导动作） | — | 按钮「讲讲结果」（针对一个任务）：只读；用任务、租约时间线、评论、图讲清结果（`actions/explain.md`）。注意它不读 findings.md（引用清单里没有 read-context） | 读任务、租约、评论、图 | 同上 | 用户点按钮 | 每个任务零或一次 | — |
| `work/tidy` | skill（引导动作） | — | 按钮「整理」：找出状态过时、重复、依赖失效的任务，给清单，用户同意后逐项改状态/改内容/去依赖/归档并留评论（`actions/tidy.md`） | 读写任务、依赖、评论 | 各写操作的通知 | 用户点按钮 | 每周 | — |
| `work/list-tasks` | tool | 读 | 列任务：可按项目、`none`（无项目）、或全部可见；默认不含已归档；上限 1000（`service.py:88-97`） | 读 `work_task`、依赖 | 无 | `work/next`、`work/tidy`；自由对话 | 每次对话 | 有：`GET /v1/work/tasks` |
| `work/get-task` | tool | 读 | 读一个任务（含推导的状态和 Root 归属）（`service.py:99-107`） | 同上 | 无 | `work/explain`、`work/tidy` | 每次对话 | 有：`GET /v1/work/task` |
| `work/ready-tasks` | tool | 读 | 列「可开始」的任务；自动任务还要求材料齐备且可派发（`service.py:116-137`） | 同上 | 无 | `work/next` | 每天 | 有：`GET /v1/work/ready` |
| `work/task-graph` | tool | 读 | 返回任务节点和依赖连线；可全量、按项目、或某任务所在的一整件事（`service.py:139-148`） | 同上 | 无 | `work/explain`、`work/tidy` | 每次对话 | 有：`GET /v1/work/graph` |
| `work/create-task` | tool | 写 | 建一个任务；可带依赖、分配、执行方式、验收标准、简报、整件事说明、幂等键、托管设置（`service.py:863-990`） | 写 `work_task`、依赖、`work_board`、`brief.md`、`spec.md` | `work` 变更通知 | 用户一句话（骨架显示没有技能引用它） | 每周几次 | 有：`POST /v1/work/tasks` |
| `work/update-task` | tool | 写 | 改标题、描述、分配、执行方式、托管设置；分配摘要变了会记变更证据（`service.py:1022-1104`） | 写 `work_task`、`work_plan_change_evidence` | `work` 变更通知 | `work/tidy`；用户一句话 | 每个任务零到几次 | 有：`POST /v1/work/tasks/update` |
| `work/move-task` | tool | 写 | 手动改状态为 todo / running / blocked / done（`ready` 当作 todo）；自动任务不许手动置 done；置 done 需要「批准」权限；置 running 或 done 要求任务当前是可开始或进行中（`service.py:1106-1137`） | 写 `work_task` | `work` 变更通知；不处理相关租约和消息 | `work/tidy`；用户一句话 | 每个手动任务几次 | 有：`POST /v1/work/tasks/move` |
| `work/add-dependency` | tool | 写 | 加一条「等待」关系，先查环；记变更证据（`service.py:1207-1233`） | 写依赖、`work_plan_change_evidence` | `work` 变更通知 | 用户一句话（没有技能引用） | 偶尔 | 有：`POST /v1/work/dependencies/add` |
| `work/remove-dependency` | tool | 写 | 去掉一条依赖；记变更证据（`service.py:1235-1251`） | 同上 | 同上 | `work/tidy` | 偶尔 | 有：`POST /v1/work/dependencies/remove` |
| `work/archive-task` | tool | 写 | 归档一个任务；还有别的任务依赖它时拒绝；记变更证据（`service.py:1253-1267`） | 写 `work_task.active`、`work_plan_change_evidence` | `work` 变更通知；持有它的租约要等下次心跳或过期才结束 | `work/tidy` | 每周 | 有：`POST /v1/work/tasks/archive` |
| `work/add-comment` | tool | 写 | 在任务下加一条评论，作者记为调用者（`service.py:1269-1278`） | 写 `work_task_comment` | `work` 变更通知 | `work/tidy`（归档/改状态时留原因） | 偶尔 | 有：`POST /v1/work/comments` |
| `work/list-comments` | tool | 读 | 按时间正序读任务评论（`service.py:1280-1284`） | 读 `work_task_comment` | 无 | `work/next`、`work/explain` | 每天 | 有：`GET /v1/work/comments` |
| `work/task-lease` | tool | 读（有副作用） | 返回当前租约、最多 20 次历史尝试、时间线；进来先清理过期租约（`leases.py:988-1003`） | 读租约、事件；可能写过期 | 可能触发过期及其消息 | `work/next`、`work/explain` | 每天 | 有：`GET /v1/work/lease` |
| `work/control-task` | tool | 写 | 对持有任务的 Agent 下指令：`stop`（租约置 `revoked`，任务置 blocked）、`pause`、`resume`、`steer`（留一句长期有效的方向）（`leases.py:1005-1058`） | 写租约、事件 `control` / `revoked`、可能写 `work_task` | stop 时发 `work.lease.blocked`；审计 `lease-revoked` 或 `lease-control` | 用户一句话 | 偶尔 | 有：`POST /v1/work/lease/control` |
| `work/answer-task-question` | tool | 写 | 回答 Agent 的提问：租约回到 `active`，有效期恢复为 900 秒，回答标记未送达，等 Agent 下次汇报时取走（`leases.py:1060-1084`） | 写租约、事件 `answered` | 解决 `work.lease.waiting`；审计 `lease-answered` | 用户一句话 | 每个提问一次 | 有：`POST /v1/work/lease/answer` |
| `work/dispatch-status` | tool | 读（有副作用） | 返回派发总览（见 T1-C） | 读开关、租约、在场记录；写挂出记录，可能写过期 | 可能发 `available` / `unclaimed` 消息 | 用户问「现在谁在干什么」 | 每天 | 有：`GET /v1/work/dispatch` |
| `work/set-dispatch-pause` | tool | 写 | 暂停或恢复派发；带项目则只管该项目，不带则全局（仅所有者）（`leases.py:1217-1253`） | 写 `work_dispatch_control`、挂出记录 | 变更通知；审计 `dispatch-pause`；刷新「有任务等领取」消息 | 用户一句话 | 每周或更少 | 有：`POST /v1/work/dispatch/pause` |

小结：66 个节点里，Tool 的独立实现只有 36 个（上下文类 5 个实现挂了 13 处；项目知识 6 个属于项目域）。

---

### T3 HTTP 路由表（24 条）

权限通用规则：全部要求登录凭据（Bearer）。之后由应用层按任务所在范围判权（`bootstrap/services.py:905-911`）：任务有项目 → 该项目的权限；无项目 → 租户级 `work.task` 权限。下表「权限要求」写的是动作名。

| 方法 路径 | 做什么 | 读写哪些对象 | 前端调用方 | 权限要求 |
|---|---|---|---|---|
| `GET /v1/work/tasks` | 列任务（`project`、`include_archived`、`limit`） | 读任务、依赖 | 无前端调用（`frontend/contract/task.ts:62` 只有类型注释）。后端变更流用它探测可见性（`http_api/changes.py:132`） | read |
| `GET /v1/work/task` | 读一个任务 | 同上 | `frontend/workspace/src/query/views/work.ts:89` → `surfaces/work/work-surface.tsx`、`frontend/web/src/mobile-next/MobileTaskDetail.tsx` | read |
| `GET /v1/work/board` | 看板一列（`status`、`level`、`query`、`cursor`） | 同上 | `views/work.ts:70` → `surfaces/work/task-board.tsx`、`query/command-search.ts`（命令面板）；`views/space.ts:106`（项目页的任务计数，一次并发 4 个请求） | read |
| `GET /v1/work/dag` | 一件事的完整图 | 同上 | `views/work.ts:75` → `work-surface.tsx`；`views/mobile-next.ts:62` | read |
| `GET /v1/work/graph` | 任务图 | 同上 | 无前端调用 | read |
| `GET /v1/work/ready` | 可开始的任务 | 同上 | 无前端调用 | read |
| `GET /v1/work/records` | Root 任务翻页（含已归档） | 同上 | 无前端调用（解析函数 `taskRecordPage` 在 `views/project-tasks.ts:95` 还在，但没人调） | read |
| `GET /v1/work/context` | 任务上下文整包：brief / inherited / notes / findings / acceptance（Root 多 spec）的正文 | 读上下文文件 | `views/work.ts:96` → `work-surface.tsx`、`MobileTaskDetail.tsx` | read |
| `POST /v1/work/tasks` | 建任务 | 写任务、依赖、`work_board`、上下文文件 | `views/project-tasks.ts:214` → `work-surface.tsx:140,150` | create |
| `POST /v1/work/tasks/update` | 改任务 | 写任务、变更证据 | 无前端调用 | update |
| `POST /v1/work/tasks/upgrade-profiles` | 把任务的团队档案版本升到当前版本（`service.py:992-1020`） | 写任务元数据、变更证据 | 无前端调用；**也没有 MCP Tool** | update |
| `POST /v1/work/tasks/move` | 改状态 | 写任务 | `views/project-tasks.ts:225` → `work-surface.tsx:174,271`、`surfaces/space/space-surface.tsx:293,363`、`MobileTaskDetail.tsx:28` | update；置 done 另需 approve |
| `POST /v1/work/dependencies/add` | 加依赖 | 写依赖、变更证据 | `project-tasks.ts:226` → `work-surface.tsx:273` | update |
| `POST /v1/work/dependencies/remove` | 去依赖 | 同上 | `project-tasks.ts:227` → `work-surface.tsx:273` | update |
| `POST /v1/work/tasks/archive` | 归档 | 写任务、变更证据 | `project-tasks.ts:228` → `work-surface.tsx:271` | delete |
| `POST /v1/work/comments` | 加评论 | 写评论 | 封装存在（`project-tasks.ts:229`，动作名 `comment`），但没有任何界面发出这个动作 → 实际无前端调用 | create |
| `GET /v1/work/comments` | 读评论 | 读评论 | 无前端调用 | read |
| `GET /v1/work/lease` | 任务的当前租约、历史尝试、时间线 | 读租约、事件（顺带清理过期） | `views/dispatch.ts:54` → `surfaces/work/lease-panel.tsx`、`MobileTaskDetail.tsx` | read |
| `POST /v1/work/lease/control` | 停止 / 暂停 / 继续 / 指方向 | 写租约、事件、可能写任务 | `dispatch.ts:63` → `lease-panel.tsx`、`MobileTaskDetail.tsx` | update |
| `POST /v1/work/lease/answer` | 回答 Agent 的提问 | 写租约、事件 | `dispatch.ts:73` → `lease-panel.tsx`、`MobileTaskDetail.tsx` | update |
| `GET /v1/work/dispatch` | 派发总览 | 读开关、租约、在场记录（顺带写挂出记录、发提醒） | `dispatch.ts:38` → `surfaces/agent/agent-connections.tsx`、`work-surface.tsx`（含按项目的 `:308`）、`surfaces/automation/running-surface.tsx`、`surfaces/automation/machines.tsx`；手机端 `views/mobile-next.ts` | 只返回调用者可写的范围 |
| `POST /v1/work/dispatch/pause` | 暂停/恢复派发 | 写 `work_dispatch_control` | `dispatch.ts:43` → `work-surface.tsx`、`running-surface.tsx` | 按项目：update；全局：仅所有者 |
| `POST /v1/work/dispatch/sweep` | 立即跑一次清扫 | 可能写租约、任务、挂出记录、消息 | 无前端调用；无 MCP Tool | 仅所有者 |
| `POST /v1/work/machines/remove` | 把一台托管机器从视图里移除，并返回它用过的凭据标签让调用方去吊销 | 删 `work_agent_presence` 行 | `dispatch.ts:213` → `surfaces/automation/machines.tsx`（随后前端再逐个调 `DELETE /v1/account/hands/hand/{label}`） | 登录即可；只能删自己名下的 |

错误码差异：前 8 条 GET 由专用控制器处理，权限不足和找不到都回 404（`http_api/query.py:36-37`）；其余 16 条走通用路由，权限不足回 403（`http_api/routing.py:124-125`）。

---

### T4 内部自动过程表

| 过程 | 触发条件 | 做什么 |
|---|---|---|
| 派发清扫线程 | 服务进程启动时开一个后台线程（`hosts/service/main.py:58-59`、`dispatch_sweeper.py`）；周期 = max(30, min(久未领取阈值/4, 300)) 秒，默认 300 秒 | 调 `sweep_unattended`：让到期租约过期、补完未完成的「退回看板」、对每个项目和「无项目」范围检查久未领取 |
| 顺路过期 | 每次 `next-task`、`claim-task`、`task-lease`、`dispatch-status` 进来时（`_expire_due`，`leases.py:407-420`） | 同上的前半段：处理到期的开放租约和未结清的退回 |
| 单个租约过期 | 持有者任意调用时发现自己已到期（`leases.py:470-471`）或被清扫扫到 | 租约置 `expired`；任务退回 todo；连续第 3 次过期则任务置 blocked、标 `exhausted`、发「卡住」消息；记事件 `expired` |
| 任务已关闭时收回租约 | 持有者下次调用或过期处理时，发现任务已 done 或已归档（`leases.py:482-495`） | 租约置 `revoked`，原因 `task-closed`；记事件；解决「等你回答」消息。**不是在任务被关闭的那一刻发生** |
| 两步退回 | 租约非成功结束时（`leases.py:327-372`） | 先把租约关掉并标 `give_back: pending`，再把任务从 running 移到 todo 或 blocked，然后标 `done`。第二步失败就留着标记，等下一次清扫补做。任务已被人手动改过或已有新持有者时不动任务 |
| 领取时抢占失败回滚 | 领取时任务版本已变（`leases.py:705-712`） | 新建的租约立刻置 `released`，原因 `task-changed`，向调用者报冲突 |
| 挂出记录同步 | 领取、提交、交还、停止、暂停开关变化、清扫、读派发总览（`_refresh_attention`，`leases.py:295-314`） | 让 `work_task_offer` 等于该范围当前可领的自动任务集合，保留首次挂出时间 |
| 消息 `work.dispatch.available` | 某范围有可领自动任务且没有同类未解决消息 | 发一条「项目 X 有 N 个任务等待 Agent 领取」；可领集合变空时解决。每个范围最多一条未解决 |
| 消息 `work.dispatch.unclaimed` | 某任务挂出超过 1800 秒仍无人领 | 发一条「Task #N 等待较久，仍没有 Agent 领取」；任务被领取或不再可领时解决 |
| 消息 `work.lease.waiting` | `ask-human` | 发「Task #N 的执行正在等你回答」（不含问题原文）；回答、提交、交还、过期、停止时解决 |
| 消息 `work.lease.blocked` | 交还时 `blocked=true`、被人停止、连续过期耗尽 | 发「Task #N 的执行已阻塞：原因」；只在任务被再次领取或提交成功时解决 |
| 消息 `work.lease.completed` | `submit-task` 成功 | 发「Task #N 已由 Agent 完成」 |
| 暂停覆盖指令 | `report-progress` / `check-lease` 返回前（`leases.py:800-804, 841-845`） | 范围被暂停且人的指令是 continue 时，把返回给 Agent 的指令改成 pause |
| 回答送达标记 | `report-progress` 或 `ask-human` 读到未送达回答时 | 把 `answer.delivered` 置 true |
| 在场刷新与节流 | `register-agent`、`next-task`、`claim-task`、`check-lease` | 更新 `last_seen_at`；托管程序的高频调用 30 秒内不重复写（`leases.py:506-509`）；90 秒内有心跳算在线（`leases.py:54`） |
| 只授权未自报的 Agent 上名册 | 每次读派发总览 | 从账号模块取当前有效的 Agent 授权，凡是没写过在场记录的，临时拼一行 `registered: false`（`leases.py:1087-1121`）；不落库 |
| 上游结论汇编 | 领取成功后（`leases.py:713-717`） | 读直接上游的 findings.md，重写本任务的 inherited.md |
| 材料齐备标记 | `commit-plan` 末尾从 Root 往回逐个；单独 `create-task` 且带简报的自动任务（`service.py:811-822, 978-988`） | 把 `oc_materials_committed` 置 1，任务才可被领取。目的：整批任务建完之前不让源头任务被抢先领走 |
| 状态与 Root 推导 | 每次读任务（`service.py:1735-1743`） | 读全部任务和依赖 → 检查无环（有环直接报错）→ 推导 `ready` → 推导每个任务的 Root |
| 团队档案版本复核 | 领取时算执行描述符、每次生成元数据时（`service.py:1420-1442`） | 任务钉住的档案版本与当前版本不一致就报 `upgrade_required`，该任务领不了 |
| 幂等去重 | 建任务带幂等键；提交规划 | 同范围同键的活动任务直接返回已有；同 digest 的回执直接返回已有 |
| 变更证据追加 | 分配变更、加/去依赖、归档 | 向 `work_plan_change_evidence` 追加一行 |
| 变更通知 | 任务写入（`_committed_task`，带 `origin: task`）、租约保存、时间线追加、上下文文件写入、在场记录写入（`principal://…`）、按项目暂停（`project://…`）、全局暂停（`work://dispatch`） | 向资源变更流发一条 `work` 通知，前端据此刷新；变更流按 `GET /v1/work/task` 或 `/tasks` 探测接收者是否可见（`changes.py:128-136`） |
| 审计回执 | 领取、提交、交还、停止、指令、回答、暂停开关、移除机器 | 追加一条审计记录 |
| 看板缓存 | 读看板 | 15 秒内复用同一份全量任务快照；任何任务写入清空 |
| 自动化模块代建任务 | 中控 Agent 调 `automation/router/open-work`（`automation/.../service.py:483`） | 调 `create_task` 建一个自动、「不需要团队」的任务；来自外部内容且未授权自动处理时先建成手动任务等人确认；有每日新建上限 |
| 自动化模块确认 | `POST /v1/automation/work/confirm`（`automation/.../service.py:353-372`） | 同意：把任务改成自动、「不需要团队」；拒绝：归档任务 |
| 空间任务卡片 | 读空间树 / 导出 | 把每个可见任务现算成 `work/{id}/task.md` |
| 迁移 `work.tasks.v1` | 首次建库（`bootstrap/storage.py:55-59`） | 建 `work_board`、`work_task`、`work_task_dependency`、`work_task_comment` |
| 迁移 `work.leases.v1` | 同上（`storage.py:62-67`） | 建租约、事件、挂出、暂停开关、在场 5 张表 |
| 迁移 `work.planning.v1`（基线） | 同上（`object_db.py:391`） | 建回执和变更证据表（`project` 必填版） |
| 迁移 `work.planning.v2` | 同上（`storage.py:70-75`） | 通过 `_next` 临时表重建上面两张表，`project` 改可空 |
| 迁移 `work.tasks.v2` | 同上（`storage.py:78-83`） | 通过 6 张 `_next` 临时表重建任务、依赖、评论、租约、事件、挂出，`project` 改可空，键改为全局任务号，保留自增水位 |
| 迁移 `retired.drop.v1` | 同上（`automation/adapters/sql_repository.py:50-67`） | 删 `automation_attempt_binding`、`task_session_binding`、`automation_runner`、`automation_lane`、`project_automation_policy` |

---

### T4b 状态机

#### 任务（存储 4 态 + 归档标记；对外 6 态）

| 状态 | 进入方式 | 可去往 | 由谁推动 |
|---|---|---|---|
| `todo`（待办，上游未完成） | 新建；手动 `move-task`；租约交还（不带 blocked）；租约过期（未耗尽）；任何时候 `move-task todo`（包括从 done 重开） | `ready`（推导）、`blocked`、归档 | 人或 Agent（手动）；系统（租约退回） |
| `ready`（可开始） | 不存储：`todo` 且全部上游 `done` 时自动呈现 | `running`、`blocked`、`done`（仅手动任务）、归档 | 系统推导 |
| `running`（进行中） | Agent 领取（`next-task` / `claim-task`）；手动 `move-task running`（要求当前是 ready 或 running） | `done`、`todo`、`blocked` | Agent 领取；人手动 |
| `blocked`（卡住） | 手动 `move-task blocked`；`release-task blocked=true`；人 `control-task stop`；连续 3 次租约过期 | `todo`（手动移回，之后才可再被领取） | 人；Agent；系统。**不能直接去 done**（见 T5-7） |
| `done`（完成） | 自动任务：只能由持有者 `submit-task` 且通过完成闸门；手动任务：`move-task done`（需批准权限，当前须是 ready 或 running）或持有者 `submit-task` | `todo` / `running` / `blocked`（手动改回，没有限制） | Agent（提交）；人（手动） |
| `archived`（已归档） | `archive-task`，前提是没有别的任务依赖它；自动化模块拒绝确认时 | 无（没有取消归档） | 人；Agent（整理）；自动化模块 |

#### 租约（6 态）

| 状态 | 进入方式 | 可去往 | 由谁推动 |
|---|---|---|---|
| `active`（执行中） | 领取成功；人回答了问题 | `waiting_human`、`succeeded`、`released`、`expired`、`revoked` | Agent；人 |
| `waiting_human`（等人回答） | `ask-human`（有效期变 7 天） | `active`（回答）、`released`、`expired`、`revoked` | Agent 发问；人回答 |
| `succeeded`（成功） | `submit-task` 通过完成闸门 | 终态 | Agent |
| `released`（已交还） | `release-task`；领取时任务已变（原因 `task-changed`） | 终态 | Agent；系统 |
| `expired`（过期） | 到期未续（默认 900 秒无汇报） | 终态 | 系统 |
| `revoked`（被收回） | 人 `control-task stop`；任务已 done 或已归档（原因 `task-closed`） | 终态 | 人；系统 |

租约之内还有三层小状态：
- 人的指令 `control.desired`：`continue` / `pause` / `stop`；返回给 Agent 时还会出现 `wait`（等人回答时）。人的动作有 4 个：`stop`、`pause`、`resume`、`steer`。
- 指令是否送达：`control_revision` 与 `acked_control_revision` 比较。
- 退回是否结清：`give_back.state` 为 `pending` / `done`。

---

### T5 发现

1. **`*_next` 不是 8 张表，是迁移过程中的临时名字。** 它们在同一条迁移里建表、复制、再改名成正式表（`adapters/objectdb_store.py:66-171`、`adapters/objectdb_receipts.py:13-49`）。骨架把它们当成独立表列出，实际库里不存在。
2. **4 张旧表已被删表迁移删除，但建表 SQL 还留在基线里。** `task_session_binding`、`automation_attempt_binding`、`automation_runner`、`automation_lane`（`platform/persistence/object_db.py:210-273, 387-389`）先建后删（`modules/automation/adapters/sql_repository.py:50-67`）。没有任何代码读写。
3. **`work_board` 只写不读。** 唯一的写入在 `objectdb_store.py:284-287`，全仓没有读取，只当外键目标。
4. **已退役的路由字段仍在签名和元数据里。** `lane_ref`、`hand_ref`、`host_selector`（`service.py:872-873, 1026-1028, 1672-1678`），每次编辑都往元数据写三个空串（`service.py:1718-1721`，白名单 `projection.py:17-19`）。
5. **HTTP 建任务能传 MCP 不暴露的内部参数。** 通用路由把请求体原样当关键字参数传入（`http_api/routing.py:112-114`），而 `create_task` 的签名里有 `_publish_materials`、`plan_receipt_ref`、`lane_ref` 等（`service.py:863-880`）。MCP Tool 只开放了其中一部分（`capabilities/work/role.py:57-77`）。HTTP 和 MCP 对同一个动作的入参范围不一致。
6. **手动任务置 done 的「证据闸门」分支走不到。** `service.py:1119-1130`：只要配置了 `access_authorize` 就走权限分支，而它在装配时总是配置的（`bootstrap/services.py:349`）。结果是两套规则：自动任务完成必须有 findings + PASS 行且人不能手动完成；手动任务完成只看「批准」权限，不看任何证据。
7. **卡住的任务不能直接标完成，报错还有误导。** `move-task done` 要求当前对外状态是 ready 或 running（`service.py:1131-1132, 1645-1651`），blocked 任务会得到「task dependencies are not complete」。
8. **「卡住」消息的指引与实际不符。** 消息写「把 Task 移回待办即可重新派发」（`application/lease_messages.py:117`），但手动移回待办不会解决这条消息；只有任务被再次领取或提交成功才解决（`leases.py:723, 947`；`move_task` 里没有任何消息处理，`service.py:1106-1137`）。
9. **人手动关掉任务时，租约不会立刻结束。** 只在持有者下次调用或租约到期时才收回（`leases.py:386-389, 472-473, 482-495`）。若租约正处于等人回答（有效期 7 天，`policies/task_lease.py:69`、`leases.py:888`）而 Agent 不再回来，它会在「正在执行」列表里最多挂 7 天。
10. **标着「读」的操作有写入。** `dispatch-status` 会让租约过期、同步挂出记录、发提醒消息（`leases.py:1182, 1189`）；`task-lease` 会让租约过期（`leases.py:992`）。两者在 MCP 上都标了 `read_only`（`role.py:152-158, 193-199`）。
11. **同一批任务有 9 种读法。** `list_tasks`、`get_task`、`ready_tasks`、`task_graph`、`task_board`、`task_records`、`task_dag`、`planning_context.existing_work`、空间的 `task.md` 卡片。其中看板、记录页、完整图、上下文整包只有 HTTP（`http_api/work.py:25-29`）；MCP 没有看板。
12. **7 条路由没有任何前端调用。** `GET /v1/work/graph`、`GET /v1/work/ready`、`GET /v1/work/records`、`GET /v1/work/comments`、`POST /v1/work/tasks/update`、`POST /v1/work/tasks/upgrade-profiles`、`POST /v1/work/dispatch/sweep`（`GET /v1/work/tasks` 也无前端调用，但后端变更流在用，`changes.py:132`）。`POST /v1/work/comments` 有封装但没有界面入口。**前端因此完全看不到也写不了评论，也改不了任务标题和描述。**
13. **MCP 与 HTTP 能力不对称。** 只有 MCP：规划（预览/提交/回执/变更证据）、整个领取协议、上下文文件的单文件读写。只有 HTTP：升级团队档案版本（`routes.py:40`）、手动清扫（`:52`）、移除机器（`:53`）、看板、完整图。
14. **`GET /v1/work/context` 的默认读取量只有 500 字节。** 控制器把 `limit` 当作字节预算，而该路径的默认 `limit` 落在兜底的 500（`http_api/work.py:35-36, 58`）。前端显式传了 262144，所以没暴露。
15. **同一域内错误码不一致。** 专用 GET 控制器把无权限回成 404（`http_api/query.py:36-37`），通用路由回 403（`http_api/routing.py:124-125`）。
16. **13 个上下文 Tool 节点只有 5 个实现。** `read-context` 挂了 4 处，`list-context`、`append-notes`、`write-result`、`append-result` 各 2 处（`capabilities/work/execution.py:28-29`、`publication.py:31, 51`）。普通任务和 Root 任务两套执行角色的 Tool 完全相同，只差说明文字和 Root 多出的项目知识。
17. **「谁来做」有 4 套并存的表达。** 团队档案分配 `allocation`（3 种状态 × 3 种参与方式 × 版本钉住 × 摘要，`service.py:583-709`）、由它推出的 `hand`（Agent 种类）、托管专用的 `machine` + `agent`（`service.py:1654-1666`）、旧的 `assignee`（`projection.py:32-52`）。另有 3 个派生开关 `dispatchable`、`materials_committed`、`requires_default_execution`；最后一个只被输出，没有任何代码读它（`projection.py:97`、`service.py:461`）。
18. **状态词表有 5 套。** 存储 4 态；对外 6 态；看板只收 5 态（不含 archived，`service.py:160`）；`move-task` 把 `ready` 当 `todo`（`service.py:1110-1111`）；租约 6 态外加指令 4 值、退回 2 值、Agent 可达性 2 值（`on_call` / `needs_reminder`）、唤醒级别 2 值。
19. **Root 是推导出来的，改一条依赖就会变。** 「没有下游的任务」就是 Root（`domain/graph.py:62-117`）。看板默认只显示 Root（`service.py:171`）。一个任务通向两个 Root 时角色变成 `shared`：它不出现在默认看板上，也无法被领取执行（`policies/task_collaboration.py:70-77`）。界面上加一条依赖就可能造出这种状态。
20. **回答问题和下指令各有 3 个入口。** MCP `work/answer-task-question` / `work/control-task`（`role.py:164-190`）、HTTP `/v1/work/lease/answer` / `/control`、中控 Agent 的 `automation/router/relay-answer` / `control`（`modules/automation/application/service.py:545-566`）。建任务也有 3 个入口：`create-task`、`commit-plan`、`automation/router/open-work`（`automation/.../service.py:483`），后者默认值不同（自动 + 不需要团队 + 每日上限）。
21. **在场记录只增不减。** 删除途径只有「移除机器」，且只删带机器的行（`leases.py:1267-1274`）。普通 Agent 自报后永远留在名册里。名册另一半来自账号授权（`leases.py:1087-1121`），两处拼接。Work 和自动化模块各自接了不同的授权来源函数（`bootstrap/services.py:562` 与 `:576`）。
22. **评论分不清是人写的还是 Agent 代写的。** 评论作者只记 principal（`service.py:1274-1276`），而租约事件会记 `via`（`leases.py:218-228`）。
23. **引导动作与实际规则有出入。** `work/tidy` 让 Agent 用 `move-task` 更新「实际已做完」的任务（`actions/tidy.md`），但自动任务手动置 done 会被拒绝（`service.py:1114-1118`）。`work/explain` 的引用清单没有 `read-context`（`actions.py:20-21`），讲结果时读不到 findings.md 和 acceptance.md 这两份真正的结果文件。`work/next` 逐个任务调 `task-lease` 找问题，而 `dispatch-status` 一次就能返回所有持有中的问题。
24. **规划提交不是一个事务。** 任务逐个创建，回执最后写（`service.py:779-850`）；中途失败靠同一 digest 重试去重。`brief.md` 里的小节叫「Depends on plan keys」，但写进去的是任务号（`service.py:783, 927, 1537`）。
25. **旧时代用语残留。** 「Task Sessions」（`role.py:230-232`、`application/task_context.py:80`）；发布说明里的「the automation evidence check owns the later transition to done」（`publication.py:22-25`），与现行的 submit-task 流程不符；常量 `SPRITE_ONLINE_SECONDS`（`leases.py:54`）；审计目标 `cockpit://work/dispatch`（`bootstrap/services.py:842`）；`domain.yaml:19` 仍指向 `check_task_sessions`；租约引用用 `task://lease/…`（`lease_messages.py:40`）而任务用 `work://task/…`。
26. **事件种类没有约束。** `EVENT_KINDS` 常量定义了 11 种（`policies/task_lease.py:38-41`），但表里 `kind` 是自由文本，写入时不校验（`objectdb_leases.py:236-245`）。
27. **两个只读 Tool 没有任何技能引用。** `work/planning/plan-receipt` 和 `work/planning/task-change-evidence` 对应的两张表（回执、变更证据）只有这两个 Tool 能读，没有 HTTP、没有前端。等于写了没人看。

---
