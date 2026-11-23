# 模块收拢：实施计划

> 日期：2026-11-23。设计：[module-consolidation-design.md](module-consolidation-design.md)。基于 master `d762a8af0`。
> 附录是 ADR 0169 草稿。操作手册沿用第二轮实施日志的附录（迁移尾链、持久表、MCP 节点改动后的再生成清单），本文只写差异。

## 一、总规则

- 一个包一个提交，提交信息 `refactor(<area>): <做了什么> [skip ci]`，正文说明做了什么、为什么，末行
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`。只用 `git add <路径>`。不推送，不触发 CI。
- **这一批不加迁移、不删表、不删行。** 任何包若需要动 `Migration(...)` 的参数、`registered_schemas()` 的顺序或 `RETIRED_DROPS`，停下报告。
- **行为冻结**：HTTP 路径与返回、表、消息类型、`waiting_on`、铃铛与红点都不变；不修设计稿 §十一 列出的缺陷。
- 搬文件用 `git mv`，保住历史；类名可以改，但旧名在原包的 `__init__` 不留别名（目录会消失），只在模块门面里给出新名。
- 每个包的通用完成条件（下文不再重复）：
  1. 后端全量检查（`run_checks.py`）的失败集合是基线失败集合的子集；
  2. 存储自测：`selftest_relational`（含 P0 新加的迁移身份用例）、`selftest_oc_owned_preflight` 通过，`selftest_transactions` 的失败与基线同名；
  3. 改了 Python 模块位置的包：`grep -rn "modules\.<旧名>\|modules/<旧名>/"`（排除 `docs/`）为 0；
  4. 改了 MCP 的包：再生成清单（第四节）全部跑过，生成物入库；旧 ref 在非文档文件里 `grep` 为 0（Hermes 与测试也算）。

## 二、包与顺序

| 包 | 内容 | 改 MCP | 改 `services.py` | 依赖 |
|---|---|---|---|---|
| **P0** 护栏 | 冻结 49 条迁移的 `identity()` 到 `storage/storage-ops/migration-identities.json` 并在 `selftest_relational` 比对；`generate_graph_seed.py` 加 `RENAMED_REFS`（新 ref 沿用旧节点 id）；`graph_admin.compatibility` 加 `bound_to_retired`；`check_domain_layout` 支持「组件模块」并补上 `space`；记录本批基线 | 否 | 否 | — |
| **P1** D 审计 | 删 `audit` 根与 `audit/append`、`POST /v1/receipts`、`AuditAPI.append`；`ReceiptWriter` 端口；三个回执函数移进 owner 适配器；前端删 `retryRecord`/`appendRecord`/`persistRecord` 与契约类型；Architecture 删 `one-creator-business/audit` | 是 | 是 | P0 |
| **P2** C 系统 | 新 `modules/system`（`instance`、`health`、`distribution`、`plan`）；`platform/storage_health.py` 搬入；受保护发布清单、路径白名单、入口检查改路径；`dependencies.yaml` 改 source | 否 | 是 | P0 |
| **P3** A 代码 | 新 `modules/agent`：会话（原 `reconciliation`）、自述、名册（`services.py` 的 4 个函数）、断开协调；`/v1/agent/*` 6 条新路由（旧路由标 `alias_of`）；`storage.py`、`retired_schemas._prelude` 改 import；登记表补 `sql.agent-sessions` | 否 | 是 | P2 |
| **P4** A MCP | `capabilities/reconciliation` 并入 `capabilities/agent`；6 个 Tool 改名并沿用 id；三份动作正文与 `uses`；`agent` 根说明；Architecture 改名 `one-creator-business/agent` | 是 | 否 | P1、P3 |
| **P5** B 拍平 | `team/ops/*` → `team/*`（14 节点沿用 id，3 个 Role 退役）；`BARRIER_PATHS` 去 `team/ops`；`bind_tool.binding_of` 旧路径别名；7 个动作的 `uses`、6 份正文、示例、Architecture `business_roles.py`/`sources.py` | 是 | 否 | P4 |
| **P6** B 成员 | 删 `team-consult`；新动作 `team/discuss`、`project/review-portfolio`；`personal-assistant` 的正文暂存为 `capabilities/automation/personal_assistant.md`（Tool 在 P12 挂上，P6 先删成员）；`migrate_from` 的「已批准改动优先」resolution 与 §4.3 的升级测试；两个新动作的前端图标 | 是 | 否 | P5 |
| **P7** E 收件箱 | 新 `modules/automation` 骨架（`api/producer.py`、`api/facade.py`、`assembly.py`）；`message` → `automation/inbox`（含 `change_notices`、`BoundMessageSink`、迁移报告、回执适配器）；11 处生产者改用 `MessageSink` / `message_sink()`；`condition_reconciliation` 改用 `standalone_sink` | 否 | 是 | P1、P3 |
| **P8** E 中控 | `automation`（旧）→ `automation/router`；`authentication.py` 改用 `is_router_connection`；`RouterWakeGate` 实现 delivery 将定义的 `WakeGate`（P8 先在 router 内定义，P9 搬到 delivery.api） | 否 | 是 | P7 |
| **P9** E 投递 | `notifications` → `automation/delivery`；`WakeGate` 端口移到 `delivery.api`；`assembly.py` 接扇出；别名文件 `oc_app/modules/notifications.py`；`integrations/agent_adapters` 与 `product-source-manifest.json` 白名单 | 否 | 是 | P8 |
| **P10** E 来源 | `information` → `automation/sources`（含 `declaration_data/`）；`_information_notice` 搬入 sources；`background_workers.py`、`hosts/workers/information_delivery.py`、两份 `tools/verification` 清单 | 否 | 是 | P9 |
| **P11** E 上报 | `resident` → `automation/reports`；结果 ref 校验闭包进 `assembly.py`；登记表补 `sql.automation-reports`；`hermes/tests` 的 import | 否 | 是 | P10 |
| **P12** E MCP | 一个 `automation` 根：`inbox`、`router`、`sources`、`reports`（去掉 `resident/automations` 一层）、Tool `personal-assistant`；删 `information`、`resident` 根；`ROUTER_SURFACE` 三条精确路径；选择器别名表；`resident://manifest` 的 `opens`；全部说明文字与唤醒载荷；Hermes（`mcp_client.py`、信息实例指令、Officer 档案、测试） | 是 | 否 | P6、P11 |
| **P13** 收尾 | 现行文档（设计稿 §十二 的清单）、`modules.md` 模块地图、ADR 0169 定稿、交接、实施日志；最终验收（第六节） | 否 | 否 | 全部 |

### 批次与并行

| 批次 | 包 | 说明 |
|---|---|---|
| B0 | P0 | 单独 |
| B1 | P1 ∥ P2 | P1 改 MCP，P2 不改；两者都碰 `services.py` 但区域不重叠（审计回执函数 / 运维与分发构造），在两个工作树做，按 P2 → P1 的顺序合并 |
| B2 | P3 | 单独（大块改 `services.py`） |
| B3 | P4 → P5 → P6（MCP 串行） ∥ P7 → P8 | MCP 链只碰能力层、种子与团队；E 代码链只碰模块与组合根。两条链在两个工作树，B3 结束时合并 |
| B4 | P9 → P10 → P11 | E 代码串行（共用 `assembly.py`、`services.py`） |
| B5 | P12 | 单独（MCP，需要 P6 与 P11） |
| B6 | P13 | 单独 |

改 MCP 的包（P1、P4、P5、P6、P12）严格串行，因为它们都重写种子图、角色地图、能力清单与指令指纹。

## 三、每个包的专门完成条件

- **P0**：`migration-identities.json` 有 49 行，`selftest_relational` 的新用例在未改动的代码上通过、故意改一个 owner 字符串时失败；
  `generate_graph_seed.py` 对 `RENAMED_REFS` 里的条目输出旧 id（单测）；`bound_to_retired` 在一个人造存储上报出节点；
  `check_domain_layout` 在基线上从失败变为只剩 `operations` 缺层（P2 之后全过）。
- **P1**：Runtime 节点 −2（Role −1、Tool −1）；`HUMAN_ROUTES` 77；`GET /v1/receipts` 的返回与之前相同（同一夹具对比）；
  工作租约、消息处置、账号生命周期三类回执仍各写一条（现有检查）；workspace 单测数 −1，前端类型检查通过。
- **P2**：`/v1/plan`、`/v1/system/address|update`、`/v1/storage/health`、`/api/setup`、`/v1/distribution/setup` 的返回与之前相同；
  `deployment.native.protect` 的自测在新路径打戳通过；`check_product_entrypoints`、`test_distribution_*`、`check_plan_access`、
  `test_instance_*` 通过；`check_domain_layout` 通过。
- **P3**：`/v1/agent/*` 与对应 `/v1/reconciliation/*` 对同一请求返回相同（逐对比较）；`HUMAN_ROUTES` 83（P1 之后）；
  断开一个 Agent 仍清掉它的在场记录（`check_account_http_session` 现有断言）；`services.py` 不再含 `_authorized_agents`、`_agent_connections`、
  `_agent_kind_aliases`、`_calling_credential`（`_credential_facts` 与 `_automation_actor` 保留）。
- **P4**：6 个 Tool 的节点 id 与 P3 时相同（读种子比对）；Runtime Role −1；`check_actions` 的动作 `uses` 校验通过；
  三份动作正文与 `agent` 根说明里没有 `reconciliation` 字样。
- **P5**：14 个节点 id 不变，3 个 Role 退役；对 `team/list-roster` 的修改草案被拒；`binding_of: team/ops/inspect/get-role` 的草案能批准；
  团队页（`team-graph.ts`）不把直接挂在 `team` 下的 Tool 显示成成员（前端单测或 ui-contract 断言）。
- **P6**：设计稿 §4.3 的两组升级测试通过；动作 50 条（交给 Agent 29）；`GET /v1/team/roster` 少 4 个内置成员；两个新动作有图标；
  `project/review-portfolio` 正文不再要求运行本机命令。
- **P7**：模块外再没有 `MessageApplication`、`BoundMessageSink`、`ObjectDbMessageRepository` 的 import（`grep`）；
  `check_message*`、`check_change_notices`、`check_message_producers`、`check_message_migration` 通过；import 方向检查加入 `check_automation`。
- **P8**：`authentication.py` 不再 import 自动化的适配器；中控连接的凭据仍被加上上限（`check_automation_mcp` 现有断言）。
- **P9**：`OC_AGENT_NOTIFICATION_PLUGIN` 指向一个用旧路径 `oc_app.modules.notifications` import 的测试插件时，服务能启动；
  `check_mobile_push`、`test_agent_entry_adapters` 通过；中控在岗时一串消息只唤醒一次（现有检查）。
- **P10**：外部事件入库后仍发一条 `information.event.received`，收件人是调用方；`check_information*`、投递 worker 通过。
- **P11**：`/v1/resident/*` 8 条返回不变；`check_resident_*`、`test_resident_public_mcp`、`hermes/tests` 中引用它的单测通过。
- **P12**：根 6 个；Runtime 约 58 / 78 / 113（以生成器为准，偏差要解释）；`information`、`resident` 两个根 Role 与全部搬家节点沿用 id；
  中控连接 discover 只看到 `automation/inbox`、`automation/router`、`automation/review`，open `automation/sources` 被拒（新检查）；
  令牌声明 `["information"]` 解析成 `automation/sources`（新检查）；`resident://manifest` 可读；Hermes 的 `report_refs` 在新树上找到三个 Tool；
  唤醒载荷里的 ref 都能 open；非文档文件里 `resident/`、`information/`（作为 MCP ref）、`team/ops`、`reconciliation/`、`audit/append` 为 0。
- **P13**：ADR 校验（严格模式）、文档生命周期自测、当前系统文档检查、新人验收检查通过；`modules.md` 地图与代码一致。

## 四、再生成清单（改 MCP 的包每次都跑）

沿用第二轮日志附录「After adding/removing/renaming any MCP Role, Skill or Tool」的 8 步，差异如下：

1. `_PINS` / `_NAVIGATION`（`runtime_instruction_reviews.py`）；Architecture 的 `instruction_reviews.py`（P1、P4、P5 会改）。
2. **先**在 `generate_graph_seed.py` 的 `RENAMED_REFS` 写入本包的旧 ref → 新 ref，**再**跑 `generate_graph_seed.py --write`；
   读回输出的 `removed`，只应包含设计稿说要退役的节点。
3. `generate_mcp_role_map.py`；4. `compile_capability_manifest.py`；
5. `tools/architecture/contracts/oc_app/capabilities.yaml`（`expected_tool_count`、`aliases`、ref 行）、`dependencies.yaml`、`facts.yaml`；
6. `wire-baseline.json`（手工改，排序列表）；
7. 计数断言：`check_routing_surface.py`（`ROOT_REFS`、`ROUTING_DESCRIPTIONS`、`ROOT_TITLES_ZH`、`EXPECTED_COUNTS`）、`check_mcp_presentation.py`、
   `presentation.py`（中英文）、`check_application_root.py`（根与 Tool 全集）、`test_graph_managed.py`（3 处）、
   `test_runtime_instruction_reviews.py`（节点数、程序数、`len(bridge.execution)`；注意 `converted` 是 `_NAVIGATION` 段数）、
   `test_runtime_instruction_reviews_native.py`、`fixtures/runtime-authored-inventory.json`（`index` 与 `programs`）、
   `check_single_facade_host.py`（路由数两处）、`check_actions.py`（动作数）；
8. 已安装实例：`graph_admin compatibility` 应报 `core_nodes_retired`（退役节点）且 `bound_to_retired` 为空；用一份 B0 时的存储副本跑一次
   `upgrade_core`，确认 `migrated` 且团队改动仍在。
9. 新增：`hermes/` 与 `autopilot/` 里 `grep` 本包的旧 ref；`delivery` 唤醒载荷里的 ref；`capabilities/*/domain.yaml` 的 `api_bindings`。

模块移动（不改 MCP）的包另查：`check_domain_layout.MODULES`、`check_oc_app_module_contracts.TEST_MODULES`、`verify_oc_sql_batch.BUSINESS_CHECKS`、
`selftest_transactions.REPOSITORIES` 与 `selftest_relational` 的冷构造模块清单、`e2e/coverage-manifest.json` 的 `paths`、
`deployment/product-source-manifest.json`、`storage/core/*.json` 与 `storage/storage-ops/*.json` 里的路径。

## 五、基线

P0 在 master 上跑一次全量后端检查并存为本批基线（第二轮结束时：130 个检查，失败 6 个：`check_distribution_facade`、
`test_runtime_instruction_reviews_native`、`check_oc_app_architecture`、`check_vertical_ownership`、`check_domain_layout`、`check_product_entrypoints`）。
本批预期修好 `check_domain_layout`；其余 5 个保持原样，不在本批修。

## 六、最终验收

1. 业务模块目录正好是 `account agent audit authorization automation project space system team work`；`check_domain_layout` 通过。
2. Runtime 根正好 6 个；节点数与设计稿 §十 一致或差异有解释；Architecture 15 / 1 / 5。
3. 迁移身份清单 49 条全部比对通过；表 51；`RETIRED_DROPS` 与 B0 相同（只允许 `_prelude` 的 import 路径变化）。
4. `HUMAN_ROUTES` 83；`/v1/reconciliation/*` 与 `/v1/agent/*` 成对一致；自动化、消息、推送、信息、常驻的全部 HTTP 夹具与 B0 输出相同。
5. 一份 B0 时的托管图存储（含设计稿 §4.3 的四种用户改动）在最终构建上 `upgrade_core` 成功，改动都在，绑出来的工具可调用。
6. 中控可见范围与 B0 相同（同一组 discover 断言）。
7. 前端：workspace / web / client 类型检查、单测（预计 116 − 1 + 0 = 115）、lint、web 脚本测试、`check:migration`、浏览器界面合同（与第二轮同样的环境例外）。
8. 文档：设计稿 §十二 列的现行文档都已更新；ADR 0169 定稿。

## 七、测试机要在第一、二轮清单上加的事

1. **已有实例升级**：从第二轮版本升级，确认没有新迁移被执行、启动的账本校验通过、持久表行数不变；
   `graph_admin upgrade-core` 的结果：`core_nodes_retired` 列表与设计稿一致、已批准的团队改动保留、从 `team/ops/inspect/*` 绑出的工具仍可调用；
   若有从 `audit/append` 绑出的工具，升级被拒并报出节点。
2. **改过要删的成员的实例**（如给 `team-consult` 加过能力）：升级后该成员作为「我沉淀的」成员保留。
3. **Hermes**：与 OC 一起升级后，常驻上报（Provider、定时定义、运行）照常写入，自动化 › 定时页有内容；信息实例能 ingest 与投递。
   先单独升级 OC、不升级 Hermes，记录失败现象写进发布说明。
4. **中控**：被指定为中控的 Agent 在新版本上 discover 看到的范围与旧版本相同，看不到 `automation/sources`、`automation/reports`。
5. **Agent 唤醒插件**（若现场配置了 `OC_AGENT_NOTIFICATION_PLUGIN`）：服务能启动，唤醒照常送达。
6. **受保护发布**：Windows 与 macOS 安装包里 Plan 仍是原生库、打戳生效、套餐状态正确。
7. **旧客户端连新服务端**：Agent 页的会话与归档审批（走 `/v1/reconciliation/*`）、消息、通知设置、铃铛、定时页都正常；
   访问日志里没有 `POST /v1/receipts`。
8. **新动作在真实 Agent 里执行一次**（Claude Code 与 Codex）：`team/discuss`、`project/review-portfolio`、`automation/personal-assistant`；
   以及改了 Tool 名的 `agent/archive-session`、`agent/organize-sessions`、`agent/resume`，改了路径的 `agent/inventory`（定时登记到 `automation/reports`）、
   `automation/review`、全部团队动作。
9. **旧令牌的选择器**：持有 `contexture_select` 含 `information` 或 `resident` 的凭据（如有）在新版本上仍能看到对应子树。

## 附录：ADR 0169 草稿

```markdown
---
id: "0169"
title: "收拢之后的模块边界：十个业务模块，六个 MCP 根；自动化是一个模块五个组件，别的模块只经 MessageSink 写消息"
status: proposed
date: 2026-11-23
decision: "业务模块收成 account、agent、audit、authorization、automation、project、space、system、team、work 十个。新 agent 模块拥有 Agent 的会话（原 reconciliation）、自述、名册组合与断开协调；automation 模块把 message、notifications、information、automation、resident 合成 inbox、router、delivery、sources、reports 五个组件，组件单向依赖，对外只有一个门面和一个生产者端口 MessageSink；system 模块收下 operations、distribution、plan 与存储健康。团队管理拍平成 team 根下的普通 Tool，team-consult、team-discuss、project-learner、personal-assistant 四个成员分别删除或变成团队动作、项目动作和自动化的 Tool。audit 不再是 MCP 根，回执只由 owner 在用例里写。MCP 根从十个变成 agent、project、work、team、automation、account 六个。这一批不改 HTTP 路径（Agent 会话另加 /v1/agent/*）、不改表与迁移、不改消息与提醒规则。"
why: "同一件事散在多个模块和多个根下：Agent 的会话叫 reconciliation，消息、推送、外部事件、定时上报和中控是五个模块却是一个页签，运维、分发、套餐各占一个目录，团队管理藏在 team/ops 下，audit 根让 Agent 可以自报回执。模块地图与前端一级入口对不上，新人和 Agent 都找不到东西。产品负责人 2026-11-23 批准按入口收拢，要求行为不变、设计可维护。"
deciders: [founder, architect]
tags: [modules, automation, agent, system, team, audit, mcp]
project: "one-creator"
depends_on: ["0158", "0161", "0167", "0168"]
related_to: ["0153", "0163"]
design_refs: ["20-modules/modules", "10-application/application", "30-interfaces/mcp", "30-interfaces/http"]
supersedes: null
superseded_by: null
---

# 0169. 收拢之后的模块边界

设计稿 `docs/briefs/module-consolidation-design.md`，实施计划 `docs/briefs/module-consolidation-plan.md`。

## 决策

1. **十个业务模块**，与前端一级入口对应：Agent → `agent`，项目 → `project`，工作 → `work`，团队 → `team`，自动化 → `automation`，
   系统 → `space`（文件）、`account` 与 `authorization`（设置 › 成员与权限）、`system`（访问地址、版本更新、诊断）。`audit` 没有入口，只供读。
2. **`agent`**：会话（上传 → 方案 → 批准 → 应用，表仍是 `reconcile_*`）、自述、名册组合、断开协调。MCP 上会话 Tool 为
   `agent/list-session-targets`、`list-sessions`、`get-session`、`submit-session`、`decide-session`、`resume-session`；HTTP 新增 `/v1/agent/*`，
   `/v1/reconciliation/*` 作为别名保留到客户端都改用新路径。
3. **`automation` 一个模块五个组件**：`inbox`（消息、处置、类型目录、资料变更消息）、`router`（席位、说明书、处理记录、在等谁、铃铛）、
   `delivery`（浏览器推送、Agent 唤醒）、`sources`（外部事件）、`reports`（Agent 上报的 Provider 与定时）。
   依赖：router → inbox、router 实现 delivery 的唤醒闸端口、delivery → inbox、sources 只经 MessageSink、reports 不依赖其他组件。
   别的模块只依赖 `automation.api`：`MessageSink`（publish / resolve / withdraw / open_for / open）与 `is_router_connection`。
   `automation.api` 不 import 任何模块。MCP 是一个根 `automation`，子 Role `inbox`、`router`、`sources`、`reports`，加 Tool `personal-assistant`。
4. **中控的可见范围不变**：上限为 `automation/inbox`、`automation/router`、`automation/review` 三个精确路径，看不到外部事件与上报。
5. **`system`**：`instance`（访问地址、版本更新）、`health`（健康消息、存储健康）、`distribution`、`plan`（仍整目录原生编译）。
6. **团队**：`team/ops` 拍平，团队管理是 `team` 根下的普通 Tool；团队只是领域专家的名册。`team-consult` 删除；`team-discuss` 成为动作 `team/discuss`；
   `project-learner` 成为项目动作 `project/review-portfolio`；`personal-assistant` 成为 `automation/personal-assistant`。
7. **审计**：删除 `audit/append` 与 `POST /v1/receipts`；回执由改数据的 owner 经内部端口 `ReceiptWriter` 写；`GET /v1/receipts` 保留。
8. **升级不丢东西**：搬家的 MCP 节点沿用原节点 id；核心迁移时已批准的团队改动优先，用户改过的待删成员保留为用户成员；
   用户从已删 Tool 绑出的工具使升级被拒并报出。迁移 id、owner、SQL 原文与注册顺序不变，本批不加迁移。

## 后果

- 好：模块地图与界面一一对应；自动化的五块代码有了明确的内部边界与一个对外端口；MCP 根 10 → 6；`check_domain_layout` 重新通过。
- 代价：Hermes 必须与 OC 一起升级；`ApplicationServices` 的通道名、`/v1/reconciliation/*`、`oc_app/modules/notifications.py` 别名暂留；
  已部署的旧插件若用旧 import 路径，靠别名维持。
- 未做：设计稿第十一节（自动化缺陷、命名统一、前端改用新路径）。
```
