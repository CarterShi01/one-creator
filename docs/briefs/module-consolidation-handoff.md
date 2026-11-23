# 模块收拢：交接

> 日期：2026-11-23。分支 `feat/module-consolidation`，从 master `86011cacb`（设计稿与实施计划的提交）拉出，未合入 master，未推送。
> 设计：[设计稿](module-consolidation-design.md)（开头有「实施结果」）。计划：[实施计划](module-consolidation-plan.md)。
> 决策：[ADR 0169](../adr/0169-modules-follow-the-entries-ten-modules-six-mcp-roots.md)。现行模块地图：[`docs/design/20-modules/modules.md`](../design/20-modules/modules.md)。
> 逐包记录：[实施日志](module-consolidation-log.md)（附录是操作手册）。前两轮：[第一轮交接](data-action-round1-handoff.md)、[第二轮交接](data-action-round2-handoff.md)。

## 一、结论

模块收拢 P0–P13 全部完成，代码在开发机上验证通过：后端检查的失败集合是基线的子集（基线 6 个，现在 5 个，没有新失败，
`check_domain_layout` 修好），存储自测、前端检查、文档检查全部通过。设计稿 A–E 五项都做了；与设计不同的地方写在设计稿的「实施结果」里，
最大的一处是个人助理按实施前定下的第 1 点做成 Skill（不是 Tool）。

这一批**不改行为**：不加迁移、不删表、不删行，HTTP 路径全部保留（只删了没有调用方的 `POST /v1/receipts`，另加 `/v1/agent/*`），
消息类型、`waiting_on`、铃铛与红点不变。自动化、推送、信息、常驻的同输出夹具与收拢前逐字节相同，只有预期的三处差异（第四节）。

产品负责人决定**和第一、二轮一起上测试机**。开发机没有真实 Agent、真实部署、Hermes 现场和桌面客户端运行环境，第五节是三批合在一起的测试机清单。

## 二、做了什么

| 批次 | 包 | 提交 | 内容 |
|---|---|---|---|
| — | — | `e1ab66578`、`86011cacb` | 设计稿与实施计划；实施前定下的五点（在 master 上） |
| B0 | P0 | `38d0a86c3` | 护栏：49 条迁移身份冻结进 `migration-identities.json` 并在 `selftest_relational` 比对；种子生成器 `RENAMED_REFS`（搬家节点沿用 id）；`graph_admin.compatibility` 的 `bound_to_retired`；`check_domain_layout` 支持组件模块；记录基线 |
| B1 | P2 | `98b71a952` | 新 `modules/system`（`instance`、`health`、`distribution`、`plan`）；`platform/storage_health.py` 搬入；受保护发布清单、路径白名单、入口检查改路径 |
| B1 | P1 | `7c07b5859` | 删 `audit` 根、`audit/append`、`POST /v1/receipts`；`ReceiptWriter` 端口，三个回执函数移进 owner 适配器；前端删 `retryRecord` 等死代码 |
| B1 | 合并 | `a6af9328f` | P2 并入（`dependencies.yaml` 一处冲突，两边都留） |
| B2 | P3 | `e7de54c6c` | 新 `modules/agent`：会话（原 reconciliation）、自述、名册、断开协调；`/v1/agent/*` 6 条新路由，旧路由标 `alias_of` |
| B3 | P4 | `c526dede6` | `reconciliation` 根并入 `agent` 根；6 个会话 Tool 改名并沿用 id；三份动作正文 |
| B3 | P7 | `5886c524c` | `message` → `automation/inbox`；`automation/api/producer.py` 的 `MessageSink`；`assembly.py`；生产者全部只依赖端口 |
| B3 | P8 | `332547b51` | 旧 `automation` → `automation/router`；`authentication.py` 改用 `router_connection_check` |
| B3 | P5 | `18e952453` | `team/ops/*` 拍平到 `team/*`（14 节点沿用 id，3 个 Role 退役）；草案旧绑定路径别名 |
| B3 | P6 | `597a56dd8` | 删 4 个成员；新动作 `team/discuss`、`project/review-portfolio`；`keep_edited_retirements`（用户改过的退役成员保留为用户成员） |
| B3 | 合并 | `a39fac1f6` | P7–P8（另一个工作树）并入，无冲突 |
| B4 | P9 | `d6c05310c` | `notifications` → `automation/delivery`；`WakeGate` 端口在 delivery.api；别名文件 `oc_app/modules/notifications.py` |
| B4 | P10 | `0605bd164` | `information` → `automation/sources`；事件通知搬进 sources |
| B4 | P11 | `dc521cb22` | `resident` → `automation/reports`；结果 ref 校验成为组装闭包；登记表补 `sql.automation-reports` |
| B5 | P12 | `5665bc508` | 一个 `automation` 根（`inbox`、`router`、`sources`、`reports`，Skill `review`、`personal-assistant`）；`ROUTER_SURFACE` 三个精确路径；选择器别名表；唤醒载荷；Hermes |
| B6 | P13 | 本提交 | 现行文档（模块地图与入口表、MCP、自动化、收件箱、外部事件、实例运营等）；ADR 0169；设计稿「实施结果」；实施日志；本交接；发布说明；最终验收 |

**规模变化（收拢开始 → 结束；前两轮的值见第二轮交接）**

| | 开始（第二轮之后） | 结束 |
|---|---|---|
| 业务模块目录（`oc_app/modules`） | 16 | 10（`account agent audit authorization automation project space system team work`） |
| Runtime MCP 根 | 10 | 6（`agent project work team automation account`） |
| Runtime MCP 节点（Role / Skill / Tool） | 256（67 / 76 / 113） | 249（58 / 79 / 112） |
| Architecture MCP 节点（Role / Skill / Tool） | 16 / 1 / 5 | 15 / 1 / 5 |
| 指令程序（`_PINS`） | 143 | 137 |
| 通用 HTTP 路由（`HUMAN_ROUTES`） | 78 | 83（6 条 `/v1/reconciliation/*` 是别名） |
| 迁移 / 表（含迁移账本） | 49 / 51 | 49 / 51（迁移身份逐字节不变） |
| 资源登记表声明的 SQL 表 | 38 | 43 |
| 动作 | 48（交给 Agent 27，直接执行 21） | 50（交给 Agent 29，直接执行 21） |
| 内置团队成员 | 38 | 34 |
| 模块依赖边（`dependencies.yaml`） | — | 15 |
| 界面登记 / 页面写接口登记 / 旧地址夹具 | 16 / 49 / 139 | 16 / 48 / 139 |
| 前端单元测试（workspace） | 116 | 116（−1 记录重试，+1 团队页不把根上 Tool 列成成员） |
| web 脚本测试 | 18 | 18 |

## 三、与计划不一样的地方

逐条在设计稿「实施结果」，要点：

1. **个人助理是 Skill**（`automation/personal-assistant`），不是 Tool，也不进动作目录：Skill 79（估 78）、Tool 112（估 113），总数 249 相同。
2. **「已批准改动优先」在 OC 里做**：`graph_managed.keep_edited_retirements` 先把旧头改过的退役节点放回新种子一侧，再做普通三方合并；Contexture 不改。
3. **团队成员 38 → 34**（设计写 37 → 33，之前的计数少了一个；−4 是对的）。
4. **`delivery` 保留 `domain/`**（有 `SEVERITIES`）；`health` 只有 application 层，`instance` 是 api + application。
5. **外部事件连接目录的 `source_ref`** 改指新文件路径（`GET /v1/information/connections` 的 4 个字符串，状态不变）。
6. **别名比计划多**：选择器别名表还映射 `automation/<消息 Tool>` → `automation/inbox/<Tool>` 与会话 6 个 Tool 的改名；
   团队草案里旧的绑定路径经 `BINDING_ALIASES` 解析；`agent/application/sessions.py` 留了 `ReconciliationApplication` 一个类名别名。
7. **测试与夹具仍 import 收件箱内部**（P7 的 grep 条件按生产代码执行）。
8. **最终验收第 5 条只做到一半**：已批准的团队改动在升级后都在，绑出来的工具的绑定与 `team/get-role` 相同，但「已认证调用」在开发机的夹具里两边都停在同一个授权错误（见第四节），留给测试机。

## 四、在开发机上验证过什么

- 后端全量检查（`run_checks.py`，130 个）：失败 5 个，都在基线里（`check_distribution_facade`、`test_runtime_instruction_reviews_native`、
  `check_oc_app_architecture`（只剩基线的两条）、`check_vertical_ownership`、`check_product_entrypoints`），没有新失败；`check_domain_layout` 修好。
- 存储自测：`selftest_relational` 28 通过（含迁移身份逐条比对）、`selftest_oc_owned_preflight` 32 通过；`selftest_transactions` 失败 3 个
  （`auth_bootstrap`、`all_owner_repositories`、`v1_frozen_upgrade`），是基线 4 个的子集。`RETIRED_DROPS` 与开始时相同，只有 `_prelude` 的一个 import 路径变化。
- 同输出夹具（收拢前的提交 vs 现在）：工作派发、想法排序、信息事件通知、项目资料、Agent 变更消息、收件箱、宿主看门狗、中控（总览、等你、消息、
  席位、唤醒节流、上限）、浏览器推送（订阅、测试、紧急消息）、外部插件按旧 import 路径加载、外部事件（接纳、总览、连接、分诊、投递 worker）、
  常驻上报（manifest、Provider、观测、定义、运行、结果 ref 校验与拒绝）、`GET /v1/receipts`。差异只有三处，都是预期的：
  唤醒载荷里的 Role 与 Tool 路径、中控令牌的 `contexture_select`（`automation` → 三个精确路径）、上面第三节第 5 条的 `source_ref`。
- `/v1/agent/*` 与 `/v1/reconciliation/*`：同一人的会话全流程 11 个请求逐对比较，状态码与正文相同（`check_agent_records`）。
- 中控可见范围：在真实服务的托管 wire 上，中控令牌 discover 只看到 `automation/inbox`、`automation/router`、`automation/review`，
  open `automation/sources` 被拒；旧令牌声明 `[information, audit]` 只看到 sources；请求头 `resident` 只看到 reports；`resident://manifest` 可读
  （`check_runtime_http`、`check_automation_mcp`）。
- 已安装实例的托管团队图（B0 时的存储副本，含设计稿 §4.3 的四种改动）：`compatibility` 报 `core_nodes_retired`（11 个节点）、`bound_to_retired` 为空；
  `upgrade_core` 迁移成功，`kept_retired` = `team-consult`；改过的 cto 描述、挂在 `team-consult` 上的 Skill、新成员、从 `team/ops/inspect/get-role`
  绑出的工具都在，后者的绑定与 `team/get-role` 相同；搬家节点（`automation/sources`、`automation/reports`、`automation/inbox/get-message` 等 9 个）
  都是原节点 id。另一份从 `audit/append` 绑出工具的存储被拒（`bound_to_retired`，报出节点）。
  **没能证明的**：在夹具里调用绑出的工具与核心 `team/get-role` 都停在 `authorization_authority_inactive`（收拢前的提交上也一样）——只证明两边走同一个处理函数。
- Hermes：`test_report_delivery`、`test_bridge_completion`、`test_information_inbound`、`test_mock_startup`、`tests.integration.test_resident_public_mcp`（真实 Hermes 发送方经 HTTP）通过。
- 受保护发布：在新路径上 `protect.collect` 得到 9 个 Plan 模块全部原生、打戳位置正确；`test_protect`、`test_product_sources`、`test_build_bundle` 通过。
- 前端：workspace / web / client 类型检查，116 个单元测试，两处 lint，18 个 web 脚本测试（含手册构建），`check:migration`（16 个界面、48 个写接口、
  139 条旧地址），`check-system-e2e.mjs`。
- 文档：ADR 校验（严格模式，147 份）、文档生命周期自测、当前系统文档检查（67 篇）、新人验收检查通过。

**没有跑的**：真实 Agent、真实部署与升级、Hermes 现场、桌面客户端、浏览器界面合同（这一批没有改页面；只删了死代码、加了两个图标）、
System E2E 真实运行、`wire-baseline.json` 对活服务重新生成。

## 五、交给测试机的事项（三批一起）

第 1–11 条是第二轮交接第五节的原文（两轮一起）；第 12–21 条是这一批新增的。

1. **每个交给 Agent 的动作在真实 Agent 里执行一次**（至少 Claude Code 和 Codex），共 27 个，含第二轮新增的 `team/capture-member`。重点：
   `agent/archive-session`（上传 → 归档方案 → Agent 页 Review 批准 → 写入项目）、`agent/organize-sessions`（没写范围时应拒绝）、
   `team/hire`（草案格式能通过批准）、`project/use`、`work/take`、`work/take-task`。
2. **连接**：OAuth 接入 → 名册显示真名（登记前按 client 名推测种类）→ 改名 → 断开后该 Agent 的访问和刷新都失效、其他 Agent 正常、
   再接入需要重新同意；退出登录后复制走的会话令牌失效，Agent 不受影响；「已允许」里撤销设备会话和旧 `hand`；
   `/oc-codex.ps1`、`/oc-mcp.ps1` 跳转后旧启动器仍能更新；匿名访问 `/admission` 得到 404、`/v1/account/admission` 得到 401。
3. **托管电脑**：「从 OC 移除这台电脑」后它的凭据确实失效，包括已经装在用户电脑上的旧桌面客户端（服务端兼容 `hand/<label>` 写法）。
4. **桌面客户端**：连接页第一屏（一个主按钮 + 「连接服务器上的 OC」链接）、完成后直接进工作区（没有 Agent 时停在 接入新 Agent）；
   四个资源页的版式、悬停、复制到剪贴板（桌面与网页实现不同）和直接执行的各个处理（上传确认、回收、暂停/继续、归档、停止确认、
   改名表单、两步断开、团队编辑提交草案、换到当前版本）；系统页签三项与旧地址跳转；Mac 上的更新入口（08-A6 前提）。
5. **已有实例升级**：迁移 `retired.drop.v2`–`v9`、`account.v6`、`project.v3` 依次执行（`v5` 重建 `reconcile_run`）；
   升级前后持久表行数不变，客户端升级检查不回滚；`project.v3` 之后旧项目读出的字段正确。
6. **System E2E**：在真实服务上跑 `frontend/web/e2e-system/` 的全部旅程，特别是第二轮改写的 J02、J03、J06、J07、J08、J09、J14、J16。
7. **`wire-baseline.json`**：用 `sweep.py` 对活服务重新生成，和手工版（现在 112 个 Tool）对比。
8. **新旧版本互通**：旧客户端连新服务端（程序访问、信息集成、基础设施、外部工具、外部 Agent 等已删页面读取失败是预期的）；
   新客户端连旧服务端（功能区退化为只有交给 Agent 的按钮；旧服务端没有 `/v1/distribution/setup`，核对 Agent › 接入新 Agent 的显示）。
9. **认领与身份**：实测认领后 7 天邮箱预授权过期的行为（为延后的 06-F9、08-C2 提供依据）；查一次是否有 `project-git` 的旧沉淀候选（R1-16）。
10. **手工清理**：主机上 SkillOpt 的定时条目、Agent 机器上的 `OTEL_*` 设置（`docs/releases/unreleased.md` 已写）。
11. **自动化不变**：中控、消息、执行、定时四页在两轮之后与之前一致（两轮都没有改它们，只有托管凭据吊销在服务端兼容）。
12. **从第二轮版本升级到这一批**：没有新迁移被执行，启动时的迁移账本校验通过，持久表行数不变。
13. **托管团队图的核心升级（`graph_admin upgrade-core`）带着已批准的团队改动**：`core_nodes_retired` 是 `reconciliation`、`audit`、`audit/append`、
    `team/ops` 三个 Role、4 个成员和 `resident/automations` 这类退役节点；改过的成员描述、加过的 Skill、新成员都在；
    改过要删的成员（例如给 `team-consult` 加过能力）的实例，升级后该成员作为「我沉淀的」成员保留。
14. **绑出的工具**：升级前从 `team/ops/inspect/*`（例如 `get-role`）绑出的工具，升级后**用真实的已认证调用跑一次**，结果与核心 `team/get-role` 相同
    （开发机的夹具只能走到同一个授权错误，没能证明这一条）；若有从 `audit/append` 绑出的工具，升级被拒并报出该节点，删掉它后能升级。
15. **Hermes 必须与 OC 一起升级**：一起升级后常驻上报（Provider、定时定义、运行）照常写入，自动化 › 定时 页有内容；信息实例能 ingest 与投递。
    再单独升级 OC、不升级 Hermes，记录失败现象（预期「Resident root not uniquely disclosed」），与发布说明核对。
16. **旧令牌里的旧根名**：持有 `contexture_select` 含 `information`、`resident`、`reconciliation`、`team/ops`、`audit` 的凭据（如有，例如 Hermes 信息实例的配置）
    在新版本上仍能看到对应子树（`automation/sources`、`automation/reports`、`agent`、`team`），`audit` 被忽略；只含 `audit` 的凭据被拒而不是放大到全量。
17. **中控**：被指定为中控的 Agent 在新版本上 discover 看到的范围与旧版本相同（`automation/inbox`、`automation/router`、`automation/review`），
    看不到 `automation/sources`、`automation/reports`、`automation/personal-assistant`；唤醒后按载荷打开 `automation/inbox` 能读到消息。
18. **Agent 唤醒插件**（若现场配置了 `OC_AGENT_NOTIFICATION_PLUGIN`）：服务能启动，唤醒照常送达。
19. **受保护发布**：Windows 与 macOS 安装包里 Plan（现在在 `oc_app/modules/system/plan`）仍是原生库、打戳生效、套餐状态正确。
20. **旧客户端连新服务端**：Agent 页的会话与归档审批（走 `/v1/reconciliation/*`）、消息、通知设置、铃铛、定时页都正常；访问日志里没有 `POST /v1/receipts`。
21. **新动作与改名的动作在真实 Agent 里执行一次**（Claude Code 与 Codex）：`team/discuss`、`project/review-portfolio`、Skill `automation/personal-assistant`；
    改了 Tool 名的 `agent/archive-session`、`agent/organize-sessions`、`agent/resume`，改了路径的 `agent/inventory`（定时登记到 `automation/reports`）、
    `automation/review`、全部团队动作（团队管理 Tool 现在直接在 `team` 下）。

## 六、合入与发布前要定的事

1. **合入方式**：master 在分支拉出之后没有新提交，可以快进合入；分支里有两个合并提交（B1、B3），建议保留逐包历史。第一、二轮已在 master。
2. **推送**：所有提交都带 `[skip ci]`。Actions 分钟数紧张，推送与是否触发 CI 由协调者决定。
3. **发布**：OC 与 Hermes 一起发布；服务端与客户端一起发布（或先发客户端）；版本号与发布说明（`docs/releases/unreleased.md` 是草稿，已加这一批）待定；
   测试机第五节通过之后再发。
4. **别名的删除时机**：测试机确认后再删 `/v1/reconciliation/*`（要先让前端改用 `/v1/agent/*`，F7）、`oc_app/modules/notifications.py`（确认没有外部插件用旧路径，F8）、
   草案绑定别名 `BINDING_ALIASES` 与选择器别名表（确认没有旧令牌与未升级的头版本）。

## 七、已知未处理

- 设计稿第十一节 F1–F10 不变：`_automation_actor` 用 `_credential_facts`（F1）、「稍后提醒」与红点（F2）、托管「移除机器」吞错误与 `autopilotSetup`（F3）、
  定时页在默认安装里恒空（F4）、「等我处理的」口径（F5）、`OperationsMessages` 死代码与无来源的消息类型（F6）、前端改用 `/v1/agent/*`（F7）、
  通道名改为组件名（F8）、Hermes 信息实例里不存在的选择器（F9）、`resident`/`information` 命名残留（F10）。
- `ApiRoute.adapter == "payload"` 分支已无路由使用；`hermes/compat/oc_app/modules/resident/**` 是 Hermes 的归档兼容包。
- `test_architecture_instruction_reviews` 断言 19 条但实际 16 条：收拢之前就不对，`run_checks` 不跑它（没有 `unittest.main`）。
- 第二轮交接第七节的各项（测试模式、`POST /v1/account/hands`、更新器合并、持久表清理、部署遗留、产品名、08-D8）不变。
- 基线就失败的 5 个后端检查、`selftest_transactions` 的 3 个、Hermes `integration/check_resident_{domain,hermes}`（早已过期）、
  `test_separation` 的一个 `connection` 证据类型错误，都与本批无关。

## 八、改这块代码要注意

- **模块与组件**：业务模块是 `oc_app/modules` 下的十个目录；Automation 与 System 是组件模块，组件表在
  `tools/verification/check_domain_layout.py` 的 `COMPONENT_MODULES`（`check_oc_app_architecture` 也读它）。加组件要同时改这张表；
  Automation 组件之间允许的 import 在 `oc_app/tests/check_automation.py` 的 `COMPONENT_IMPORTS`，组件内的线画在 `automation/assembly.py`，不要回到 `services.py`。
- **写消息**：别的模块只 import `oc_app.modules.automation.api`（`MessageSink`、`MessageConflict`），由 `services.automation.message_sink(producer_id, recipient)` 取得实现；
  `automation.api` 必须保持叶子（不 import 任何模块）。
- **迁移身份**：`storage/storage-ops/migration-identities.json` 冻结了 49 条迁移；搬含 `Migration(...)` 的文件只改 import。加新迁移时这份文件要一起更新（它是有意的门槛）。
  下一个可用编号仍是 `retired.drop.v10`、`account.v7`、`project.v4`；持久表规则不变。
- **搬 MCP 节点**：先在 `generate_graph_seed.py` 的 `RENAMED_REFS` 写旧 ref → 新 ref（父子每个节点一条），再 `--write`；读回 `removed` 只应有真退役的节点。
  其余再生成清单在实施日志附录（`compile_capability_manifest.py` 要在 `generate_mcp_role_map.py` 之前跑）。退役一个 Tool 前想清楚用户可能从它绑出的工具：
  那会让核心升级被拒（`bound_to_retired`）。
- **中控范围**：`oc_app/bootstrap/authentication.py` 的 `ROUTER_SURFACE` 是三个精确路径；往 `automation` 下加东西不会自动给中控看到，也不要把它改回 `automation`。
- **旧名别名**：`oc_app/bootstrap/graph_selection.py` 的 `SELECTOR_ALIASES`（令牌与请求头）、`graph_team_drafts.BINDING_ALIASES`（草案）、`/v1/reconciliation/*`（`ApiRoute.alias_of`，
  `check_single_facade_host` 断言每条别名都指向存在的 `/v1/agent/*`）。`HUMAN_ROUTES` 现在 83。
- **Hermes**：`hermes/mcp_client.py::report_refs` 找 `automation` 根下的 `reports`；改 `automation/reports` 的树要同时改 Hermes 并一起发布。
