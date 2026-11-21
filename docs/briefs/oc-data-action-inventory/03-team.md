## 3. 团队（Team）

范围：`oc_app/modules/team`、`oc_app/capabilities/team`、`oc_app/http_api/team.py` 及其在 `oc_app/bootstrap` 的装配；表 `oc_team_*`、`oc_usage_*`；Team 声明文件。全部取自代码，未运行测试或服务。

读表前先知道四件事：

1. **「预计频次」一律是按操作性质做的估计**，不是实测。产品没有用量统计接口可读。
2. **Team 的"角色、技能、工具"不在数据库里。** 它们是随产品内置的 Python 类 + Markdown 正文（`oc_app/capabilities/team/`），启动时编进"托管运行图"；数据库里只存"对它们的改动提案和周边流水"。
3. **服务端只有一种模式：托管运行图是 Team 的唯一权威**（`oc_app/bootstrap/service.py:31-45`、`graph_managed.py:64`）。草案被批准后直接改运行图并发布，不再走"批准后开 PR"。
4. **155 个 Team 工具里，116 个是把调用转发到外部 MCP 服务，39 个是 OC 自己实现的 `team/ops/*`。** 外部转发都经"Agent 网关"，没配 `OC_GATEWAY_URL` 时 7 条绑定全部标为不可用（`oc_app/platform/connectors/agent_gateway/channel.py:121-128`）。

骨架核对：`mcp-team.md` 的 251 个节点全部落表：T2a 53 个，T2b 角色 42 个、Skill 节点 40 个、工具节点 116 个。

「未核实」表示我没有读到足以下结论的代码。
### T1 数据对象表

路径省略前缀时：`cap/` = `oc_app/capabilities/team/`，`mod/` = `oc_app/modules/team/`。`oc_team_record` 的每一行是 `(kind, id, revision, position, payload JSON)`，下面每个 kind 单列一行。保存方式是"整类读出 → 改 → 整类比对写回"（`mod/adapters/sql_state.py:109-130`），所以没有单行删除接口；除特别说明外，**这些记录都没有删除途径**。

#### A. 数据库里的对象

| 对象 | 存放位置 | 关键字段与状态取值 | 含义 | 产生途径 | 更新与删除途径 | 谁读它 | 是否仍在用 | 预计频次 |
|---|---|---|---|---|---|---|---|---|
| Team 库启用标记 | 表 `oc_team_authority`（单行 id=1） | `state`: `verified` / `active`；`source_digest`、`format_version`、`activated_at` | 一个开关：Team 记录表是否已启用。不是 `active` 时所有 Team 记录读写都报错 | 安装时 `deployment/personal_owner_bootstrap.py` 调 `initialize_empty`；或运维用 `oc_app/hosts/cli/owner_storage.py --dataset team` 从旧文件导入 | 导入流程 `verified → active`（`oc_app/bootstrap/owner_import.py:258-271`）；无删除 | 每次 Team 记录读写（`sql_state.py:97-100`） | 活跃（每次访问都查） | 写：每个实例一次 |
| 旧的分类表 | 表 `oc_team_draft`、`oc_team_run`、`oc_team_routine`、`oc_team_promotion`、`oc_team_taskset`、`oc_team_acquisition`、`oc_team_learning_task`、`oc_team_learning_batch`、`oc_team_recommendation`、`oc_team_suggestion` | `id, revision, position, payload` | 第一版每类一张表 | 迁移 `team.v1` 建表 | 迁移 `team.v2` 把数据并入 `oc_team_record` 后 **DROP**（`sql_state.py:28-38`） | 无 | 残留：只存在于迁移脚本，升级后库里没有这些表 | 0 |
| 草案 `draft` | `oc_team_record` kind=`draft`，id=`trd_…` | `status`: `pending` / `approved` / `dismissed` / `revision_requested`；`kind`（自由文本，实际出现：`skill_evolution`、候选种类 `skill`/`plugin`/`role`/`tool`/`mcp`/`repository`、`reconciliation-candidate`、Agent 自填）；`target_scope`: `role` / `resource`；`name`、`title`、`reason`、`effect`、`body`、`source`（`cockpit` / `team-construction:<id>` / `team-construction:skillopt-sleep` / `reconciliation:<run>`）、`project`、`idempotency_key`、`decision{by,at,note,status,result}`；`graph{review, outbox, approved_digest, approval_ref, release_approval_ref, commit_receipt, release_receipt}`，其中 `outbox`: `unapproved` / `pending` / `committed` / `requested` / `cancelled`；可选 `expertcompose` | 一张"想改团队"的申请单，等人批 | MCP `team/ops/govern/create-draft`、`promote-run`、`promote-capability`、`team/ops/develop/submit-capability-change`；HTTP `POST /v1/team/drafts`；对账模块 `reconciliation` 的 `create_team_draft` 步骤（`oc_app/modules/reconciliation/application/service.py:722-732`） | `decide-draft`（定状态）、`review-draft-graph`（写 `graph.review`）、`dispatch-draft-graph`（推进 `outbox`）；无删除 | 界面「团队 → 审核」、手机审核页、`list-drafts` / `get-draft`、建设记录回读自己的草案 | 活跃 | 低：每月几张到几十张 |
| 演化运行 `run` | kind=`run`，id=`trun_…`，只留最近 200 条（`mod/application/ops_service.py:404-408`） | `status`: `candidate` / `no_change`（由 provider 返回，`mod/providers/skillopt_sleep/server.py:138`）；`accepted`、`proposal`（候选 Skill 正文）、`skill`、`taskset_id`、`backend`、`model`、`dry_run`、`requested_by`、`started_at`、`ended_at`、`draft_id`、`stage_id` | 一次"让工具自动改写某个技能说明"的运行结果 | `run-skill-evolution`、`run-routine-now`；cron 自己跑的不入库，只在查询时从 provider 目录读回 | `promote-run` 回填 `draft_id`；超 200 条时最旧的被挤掉 | 界面「团队 → 学习」、`list-runs` / `get-run` | 依赖外部工具：SkillOpt 被列为产品包禁用依赖（见 T5-3），打包安装里跑不起来 | 极低 |
| 例程 `routine` | kind=`routine`，id=`trt_…` | `status`: `active` / `disabled`（代码里还判断 `retired`，但**没有任何地方写入 `retired`**，`ops_service.py:216,293`）；`name`、`skill`、`taskset_id`、`backend`、`model`、`max_tasks`、`edit_budget`、`schedule{kind:daily,hour,minute}`、`authority_ceiling: propose` | OC 对"本机 crontab 里一条每日任务"的登记 | `create-routine`（先让 SkillOpt 装 crontab，成功才记） | `disable-routine`、`restore-routine`；无删除 | 界面「团队 → 学习」、`list-routines`、`list-runs` | 同上，依赖 SkillOpt 与本机 crontab | 极低 |
| 运行转草案对照 `promotion` | kind=`promotion`，id=run_id | `{run_id, draft_id}` | 记住"哪次运行已经转成了哪张草案"，防止重复转 | `promote-run` | 无 | `list-runs` / `get-run` | 同 run | 极低 |
| 任务集 `taskset` | kind=`taskset`，id=`tset_…`；跑的时候另导出只读文件 `sql-exports/tasksets/<id>.json` | `format: skillopt_sleep.tasks.v1`、`skill`、`reviewed: true`、`reviewed_by`、`reviewed_at`、`note`、`n_sessions`、`tasks[]`（每条 `id`、`intent`、`split`: `train` / `val` / `test`、`outcome`、`reference`、`rubric`…） | 一批人审过的例题，用来评价技能改得好不好 | `submit-taskset`、HTTP `POST /v1/team/ops/tasksets` | **不可改**（内容不同直接拒绝，`sql_state.py:176-186`）；无删除 | `run-skill-evolution`、`create-routine`、界面 | 同 run | 极低 |
| 能力建设记录 `acquisition` | kind=`acquisition`，id=`ta_<24 hex>`，查询只返回最近 100 条 | `status`: `active` / `paused` / `waiting_input` / `completed`（后两者多为读取时按草案与回执推算）；`stage`: `inspect` / `discover` / `adapt` / `prepare` / `validate` / `review` / `effective`；`outcome`: 空 / `no_change` / `recommendation_only` / `applied`；`goal`: `introduce` / `improve` / `equip` / `merge` / `retire` / `diagnose`；`steps[]`（`inspect`/`prepare`/`validate`/`review`/`effective`，各自 `pending`/`current`/`done`/`skipped`）；`revision`、`controller_generation`、`requirements[]`、`searches[]`、`draft_ids[]`、`assistant{active_run_id,status}`（`idle`/`superseded`/`paused`/`resuming`）、`completion`；内嵌：**候选** `candidates[]`（`status`: `discovered`/`catalogued`/`staged`/`failed`，`kind`: `skill`/`plugin`/`role`/`tool`/`mcp`/`repository`，`files` 为 base64 全文，`digest`、`components[]`、`checks[]`）；**改动** `changes[]`（`status`: `prepared`/`superseded`/`submitted`）；**验证** `validations[]`（检查类 `status`: `complete`/`needs-adaptation`/`incomplete`/`failed`/`blocked`；目标运行时类 `outcome`: `passed`/`findings`/`failed`）；**事件** `events[]`（`created`、`requirement-added`、`construction-goal-refined`、`construction-pause`、`construction-resume`、`construction-completed`、`assistant-run-bound`、`searched`、`source-added`、`candidate-staged`、`candidate-stage-failed`、`candidate-checked`、`change-prepared`、`target-validation-recorded`、`draft-created`） | 一件"给团队加一项或改一项能力"的全过程档案：想要什么、找到哪些方案、下载了什么、检查结果、送审了哪张单 | `create-acquisition`、HTTP `POST /v1/team/ops/acquisitions` | discover / develop 下全部写工具及同名 HTTP；无删除 | 界面「团队 → 建设」（`team-acquisition.tsx`）、`list-acquisitions` / `get-acquisition` | 活跃，但"搜索 / 固定"要能访问外网 | 很低：每月几条，每条内部十几次写 |
| 学习任务 `learning_task` | kind=`learning_task` | payload 以 `task_id` 为主键，其余字段代码中无定义 | 旧"学习"功能的数据 | 无（只有旧数据导入脚本 `mod/adapters/migration.py:52-59` 会写） | 无 | 无：`SqlLearningRepository`（`sql_state.py:259`）没有任何调用方 | **残留** | 0 |
| 学习批次 `learning_batch` | kind=`learning_batch` | 主键 `batch_id` | 同上 | 同上 | 无 | 无 | **残留** | 0 |
| 学习建议 `recommendation` | kind=`recommendation` | 主键 `recommendation_id` | 同上 | 同上 | 无 | 无 | **残留** | 0 |
| 建议集 `suggestion` | kind=`suggestion`，id=`team` 或 `project:<slug>` | `document[]`；Team 类每条 `{id,type,priority,title,targets,reason,handoff}`，`type`: `merge`/`disable`/`sharpen`/`scope`/`describe`/`add`；项目类 `{id,type,priority,title,reason,evidence,handoff}`，`type`: `stalled`/`focus`/`debt`/`attribution`/`horizon`/`other`；`priority`: `high`/`medium`/`low` | 外部分析脚本写进来的"建议清单"，每个范围只留最新一份 | 命令行 `oc_app/hosts/cli/team_suggestions.py`、`project_suggestions.py`（从标准输入读 JSON） | 同命令整份覆盖；无删除 | **没找到读它的代码**：`SqlSuggestions.read`（`sql_state.py:285`）无调用方，无 HTTP、无 MCP | **残留**（只写不读） | 0（除非有人手动跑命令） |
| 用量库启用标记 | 表 `oc_usage_authority` | 同 Team 启用标记 | 用量表是否启用 | 同上（dataset=`usage`） | 同上 | 用量读写 | 活跃 | 一次 |
| 用量事件 | 表 `oc_usage_event`，主键 `(source, event_key)` | `ts`、`ingested_at`、`name`、`kind`（实际写入：`mcp`、`skill`；定义了但无人写：`learn_deposit`/`reflect_run`/`skill_candidate`/`skill_promoted`）、`hand`、`user`、`outcome`（失败类：`error`/`crashed`/`timed_out`/`gave_up`/`fail`/`failed`/`blocked` 不计数）、`count`、`envelope` | "某个技能或某个外部工具服务被用了几次"的计数流水，只有名字和次数，不含内容 | 定时进程 `oc_app/hosts/workers/team_usage.py`（抓网关计数）、常驻进程 `team_otel.py`（收 Claude Code 遥测）、命令行 `team_usage.py` | 只追加；无删除 | 命令行查询；`storage/storage-ops/health_paths.py`。**没有 HTTP 路由，也没有 MCP 工具读它，界面看不到** | 残留倾向：两个写入方都不是默认安装的一部分（见 T4） | 默认安装为 0 |
| 采集游标 | 表 `oc_usage_cursor` | `source`、`revision`、`position` JSON | 上次抓到网关计数器的哪个值 | 用量采集进程 | 每次采集推进 | 采集进程 | 同上 | 同上 |
| 采集状态 | 表 `oc_usage_status`（id=`sweep`） | `at`、`payload` | 最近一次采集的结果 | 用量采集进程 | 覆盖写 | 存储健康检查脚本 | 同上 | 同上 |

#### B. 随产品内置的声明文件（不在数据库）

| 对象 | 存放位置 | 关键字段 | 含义 | 产生途径 | 更新与删除途径 | 谁读它 | 是否仍在用 | 预计频次 |
|---|---|---|---|---|---|---|---|---|
| 业务角色（Profile） | `cap/profiles/<name>.py`（标签与装备）+ `cap/profiles/<name>.md`（职责正文），共 39 对；名单在 `cap/profiles/__init__.py:54-94` | 类属性 `hand`（必填）、`division`、`project`（`*` 或某项目名）、`model`、`fallback_hands`、`connectors`、`mcp_bindings`、`plugins`；构造时给 `skills=[…]`、`tools=[…]`、`children=[…]` | 一个"岗位"：它是谁、跑在哪种 Agent 上、会什么、能用什么 | 随产品内置 | 改代码发版；或运行期经草案（`add_profile` / `update_profile`）改托管运行图 | `team` 根节点展开、`list-roster` 等、`/v1/team/roster`、项目类型解析、任务指派校验（`oc_app/modules/work/application/service.py:1402-1404`） | 活跃 | 读：中；改：极低 |
| 技能（Skill）声明与正文 | 类在 `cap/skills/{design,engineering,knowledge,orchestration,product,project_types,security}.py`；正文在 `cap/skills/bodies/<name>.md`，18 份 | `name`、`description`、`instructions`（取自正文）、`uses` | 一份"遇到这类事该怎么做"的说明书 | 随产品内置 | 同上（`add_skill` / `update_skill`） | 角色展开；`run-skill-evolution` 取正文；能力建设取内部材料 | 活跃 17 份；`finding-unknowns` 定义了类但**没有任何角色使用**（`cap/skills/knowledge.py:18`） | 读：中 |
| 运行时类型（Hand） | 目录来自 `hands/adapters`；`cap/hands.py:37-49` 转成 4 个值 `pi`、`codex`、`claude-code`、`copilot`，另加一个占位 `external-agent` | `name`、`display`、`when_to_use`、`supports`、`harnesses` | "哪一类 Agent 能领这个岗位的活" | 随产品内置 | 改代码 | `list-hands`、花名册投影、指派校验 | 活跃 | 读：低 |
| 外部 MCP 绑定（McpBinding） | 共用 3 条在 `cap/external_mcp/curated.py`（context7、playwright、github-mcp）；角色自带 4 条在 `profiles/human_agent_co_intent.py:11-18`（cointent）、`profiles/windows_vps_operation.py:20-35`（a-browser、a-win、a-cu） | `binding_id`、`target`、`route`、`contract`（快照文件路径）、`exposure`: `curated` / `native-all`、`role_ref`、`required` | "这组工具其实是转给哪个外部服务"的登记 | 随产品内置 | 改代码 | 启动时交给 Agent 网关通道（`oc_app/bootstrap/runtime.py:10`）；花名册投影 | 活跃（7 条） | 启动时读一次 |
| 外部 MCP 契约快照 | `cap/external_mcp/contracts/*.json`，8 份（上述 7 条 + `lark.json`） | `schema: oc.mcp-contract/1`、`bindingId`、`tools[]`、`digest` | 外部服务当时的工具清单存档，用来生成代理类并校验没变 | 开发者跑 `tools/team/sync_mcp_contract.py --sync` | 同命令 | 绑定校验；生成器 | 7 份活跃；`lark.json` **无绑定引用** | 开发期 |
| 自动生成的代理工具类 | `cap/external_mcp/generated/*.py`，8 个模块 97 个类 | `binding_id`、`wire_name`、`input_schema` | 把外部工具原样变成 OC 工具节点的壳 | 上述生成器 | 重新生成 | 运行期只导入 4 个模块：`cointent`、`a_browser`、`a_win`、`a_cu`（44 个类） | `context7`、`playwright`、`github_mcp`、`lark` 4 个模块（53 个类）**运行期无人导入**，只被生成器自检引用 | — |
| 手写的外部工具包装 | `cap/tools/docs.py`（2 个）、`cap/tools/browser.py`（12 个）、`cap/tools/github.py`（20 个） | 每个类一个 `invoke`，内部调 `agent_gateway(self).call(连接器, 上游工具名, 参数)` | 用中文重写了说明和参数名的外部工具入口 | 随产品内置 | 改代码 | dev、code-reviewer、devops、pm、frontend、qa、architect、security 等角色 | 活跃 | — |
| Team 运营工具 | `cap/ops.py`（24 个）、`cap/acquisition_tools.py`（15 个） | 见 T2a | OC 自己实现的 39 个工具 | 随产品内置 | 改代码；托管图里 `team/ops` 是不可改屏障（`oc_app/bootstrap/graph_managed.py:47`） | Agent | 活跃 | 见 T2a |
| 引导动作 | `cap/actions.py` + `cap/actions/consult.md`、`capture.md` | `module`、`name`、`title`、`sentence`、`uses[]` | 界面上"复制一句话给 Agent"的按钮及其步骤说明 | 随产品内置 | 改代码 | `GET /v1/actions`；`team` 根节点 | 活跃 | 低 |
| 域说明 | `cap/domain.yaml` | `operations.roles`、`provider_contract`、`invariants` | 给架构检查看的自述 | 随产品内置 | 改文件 | 未核实运行期是否读取 | 未核实 | — |
| 运行图种子身份表 | `oc_app/runtime/graph-seed.runtime.json` | `node_ids`：440 对「路径 → 稳定节点号」，其中 Team 251 对；`publication_ids` 2 对 | 给每个节点一个不随改名变化的编号 | 生成（生成器位置未核实） | 重新生成 | 托管运行图启动（`graph_managed.py`） | 活跃 | 启动时 |
| 托管运行图（各版本） | 磁盘目录，由 `OC_GRAPH_STORE` 或存储目录决定（`graph_managed.py:65-70`）；内部格式属 Contexture，未核实 | 版本号、节点定义、发布记录 | Team 树"现在长什么样"以及每次改动的历史 | 首次启动由代码声明播种（版本 1） | 草案批准、`/v1/graph/revert`、空间文件夹导入（`oc_app/bootstrap/space.py:69-130`） | 所有 MCP 展开、`/v1/team/tree`、`/v1/graph/*` | 活跃 | 改：极低 |
| 能力清单的连接器段 | `.gen/oc-app-capability-manifest.v2.json` → `connectors`（7 条，共 116 个操作） | `ref: team://binding/<id>`、`route`、`contract_digest`、`operations[{ref, wire_name}]` | 机器生成的"哪个工具走哪条绑定"对照 | 生成 | 重新生成 | 未核实运行期读者（本清单用它核对工具来源） | 生成物 | — |
| 网关目标表 | `substrate/tool_access/gateway/targets.yaml`，8 个目标 | `host`、凭据策略 | 每条绑定背后的真实地址（公网、容器名、宿主机端口） | 部署侧手写 | 改文件 | 外部的 agentgateway 进程（不是 OC 进程） | 仅在自建网关的部署里有意义；地址里有 `github-mcp:8082`、`playwright-mcp:8931`、`host.docker.internal` 这类容器地址 | — |
| 角色地图静态文件 | `oc_app/architecture/mcp-role-map.v2.json` | `surfaces[]`、`content_digest` | 给界面画"全部节点地图"的底稿 | 生成 | 重新生成 | `GET /v1/system/role-map` | 活跃 | 低 |
| 团队来源收藏 | `docs/reference/team-sources/sources.yaml` | `sources[{id, repository, note, mined_for, status, ref, license}]` | 人工收集的"可以去哪些仓库找能力"清单 | 手写 | 改文件 | `search-capabilities` 的 `team-curated` 来源（`mod/providers/discovery/sources.py:99-100`，运行时读 `docs/` 目录） | 该文件在 `docs/` 下，是否随安装包分发未核实 | 极低 |
| SkillOpt 工作目录 | `<provider_home skillopt-sleep>/workspaces/<skill>/skills/<skill>/SKILL.md` 及 SkillOpt 自己的暂存文件 | — | 给外部优化工具用的临时工作区 | `run-skill-evolution`、`create-routine` | 每次运行覆盖 | SkillOpt 子进程；`list-runs` 读历史 | 依赖 SkillOpt | 极低 |

### T2a MCP 节点表：Team 自身节点（53 行）

| ref | 类型 | 读写 | 实际做什么 | 读写哪些数据对象 | 副作用 | 触发时机 | 预计频次 | 等价 HTTP 路由 |
|---|---|---|---|---|---|---|---|---|
| `team` | Role | — | Team 根节点。打开它得到全部业务角色子节点 + ops 子树 + 两个引导动作的清单；本身不执行任何操作 | Profile 声明（经托管运行图） | 无 | Agent 首次进入 Team 域时 | 每个会话 0–1 次 | GET /v1/team/tree（只给人看的元数据） |
| `team/ops` | Role | — | 内部元角色，只是 inspect / discover / develop / govern / operate 五个子角色的容器；在托管图里被标为不可改（BARRIER） | — | 无 | Agent 逐级展开时 | 低 | 无 |
| `team/ops/inspect` | Role | — | 子角色：读 Team 声明 | — | 无 | 展开时 | 低 | 无 |
| `team/ops/inspect/inspect-team` | Skill | — | Skill，一句提示词：提改动前先看声明 | — | 无 | 随角色展开 | 低 | 无 |
| `team/ops/inspect/list-roster` | Tool | 读 | 返回全部 Profile 的投影（name / hand / division / project / model / skills / connectors / mcp_bindings / plugins…） | 读 Profile 声明 | 无 | consult、capture 第一步；任何要选角色的时候 | 中，每会话 0–2 次 | GET /v1/team/roster |
| `team/ops/inspect/get-role` | Tool | 读 | 按名字读一个 Profile 投影；不存在抛 KeyError | 读 Profile 声明 | 无 | consult 第 3 步 | 中低 | 无单独路由（roster 里已含） |
| `team/ops/inspect/list-resources` | Tool | 读 | 汇总所有 Profile 用到的 skill 名与 cc-plugin 名并去重。**描述写了 MCP connectors，但实现不返回连接器** | 读 Profile 声明 | 无 | consult、capture | 低 | GET /v1/team/resources |
| `team/ops/inspect/scope-roster` | Tool | 读 | 用选择器表达式（按 name / hand / division / project）筛 Profile | 读 Profile 声明 | 无 | consult 缩小范围 | 低 | 无 |
| `team/ops/inspect/list-hands` | Tool | 读 | 列出 4 个运行时类型（pi / codex / claude-code / copilot）及其支持的装备种类 | 读 Hand 目录 | 无 | consult | 低 | 无 |
| `team/ops/discover` | Role | — | 子角色：找能力缺口与外部能力来源 | — | 无 | 展开时 | 很低 | 无 |
| `team/ops/discover/discover-team-opportunities` | Skill | — | Skill，提示词：先看花名册，再建/续建设记录、搜索或导入、固定、检查；外部内容当不可信材料 | — | 无 | 随角色展开 | 很低 | 无 |
| `team/ops/discover/acquisition-sources` | Tool | 读 | 列出可搜索来源（team-curated / mcp-registry / github / npm-registry / url）、已注册的检查器及其是否可用 | 读内存注册表 | 无 | 建设流程开头 | 很低 | GET /v1/team/ops/acquisition-sources |
| `team/ops/discover/list-acquisitions` | Tool | 读 | 列出最近 100 条能力建设记录的摘要 | 读 acquisition | 无 | 续做建设时 | 很低 | GET /v1/team/ops/acquisitions |
| `team/ops/discover/get-acquisition` | Tool | 读 | 读一条建设记录（给 Agent 的是裁剪版：最近 5 条要求、3 次搜索、5 个改动、10 个验证，不带文件内容与事件流） | 读 acquisition、draft、审计回执 | 无 | 建设每一步之间 | 很低 | GET /v1/team/ops/acquisition |
| `team/ops/discover/create-acquisition` | Tool | 写 | 新建一条能力建设记录；goal 取 introduce / improve / equip / merge / retire / diagnose；request_key 幂等 | 写 acquisition | 团队区红点 | 要引入或调整一项能力时 | 很低，每月几次 | POST /v1/team/ops/acquisitions |
| `team/ops/discover/control-capability-construction` | Tool | 写 | 把建设记录置为 paused 或 active，controller_generation +1（并不真的取消任何运行） | 写 acquisition | 红点 | 人或 Agent 想暂停时 | 极低 | POST /v1/team/ops/acquisition/control |
| `team/ops/discover/refine-capability-construction` | Tool | 写 | 改建设记录的 goal / 目标 Role / 标题；已准备的改动标 superseded，阶段回到 inspect；已有草案后禁止 | 写 acquisition | 红点 | Agent 重新理解用户目标时 | 极低 | POST /v1/team/ops/acquisition/refine |
| `team/ops/discover/search-capabilities` | Tool | 写 | 并发访问所选外部来源搜索，每来源最多留 12 个候选进记录；单个来源失败只记失败不中断 | 写 acquisition.candidates / searches | **对外发 HTTPS 请求**（GitHub API、npm、MCP Registry）；红点 | 建设的「找方案」阶段 | 极低 | POST /v1/team/ops/acquisition/search |
| `team/ops/discover/import-capability` | Tool | 写 | 把一个公开 HTTPS 链接登记成候选（此时不下载） | 写 acquisition.candidates | 红点 | 用户直接给链接时 | 极低 | POST /v1/team/ops/acquisition/import |
| `team/ops/develop` | Role | — | 子角色：固定、检查候选，准备改动，跑 Skill 演化 | — | 无 | 展开时 | 很低 | 无 |
| `team/ops/develop/develop-team-capability` | Skill | — | Skill，提示词：只用已审证据，provider 产物都只是候选 | — | 无 | 随角色展开 | 很低 | 无 |
| `team/ops/develop/stage-capability` | Tool | 写 | 下载候选（或其中一个组件）的文件，base64 存进记录并算 sha256 固定版本；上限 100 个文件 / 1 MB | 写 acquisition.candidates[].files / digest | **对外下载**；红点 | 选定候选后 | 极低 | POST /v1/team/ops/acquisition/stage |
| `team/ops/develop/check-capability` | Tool | 写 | 把已固定文件写到临时目录，跑检查器（内置结构检查；skills-ref、Cisco skill-scanner 要本机装了才有）并记一条验证 | 写 acquisition.validations | 启动子进程（最多 120 秒） | 固定之后 | 极低 | POST /v1/team/ops/acquisition/check |
| `team/ops/develop/prepare-capability-change` | Tool | 写 | 由固定候选或现有 Skill/Role 生成一份 `oc.team-capability-change/1` 改动提案（不需要人写 YAML） | 写 acquisition.changes | 红点 | 检查之后 | 极低 | POST /v1/team/ops/acquisition/change |
| `team/ops/develop/record-target-validation` | Tool | 写 | 校验一个已 succeeded 的 Work 租约（task://lease/wl_…），把它作为「在目标运行时上验证过」的证据绑到改动上 | 读 work_task_lease；写 acquisition.validations | 红点 | 目标 Agent 跑完验证任务后 | 极低 | POST /v1/team/ops/acquisition/target-validation |
| `team/ops/develop/submit-capability-change` | Tool | 写 | 要求改动已有 passed 的目标验证，然后生成一张草案送审 | 写 draft、acquisition | 新增 pending 草案；红点 | 验证通过后 | 极低 | POST /v1/team/ops/acquisition/submit |
| `team/ops/develop/close-capability-construction` | Tool | 写 | 以 no_change 或 recommendation_only 结束建设，必须带 1–20 条证据引用 | 写 acquisition | 红点 | 诊断类建设收尾 | 极低 | POST /v1/team/ops/acquisition/close |
| `team/ops/develop/submit-taskset` | Tool | 写 | 提交一份「人已审过」的评测任务集（1–200 条），用于优化某个 Skill；存入后不可改 | 写 taskset | 红点 | 想自动优化某 Skill 前 | 极低 | POST /v1/team/ops/tasksets |
| `team/ops/develop/list-tasksets` | Tool | 读 | 列任务集摘要（不含任务正文） | 读 taskset | 无 | 同上 | 极低 | GET /v1/team/ops/tasksets |
| `team/ops/develop/run-skill-evolution` | Tool | 写 | 把 Skill 正文写到 provider 工作目录，起一个 SkillOpt-Sleep 子进程（stdio MCP）跑一次优化，结果记为一条 run；默认 backend=mock | 读 taskset、Skill 正文；写 run；写磁盘工作目录与任务集导出文件 | **起子进程，最长约 1 小时；选真实 backend 时会调用外部模型** | 人或 Agent 手动触发 | 极低 | POST /v1/team/ops/runs |
| `team/ops/govern` | Role | — | 子角色：草案的创建、审查、裁决 | — | 无 | 展开时 | 低 | 无 |
| `team/ops/govern/govern-team-change` | Skill | — | Skill，提示词：批准只是授权后续 PR/应用，不直接改线上 Team | — | 无 | 随角色展开 | 低 | 无 |
| `team/ops/govern/create-draft` | Tool | 写 | 提一张 Team 声明改动草案（kind / name / target_scope 取 role 或 resource / body）；project 默认写死 one-creator | 写 draft | 红点；配了 ExpertCompose 时还会向它提交 | team/capture 最后一步 | 低，每月几次 | POST /v1/team/drafts |
| `team/ops/govern/list-drafts` | Tool | 读 | 按状态列草案（默认 pending），正文只给前 1200 字预览 | 读 draft | 无 | capture 查重；人看待审 | 低 | GET /v1/team/drafts |
| `team/ops/govern/get-draft` | Tool | 读 | 读一张草案全文 | 读 draft | 无 | 审阅时 | 低 | GET /v1/team/draft |
| `team/ops/govern/promote-run` | Tool | 写 | 把一次已 accepted 的演化运行的候选 Skill 正文包成草案（kind=skill_evolution），并记下 run→draft 对应 | 写 draft、promotion、run.draft_id | 红点 | 运行出候选后 | 极低 | POST /v1/team/ops/run/promote |
| `team/ops/govern/decide-draft` | Tool | 写 | 裁决草案：approve / dismiss / revise。服务端只有托管图模式：approve 必须先做过图审查，批准即提交到运行图并自动发布 | 写 draft（status、decision、graph.outbox）；批准时写托管运行图 | 批准会**改变所有 Agent 看到的 Team 树** | 人裁决（Agent 有 team.govern 也能调） | 低 | POST /v1/team/draft-decision |
| `team/ops/govern/promote-capability` | Tool | 写 | 老路径：直接把 Agent 写的 YAML 改编稿 + 证据说明提交为草案，跳过「准备改动 / 目标验证」 | 写 draft、acquisition | 新增 pending 草案；红点 | 固定候选后直接送审 | 极低 | POST /v1/team/ops/acquisition/promote |
| `team/ops/govern/review-draft-graph` | Tool | 写 | 把草案翻译成对运行图的精确事务并预览，结果存进 draft.graph.review。**只认正文是 `oc.team-graph-draft/1` 的草案**，其它草案报错 | 写 draft.graph；读托管运行图 | 无 | 批准前必经一步 | 低 | POST /v1/team/draft-graph/review |
| `team/ops/govern/dispatch-draft-graph` | Tool | 写 | 对已批准草案补做「提交 → 请求发布」（故障恢复用；正常批准时已自动执行） | 写 draft.graph.outbox；写托管运行图 | 发布新一版 Team 树 | 批准后自动发布中途失败时 | 极低 | POST /v1/team/draft-graph/dispatch |
| `team/ops/govern/draft-graph-status` | Tool | 读 | 读草案的批准 / 出站状态和运行图侧的提交、发布回执 | 读 draft、托管运行图 | 无 | 排查时 | 极低 | GET /v1/team/draft-graph/status |
| `team/ops/operate` | Role | — | 子角色：看 provider、运行记录、例程 | — | 无 | 展开时 | 很低 | 无 |
| `team/ops/operate/operate-team-routines` | Skill | — | Skill，提示词：调度由 provider 自己的 cron 执行，OC 只管可见与授权 | — | 无 | 随角色展开 | 很低 | 无 |
| `team/ops/operate/list-providers` | Tool | 读 | 返回 skillopt-sleep 这一个 provider 的描述（是否已安装、本机有没有 crontab）；执行 provider 注册表是空的 | 读内存 | 无 | 排查时 | 极低 | GET /v1/team/ops/providers |
| `team/ops/operate/list-runs` | Tool | 读 | 列演化运行：库里手动跑的 + 为每个未退役例程起子进程向 provider 读回的 cron 运行历史 | 读 run、routine、promotion；读 provider 工作目录 | 每个例程起一次子进程 | 看结果时 | 极低 | GET /v1/team/ops/runs |
| `team/ops/operate/get-run` | Tool | 读 | 读一次运行详情，含候选 Skill 正文 | 读 run | 可能起子进程 | 看结果时 | 极低 | GET /v1/team/ops/run |
| `team/ops/operate/list-routines` | Tool | 读 | 列例程（OC 侧只是一份登记） | 读 routine | 无 | 看例程时 | 极低 | GET /v1/team/ops/routines |
| `team/ops/operate/create-routine` | Tool | 写 | 让 SkillOpt 在**本机 crontab** 装一条每日定时，成功后在 OC 记一条 routine | 写 routine；写磁盘工作目录 | **改操作系统 crontab** | 想每天自动优化某 Skill 时 | 极低 | POST /v1/team/ops/routines |
| `team/ops/operate/disable-routine` | Tool | 写 | 从 crontab 删掉该条，routine 置 disabled | 写 routine | 改 crontab | 停用时 | 极低 | POST /v1/team/ops/routine/disable |
| `team/ops/operate/restore-routine` | Tool | 写 | 按登记重新装 crontab，routine 置 active | 写 routine | 改 crontab | 恢复时 | 极低 | POST /v1/team/ops/routine/restore |
| `team/ops/operate/run-routine-now` | Tool | 写 | 按例程参数立刻跑一次演化（等同 run-skill-evolution） | 读 routine；写 run | 起子进程 | 手动试跑 | 极低 | POST /v1/team/ops/routine/run |
| `team/consult` | Skill（引导动作） | — | 引导动作「问问团队」：一段固定步骤的提示词，带 Agent 依次调 list-roster / scope-roster / get-role / list-resources / list-hands，然后回答「谁适合做」；只读，不建任务 | 只读 Profile 声明 | 无 | 用户在界面复制这句话贴给 Agent | 低，每周几次 | 无（步骤里的工具各有对应） |
| `team/capture` | Skill（引导动作） | — | 引导动作「沉淀能力」：提示词带 Agent 调 list-roster / list-resources / list-drafts，再用 create-draft 提一张草案等人裁决 | 读 Profile 声明；写 draft | 新增一张 pending 草案，团队区红点 | 用户复制这句话贴给 Agent | 低，每月几次 | 无 |

### T2b 内置业务角色表（42 个角色节点：39 个花名册角色 + 3 个子角色）

所有业务角色都只是"声明"：一段职责正文 + 一组 Skill 正文 + 可选的外部工具。除 `area`、`goal`（项目类型解析）和带 `kanban-orchestrator` 的 `cto`（被标 orchestrator）外，**没有任何产品代码按角色名做分支**（在 `oc_app`、`hands`、三个前端目录里按名字搜索，只命中声明自身、运行图种子和角色地图）。角色被用到的地方只有三处：Agent 展开节点读提示词、任务指派时校验"指派对象是已声明角色且适用于该项目"、界面花名册展示。

"与上下文管理的关系"一列是我的判断，标准：该角色是否服务于"项目资料 / 任务 / 团队本身"的管理（核心），还是与之无关的通用岗位模板（无关），还是私有项目、OC 自研或接线验证用（示例或测试件）。

"声明位置"一列括号里依次是：运行时类型 / 分组 / 适用项目（`*` 为所有项目）。其后的"OC 不提供、需装在 Agent 本机的连接器"取自 `connectors` 标签里减去已由网关绑定提供的那些：OC 只记名字，不提供这些工具（如 serena、codebase-memory、figma-context、trivy）。

| 角色 | 一句话职责 | Skill 数与名称 | Tool 数与名称 | Tool 来源 | 与上下文管理的关系 | 声明位置（运行时 / 分组 / 适用项目） |
|---|---|---|---|---|---|---|
| `team/area` | Area Project 的强制 Type Role：定义长期责任域的边界、标准、Resource 和审查方法。 | 1：manage-area-project | 0 | 无工具 | 核心：Project 类型 `area` 的强制角色，项目模块解析类型时会查它 | `profiles/area.py` + `profiles/area.md`（external-agent / project / *） |
| `team/automation-operator` | 自动执行员:领取已通过 Project Policy 准入的 Task，在指定工作区内执行，需要判断或授权时经 ask-human 交还人… | 0 | 0 | 无工具 | 无关：属自动执行（领任务干活），只有提示词 | `profiles/automation_operator.py` + `profiles/automation-operator.md`（pi / operations/automation / *） |
| `team/architect` | 系统架构师：选型、接口契约、技术路线、架构评审。不写实现，不 merge。 | 7：software-development、diagramming、mcp-builder、architecture-review-rubric、write-design-doc、write-adr-from-decision、threat-modeling | 2：look-up-library-docs、resolve-library-id | 外部 MCP 绑定：context7 | 无关：通用岗位模板 | `profiles/architect.py` + `profiles/architect.md`（ /  / *）；OC 不提供、需装在 Agent 本机的连接器：codebase-memory、serena |
| `team/code-reviewer` | 独立代码评审(独立第二人,非作者):代码质量/可维护性/最佳实践,不跑运行测试 | 1：software-development | 10：look-up-library-docs、resolve-library-id、list-pull-request-files、list-pull-requests、read-file、read-pull-request、read-pull-request-diff、search-code、start-pull-request-review、submit-pull-request-review | 外部 MCP 绑定：context7、github-mcp | 无关：通用岗位模板 | `profiles/code_reviewer.py` + `profiles/code-reviewer.md`（claude-code / engineering / *）；OC 不提供、需装在 Agent 本机的连接器：codebase-memory、serena |
| `team/code-reviewer-codex` | 第二意见代码评审(Codex/GPT 系,非 Anthropic 模型交叉验证):与 code-reviewer 结对复审同一 diff,… | 1：software-development | 2：look-up-library-docs、resolve-library-id | 外部 MCP 绑定：context7 | 无关：通用岗位模板 | `profiles/code_reviewer_codex.py` + `profiles/code-reviewer-codex.md`（codex / engineering / *） |
| `team/claude-vscode-operator` | Windows 工作区 Claude 自动执行员:在日常 VS Code 工作区对应的 OC-owned Claude 运行时执行 aut… | 0 | 0 | 无工具 | 无关：属自动执行，只有提示词 | `profiles/claude_vscode_operator.py` + `profiles/claude-vscode-operator.md`（claude-code / operations/automation / *） |
| `team/content-writer` | 内容创作:种草/科普/文案内容草稿,品牌嗓音 | 1：creative | 0 | 无工具 | 无关：通用岗位模板，只有提示词 | `profiles/content_writer.py` + `profiles/content-writer.md`（claude-code / gtm-marketing / *） |
| `team/copilot-operator` | Copilot 自动执行员:在 Copilot 运行时经租约领取并执行 Task，在指定工作区内执行，需要判断或授权时经 ask-huma… | 0 | 0 | 无工具 | 无关：属自动执行，只有提示词 | `profiles/copilot_operator.py` + `profiles/copilot-operator.md`（copilot / operations/automation / *） |
| `team/copilot-vscode-operator` | Windows 工作区 Copilot 自动执行员:在日常 VS Code 工作区对应的受管运行时执行 automatic Task；与后… | 0 | 0 | 无工具 | 无关：属自动执行，只有提示词 | `profiles/copilot_vscode_operator.py` + `profiles/copilot-vscode-operator.md`（copilot / operations/automation / *） |
| `team/cto` | 路由型总指挥：把目标拆成别人能领走的任务图，按能力派活，升级与日报。自己不执行，不合并。 | 1：kanban-orchestrator | 0 | 无工具 | 核心：任务拆解与派活；带 kanban-orchestrator，被标为 orchestrator | `profiles/cto.py` + `profiles/cto.md`（external-agent / leadership / *） |
| `team/data` | 数据/ML 工程:表格与数据集整理、格式转换、数据采集/清洗管线、质量评估、模型训练输入与(后续)微调流水线;【不做】普通笔记编辑 | 0 | 0 | 无工具 | 无关：通用岗位模板，只有提示词 | `profiles/data.py` + `profiles/data.md`（claude-code / data / *） |
| `team/designer` | UX/UI 设计:交互、视觉、信息架构、可访问性 | 2：creative、diagramming | 0 | 无工具 | 无关：通用岗位模板，只有提示词 | `profiles/designer.py` + `profiles/designer.md`（claude-code / design / *）；OC 不提供、需装在 Agent 本机的连接器：a11y-mcp、figma-context |
| `team/dev` | 后端实现:修复 bug、实现业务逻辑/算法/API/数据库,挑顶票→choose-engine 委派 Claude Code/Codex→… | 1：software-development | 10：look-up-library-docs、resolve-library-id、list-commits、list-issues、list-pull-requests、open-pull-request、read-file、read-issue、read-pull-request、search-code | 外部 MCP 绑定：context7、github-mcp | 无关：通用岗位模板 | `profiles/dev.py` + `profiles/dev.md`（claude-code / engineering / *）；OC 不提供、需装在 Agent 本机的连接器：codebase-memory、serena |
| `team/dev-codex` | targeted 实现手(Codex/GPT 系):1-3 文件的小步修复、快速原型/spike、第二模型实现对照;大规模实现/多模块改造… | 1：software-development | 2：look-up-library-docs、resolve-library-id | 外部 MCP 绑定：context7 | 无关：通用岗位模板 | `profiles/dev_codex.py` + `profiles/dev-codex.md`（codex / engineering / *） |
| `team/devops` | 运维:部署/监控/通知/回滚 | 0 | 9：look-up-library-docs、resolve-library-id、list-commits、list-workflow-jobs、list-workflow-runs、read-file、read-job-logs、read-pull-request、read-workflow-run | 外部 MCP 绑定：context7、github-mcp | 无关：通用岗位模板 | `profiles/devops.py` + `profiles/devops.md`（claude-code / engineering / *）；OC 不提供、需装在 Agent 本机的连接器：codebase-memory、serena |
| `team/finance` | 财务测算:成本/定价假设/runway/融资测算(草稿,创始人决策) | 2：productivity、research | 0 | 无工具 | 无关：通用岗位模板，只有提示词 | `profiles/finance.py` + `profiles/finance.md`（claude-code / ops-finance / *） |
| `team/frontend` | 前端:Web/移动端实现,交互/可视化/分享/可访问性 | 1：software-development | 14：click、fill-form、hover、navigate、navigate-back、press-key、resize-viewport、select-option、take-page-snapshot、take-screenshot、type-text、wait-for、look-up-library-docs、resolve-library-id | 外部 MCP 绑定：context7、playwright | 无关：通用岗位模板 | `profiles/frontend.py` + `profiles/frontend.md`（claude-code / engineering / *）；OC 不提供、需装在 Agent 本机的连接器：a11y-mcp、chrome-devtools、codebase-memory、figma-context、serena、shadcn-ui |
| `team/goal` | Goal Project 的强制 Type Role：定义有限结果的创建、修改、Resource 和审查方法。 | 1：manage-goal-project | 0 | 无工具 | 核心：Project 类型 `goal` 的强制角色，同上 | `profiles/goal.py` + `profiles/goal.md`（external-agent / project / *） |
| `team/growth` | 增长执行机制:转化漏斗、老带新裂变路径、留存、可度量增长实验;【不做】品牌/渠道/活动方向草案(marketing-lead) | 2：productivity、research | 0 | 无工具 | 无关：通用岗位模板，只有提示词 | `profiles/growth.py` + `profiles/growth.md`（claude-code / gtm-marketing / *） |
| `team/HumanAgentCoIntent` | 维护人类意图、代码实际行为与 Agent 实施工作之间的可审查对齐：把代码解释为 Responsibilities 和 Workflows… | 0 | 4：contexture_discover、contexture_invoke、contexture_invoke_read_only、contexture_open | 外部 MCP 绑定：cointent | 示例或测试件：4 个工具全部转发到外部 cointent 服务 | `profiles/human_agent_co_intent.py` + `profiles/HumanAgentCoIntent.md`（claude-code / engineering / *） |
| `team/marketing-lead` | 营销策略:品牌定位、拉新方向、渠道与活动 campaign 策略草稿(产方向草案,不统筹/不指挥他人) | 2：productivity、research | 0 | 无工具 | 无关：通用岗位模板，只有提示词 | `profiles/marketing_lead.py` + `profiles/marketing-lead.md`（claude-code / gtm-marketing / *） |
| `team/mcp-canary` | 接线验证件（一次性，验完即删）：端到端验证一条外部 MCP 的接线是否通。不干业务活。 | 0 | 0 | 无工具 | 示例或测试件：描述自称「一次性，验完即删」；声明需要 dify-canary 连接器但没有任何工具 | `profiles/mcp_canary.py` + `profiles/mcp-canary.md`（claude-code / meta / *）；OC 不提供、需装在 Agent 本机的连接器：dify-canary |
| `team/mongolist` | 传统蒙文(Hudum)编码/整形/转写专家:Unicode 整形 · FVS/MVS · Menksoft 互操作;编码回归 block … | 0 | 0 | 无工具 | 示例或测试件：只适用于项目 monge-ai 的私有领域角色 | `profiles/mongolist.py` + `profiles/mongolist.md`（claude-code / domain / monge-ai） |
| `team/oc-revolution` | OC 自我进化架构师:持有 OC 的 mission/架构原理/升级手册(真相源 docs/design/ · docs/adr/ · R… | 2：research、software-development | 0 | 无工具 | 示例或测试件：OC 自己研发用的角色，指向本仓库 docs/design | `profiles/oc_revolution.py` + `profiles/oc-revolution.md`（external-agent / meta / *） |
| `team/office-docs-codex` | Office 文档产出(Codex 原生 $slides/$doc/$pdf/$spreadsheet system skills,零安装… | 0 | 0 | 无工具 | 无关：Office 文档产出；只有提示词 | `profiles/office_docs_codex.py` + `profiles/office-docs-codex.md`（codex / ops-support / *） |
| `team/personal-assistant` | 个人助理：可由任一已授权 Agent 显式调用的个人生产力查询角色 | 0 | 0 | 无工具 | 核心：个人查询角色；只有提示词 | `profiles/personal_assistant.py` + `profiles/personal-assistant.md`（external-agent / meta / *） |
| `team/pm` | 产品经理:需求澄清、优先级、写清票;不实现 | 3：productivity、research、write-prd | 7：comment-on-issue、list-issues、list-pull-requests、open-issue、read-issue、search-issues、update-issue | 外部 MCP 绑定：github-mcp | 无关：通用岗位模板 | `profiles/pm.py` + `profiles/pm.md`（claude-code / product / *） |
| `team/project-learner` | Project 组合审查者：按树、tag 与当前 Work 事实提出继续、暂停、拆分或合并建议 | 0 | 0 | 无工具 | 核心：按项目树和任务事实提建议；只有提示词，没有工具 | `profiles/project_learner.py` + `profiles/project-learner.md`（external-agent / meta / *） |
| `team/qa` | 测试/质量保障:复现用户缺陷与偶发故障、回归验证,审 PR 的 build/健康/运行正确性→人话总结,如实报失败(测运行行为,不评代码质… | 1：software-development | 14：click、fill-form、hover、navigate、navigate-back、press-key、resize-viewport、select-option、take-page-snapshot、take-screenshot、type-text、wait-for、look-up-library-docs、resolve-library-id | 外部 MCP 绑定：context7、playwright | 无关：通用岗位模板 | `profiles/qa.py` + `profiles/qa.md`（claude-code / engineering / *）；OC 不提供、需装在 Agent 本机的连接器：a11y-mcp、codebase-memory、mcp-k6、serena |
| `team/researcher` | 深度研究:对一个明确问题做多源检索+对抗核验+带引用综合(含市场/竞品/用户调研与分析,已并入 market-researcher),产出… | 1：research | 0 | 无工具 | 无关：通用岗位模板，只有提示词 | `profiles/researcher.py` + `profiles/researcher.md`（claude-code / strategy / *） |
| `team/ruthless-vc` | 毒辣早期投资人(项目级:idea-factory):对一条创业 idea 做 founder-fit 优先的极限拷打,默认拒投,挑致命毛病 | 0 | 0 | 无工具 | 示例或测试件：只适用于项目 idea-factory 的私有角色 | `profiles/ruthless_vc.py` + `profiles/ruthless-vc.md`（claude-code / leadership / idea-factory） |
| `team/sales` | 销售/BD:合作线索、商务方案草稿(对外承诺=人工门) | 2：productivity、research | 0 | 无工具 | 无关：通用岗位模板，只有提示词 | `profiles/sales.py` + `profiles/sales.md`（claude-code / gtm-sales / *） |
| `team/security` | 安全:PR secret/OWASP/依赖 CVE 审,Critical block merge | 4：claude-code-sanitize、owasp-asvs-review、software-development、secret-scan | 2：look-up-library-docs、resolve-library-id | 外部 MCP 绑定：context7 | 无关：通用岗位模板 | `profiles/security.py` + `profiles/security.md`（claude-code / engineering / *）；OC 不提供、需装在 Agent 本机的连接器：codebase-memory、mcp-scan、serena、trivy |
| `team/seo` | SEO/ASO:搜索/应用商店排名、竞品排名变化、关键词、内容结构与优化 | 2：productivity、research | 0 | 无工具 | 无关：通用岗位模板，只有提示词 | `profiles/seo.py` + `profiles/seo.md`（claude-code / gtm-marketing / *） |
| `team/social-media` | 社媒运营:小红书/抖音/视频号/公众号的发布、评论区互动与回复、种草与社区(中国平台);【不做】跨渠道客服分类与升级(support) | 0 | 0 | 无工具 | 无关：通用岗位模板，只有提示词 | `profiles/social_media.py` + `profiles/social-media.md`（claude-code / gtm-marketing / *） |
| `team/support` | 客服:意图分类、回复草稿、升级规则 | 1：productivity | 0 | 无工具 | 无关：通用岗位模板，只有提示词 | `profiles/support.py` + `profiles/support.md`（claude-code / ops-support / *） |
| `team/team-consult` | 团队咨询顾问：读实时花名册，给一件事推荐最合适的身份与配套装备，并指出能力缺口。只读，不落卡。 | 0 | 0 | 无工具 | 核心：与 team/consult 引导动作同题，只有提示词 | `profiles/team_consult.py` + `profiles/team-consult.md`（external-agent / leadership / *） |
| `team/team-discuss` | 议事主持：中立挑 panel，组织多个身份就一个开放问题轮流辩论，收敛成纪要。不产可执行卡。 | 0 | 0 | 无工具 | 无关：多角色讨论主持；只有提示词 | `profiles/team_discuss.py` + `profiles/team-discuss.md`（external-agent / leadership / *） |
| `team/windows-vps-operation` | 通过持久登录的远端 Windows 工作环境完成网页与原生桌面应用操作；统一组织结构化浏览器、Windows UI Automation … | 0 | 0 | 无工具 | 示例或测试件：40 个工具全部转发到一台远端 Windows 机器上的 3 个 MCP 服务 | `profiles/windows_vps_operation.py` + `profiles/windows-vps-operation.md`（codex / operations / *） |
| `team/windows-vps-operation/browser` | 通过持久登录的远端 Windows 浏览器执行网页操作。 | 0 | 12：browser_click、browser_fill_form、browser_hover、browser_navigate、browser_navigate_back、browser_press_key、browser_resize、browser_select_option、browser_snapshot、browser_take_screenshot、browser_type、browser_wait_for | 外部 MCP 绑定：a-browser | 示例或测试件：同上级 | `profiles/windows_vps_operation.py`（子 Role） |
| `team/windows-vps-operation/windows-ui` | 通过 Windows UI Automation 与系统 primitive 操作原生应用。 | 0 | 19：App、Click、Clipboard、FileSystem、Move、MultiEdit、MultiSelect、Notification、PowerShell、Process、Registry、Scrape、Screenshot、Scroll、Shortcut、Snapshot、Type、Wait、WaitFor | 外部 MCP 绑定：a-win | 示例或测试件：同上级 | `profiles/windows_vps_operation.py`（子 Role） |
| `team/windows-vps-operation/computer-use` | 结构化浏览器与 UIA 无法可靠操作时的视觉 Computer Use 兜底。 | 0 | 9：click、drag、get_app_state、list_apps、perform_secondary_action、press_key、scroll、set_value、type_text | 外部 MCP 绑定：a-cu | 示例或测试件：同上级 | `profiles/windows_vps_operation.py`（子 Role） |

#### T2b-1 业务角色下的 Skill（40 个节点，17 种正文）

| Skill | 用它的角色 | 一句话内容 | 正文文件 |
|---|---|---|---|
| `architecture-review-rubric` | 1：architect | 逐维评审一个设计/选型/契约：可逆性、降级路径、契约清晰度、最小权限、复杂度预算。 | `skills/bodies/architecture-review-rubric.md` |
| `claude-code-sanitize` | 1：security | 给一台交接来的 Claude Code 机器消毒：隔离旧账号、凭证、浏览器状态与工作区残留，并验证干净。 | `skills/bodies/claude-code-sanitize.md` |
| `creative` | 2：content-writer、designer | 写给人看的东西：先定读者的处境，具体压过形容，一篇一个意思。 | `skills/bodies/creative.md` |
| `diagramming` | 2：architect、designer | 把一个设计画出来让它能被评审。先判值不值得画，再选图。 | `skills/bodies/diagramming.md` |
| `kanban-orchestrator` | 1：cto | 把一个目标拆成别人能领走执行的任务图：粒度、标题、依赖纪律，以及按能力派活。 | `skills/bodies/kanban-orchestrator.md` |
| `manage-area-project` | 1：area | 创建、修改和审查 area Type Project；用长期标准、边界和子 Project 表达责任域。 | `skills/bodies/manage-area-project.md` |
| `manage-goal-project` | 1：goal | 创建、修改和审查 goal Type Project；把有限结果、期限、成功判据和证据写入普通 Project Resource。 | `skills/bodies/manage-goal-project.md` |
| `mcp-builder` | 1：architect | 设计一个 MCP 服务端的工具面：workflow 还是 coverage、路由面怎么写、错误契约、用 eval 收敛。 | `skills/bodies/mcp-builder.md` |
| `owasp-asvs-review` | 1：security | 按 OWASP Top-10 与 ASVS 逐条评审：访问控制、注入、认证、SSRF、反序列化。补 SAST 抓不到的逻辑级越权。 | `skills/bodies/owasp-asvs-review.md` |
| `productivity` | 7：finance、growth、marketing-lead、pm、sales、seo、support | 幕僚手艺：让人三十秒内知道该管哪件事。要拍板的在最前，所有权到人，容量讲已承诺。 | `skills/bodies/productivity.md` |
| `research` | 8：finance、growth、marketing-lead、oc-revolution、pm、researcher、sales、seo | 产出有据可查的结论：多源异质、每条能追到出处、主动找反证，综合而不是罗列。 | `skills/bodies/research.md` |
| `secret-scan` | 1：security | Security 用现有 Gitleaks CLI 审查明确授权的 Git/文件范围，输出脱敏证据；不新建扫描器或自动放行。 | `skills/bodies/secret-scan.md` |
| `software-development` | 9：architect、code-reviewer、code-reviewer-codex、dev、dev-codex、frontend、oc-revolution、qa、security | 在一个你没写过的仓库里安全地做出一处改动：先读再改、小步可跑、改行为就有测试。 | `skills/bodies/software-development.md` |
| `threat-modeling` | 1：architect | Architect 在已授权材料上分析资产、信任边界、滥用场景与控制缺口；不攻击或自动批准实现。 | `skills/bodies/threat-modeling.md` |
| `write-adr-from-decision` | 1：architect | Architect 将明确决策写成待审 ADR；保留既有记录，接受需人批准，现状设计另行更新。 | `skills/bodies/write-adr-from-decision.md` |
| `write-design-doc` | 1：architect | 把系统某一面的当前设计写进 docs/design/，带代码锚点。设计文档是现状，ADR 是当时为什么。 | `skills/bodies/write-design-doc.md` |
| `write-prd` | 1：pm | 把零散需求与对话蒸馏成一份可被决策与实现的 PRD，作为后续设计与 ADR 的产品锚点。 | `skills/bodies/write-prd.md` |

#### T2b-2 业务角色下的全部工具节点（116 行，全部是外部 MCP 转发，OC 自己不实现）

各连接器工具数：context7 18（查第三方库文档（公网 mcp.context7.com））、github-mcp 30（读写 GitHub 仓库 / PR / Issue / Actions）、playwright 24（操作一个真实浏览器）、cointent 4（外部 cointent 服务）、a-browser 12（远端 Windows 上的浏览器）、a-win 19（远端 Windows 原生界面与系统）、a-cu 9（远端 Windows 视觉操作兜底）。

| ref | 读写 | 来源连接器（上游工具名） | 一句话用途 |
|---|---|---|---|
| `team/architect/look-up-library-docs` | 读 | context7（`query-docs`） | 取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。 |
| `team/architect/resolve-library-id` | 读 | context7（`resolve-library-id`） | 把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。 |
| `team/code-reviewer/look-up-library-docs` | 读 | context7（`query-docs`） | 取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。 |
| `team/code-reviewer/resolve-library-id` | 读 | context7（`resolve-library-id`） | 把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。 |
| `team/code-reviewer/list-pull-request-files` | 读 | github-mcp（`pull_request_read`） | 列出一个 PR 改了哪些文件，用来判断改动面。 |
| `team/code-reviewer/list-pull-requests` | 读 | github-mcp（`list_pull_requests`） | 列出仓库当前的 PR，可按状态筛。 |
| `team/code-reviewer/read-file` | 读 | github-mcp（`get_file_contents`） | 读远端仓库里一个文件的内容，不用先克隆。 |
| `team/code-reviewer/read-pull-request` | 读 | github-mcp（`pull_request_read`） | 读一个 PR 的标题、状态与描述。 |
| `team/code-reviewer/read-pull-request-diff` | 读 | github-mcp（`pull_request_read`） | 读一个 PR 的完整 diff。评审先读 diff，再读描述。 |
| `team/code-reviewer/search-code` | 读 | github-mcp（`search_code`） | 在远端仓库里搜代码，用来找既有实现照着写。 |
| `team/code-reviewer/start-pull-request-review` | 写 | github-mcp（`pull_request_review_write`） | 开一份待提交的评审，逐条攒意见。攒完再 submit。 |
| `team/code-reviewer/submit-pull-request-review` | 写 | github-mcp（`pull_request_review_write`） | 提交待评审。可以是 COMMENT / APPROVE / REQUEST_CHANGES —— 不会合并。 |
| `team/code-reviewer-codex/look-up-library-docs` | 读 | context7（`query-docs`） | 取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。 |
| `team/code-reviewer-codex/resolve-library-id` | 读 | context7（`resolve-library-id`） | 把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。 |
| `team/dev/look-up-library-docs` | 读 | context7（`query-docs`） | 取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。 |
| `team/dev/resolve-library-id` | 读 | context7（`resolve-library-id`） | 把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。 |
| `team/dev/list-commits` | 读 | github-mcp（`list_commits`） | 列出一个分支上的提交。 |
| `team/dev/list-issues` | 读 | github-mcp（`list_issues`） | 列出仓库的 issue，可按状态与标签筛。 |
| `team/dev/list-pull-requests` | 读 | github-mcp（`list_pull_requests`） | 列出仓库当前的 PR，可按状态筛。 |
| `team/dev/open-pull-request` | 写 | github-mcp（`create_pull_request`） | 从一个已经 push 的分支创建 PR。不会合并它。 |
| `team/dev/read-file` | 读 | github-mcp（`get_file_contents`） | 读远端仓库里一个文件的内容，不用先克隆。 |
| `team/dev/read-issue` | 读 | github-mcp（`issue_read`） | 读一个 issue 的标题、状态与正文。 |
| `team/dev/read-pull-request` | 读 | github-mcp（`pull_request_read`） | 读一个 PR 的标题、状态与描述。 |
| `team/dev/search-code` | 读 | github-mcp（`search_code`） | 在远端仓库里搜代码，用来找既有实现照着写。 |
| `team/dev-codex/look-up-library-docs` | 读 | context7（`query-docs`） | 取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。 |
| `team/dev-codex/resolve-library-id` | 读 | context7（`resolve-library-id`） | 把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。 |
| `team/devops/look-up-library-docs` | 读 | context7（`query-docs`） | 取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。 |
| `team/devops/resolve-library-id` | 读 | context7（`resolve-library-id`） | 把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。 |
| `team/devops/list-commits` | 读 | github-mcp（`list_commits`） | 列出一个分支上的提交。 |
| `team/devops/list-workflow-jobs` | 读 | github-mcp（`actions_list`） | 列出一次 CI 运行里的各个 job 与它们的结果。 |
| `team/devops/list-workflow-runs` | 读 | github-mcp（`actions_list`） | 列出最近的 CI 运行，用来看一条流水线是不是一直在红。 |
| `team/devops/read-file` | 读 | github-mcp（`get_file_contents`） | 读远端仓库里一个文件的内容，不用先克隆。 |
| `team/devops/read-job-logs` | 读 | github-mcp（`get_job_logs`） | 读一个失败 job 的日志。定位 CI 失败先读它，不要靠猜。 |
| `team/devops/read-pull-request` | 读 | github-mcp（`pull_request_read`） | 读一个 PR 的标题、状态与描述。 |
| `team/devops/read-workflow-run` | 读 | github-mcp（`actions_get`） | 读一次 CI 运行的状态与结论。 |
| `team/frontend/click` | 写 | playwright（`browser_click`） | 点一个元素。element 是给人读的描述，ref 来自页面快照。 |
| `team/frontend/fill-form` | 写 | playwright（`browser_fill_form`） | 一次填多个字段。比逐个 type 少几轮往返。 |
| `team/frontend/hover` | 写 | playwright（`browser_hover`） | 悬停在一个元素上，用来触发只在 hover 时出现的东西。 |
| `team/frontend/navigate` | 写 | playwright（`browser_navigate`） | 打开一个 URL。 |
| `team/frontend/navigate-back` | 写 | playwright（`browser_navigate_back`） | 后退一步。 |
| `team/frontend/press-key` | 写 | playwright（`browser_press_key`） | 按一个键，如 Escape / Enter / Tab。 |
| `team/frontend/resize-viewport` | 写 | playwright（`browser_resize`） | 改视口尺寸。验响应式断点用。 |
| `team/frontend/select-option` | 写 | playwright（`browser_select_option`） | 在一个下拉里选值。 |
| `team/frontend/take-page-snapshot` | 读 | playwright（`browser_snapshot`） | 取当前页的可访问性快照。**先做这个再动手** —— 后续操作要用它给出的元素 ref。 |
| `team/frontend/take-screenshot` | 读 | playwright（`browser_take_screenshot`） | 截当前页。给人看用；判断页面结构用快照，不用截图。 |
| `team/frontend/type-text` | 写 | playwright（`browser_type`） | 往一个输入框里打字。 |
| `team/frontend/wait-for` | 写 | playwright（`browser_wait_for`） | 等某段文字出现或消失。**别用固定时长的睡眠代替它** —— 那是不稳定测试的主要来源。 |
| `team/frontend/look-up-library-docs` | 读 | context7（`query-docs`） | 取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。 |
| `team/frontend/resolve-library-id` | 读 | context7（`resolve-library-id`） | 把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。 |
| `team/HumanAgentCoIntent/contexture_discover` | 读 | cointent（`contexture_discover`） | List the top-level capabilities this server serves, as short routing cards. Mos… |
| `team/HumanAgentCoIntent/contexture_invoke` | 写 | cointent（`contexture_invoke`） | Run a tool that changes something. Use this for every tool whose card says read… |
| `team/HumanAgentCoIntent/contexture_invoke_read_only` | 读 | cointent（`contexture_invoke_read_only`） | Run a tool that leaves the world unchanged. Use this for every tool whose card … |
| `team/HumanAgentCoIntent/contexture_open` | 读 | cointent（`contexture_open`） | Open one role, skill or tool by ref. Opening a role returns its instructions an… |
| `team/pm/comment-on-issue` | 写 | github-mcp（`add_issue_comment`） | 在一个 issue 下留言。 |
| `team/pm/list-issues` | 读 | github-mcp（`list_issues`） | 列出仓库的 issue，可按状态与标签筛。 |
| `team/pm/list-pull-requests` | 读 | github-mcp（`list_pull_requests`） | 列出仓库当前的 PR，可按状态筛。 |
| `team/pm/open-issue` | 写 | github-mcp（`issue_write`） | 建一个 issue。标题写清楚现象，不是猜测的原因。 |
| `team/pm/read-issue` | 读 | github-mcp（`issue_read`） | 读一个 issue 的标题、状态与正文。 |
| `team/pm/search-issues` | 读 | github-mcp（`search_issues`） | 跨仓库搜 issue，用来查一个问题是不是已经报过。 |
| `team/pm/update-issue` | 写 | github-mcp（`issue_write`） | 改一个 issue 的标题、正文、状态或标签。 |
| `team/qa/click` | 写 | playwright（`browser_click`） | 点一个元素。element 是给人读的描述，ref 来自页面快照。 |
| `team/qa/fill-form` | 写 | playwright（`browser_fill_form`） | 一次填多个字段。比逐个 type 少几轮往返。 |
| `team/qa/hover` | 写 | playwright（`browser_hover`） | 悬停在一个元素上，用来触发只在 hover 时出现的东西。 |
| `team/qa/navigate` | 写 | playwright（`browser_navigate`） | 打开一个 URL。 |
| `team/qa/navigate-back` | 写 | playwright（`browser_navigate_back`） | 后退一步。 |
| `team/qa/press-key` | 写 | playwright（`browser_press_key`） | 按一个键，如 Escape / Enter / Tab。 |
| `team/qa/resize-viewport` | 写 | playwright（`browser_resize`） | 改视口尺寸。验响应式断点用。 |
| `team/qa/select-option` | 写 | playwright（`browser_select_option`） | 在一个下拉里选值。 |
| `team/qa/take-page-snapshot` | 读 | playwright（`browser_snapshot`） | 取当前页的可访问性快照。**先做这个再动手** —— 后续操作要用它给出的元素 ref。 |
| `team/qa/take-screenshot` | 读 | playwright（`browser_take_screenshot`） | 截当前页。给人看用；判断页面结构用快照，不用截图。 |
| `team/qa/type-text` | 写 | playwright（`browser_type`） | 往一个输入框里打字。 |
| `team/qa/wait-for` | 写 | playwright（`browser_wait_for`） | 等某段文字出现或消失。**别用固定时长的睡眠代替它** —— 那是不稳定测试的主要来源。 |
| `team/qa/look-up-library-docs` | 读 | context7（`query-docs`） | 取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。 |
| `team/qa/resolve-library-id` | 读 | context7（`resolve-library-id`） | 把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。 |
| `team/security/look-up-library-docs` | 读 | context7（`query-docs`） | 取一个库的当前文档，用来代替凭记忆写 API。先用 resolve-library-id 拿 id。 |
| `team/security/resolve-library-id` | 读 | context7（`resolve-library-id`） | 把一个库名解析成文档服务认得的 id。先解析再取文档，名字直接猜通常取不到。 |
| `team/windows-vps-operation/browser/browser_click` | 写 | a-browser（`browser_click`） | Perform click on a web page |
| `team/windows-vps-operation/browser/browser_fill_form` | 写 | a-browser（`browser_fill_form`） | Fill multiple form fields |
| `team/windows-vps-operation/browser/browser_hover` | 写 | a-browser（`browser_hover`） | Hover over element on page |
| `team/windows-vps-operation/browser/browser_navigate` | 写 | a-browser（`browser_navigate`） | Navigate to a URL |
| `team/windows-vps-operation/browser/browser_navigate_back` | 写 | a-browser（`browser_navigate_back`） | Go back to the previous page in the history |
| `team/windows-vps-operation/browser/browser_press_key` | 写 | a-browser（`browser_press_key`） | Press a key on the keyboard |
| `team/windows-vps-operation/browser/browser_resize` | 写 | a-browser（`browser_resize`） | Resize the browser window |
| `team/windows-vps-operation/browser/browser_select_option` | 写 | a-browser（`browser_select_option`） | Select an option in a dropdown |
| `team/windows-vps-operation/browser/browser_snapshot` | 读 | a-browser（`browser_snapshot`） | Capture accessibility snapshot of the current page, this is better than screens… |
| `team/windows-vps-operation/browser/browser_take_screenshot` | 读 | a-browser（`browser_take_screenshot`） | Take a screenshot of the current page. You can't perform actions based on the s… |
| `team/windows-vps-operation/browser/browser_type` | 写 | a-browser（`browser_type`） | Type text into editable element |
| `team/windows-vps-operation/browser/browser_wait_for` | 读 | a-browser（`browser_wait_for`） | Wait for text to appear or disappear or a specified time to pass |
| `team/windows-vps-operation/windows-ui/App` | 写 | a-win（`App`） | Open/start/launch applications and manage windows. Keywords: open, start, launc… |
| `team/windows-vps-operation/windows-ui/Click` | 写 | a-win（`Click`） | Performs mouse clicks at specified coordinates [x, y] or passing a UI element's… |
| `team/windows-vps-operation/windows-ui/Clipboard` | 写 | a-win（`Clipboard`） | Copy/paste clipboard operations. Keywords: copy, paste, cut, clipboard, text tr… |
| `team/windows-vps-operation/windows-ui/FileSystem` | 写 | a-win（`FileSystem`） | Manages file system operations with eight modes: 'read' (read text file content… |
| `team/windows-vps-operation/windows-ui/Move` | 写 | a-win（`Move`） | Moves mouse cursor to coordinates [x, y] or passing a UI element's label/id. Se… |
| `team/windows-vps-operation/windows-ui/MultiEdit` | 写 | a-win（`MultiEdit`） | Enters text into multiple input fields at specified coordinates locs=[[x,y,text… |
| `team/windows-vps-operation/windows-ui/MultiSelect` | 写 | a-win（`MultiSelect`） | Selects multiple items such as files, folders, or checkboxes if press_ctrl=True… |
| `team/windows-vps-operation/windows-ui/Notification` | 写 | a-win（`Notification`） | Sends a Windows toast notification with a title and message. |
| `team/windows-vps-operation/windows-ui/PowerShell` | 写 | a-win（`PowerShell`） | Shell/command execution. Keywords: shell, run, execute, cmd, terminal, command … |
| `team/windows-vps-operation/windows-ui/Process` | 写 | a-win（`Process`） | List and kill running processes. Keywords: task manager, running tasks, kill, t… |
| `team/windows-vps-operation/windows-ui/Registry` | 写 | a-win（`Registry`） | Read and write the Windows Registry. Keywords: regedit, registry key, HKEY, HKC… |
| `team/windows-vps-operation/windows-ui/Scrape` | 读 | a-win（`Scrape`） | Fetch/scrape web page content from a URL. Keywords: scrape, fetch, browse, web,… |
| `team/windows-vps-operation/windows-ui/Screenshot` | 读 | a-win（`Screenshot`） | Captures a fast screenshot-first desktop snapshot with cursor position, desktop… |
| `team/windows-vps-operation/windows-ui/Scroll` | 写 | a-win（`Scroll`） | Scrolls at coordinates [x, y], a UI element's label/id, or current mouse positi… |
| `team/windows-vps-operation/windows-ui/Shortcut` | 写 | a-win（`Shortcut`） | Executes keyboard shortcuts using key combinations separated by +. Examples: "c… |
| `team/windows-vps-operation/windows-ui/Snapshot` | 读 | a-win（`Snapshot`） | Take a screenshot and inspect the screen. Keywords: screenshot, screen capture,… |
| `team/windows-vps-operation/windows-ui/Type` | 写 | a-win（`Type`） | Types text at specified coordinates [x, y] or passing a UI element's label/id. … |
| `team/windows-vps-operation/windows-ui/Wait` | 读 | a-win（`Wait`） | Pauses execution for specified duration in seconds. Use when waiting for: appli… |
| `team/windows-vps-operation/windows-ui/WaitFor` | 读 | a-win（`WaitFor`） | Waits until a UI condition is satisfied, polling the Windows accessibility tree… |
| `team/windows-vps-operation/computer-use/click` | 写 | a-cu（`click`） | Click an element by index or pixel coordinates from screenshot. This tool is pa… |
| `team/windows-vps-operation/computer-use/drag` | 写 | a-cu（`drag`） | Drag from one point to another using pixel coordinates. This tool is part of pl… |
| `team/windows-vps-operation/computer-use/get_app_state` | 读 | a-cu（`get_app_state`） | Get the state of an already running app's key window and return a screenshot an… |
| `team/windows-vps-operation/computer-use/list_apps` | 读 | a-cu（`list_apps`） | List the apps on this computer. Returns the set of apps that are currently runn… |
| `team/windows-vps-operation/computer-use/perform_secondary_action` | 写 | a-cu（`perform_secondary_action`） | Invoke a secondary accessibility action exposed by an element. This tool is par… |
| `team/windows-vps-operation/computer-use/press_key` | 写 | a-cu（`press_key`） | Press a key or key-combination on the keyboard, including modifier and navigati… |
| `team/windows-vps-operation/computer-use/scroll` | 写 | a-cu（`scroll`） | Scroll an element in a direction by a number of pages. This tool is part of plu… |
| `team/windows-vps-operation/computer-use/set_value` | 写 | a-cu（`set_value`） | Set the value of a settable accessibility element. This tool is part of plugin … |
| `team/windows-vps-operation/computer-use/type_text` | 写 | a-cu（`type_text`） | Type literal text using keyboard input. This tool is part of plugin `Computer U… |

### T3 HTTP 路由表

权限通用规则（下表只写差异）：全部要求已登录的 Bearer 凭据。通用路由在 `oc_app/http_api/routes.py:102-136` 登记，由 `routing.py` 按 `channel.operation` 转给服务；权限在服务方法里查：草案类要 `team.govern`，Team Ops 类要 `team.optimize`（标为 elevated），并再过一道租户资源授权 `team.declaration-governance-learning-usage`（动作 read / create / update / approve）。能力建设类的**读操作也按 update 授权**（`mod/application/acquisition.py:56-58`）。

前端路径省略前缀 `frontend/`。`workspace/src/surfaces/operations/` 简写为 `ops/`。

| 方法 路径 | 做什么 | 读写哪些对象 | 前端调用方 | 权限要求 |
|---|---|---|---|---|
| GET `/v1/team/roster` | 全部角色投影 | 读 Profile 声明 | `workspace/src/query/views/assemble.ts:95`（团队全景、对象页、空间页的聚合读取） | 登录 + 租户 read；不查 team.* 权限 |
| GET `/v1/team/resources`（`?kind=`） | 去重后的 skill / cc-plugin 名单 | 读 Profile 声明 | `assemble.ts:96` | 同上 |
| GET `/v1/team/tree` | 当前托管图里调用者有权看的 Team 树元数据（`oc.team-tree/2`），不含提示词正文 | 读托管运行图 | `workspace/src/query/views/team-tree.ts:70` → `operationsApi.teamTree` → `ops/team-surface.tsx`、`team-graph.tsx` | 登录 + 先过 `list_roster` 的租户 read（`oc_app/bootstrap/graph_http.py:203-211`） |
| POST `/v1/team/drafts` | 新建草案 | 写 draft | `workspace/src/query/views/routes.ts:122-130`（界面"提交 team 意图"时；其 `effect` 文案仍写着旧的 `team_upsert` / `validate_roster`） | team.govern + 租户 create |
| GET `/v1/team/drafts`（`?status=`） | 列草案 | 读 draft | `assemble.ts:98`；`web/src/mobile-next/MobileReviewsSurface.tsx`（经 `operationsApi.drafts`） | team.govern + 租户 read |
| GET `/v1/team/draft`（`?draft_id=`） | 读一张草案全文 | 读 draft | 无前端直接调用（变更通知里把它登记为回读路径，`mod/application/service.py:43-47`） | team.govern + 租户 read |
| POST `/v1/team/draft-decision` | 裁决草案 | 写 draft；批准时写托管运行图 | `ops/team-operations.tsx:301`（带审查摘要）、`ops/team-acquisition.tsx:100`、`web/src/mobile-next/MobileReviewsSurface.tsx:135`（后两处不带审查摘要） | team.govern + 租户 approve；托管侧还校验当前操作者 |
| POST `/v1/team/draft-graph/review` | 生成并保存图审查 | 写 draft.graph | `ops/team-operations.tsx:295` | team.govern + 租户 create |
| POST `/v1/team/draft-graph/dispatch` | 补做提交与发布 | 写 draft.graph、托管运行图 | 无前端调用 | team.govern + 租户 approve |
| GET `/v1/team/draft-graph/status` | 读出站与回执状态 | 读 draft、托管运行图 | 无前端调用 | team.govern + 租户 read |
| GET `/v1/team/ops/overview` | 一次返回 providers、runs、routines、tasksets 和三个计数 | 读 run、routine、taskset、promotion | `assemble.ts:101`（仅当有 team.optimize） | team.optimize + 租户 update |
| GET `/v1/team/ops/providers` | provider 描述 | 内存 | 无前端调用（overview 已含） | team.optimize |
| GET `/v1/team/ops/acquisition-sources` | 来源、检查器、执行器清单 | 内存 | `ops/team-acquisition.tsx`（`acquisitionApi.sources`） | team.optimize |
| GET `/v1/team/ops/acquisitions` | 列建设记录 | 读 acquisition | `ops/team-acquisition.tsx` | team.optimize |
| GET `/v1/team/ops/acquisition`（`?task_id=`） | 读一条完整建设记录（HTTP 给的是全量，含文件与事件） | 读 acquisition、draft、审计回执 | `ops/team-acquisition.tsx` | team.optimize |
| POST `/v1/team/ops/acquisitions` | 新建建设记录 | 写 acquisition | `ops/team-acquisition.tsx` | team.optimize |
| POST `/v1/team/ops/acquisition/control` | 暂停 / 恢复 | 写 acquisition | `ops/team-acquisition.tsx` | team.optimize |
| POST `/v1/team/ops/acquisition/refine` | 改目标类型 / 目标角色 | 写 acquisition | 无前端调用 | team.optimize |
| POST `/v1/team/ops/acquisition/search` | 搜外部来源 | 写 acquisition；对外 HTTPS | `ops/team-acquisition.tsx` | team.optimize |
| POST `/v1/team/ops/acquisition/import` | 登记链接为候选 | 写 acquisition | `ops/team-acquisition.tsx` | team.optimize |
| POST `/v1/team/ops/acquisition/stage` | 下载并固定候选 | 写 acquisition；对外下载 | `ops/team-acquisition.tsx` | team.optimize |
| POST `/v1/team/ops/acquisition/check` | 跑检查器 | 写 acquisition | `ops/team-acquisition.tsx` | team.optimize |
| POST `/v1/team/ops/acquisition/change` | 准备改动提案 | 写 acquisition | 无前端调用 | team.optimize |
| POST `/v1/team/ops/acquisition/target-validation` | 记录目标运行时验证 | 读任务租约；写 acquisition | 无前端调用 | team.optimize |
| POST `/v1/team/ops/acquisition/submit` | 改动送审 | 写 draft、acquisition | 无前端调用 | team.optimize |
| POST `/v1/team/ops/acquisition/close` | 无改动结束 | 写 acquisition | 无前端调用 | team.optimize |
| POST `/v1/team/ops/acquisition/promote` | 候选直接送审 | 写 draft、acquisition | `acquisitionApi.promote` 已定义（`workspace/src/query/acquisition.api.ts:26`）但**没有组件调用** | team.optimize |
| POST `/v1/team/ops/tasksets` | 提交任务集 | 写 taskset | `ops/team-operations.tsx`（`submitTaskset`） | team.optimize |
| GET `/v1/team/ops/tasksets` | 列任务集 | 读 taskset | 无前端直接调用（overview 已含；变更通知登记为回读路径） | team.optimize |
| POST `/v1/team/ops/runs` | 跑一次 Skill 演化 | 写 run；起子进程 | `ops/team-operations.tsx`（`runEvolution`） | team.optimize |
| GET `/v1/team/ops/runs` | 列运行 | 读 run 等 | 无前端直接调用（overview 已含） | team.optimize |
| GET `/v1/team/ops/run`（`?run_id=`） | 运行详情 | 读 run | 无前端调用 | team.optimize |
| POST `/v1/team/ops/run/promote` | 运行候选转草案 | 写 draft、promotion、run | `ops/team-operations.tsx`（`promoteRun`） | team.optimize（内部以 team.optimize 提交草案，不需要 team.govern） |
| GET `/v1/team/ops/routines` | 列例程 | 读 routine | 无前端直接调用（overview 已含） | team.optimize |
| POST `/v1/team/ops/routines` | 建例程（装 crontab） | 写 routine；改系统 crontab | `ops/team-operations.tsx`（`createRoutine`） | team.optimize |
| POST `/v1/team/ops/routine/disable` | 停用 | 写 routine；改 crontab | `ops/team-operations.tsx`（`changeRoutine`） | team.optimize |
| POST `/v1/team/ops/routine/restore` | 恢复 | 写 routine；改 crontab | 同上 | team.optimize |
| POST `/v1/team/ops/routine/run` | 立即跑一次 | 写 run；起子进程 | 同上 | team.optimize |
| GET `/v1/graph/status` | 托管图的发布状态 | 读托管运行图 | `workspace/src/query/operations.queries.ts`（`graphStatus`）→ `ops/team-versions.tsx` | 登录 + 图权限 `graph.read`（`oc_app/bootstrap/graph_managed.py:903`） |
| GET `/v1/graph/history`（`?limit=`） | 版本列表，新的在前 | 读托管运行图 | 同上（`graphHistory`） | 同上 |
| GET `/v1/graph/diff`（`?from=&to=`） | 两个版本之间的定义差异 | 读托管运行图 | 同上（`graphDiff`） | 同上 |
| GET `/v1/graph/node-history`（`?node_id=`） | 改过某个节点的版本 | 读托管运行图 | 无前端调用 | 同上 |
| POST `/v1/graph/revert` | 回退到某个版本（可只回退部分节点） | 写托管运行图并发布 | `ops/team-versions.tsx`（`graphRevert`） | `graph.read`；按注释，创始人一步完成，Agent 只拿到预览不能提交（实现细节未逐行核实） |
| GET `/v1/graph/role-map-surface` | 当前运行图的节点地图片段 | 读托管运行图 | 无前端直接调用；只被 `/v1/system/role-map` 在进程内调用（`oc_app/http_api/server_info.py:88-91`） | `graph.read` |
| GET `/v1/graph/project-navigation` | 运行图里的项目导航视图 | 读托管运行图 | 无前端调用；属项目域，仅因同一控制器列出 | `graph.read` |
| POST `/v1/graph/project-navigation/refresh` | 刷新项目导航 | 写托管运行图（未核实细节） | 无前端调用；属项目域 | `graph.read` |
| GET `/v1/system/role-map` | 返回角色地图：静态底稿里的 Runtime 面换成当前运行图实际提供的那份 | 读 `oc_app/architecture/mcp-role-map.v2.json` + 托管运行图 | `workspace/src/query/operations.queries.ts`（`roleMap`）；使用组件未逐一核实 | 登录即可（`server_info.py:120-123`） |

### T4 内部自动过程表

**例程是否在 OC 里执行：不执行。** OC 进程里没有任何定时器或调度循环。`create-routine` 让外部工具 SkillOpt 在操作系统 crontab（Windows 上是计划任务）里装一条每日任务，到点由操作系统直接起 SkillOpt，不经过 OC；OC 只存一条登记，并在有人查询时再去 SkillOpt 的工作目录把结果读回来。

| 过程 | 触发条件 | 做什么 |
|---|---|---|
| 例程每日运行 | 操作系统 crontab 到点（`mod/providers/skillopt_sleep/server.py:195-212` 安装） | SkillOpt 自己读任务集文件和 Skill 副本，产出候选，写在自己的工作目录。OC 不参与、不记库、不发通知 |
| 例程结果回读 | 有人调 `list-runs` / `get-run` / `GET /v1/team/ops/overview` | 对每个未退役例程起一个 stdio 子进程问 SkillOpt 要历史，拼进返回值；不落库（`mod/application/ops_service.py:214-235`）。所以打开「团队」页就会起子进程 |
| 手动演化运行 | `run-skill-evolution` / `run-routine-now` / 对应 HTTP | 在请求内同步等待 SkillOpt 子进程（超时上限 3660 秒，`client.py:64`），结果存一条 run |
| SkillOpt provider | 每次调用时现起，用完即退 | `python -m oc_app.modules.team.providers.skillopt_sleep.server`，对外只开放 4 个操作：evolve_skill、skill_history、schedule_skill、unschedule_skill；故意不开放"采纳" |
| 用量采集（网关） | 宿主机 cron 跑 `oc_app/hosts/workers/team_usage.py`；由 `ops/deploy/reconcile_host_cron.py` 安装，登记在 `oc_app/modules/operations/adapters/declaration_data/core/deployed_units.yaml:167-179` | 抓 agentgateway 的 Prometheus 计数（`OC_AGENTGATEWAY_METRICS`，默认 `http://oc-agentgateway:15020/metrics`），按外部服务名算增量写 `oc_usage_event`（kind=`mcp`），推进游标，覆盖写采集状态。**不是 OC 服务进程的一部分** |
| 用量接收（遥测） | 常驻进程 `oc_app/hosts/workers/team_otel.py`，监听 4318 端口；部署定义在 `substrate/observability/telemetry_ingest/compose.yaml` | 收 Claude Code 发来的 `skill_activated` 遥测，写 `oc_usage_event`（kind=`skill`）。**是一个容器编排里的独立服务** |
| 用量查询 / 手工记录 | 人手动跑 `oc_app/hosts/cli/team_usage.py` | 读计数、事件或采集状态 |
| 建议集发布 | 人或外部脚本跑 `oc_app/hosts/cli/team_suggestions.py`、`project_suggestions.py` | 校验后整份覆盖写 `suggestion` 记录；没有读者 |
| Team / 用量库启用 | 安装时 `deployment/personal_owner_bootstrap.py`；旧数据迁移时 `oc_app/hosts/cli/owner_storage.py` | 新装：写一条空的启用标记并置 `active`。迁移：把旧 JSON 文件（drafts、ops、learning、acquisition、taskset、suggestions）转成记录，核对一致后激活（`mod/adapters/migration.py`、`usage_migration.py`、`oc_app/bootstrap/owner_import.py`） |
| 运行图播种 | 服务启动且图存储为空 | 把 `cap/` 里的代码声明编成版本 1，节点号取自 `graph-seed.runtime.json`；Team 根可加新角色，各角色可改，`team/ops`、`team/security` 及其它根不可改（`graph_managed.py:45-48,134-142`） |
| 草案批准后自动发布 | `decide-draft` 的 approve | 同一请求内：铸两张批准凭据 → 记 `outbox=pending` → 提交到运行图（`committed`）→ 请求发布（`requested`）→ 让本实例开始提供新版本（`service.py:355-392`、`oc_app/bootstrap/graph_team_drafts.py:227-251`）。中途失败留在 outbox，等人调 dispatch |
| 外部工具连接维护 | 服务启动（`oc_app/bootstrap/runtime.py`） | 为 7 条绑定各起一个后台协程连接网关并保持会话，断了按 1–30 秒退避重连；没配 `OC_GATEWAY_URL` 时不起协程，直接全部标"不可用"（`channel.py:121-128,296-309`） |
| 外部能力搜索与下载 | `search-capabilities`、`stage-capability` | 请求内直接访问 `api.github.com`、`raw.githubusercontent.com`、`registry.npmjs.org`、`registry.modelcontextprotocol.io` 或用户给的公开链接（`mod/providers/discovery/sources.py:131-166`） |
| 候选检查 | `check-capability` | 请求内起子进程跑本机的 `skills-ref` 和 `skill-scanner`（若存在，路径可由 `OC_SKILLS_REF_BIN`、`OC_SKILL_SCANNER_BIN` 指定），单个最多 120 秒 |
| 团队改动红点 | 任一草案、建设记录、任务集、运行、例程写入 | 发一条 `team` 变更；Agent 做的改动汇成团队区一个共用红点「团队里有 Agent 做的改动」（`oc_app/bootstrap/change_notices.py:24-34`） |
| ExpertCompose 对接 | 仅命令行工具等非服务进程、且设了 `OC_EXPERTCOMPOSE_URL` 或 `OC_EXPERTCOMPOSE_RELEASE_MANIFEST` 时（`oc_app/bootstrap/services.py:233-287`） | 用外部 ExpertCompose 服务的蓝图当花名册，并在建草案 / 裁决时向它提交。服务进程因为注入了托管图目录，设这些变量会直接报错（`services.py:240-242`）；另有一次性导入命令 `graph_admin import-expertcompose` |

### T5 发现

结论都来自读代码，没有起服务验证；凡写"无调用方"的，是在 `oc_app`、`hands`、`tools`、`ops`、`deployment`、`storage` 及三个前端目录（排除 tests）里搜索的结果。

#### 5.1 哪些是产品必需，哪些是内部或研发用

| 部分 | 判断 | 依据 |
|---|---|---|
| 花名册只读：`list-roster`、`get-role`、`scope-roster`、`list-hands`、`list-resources`；`GET /v1/team/roster`、`/resources`、`/tree` | 必需 | 界面团队页、`team/consult`、任务指派校验（`oc_app/modules/work/application/service.py:1402-1404`）、项目类型解析（`oc_app/capabilities/project/type_role.py:29-33`）都靠它 |
| 角色 `area`、`goal` | 必需 | 项目类型的强制角色，由 `resolve_project_types` 解析（`mod/application/service.py:73-111`） |
| 草案：`create-draft`、`list-drafts`、`get-draft`、`decide-draft`、`review-draft-graph` 及对应 5 条路由 | 必需（"改团队"唯一的受审入口） | `team/capture`、界面审核页、手机审核页都用 |
| 版本：`/v1/graph/status`、`history`、`diff`、`revert` | 必需程度取决于是否保留"团队可在运行期改" | `ops/team-versions.tsx` 在用 |
| 两个引导动作 `team/consult`、`team/capture` | 必需 | `cap/actions.py:4-21` |
| 能力建设：discover 8 个 + develop 前 6 个 + `promote-capability`，共 15 个工具、15 条路由、`acquisition` 记录 | 内部 / 进阶 | 流程是"上网找开源技能 → 下载固定 → 检查 → 送审"，需要外网和可选的本机检查器 |
| Skill 自动演化：任务集、运行、例程，共 12 个工具、13 条路由、4 类记录 | 内部 / 研发用 | 完全依赖外部工具 SkillOpt，见 5.3 |
| 用量统计：3 张 `oc_usage_*` 表、2 个后台进程、1 个命令行 | 内部 | 没有任何界面或 Agent 入口能读到 |
| 建议集 `suggestion` | 内部且只写不读 | 见 5.4 |
| 39 个业务角色中除 `area`、`goal` 外的 37 个，及其 116 个外部工具 | 不是必需，是"自带的岗位模板库" | 产品代码不依赖任何一个的名字；116 个工具全部要外部服务才能用 |

#### 5.2 行为与说明对不上的地方（可能是缺陷）

1. **在服务端，非"图草案"格式的草案无法被批准。** 批准必须先有图审查（`mod/application/service.py:361-364`），而图审查只接受正文是 `oc.team-graph-draft/1` 的草案，否则报"draft is not an oc.team-graph-draft/1 document"（`oc_app/bootstrap/graph_team_drafts.py:192-195`）。但所有自动产生草案的路径写的都不是这个格式：演化运行转草案写 `{name, source, skill_md}`（`mod/application/ops_service.py:256-266`），能力建设送审写 `{proposal, change_digest, validations}`（`mod/application/acquisition.py:571-581`），对账写 `source: reconciliation…`（`oc_app/modules/reconciliation/application/service.py:722-732`）。`cap/`、`mod/` 和前端里没有任何地方出现 `oc.team-graph-draft` 这个字样，`team/capture` 的步骤说明和 `team/ops/govern` 的说明也没告诉 Agent 这个格式。结果：这些草案只能被驳回或退回修改，批准会报错。
2. **`team/ops/govern` 的说明与实际相反。** 说明写"批准只授权后续 PR/应用，不改线上 Team"（`cap/ops.py:60`、`cap/domain.yaml` 的 invariants），实际批准后同一请求内就提交并发布到运行图（`service.py:388-391`，`graph_team_drafts.py:230`）。
3. **两处界面批准时不带图审查。** `frontend/workspace/src/surfaces/operations/team-acquisition.tsx:100` 和 `frontend/web/src/mobile-next/MobileReviewsSurface.tsx:135` 直接调 `draft-decision`，按第 1 条在选"批准"时会收到 `exact_graph_review_required`；只有 `team-operations.tsx:295-301` 走了"先审查再批准"。
4. **`list-resources` 的说明多写了一项。** 说明是"List Team Skills, MCP connectors, and plugins"（`cap/ops.py:82`），实现只返回 skill 和 cc-plugin（`service.py:113-124`）。
5. **`create-draft` 的 `project` 默认值写死 `one-creator`**（`cap/ops.py:124`、`service.py:205,221`；任务集里还有 `one-creator-team`，`mod/domain/ops.py:42`、`mod/application/ops_service.py:153`）。对别的用户没有意义。
6. **例程状态 `retired` 只被判断、从不被写入**（`ops_service.py:216,293`）。结果：一个 Skill 建过例程后，即使停用也永远占着"每个 Skill 只能一个例程"的名额，且没有删除例程的接口。
7. **界面提交 team 意图时的文案还是旧架构**：`frontend/workspace/src/query/views/routes.ts:126-127` 写"批准后经 team_upsert 写入…并运行 validate_roster"，这两个东西在后端已不存在。

#### 5.3 需要默认安装里没有的外部后端

| 功能 | 需要什么 | 默认安装的情况 |
|---|---|---|
| 116 个业务角色工具（7 条绑定） | 一个 agentgateway 进程 + `OC_GATEWAY_URL`；其后还要：context7 公网服务、github-mcp 容器 + GitHub 令牌、playwright-mcp 容器、cointent 私有服务 + 令牌、一台开着 3 个 MCP 端口的 Windows 机器（`substrate/tool_access/gateway/targets.yaml`） | 没配 `OC_GATEWAY_URL` 时 7 条绑定全部"不可用"（`channel.py:121-128`），工具节点仍然出现在树里，调用即失败。个人版声明目录里的文件就叫 `no-private-gateway.yaml`（`oc_app/bootstrap/services.py:502`） |
| Skill 演化与例程（12 个工具） | Python 包 `skillopt` / `skillopt_sleep`；例程还要本机 crontab | `pyproject.toml:14` 把它列为依赖，但 `deployment/product-source-manifest.json:242-243` 把 `skillopt`、`skillopt-sleep` 列为**产品包禁用依赖**。按后者，打包安装里 provider 状态是 `unavailable`（`mod/providers/skillopt_sleep/client.py:20-26`），运行与建例程都会失败。本开发机的虚拟环境里装了 |
| 候选安全检查 | 本机可执行文件 `skills-ref`、`skill-scanner` | 没装时这两项结果是 `unavailable`，验证结论变成 `incomplete`（`mod/providers/capability_checks.py:88-98`） |
| 能力搜索与固定 | 能访问 GitHub、npm、MCP Registry | 纯本地离线时全部失败；`team-curated` 来源还要读 `docs/reference/team-sources/sources.yaml`，该文件是否随包未核实 |
| 用量采集 | agentgateway 的指标端口 + 宿主机 cron；遥测接收是容器编排里的独立服务 | 都不在 OC 服务进程内 |
| ExpertCompose | 外部 ExpertCompose 服务 | 服务进程设了相关变量会直接拒绝启动（`services.py:240-242`）；`ExpertComposeTeamWriter`（`mod/adapters/expertcompose.py:192`，全文件 614 行）在服务里永远不会被构造，只剩命令行等非服务进程和一次性导入会用到其中的读取部分 |

#### 5.4 死代码与无法到达的代码

| 内容 | 位置 | 证据 |
|---|---|---|
| 三类"学习"记录及其仓储 | `mod/adapters/sql_state.py:259-280`、`learning_filesystem.py` | `SqlLearningRepository` / `LearningRepository` 无调用方；仍占着 `oc_team_record` 的 3 个 kind |
| 建议集的读取 | `sql_state.py:285-288` | `SqlSuggestions.read` 无调用方；写入只有两个命令行 |
| 建设记录的"补充要求"和"绑定助手运行" | `mod/application/acquisition.py:109`、`:227` | `add_requirement`、`bind_assistant_run` 无调用方，无 MCP 工具、无路由；`requirements`、`assistant` 字段因此永远是初值 |
| 执行 provider 注册表 | `mod/providers/capability_registry.py:53-116`；装配在 `oc_app/bootstrap/services.py:308` | 建了空注册表，没有任何地方 `register`；`acquisition-sources` 返回的 `executors` 永远是空数组 |
| 外部技能集市来源 `skill-hub` | `mod/providers/discovery/sources.py:37-41,122,168` | 只有传入 `hub` 才注册，装配处是 `DiscoverySources()` 不带参数（`services.py:329`） |
| 飞书（lark）绑定 | `cap/external_mcp/contracts/lark.json`、`generated/lark.py`（24 个类）、`targets.yaml` 的 lark 目标、`channel.py:61` 的 lark 特判 | 没有任何角色或绑定声明引用 |
| 3 个生成的代理模块 | `cap/external_mcp/generated/context7.py`、`playwright.py`、`github_mcp.py`（29 个类） | 运行期无人导入；这三条绑定实际用的是手写包装 `cap/tools/*.py` |
| 旧路由对照与白名单函数 | `cap/tools/__init__.py:29-66`（`ROUTES`、`allow_lists`） | 无调用方 |
| 角色地图导出 | `cap/source_pack.py`（127 行） | 只能当命令行跑，产品内无调用方 |
| Skill `finding-unknowns` | `cap/skills/knowledge.py:18-31` + 正文 | 没有角色使用，不出现在 251 个节点里 |
| `mod/adapters/` 下 5 个只有一行别名的文件 | `filesystem.py`、`ops_filesystem.py`、`acquisition_filesystem.py`、`learning_filesystem.py`、`usage.py` 的转发函数 | 名字叫 Json*/filesystem，实际都指向 SQL 实现 |
| 产品源清单里的陈旧条目 | `deployment/product-source-manifest.json:77`、`:249` | 列着不存在的 `oc_app/modules/team/adapters/hermes_usage.py` 和标识 `team-hermes` |
| 用量里的 4 种"漏斗"事件 | `mod/domain/usage.py:9-11` | `learn_deposit` 等只在定义和自测里出现，无人写入 |

#### 5.5 重复

| 重复项 | 说明 |
|---|---|
| 送审有两条路 | `promote-capability`（Agent 自写 YAML 直接送审，`acquisition.py:595`）与 `prepare-capability-change → record-target-validation → submit-capability-change`（`:384`、`:477`、`:539`）并存；界面只调前半段（搜索、固定、检查），两条送审路界面都不调用（`promote` 的前端函数已定义但无组件使用），实际只有 Agent 经 MCP 走 |
| 建草案有两个入口 | `create_draft`（要 team.govern，来源 `cockpit`）和 `submit_draft`（要 team.optimize，带幂等键，来源必须是 construction 或 reconciliation），字段几乎相同（`service.py:203-249`） |
| 同一批读数据有三种取法 | `overview` 一次返回 providers + runs + routines + tasksets；另有 4 条单独的 GET 路由和 4 个 MCP 读工具返回同样内容；界面只用 `overview` |
| 浏览器工具有三套 | `team/frontend/*` 与 `team/qa/*` 各 12 个（同一批手写类，连 playwright），`team/windows-vps-operation/browser/*` 12 个（同样的上游工具名，连 a-browser）；`a-cu` 又有一套点击 / 输入 / 滚动 |
| 文档查询工具挂了 9 遍 | `look-up-library-docs`、`resolve-library-id` 在 9 个角色下各出现一次，共 18 个节点，是同两个类 |
| GitHub 工具跨角色重复 | 20 个手写类在 dev、code-reviewer、devops、pm 四个角色下共出现 30 次 |
| 角色之间的近似重复 | `dev` 与 `dev-codex`、`code-reviewer` 与 `code-reviewer-codex` 只差运行时；4 个 `*-operator` 都是"自动执行员"，只差运行时和是否 VS Code；`team-consult` 角色与 `team/consult` 引导动作同题 |
| 角色地图有两个数据源 | 静态文件 `oc_app/architecture/mcp-role-map.v2.json` 与运行图实时片段 `/v1/graph/role-map-surface`，由 `/v1/system/role-map` 现场拼（`oc_app/http_api/server_info.py:38-51`） |
| Team 树有两种读法 | `/v1/team/roster`（按角色的平铺投影）与 `/v1/team/tree`（运行图节点树）；界面两个都用 |

#### 5.6 规模小结

| 项 | 数量 |
|---|---|
| Team MCP 节点 | 251（角色 49、Skill 47、工具 155） |
| OC 自己实现的工具 | 39（读 16、写 23） |
| 转发到外部的工具 | 116（context7 18、playwright 24、github-mcp 30、cointent 4、a-browser 12、a-win 19、a-cu 9） |
| 范围内 HTTP 路由 | 47（Team 通用 35、Team 专用只读 3、图管理 8、角色地图 1） |
| 其中没有前端调用的路由 | 18（含只定义了前端函数、无组件使用的 `acquisition/promote`） |
| `oc_team_record` 的 kind | 10（在用 6：draft、run、routine、promotion、taskset、acquisition；残留 4：learning_task、learning_batch、recommendation、suggestion） |

---
