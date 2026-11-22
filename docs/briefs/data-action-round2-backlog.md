# 数据 + 动作：第二轮（由内而外）待办

> **第二轮已实施（2026-11-22）**：结果见下方「第二轮实施结果」。
>
> **第二轮设计与计划（2026-11-22）**：本清单逐条核实后的决定见[第二轮设计](data-action-round2-design.md)，
> 分批实施步骤见[第二轮实施计划](data-action-round2-implementation-plan.md)。下文保留为输入原文。

> 状态：待办清单，写于 2026-11-22。基线：master `45637975e`。**在第一轮实现并合入之后使用。**
> 输入：[代码级盘点](oc-data-action-inventory/README.md)（盘点自身的基线是 master `37e73a45e`，2026-11-21）和
> [第一轮设计稿](data-action-outside-in-design.md)。
> 本文没有读代码，也没有运行任何东西；全部内容来自这两份文档。盘点里标了「未核实」「按代码推断未运行」的地方，本文原样保留。
> **2026-11-22 增补**：第〇节是第一轮实施后的实际结果，依据是实施记录和当时的代码；第三至十节表格里凡是与实际不同的行，
> 在「第一轮之后的状态」一列开头加了「**第一轮实际：…**」，其后是原来的预判。第十二节的统计仍是实施前的预判。

## 第二轮实施结果（2026-11-22）

第二轮在分支 `feat/data-action-round2` 上实施完（P1–P20）。每一行的决定以[第二轮设计](data-action-round2-design.md)为准，
设计稿开头的「实施结果」写了每处与设计不同的地方；交接（含两轮一起的测试机清单）见[第二轮交接](data-action-round2-handoff.md)，
逐包记录见[实施日志](data-action-round2-log.md)，决策见 [ADR 0168](../adr/0168-agents-connect-by-oauth-and-oc-calls-no-model.md)，
第二轮之后的路由、表、MCP 节点与动作全表见 [11-skeletons-after-round2.md](oc-data-action-inventory/11-skeletons-after-round2.md)。
下文第〇至十二节保留为第二轮开始前的原文，没有逐行改。

| 状态 | 条目 |
|---|---|
| 做完（按设计稿第三至十节） | 01-2、01-3、01-4、01-6、PW-N5、PW-N2、01-19、01-10、07-1、01-11、01-12、01-14、01-15、01-16、01-17、01-18、07-11、07-12、PW-N3、PW-N1、PW-N6；02-4、02-7、02-9、02-10、02-11、02-14、02-15、02-16、02-18、02-19、02-21、02-23、02-24、02-25、02-26、02-27、07-9、PW-N4；03-5.1-3、TA-N4、03-5.1-4、TA-N5、03-5.1-10、TA-N10、03-5.2-1、TA-N2、03-5.2-4、03-5.2-5、03-5.4-9、03-5.4-10、03-5.4-11、03-5.4-12、03-5.5-2、R1-15、TA-N1、TA-N7、R1-S6-1、R1-6、R1-9、R1-S6-2、TA-N3、TA-N12；05-F3、08-A3、R1-14、05-F9、08-C4、08-A4、R1-2、R1-S6-8、TA-N6、TA-N11；06-F27、06-F19、06-F37、06-F4、08-B1、05-F2、06-F3、CN-N3、R1-17、08-B2、06-F5、06-F6、08-A2、06-F8、06-F10、08-D11、06-F16、06-F17、06-F18、TA-N13、06-F20、06-F22、06-F25、06-F26、06-F28、06-F30、06-F31、06-F33、06-F36、CN-N4、06-F39、08-C1、08-C3、08-C6、08-C8、R1-S6-7、CN-N1、CN-N2；04-13、SF-N7、08-D4、R1-12、SF-N8、R1-7、03-5.4-6、03-5.3-1、TA-N9、08-C7、08-D3、08-A7、08-D6、SF-N10、08-D7、SF-N2、08-A8、08-B6；07-4、SF-N3、08-D2、07-5、07-7、08-D9、07-8、07-10、R1-S6-6、R1-11、SF-N4；R1-10、R1-18、SF-N6 |
| 做了，但做法与设计不同（理由见设计稿「实施结果」） | 01-5（返回的 ref 不变）、01-8（另把 etag 冲突从 503 改为 409）、01-9（无历史时是删除）、01-13（`catalog.py` 整个删）、02-5（`idempotency_key` 仍接受）、02-22（不加列，来源写进 `author`）、R1-4（标题「换到当前版本」）、03-5.3-6（保留 `ExpertNetProfileCatalog`）、03-5.5-9（打开成员仍读团队树）、R1-S6-3（通知仍是整个团队）、05-F6（两个字段只能为空但保留）、06-F7（新增 `GET /v1/distribution/setup`）、08-D5（按钮删除而不是接上）、08-D8（接上了，但暂时没有可清的消息） |
| 只做了一部分 | R1-1（按设计只换工作租约）、02-17（按设计只删 `requires_default_execution`）、08-B4（按设计只有系统那一处）、06-F2（`POST /v1/account/hands` 还有托管配对与命令行在调，未删）、06-F29（测试模式与 `EnvironmentTokenVerifier` 保留，四个子进程测试仍用 `OC_AUTHORIZATION_ENFORCED=0`）、08-D10（推送标题、安装包作者等未改）、SF-N1 / 04-11 / 04-12（`cli-proxy-api` 路由部署单元保留，Hermes 在用）、05-F14 / 06-F38（`OperationsMessages` 与 `dmz_proxy` 保留）、R1-S6-5（System E2E 只过了静态核对，真实运行在测试机）、R1-21 / SF-N5（手工改，测试机上用 `sweep.py` 重新生成） |
| 延后 | 08-A6（两个更新器合并，需要 Mac 真机） |
| 不处理与延后（设计稿第十一节，未变） | 自动化范围 36 条（含 TA-N8 `_credential_facts`、CN-N5 移除机器时的服务端吊销）、多成员 7、持久表 4、需要真机 3（06-F1、06-F9、08-C2）、只记录 18、手机端 4；SF-N9 已核对：编排文件仍被 `ops/` 的 Docker 核心机链路使用 |

## 〇、第一轮实际结果

分支 `feat/data-action-round1`（从 master `e426e5aa6` 分出）。后端 S1（删除，包 D1–D10）、S2（动作登记）、S3（后端补齐）、
S4（新动作）已提交；前端通用部件 S5 与四个资源的迁移 S6 在另一分支 `feat/data-action-round1-fe` 上进行，写本节时尚未合入。
决策记录：[ADR 0167](../adr/0167-data-and-actions-are-the-one-abstraction.md)。设计稿与实现不同的地方见设计稿开头的「实施后的更正」。
第一轮之后的路由、表、MCP 节点与动作登记全表见 [10-skeletons-after-round1.md](oc-data-action-inventory/10-skeletons-after-round1.md)
（基线骨架 `09-appendix-skeletons.md` 未改动）。

### 0.1 数字

| | 第一轮前 | S1 删除后 | 现在（S4 之后） |
|---|---|---|---|
| Runtime MCP 节点 Role / Skill / Tool | 77 / 67 / 296（440） | 69 / 62 / 125（256） | 69 / 76 / 128（273） |
| Architecture MCP 节点 Role / Skill / Tool | 18 / 1 / 5 | 17 / 1 / 5 | 17 / 1 / 5 |
| 有指令的程序（Role + Skill） | 144 | 131 | 145 |
| 通用 HTTP 路由（`HUMAN_ROUTES`） | 138 | 87 | 94（S3 加 7 条） |
| 客户端专用路由（`CLIENT_ROUTES`） | 1 | 0（整组删除） | 0 |
| 迁移 | 39 | 44 | 44（`retired.drop.v2`–`v6`） |
| 迁移后的表（含迁移账本） | 70 | 57 | 57 |
| 声明为 OC 自有的表 | 54 | 44 | 44 |
| 动作登记 | 14（全部交给 Agent） | 12 | 26 交给 Agent + 18 直接执行（16 个进目录） |

删掉的 13 张表：`project_intent_node`；`project_execution_workspace`、`workspace_instance`、`project_binding_ticket`；
`project_adoption_run`、`_checkpoint`、`_receipt`；`reconcile_binding`、`reconcile_coverage`；`oc_usage_event`、`_cursor`、`_status`、`_authority`。
依赖：`skillopt` 及只由它带进来的 15 个包从 `pyproject.toml`、`uv.lock`、Dockerfile 移除。

### 0.2 各包实际删了什么

| 包 | 删除 | 没删、或与计划不同 |
|---|---|---|
| D1 意图图 | 模块、Role `project-intent` 与 13 个 Tool、Architecture 业务域、2 条路由、1 张表、项目页「意图」 | `team/HumanAgentCoIntent` 正文里还提到 ProjectIntent（只是文字） |
| D2 执行工作区 | `workspace.py`、`binding.py` 等 5 个文件、3 个 Tool、7 条页面路由、客户端上报路由 `/v1/workspaces/observe`（`CLIENT_ROUTES` 整组）、命令 `oc workspace observe`、3 张表 | 计划说「没有命令调用上报」是错的，`distribution/cli/oc` 有这个命令，一并删了 |
| D3 重复接口与残留表 | `/v1/project-context/list`、`/read`、死代码 `capabilities/context.py`、`project_adoption_*` 3 张表 | **`project_member` 没删**：它在客户端升级检查的持久表里 |
| D4 文档保存规则 | 规则、项目 Git 目标、7 个 Tool、4 条路由、页面面板 | 沉淀改为固定写入 `projects/<slug>/documents/<genre>/<path>`；旧的 `project-git` 候选仍能读出，批准时要求重新提出 |
| D5 知识同步绑定 | 3 个 Tool、4 条路由、2 张表、页面绑定与排程表单、状态 `needs_rebase` | 删表前先重建 `reconcile_run` 等三张表去掉外键（删除迁移可以带一段前置 SQL） |
| D6 Agent 能力页 | 只删前端两个文件和导航 | 常驻上报后端、查询全部保留 |
| D7 能力优化 | SkillOpt 模块、14 个 MCP 节点、13 条路由、依赖 | 原本在迁移里删的团队记录行已撤回（见 0.3） |
| D8 能力建设与治理页 | 建设流水线、19 个 MCP 节点、15 条路由、两页 | 草案、名册、图历史与回滚接口保留 |
| D9 外部工具转发 | 116 个 Tool、`windows-vps-operation` 的 3 个子角色、成员 `team/mcp-canary`（共 120 个节点）、网关通道与绑定 | 系统 › 外部工具保留，恒为空；部署层的网关配置未动 |
| D10 零散残留 | 用量账本 4 张表及其全部写入方、建议集、2 个重复 `read-context` 节点、3 条路由、3 个查询路径、动作 `work/next`、`agent/overview`、「机器上的定时」、团队 Skill/Tool 对象页 | **`work_board` 没删**；`POST /v1/work/tasks/upgrade-profiles` 保留；建议集的行不删 |
| S2 动作登记 | — | 新字段 `kind`、`group`、`hint`、`command`、`order`、`available`；`/v1/actions` 默认只返回交给 Agent 的动作 |
| S3 后端补齐 | — | 新增路由：会话列表、自述读取、项目暂停/恢复/归档、任务补充说明的写与读；新增 Tool：`reconciliation/list-sessions`、`agent/read-self-description`、`agent/write-self-description` |
| S4 新动作 | — | 14 个新动作；「全部盘点」「给它加能力」没有登记 |

### 0.3 第一轮新发现、留给第二轮的事

| 编号 | 问题 | 证据 | 建议 | 涉及范围 |
|---|---|---|---|---|
| R1-1 | `ApplicationServices._credential_facts` 用 `isinstance(principal.claims, dict)` 判断，而 Contexture 总把 claims 冻结成 MappingProxyType，所以 `kind`、`label` 恒为空：自动化永远认不出调用方是 Agent，工作名册上的 Agent 显示为 client id。S3 另写了 `_calling_credential` 绕开，没有修原处 | `oc_app/bootstrap/services.py:610-616` | 修。一行改成判断 Mapping；会改变自动化的行为，所以留到自动化那一轮 | 自动化 |
| R1-2 | Agent 的自述页不在 系统 › 文件 的目录、历史和导出里：空间只认 `projects`、`team`、`work` 三块，自述写入因此也没有文件历史 | `oc_app/modules/space/domain/paths.py:14`；`content/agents/<agent_key>/self.md`（`oc_app/modules/reconciliation/application/self_description.py`） | 修。空间加一块 `agents`，或者把自述挪进已有的一块 | 系统 |
| R1-3 | `work_board` 的写入保留：`work_task`、`work_task_lease` 以外键引用它，去掉 `INSERT OR IGNORE` 会让每个带项目的任务创建失败；它还在客户端持久表里 | `oc_app/modules/work/adapters/objectdb_store.py:30,69,102,285`；`objectdb_leases.py:27` | 删。要重建 Work 的表去掉外键，并先让客户端升级检查不再要求这张表 | 否 |
| R1-4 | `POST /v1/work/tasks/upgrade-profiles` 没有页面或 MCP 调用方，但它是清除 `upgrade_required` 派发阻塞的唯一途径 | `oc_app/http_api/routes.py:39` | 待定。要么登记成任务上的一个直接执行动作，要么连同 `upgrade_required` 一起去掉 | 否 |
| R1-5 | 删掉工作 › 项目自动化里的「机器上的定时」后，托管电脑本机配置的定时在 OC 里没有任何地方显示，接口仍返回 | `/v1/work/dispatch` 的 `machines[].schedules`：`oc_app/modules/work/application/leases.py:527-551` | 与 05-F4 一起定：并进自动化 › 定时，或者不再上报 | 自动化 |
| R1-6 | 权限 `team.optimize` 的说明还写「运行 Team Ops、Skill 演化和例程」；它现在只管 `submit_draft`（知识同步的团队落点） | `oc_app/modules/authorization/domain/capabilities.py:46`；`oc_app/modules/account/domain/permissions.py:62` | 改说明，或者并进 `team.govern` | 连接 |
| R1-7 | 部署层还给 OC 传 `OC_GATEWAY_URL`、`OC_GATEWAY_TOKEN`，OC 已经不读；`ops/deploy/provision_external_tools.py` 还在准备网关令牌和 Cointent 令牌；agentgateway 的 compose 文件、`substrate/tool_access/providers/`（github、lark、playwright）、`tools/architecture/contracts/system/owners.yaml` 的 `github-mcp`、`playwright` 两行也还在 | `oc_app/runtime/compose.yaml:36-37`；`ops/compose/stack.yml:141-142`；`ops/deploy/provision_external_tools.py`；`substrate/tool_access/providers/` | 删。整个外部工具网关在 OC 侧已经没有使用者 | 系统 |
| R1-8 | 团队记录 `oc_team_record` 里退役类型的行（演化运行、例行任务、送审、评测任务集、能力建设、建议集等）留着不读。客户端升级脚本发现持久表行数变少就判为数据丢失并回退升级，所以迁移不能删这些行 | `frontend/client/host/scripts/windows-apply-update.ps1:66-70,179-183`（`windows-field-upgrade.ps1`、`mac-apply-update.sh` 同）；`oc_app/modules/team/adapters/sql_state.py` 的 `RECORD_KINDS` | 待定。先决定客户端检查要不要允许行数按已知的退役清理减少；改了脚本、所有客户端都升级之后再清行。`work_board`、`project_member` 的删表同理 | 系统（客户端更新） |
| R1-9 | 成员 `team/windows-vps-operation` 的正文还让 Agent 先进入 `browser`、`windows-ui`、`computer-use` 三个子角色，它们已经删了 | `oc_app/capabilities/team/profiles/windows-vps-operation.md:7-11` | 改正文 | 否 |
| R1-10 | `docs/codex-onboarding-runbook.md` 还在讲 Project Binding、`/project bind`、`/adopt` | `docs/codex-onboarding-runbook.md:5,48,64` | 改写或删 | 连接 |
| R1-11 | Playwright 界面合同用例（`frontend/web/ui-contract/`、`frontend/client/ui-contract/`）在第一轮每个包都改过，但一次都没跑过；`actions.spec.ts` 还在模拟旧的 `agent/inventory` 集合按钮 | 实施记录每个包的「检查」一栏 | 在能跑浏览器的机器上跑一遍再修 | 否 |
| R1-12 | 系统 › 外部工具保留，后端恒返回 `count: 0`，页面显示空状态，底部说明仍写「Team McpBinding + runtime registry」；Playwright 夹具还模拟两个绑定。`ProfileDescriptor.mcp_bindings` 与存储里的 `mcp_bindings` 字段恒为空，因为已存的托管图元数据要求有这个字段 | `oc_app/platform/connectors/agent_gateway/`（`ExternalToolsProjection`、`ExternalToolStatusRegistry`） | 删整页及其后端，或者说明它以后显示什么 | 系统 |
| R1-13 | 待批准的会话不是「等你」条目，不进 `/v1/attention`；Agent 页的 Review 要单独读 `GET /v1/reconciliation/sessions` | `oc_app/modules/reconciliation/domain/sessions.py` | 待定。与 08-A1「等你处理的事只留一个主入口」一起定 | 自动化 |
| R1-14 | `reconciliation/list-sources` 返回的 `agents`、`sources` 恒为空 | `oc_app/modules/reconciliation/application/service.py:125-140`（`overview`） | 删这两个键 | 否 |
| R1-15 | `submit_draft` 仍接受 `team-construction:` 来源（能力建设已删），只因系统端到端的种子数据和一个外部检查还在用 | `oc_app/modules/team/application/service.py`；`e2e/system/seed.py` | 与 03-5.5-2 一起并掉 | 否 |
| R1-16 | 沉淀候选的 `target_location` 仍接受 `"project-git"`，只为读出旧行；批准这种旧行会要求重新提出 | `oc_app/modules/project/policies/knowledge_promotion.py` | 确认没有旧行后删这个取值 | 否 |
| R1-17 | 「改名」「断开」登记为 `available=False`，页面不显示；单独断开一个 OAuth 接入的 Agent 仍做不到 | `oc_app/capabilities/agent/actions.py` | 随连接那一轮（第十一节第 2 项） | 连接 |
| R1-18 | 手动清理项：主机上 SkillOpt 写入的定时条目（`python -m skillopt_sleep`）、Agent 机器上指向 `:4318` 的 Claude Code `OTEL_*` 导出设置，都不会被自动移除 | `docs/design/20-modules/collaboration.md` §3；`docs/design/40-runtime/integrations.md` | 在发布说明里写明 | 系统 |
| R1-19 | 桌面端在 S6 合入之前没有批准团队草案的页面（只有 MCP 和手机审阅），团队图的历史与回滚接口也没有页面用 | `frontend/workspace/src/surfaces/operations/`（D8 后） | S6 的 Review 与「历史版本」 | 否 |
| R1-20 | 驾驶舱在手机平台上不再有 Agent 分支（已经没有可在手机上显示的 Agent 页面）；手机应用自己的 Agent 页签不变 | `frontend/frontend-core/src/surface.ts` 的 `MOBILE_SURFACES` | 与 07-14 手机端一起定 | 否 |
| R1-21 | `tools/verification/deployment_contract/wire-baseline.json` 只能对着活的服务重新生成，第一轮是手工删的；它本来就缺 reconciliation 和 agent 的条目 | `tools/verification/deployment_contract/wire-baseline.json` | 在测试机上重新生成一次 | 系统 |
| R1-22 | 测试机上还没做的验收：每个新动作在真实 Agent（至少 Claude Code、Codex）里完整执行一次；已有实例从旧版本升级（删除迁移与图节点退役）；旧客户端连新服务端；客户端带着持久表的升级 | 实施计划第十三节 | 交测试机 | 系统 |

### 第一轮 S6 之后补充（2026-11-22）

| 编号 | 问题 | 证据 | 第二轮建议 |
|---|---|---|---|
| R1-S6-1 | 团队「我沉淀的」是近似判断：服务端没有「内置 / 自建」标记，凡被已批准草案点名的成员都算我沉淀的，批准过的内置成员编辑会把它移到这一组 | `frontend/workspace/src/surfaces/operations/team-page.tsx` | 修：服务端给成员加来源字段 |
| R1-S6-2 | 设计里成员对象上的「给它加能力」没有登记成动作 | 动作目录 `oc_app/capabilities/team/actions.py` | 待定：加一个 `team/add-skill`，或并入「沉淀能力」 |
| R1-S6-3 | 成员级 Activity 为空：团队历史记录不带成员 | `query/views/resource-activity.ts` | 修：变更通知带上成员 |
| R1-S6-4 | 自动化 › 消息仍用旧的 `ModuleActions` 按钮组件 | `frontend/workspace/src/surfaces/actions/` | 并：自动化迁到资源页模板时一起删 |
| R1-S6-5 | System E2E 三条旅程仍操作已删除的页面 | `frontend/web/e2e-system/journeys/{workspace/project-resources,work/task-lifecycle,information/triage-lifecycle}` | 修：在有真实服务的环境里改写 |
| R1-S6-6 | 功能区部分命令图标是占位圆点；窄屏下右上图例被截断 | `surfaces/resource/` | 修：补正式图标，图例在窄屏下折行或收起 |
| R1-S6-7 | 「Agent 与连接」旧名还在客户端连接流程和网页设备设置页 | `frontend/client/src/connection/ConnectionApplication.tsx`、`frontend/web/src/app/setup/DeviceSetupApplication.tsx` | 修：随连接那一轮统一叫法 |
| R1-S6-8 | 自述页不在系统 › 文件里显示 | 系统 › 文件只认 projects/team/work | 修：文件树加 agents 目录 |

## 一、背景

### 1.1 为什么分两轮

产品要收成一个抽象：数据 + 动作。精简分两轮做，方向相反。

- **盘点（已完成）。** 先把代码里实际有什么全部读了一遍：数据对象、MCP 节点、HTTP 路由、页面和控件。
  结果在 `docs/briefs/oc-data-action-inventory/`，共 8 章加 1 份附录。每章最后有一节「发现」，列出重复、走不通、没人用和对不上的地方，每条带 `file:line` 证据。
- **第一轮：由外而内（设计稿已写，尚未实现）。** 从用户看到的页面出发，定下统一形态，再反推后端该留什么、删什么。
  见 [data-action-outside-in-design.md](data-action-outside-in-design.md)。
- **第二轮：由内而外（本文是它的输入）。** 第一轮实现之后，回到盘点的「发现」，逐条问：这一条还在不在？还在的，是并、是删、还是修？
  设计稿第十二节第 3 点已经写明要做这一轮。

### 1.2 第一轮做了什么

- 范围只有四个一级资源：Agent、项目、工作、团队。
- 四个资源共用一个页面模板：顶部功能区（New / Use / Organize / Review）、左侧集合、中间对象、右侧 Review 与 Activity（设计稿第四节）。
- 动作登记在一张表里，分「交给 Agent」和「直接执行」两种（设计稿第三节）。
- 四种「等人点头」的东西在前端统一成 Review 一种卡片；后端四个决定接口不合并（设计稿第六节）。
- 老功能只有两种去向：合入新设计（设计稿 8.1），或者删除（设计稿 8.2）。删除指页面、后端接口、MCP 节点和表一起删。

### 1.3 第一轮没有做什么

- **自动化页签**整体没动：中控、消息、执行（托管）、定时。
- **连接与身份**整体没动：登录、认领、设备、Agent 的 OAuth 接入、凭证、成员。
- **系统页签**整体没动。
- 手机端没有设计（设计稿第十一节第 4 点）。
- 设计稿第十二节自己列出的未覆盖项：工作里「谁来做」的四套表达、五套状态词、九种读法、Root 由依赖边推导；
  项目文件的多条读路径和两套回收；消息、通知、信息事件的重叠；连接的四套流程、七种凭证、多成员体系；命名冲突和外露的内部术语。

### 1.4 第二轮必须遵守的已定结论

这些是产品负责人在第一轮过程中或更早定下的，第二轮不要重新讨论。

1. 自动化、连接、系统在第一轮范围之外。第二轮才处理它们。
2. **自动化 › 定时页保留。** 自动化页签之外的所有定时相关功能删除（知识同步的排程、团队的例行任务、工作 › 项目自动化页里「机器上的定时」一块）。见设计稿 8.2 最后一行和第九节第 1 点。
3. **内置团队成员保留**，但它们名下转发到外部服务的工具删除（116 个 Tool、7 个外部绑定）。见设计稿 5.4 和 8.2。
4. **会话只存概括和提炼出的资料**，不存对话全文。见设计稿 5.3。
5. **OC 是单人所有。** 一个 OC 只有一个人。现在不设计成员登录和企业功能。
6. **OC 自己没有模型，也从不触发 Agent。** 动作由 Agent 经 OC 的 MCP 执行；OC 只记录 Agent 侧的自动化，不运行、不触发。

### 1.4a 第二轮范围（2026-11-22 定）

1. **自动化一级页签下的全部内容不动**：中控、消息、执行（含托管小助手）、定时，以及它们背后的后端。
   落在这一块的条目（第七节，以及其它节里涉及中控、消息、托管、定时的行）第二轮只记录，不处理。
2. **纳入第二轮**：项目、工作、团队、Agent 的后端遗留问题；连接与身份；系统与外壳；前端通用。
3. **测试机**：第一轮不单独做真机验证，第二轮全部完成后，两轮一起在测试机上验证。
4. 第一轮已于 2026-11-22 合入 master（合并提交 `131dce511`）。第二轮从这个提交开始核实。
5. **多成员体系保留**（2026-11-22 定）：授权表、成员与邀请、权限路由、成员页等现在不删，未来需要。
   相关条目第二轮只记录，不按「单人所有」删除；但其中的缺陷（如权限目录重复、权限存两处）仍可修。

### 1.5 相关文档

| 文档 | 用途 |
|---|---|
| [data-action-outside-in-design.md](data-action-outside-in-design.md) | 第一轮设计稿。重点看第八节（合入与删除）、第九节（对范围外的影响）、第十二节（下一步） |
| [oc-data-action-inventory/README.md](oc-data-action-inventory/README.md) | 盘点总览。0.3 节是盘点作者另外对照代码抽查过的 6 条结论 |
| `oc-data-action-inventory/01`–`08` | 各章「发现」，本文逐条引用 |
| `oc-data-action-inventory/09-appendix-skeletons.md` | 机器生成的全量骨架（路由、建表语句、440 个 MCP 节点），核对时用 |

第一轮的实施步骤见 [data-action-outside-in-implementation-plan.md](data-action-outside-in-implementation-plan.md)。本文没有以它为依据；它如果比设计稿多删或少删了什么，以实际合入的代码为准。

## 二、怎样使用本文

### 2.1 开始第二轮的步骤

1. **确认第一轮已合入。** 记下当时的 master 提交号，和本文的基线 `45637975e` 对比。
2. **先看各节的「随第一轮消失」表。** 逐行确认它确实没了。设计稿只写到条目一级（例如「约 15 个 Tool」），
   有些行的「第二轮建议」写了「核对」，说明设计稿没有点名某个部分，需要看一眼。
3. **再看各节的「仍然存在 / 部分解决」表。** 每一行都要对照当时的代码重新核实一次：行号一定已经变了，
   文件可能改名，问题也可能已经顺手修了。核实方法是用证据列里的函数名、路由、表名去搜，不要按行号找。
4. **对每一行做决定：删、并、修，或者明确写下不处理。** 「第二轮建议」一列是起点，不是结论。
5. **按第十一节的顺序开工**，先处理已确认的缺陷，再处理影响用户心智的重复，最后清理死代码。

### 2.2 表格怎么读

- **编号**：`章节号-原编号`，例如 `02-7` 是第 2 章「发现」第 7 条，`06-F3` 是第 6 章 F3。
  原文没有编号的表格，本文按行顺序自编，写成 `03-5.1-1`（第 3 章 5.1 表第 1 行），并在该节开头注明。
- **证据**：照抄盘点原文给出的路径和行号。原文证据很多时只抄主要的几处，其余写「等」，以原文为准。
  第 7 章用文件缩写（`SS`、`WS`、`QW` 等），第 8 章用路径前缀缩写（`ws/`、`cl/`、`host/`、`web/`），对照表在各章开头。
- **第一轮之后的状态**，三类之一：
  - **仍然存在**：第一轮不涉及。写「仍然存在（不确定）」的，是设计稿没有明说、本文无法判断，按最保守的归类。
  - **部分解决**：第一轮解决了一部分，后面写明剩下什么。
  - **随第一轮消失**：这条发现所说的东西被第一轮删除或完全取代，后面写明是设计稿哪一节哪一行。
- **第二轮建议**：删 / 并 / 修 / 待定，加一句理由。
- **涉及范围**：这一条是否落在第一轮没动的三块（自动化 / 连接 / 系统）里。「否」表示它在四个资源的范围内，第一轮本可以处理但没有处理。

### 2.3 没有收进表格的内容

- 第 3 章 5.6「规模小结」、第 7 章「计数汇总」、第 8 章「数量汇总」是数字汇总，不是发现，没有逐行列入。
- 第 9 章是附录骨架，没有「发现」一节。

## 三、项目

来源：第 1 章 T5 发现 19 条，第 7 章 F5 发现中与项目有关的 4 条（07-1、07-2、07-11、07-12）。

### 3.1 仍然存在或部分解决

| 编号 | 问题 | 证据 | 第一轮之后的状态 | 第二轮建议 | 涉及范围 |
|---|---|---|---|---|---|
| 01-1 | 目录绑定已停用，但依赖它的「执行工作目录」整套还在；新登记的目录永远停在 `observed`，选择和确认必然失败 | `adapters/objectdb_binding_repository.py:1-6`；`application/workspace.py:129-133,145`、`:287-291`、`:323-331`；`distribution/cli/oc:1419-1433` | **第一轮实际：已全部消失：`domain/binding.py`、`record-knowledge-receipt`、`oc workspace observe` 也已删除（D2、D4）。** 部分解决。设计稿 8.2「执行工作区（2 张表、3 个 Tool、8 条路由）」和残留表 `project_binding_ticket` 删除。设计稿没有点名的：`domain/binding.py` 的两个类、`record-knowledge-receipt`、命令行 `oc workspace observe` | 删。核对这三样是否一并消失，没有就补删 | 否 |
| 01-2 | 有几张表只有建表语句，没有读写或只读不写 | `object_db.py:172-205`；`account/adapters/project_view.py:29`；`object_db.py:274`；`automation/adapters/sql_repository.py:49-57` | **第一轮实际：`project_adoption_*` 已删；`project_member` 没删（客户端升级检查的持久表），只删了读取方。** 部分解决。`project_adoption_*`、`project_member` 随设计稿 8.2「残留表」删除。剩下：`project_automation_policy`（先建后删的建表语句）、`project_tree_cutover`（一次性迁移标记） | 删建表语句；迁移标记待定，看老库升级是否还要它 | 否 |
| 01-3 | 一批代码没有任何调用方，其中两个方法一调用就报错 | `adapters/documents.py`、`adapters/resources.py`；`capabilities/context.py`；`application/workspace.py:219`、`:234`；`application/service.py:44-55`；`domain/policies.py:70`；`capabilities/project/domain.yaml:18` | **第一轮实际：`capabilities/context.py` 与 `workspace.py` 已删（D2、D3）。** 部分解决。`workspace.py` 的两个函数应随执行工作区删除（设计稿 8.2，需核对）。其余不在设计稿里 | 删。都是死代码 | 否 |
| 01-4 | 一批 HTTP 路由没有前端调用；Agent 的令牌又被这些路由拒绝，所以没有任何使用者 | `space.api.ts:28`；`space.queries.ts:20-25`；`query/views/work.ts:143`；`http_api/application.py:146-148` | **第一轮实际：`POST /v1/project-knowledge/receipt`、`GET /v1/project-documents/target` 已删（D4）；剩 `POST /v1/projects`、`POST /v1/project-knowledge/promotions`、`ingest-adr`。** 部分解决。工作区相关的路由和 `project-context` 两条随设计稿 8.2 删除。剩下：`POST /v1/projects`、`POST /v1/project-knowledge/promotions`、`POST /v1/project-knowledge/receipt`、`GET /v1/project-documents/target`、`POST /v1/project-resources/ingest-adr` | 删，或者明确给谁用。`POST /v1/projects` 见 01-6 | 否 |
| 01-5 | 同一批项目文件有四条读路径、四个名字（Context / Resource / Document / Space file），路径写法也有三种 | `application/service.py:208-209`、`:206-207`；`adapters/content_storage.py:52`；`space/domain/paths.py:62-71` | 部分解决。`project-context` 这组重复接口随设计稿 8.2 删除。还剩三条：MCP `project/resource`、HTTP `/v1/project-resources`、HTTP `/v1/space/tree` 和 `/file`。设计稿第十二节把它列为未覆盖 | 并。定一个名字、一种路径写法；空间直读是否保留要单独决定 | 否 |
| 01-6 | 页面和 Agent 能做的事不对称：删除、移动、建目录、上传只有页面能做；暂停、恢复只有 Agent 能做；新建项目的 HTTP 路由存在但前端主动拒绝，提示语还在讲已停用的目录绑定 | `actions/organize.md:13`；`query/views/routes.ts:153-154`；`capabilities/project/role.py:47-72` | **第一轮实际：暂停、恢复、归档已有页面接口 `POST /v1/projects/pause`、`resume`、`archive`（S3）；移动、回收仍只有页面能做。** 部分解决。归档补页面接口（设计稿 5.1、第十节第 3 点）；意图图删除后那一项不对称消失；工作区命名错位随执行工作区消失。剩下：移动和回收归谁（设计稿只说「给 Agent 或明确只归页面」）、暂停和恢复没有页面入口、新建项目的拒绝提示语、`exposure` 参数只有 HTTP 能设 | 修。逐项定归属，改掉过时提示语 | 否 |
| 01-8 | Agent 写文件不带 etag 时会直接覆盖，说明里却写的是「可选的冲突检查」；二进制上传不带 etag 时反而是「只能新建」，两种写法语义相反 | `adapters/project_files.py:397-413`；`platform/context_storage.py:101-113`、`:133` | 仍然存在 | 修。第一轮之后正文可以在页面就地编辑，人和 Agent 同时改的机会变多，覆盖风险更高 | 否 |
| 01-9 | 删除后找回有两套：项目回收站和空间历史。删一个文件同时进两处；回收站不能清空，还占配额 | `project_files.py:279-306` | 仍然存在。设计稿第十二节把它列为未覆盖；设计稿 5.1 保留了「回收」和「历史」两个动作 | 并。留一套 | 否 |
| 01-10 | 哪些目录可以编辑，三处定义不一致（空间视图、前端、服务端） | `space/domain/paths.py:17`；`query/views/work.ts:162-193`；`application/service.py:305-307` | 仍然存在（不确定）。第一轮把内容并成一棵目录树，必须给出一个答案，但设计稿没有写是哪一个 | 修。以服务端为准定一处，前端不再自己校验。与 07-1 一起做 | 否 |
| 01-11 | 文件改动不进审计表，只进文件历史；工作目录操作却进审计表 | `adapters/content_storage.py:44`；`services.py:688-699` | 仍然存在。Activity 用的是变更通知和 `GET /v1/changes`（设计稿第七节），不依赖审计表 | 待定。先定审计表还要不要记文件改动 | 否 |
| 01-12 | 导入的预览只存在内存里，最多 3 份、30 分钟；服务重启后提交会报「预览已过期」。导入不更新已有项目的 `project.md`，`work/` 下内容一律跳过 | `space/application/service.py:88,361-367`、`:303-305,331-339` | 仍然存在 | 修或写明限制 | 否 |
| 01-13 | 仓库里有第二份项目清单，是作者个人数据（16 个项目 YAML），与数据库里的项目互不相通 | `adapters/declarations/data/`；`catalog.py:4`、`:26` | 仍然存在 | 删。个人数据不该在产品里 | 否 |
| 01-14 | 前端固定读取一个叫 `focus` 的项目里的文件；这个项目只由一次性迁移创建，新装的 OC 没有 | `query/views/assemble.ts:93`；`bootstrap/project_tree_cutover.py:109-112` | 仍然存在（不确定）。项目页面重做时可能顺手去掉，设计稿没有提 | 删 | 否 |
| 01-15 | 每次读项目都在处理七个旧字段（`area`、`category`、`division` 等） | `objectdb_repository.py:82-113`、`:23` | 仍然存在 | 删兼容层。先确认项目类型现在从哪里来 | 否 |
| 01-16 | 默认值里有占位文字和旧称谓：`TODO(founder): describe this project`、`principal://founder`、`founder-required`、「Task 知识等待确认」 | `domain/policies.py:34`、`:14`；`policies/knowledge_promotion.py:15`；`bootstrap/message_integrations.py:47` | 仍然存在 | 修。用户能看到其中几处 | 否（消息文案一处涉及自动化） |
| 01-17 | `ingest-adr` 是给开发者用的功能：解析 ADR 文件头，写到固定路径；有 Tool 和路由，没有动作也没有界面 | `application/service.py:420-438` | 仍然存在。设计稿删除意图图时说「决策写进内容」，没有提 `ingest-adr` | 删。决策已经定为写进内容 | 否 |
| 01-18 | `GET /v1/projects` 把无权限也回成 404，其他路由回 403 | `http_api/query.py:36-37`；`http_api/routing.py:122-123` | 仍然存在 | 修。与 02-15 是同一处 | 否 |
| 01-19 | 本域有 7 套带状态的对象 | 见原文 | 部分解决。意图节点、工作目录、执行目录、绑定票据四套随设计稿 8.2 消失。剩下三套：项目（3 态）、知识沉淀（4 态）、回收站回执（3 态） | 待定。01-9 合并后回收站回执可能再少一套 | 否 |
| 07-1 | 项目资料页在 `notes` 目录下显示「新建目录」「回收」「移动」「恢复」，但前端自己的校验要求路径以 `resources/` 开头，点了必然失败。（读代码得出，没有运行验证） | SS:272、SS:328；QW:161-164、QW:166-173、QW:177-182、QW:186-190；`oc_app/modules/project/application/service.py:301-306` | 仍然存在（不确定）。页面会重做，但前端查询层的校验（QW）是否保留，设计稿没有说 | 修。与 01-10 一起做 | 否 |
| 07-11 | 项目列表的分页是假的：每取一页都重新读完整列表再在前端切片，页面还会自动把所有页取完 | QS:65-75；SS:439-441、SS:146；WS:54-56 | 仍然存在（不确定）。集合页重做，但设计稿没有提读取方式 | 修。要么服务端真分页，要么前端不分页 | 否 |
| 07-12 | 概况页的「就绪」数是「就绪 + 待办」之和，和看板「就绪」一列对不上 | QS:115 | 仍然存在（不确定）。设计稿的项目概况没有列这个读数，可能随重做消失 | 修或删这个读数 | 否 |

### 3.2 随第一轮消失

| 编号 | 问题 | 证据 | 第一轮之后的状态 | 第二轮建议 | 涉及范围 |
|---|---|---|---|---|---|
| 01-7 | 意图图是一座孤岛：1 张表、14 个 MCP 节点、2 条路由、1 个只读区块，没有任何动作或 Skill 用它。「项目做过什么决定」记在四处 | `capabilities/project/actions.py:4-39` | 随第一轮消失。设计稿 8.2「意图图」整体删除。决定的记录从四处变三处（`adr` 类文档、`memory.md` 汇总、沉淀） | 核对已删。剩下三处是否再并，和 01-17 一起定 | 否 |
| 07-2 | 「新建项目」这个动作没有任何入口 | SS:138-149 | 随第一轮消失。设计稿 5.1：项目集合的 New 分组有「新建项目」 | 核对按钮确实出现 | 否 |

## 四、工作

来源：第 2 章 T5 发现 27 条，第 7 章 F5 发现中与工作有关的 2 条（07-9、07-13）。

### 4.1 仍然存在或部分解决

| 编号 | 问题 | 证据 | 第一轮之后的状态 | 第二轮建议 | 涉及范围 |
|---|---|---|---|---|---|
| 02-1 | 附录骨架里列的 8 张 `*_next` 表不是真的表，是迁移过程中的临时名字 | `adapters/objectdb_store.py:66-171`；`adapters/objectdb_receipts.py:13-49` | 仍然存在。这是盘点骨架的读法问题，不是产品问题 | 待定。重新生成骨架时排除它们即可 | 否 |
| 02-2 | 4 张旧表已被迁移删除，但建表语句还留在基线里：`task_session_binding`、`automation_attempt_binding`、`automation_runner`、`automation_lane` | `platform/persistence/object_db.py:210-273, 387-389`；`modules/automation/adapters/sql_repository.py:50-67` | 仍然存在 | 删。与 04-16、05-F10 是同一批表 | 自动化 |
| 02-4 | 已退役的三个路由字段 `lane_ref`、`hand_ref`、`host_selector` 还在签名和元数据里，每次编辑都写三个空串 | `service.py:872-873, 1026-1028, 1672-1678`、`:1718-1721`；`projection.py:17-19` | 仍然存在 | 删 | 否 |
| 02-5 | 页面建任务能传 Agent 传不了的内部参数，因为通用路由把请求体原样传进去 | `http_api/routing.py:112-114`；`service.py:863-880`；`capabilities/work/role.py:57-77` | 仍然存在。「新建任务」在第一轮登记为直接执行的动作，仍然走这条路由 | 修。HTTP 入参加白名单 | 否 |
| 02-6 | 完成任务有两套规则：自动任务必须有结果和 PASS 行，人不能手动完成；手动任务只看权限，不看任何证据。其中「证据闸门」分支永远走不到 | `service.py:1119-1130`；`bootstrap/services.py:349` | **第一轮实际：走不到的分支已删（D10）。** 部分解决。走不到的分支随设计稿 8.2「走不到的完成规则分支」删除。两套规则本身还在 | 待定。先定手动任务完成要不要看证据 | 否 |
| 02-7 | 卡住的任务不能直接标完成，报错说「依赖没完成」，有误导 | `service.py:1131-1132, 1645-1651` | 仍然存在。第一轮任务对象有「改状态」动作，会直接碰到 | 修 | 否 |
| 02-8 | 「卡住」消息写「把任务移回待办即可重新派发」，但手动移回待办并不会解决这条消息 | `application/lease_messages.py:117`；`leases.py:723, 947`；`service.py:1106-1137` | 仍然存在 | 修。改文案或让移回待办真的解决消息 | 自动化（消息） |
| 02-9 | 人手动关掉任务时，Agent 手里的租约不会立刻结束；如果正在等人回答，它会在「正在执行」里最多挂 7 天 | `leases.py:386-389, 472-473, 482-495`；`policies/task_lease.py:69`；`leases.py:888` | 仍然存在 | 修。关任务时同时收回租约 | 否 |
| 02-10 | 两个标着「只读」的操作其实会写：`dispatch-status` 会让租约过期并发提醒消息，`task-lease` 会让租约过期 | `leases.py:1182, 1189`、`:992`；`role.py:152-158, 193-199` | 仍然存在 | 修。要么改标记，要么把写入挪走 | 否 |
| 02-11 | 同一批任务有 9 种读法；看板、记录页、完整图只有页面有，Agent 没有看板 | `http_api/work.py:25-29` | 仍然存在。设计稿第十二节把它列为未覆盖。删除无调用方路由后（02-12）数量可能减少，以代码为准 | 并 | 否 |
| 02-12 | 7 条路由没有前端调用。后果：页面看不到也写不了评论，改不了任务标题和描述 | `changes.py:132` | **第一轮实际：「补充说明」= `POST /v1/work/comments`（S3 新加，任务不必被持有）；`POST /v1/work/tasks/update` 已删（D10），页面不能改标题和描述。** 部分解决。无调用方的路由随设计稿 8.2「无调用方的路由」删除。剩下的问题：第一轮任务对象有「补充说明」动作，它是不是评论、标题和描述能不能改，设计稿没有写 | 待定。核对「补充说明」落在哪条接口；定标题和描述由谁改 | 否 |
| 02-13 | 页面和 Agent 能做的事不对称：规划和整套领取协议只有 Agent 有；升级团队档案版本、手动清扫、移除机器、看板、完整图只有页面有 | `routes.py:40`、`:52`、`:53` | 仍然存在。设计稿第十节第 3 点只点名了项目的不对称 | 待定。逐项定归属 | 否（移除机器涉及自动化） |
| 02-14 | `GET /v1/work/context` 默认只读 500 字节；前端显式传了大数所以没暴露 | `http_api/work.py:35-36, 58` | 仍然存在 | 修 | 否 |
| 02-15 | 同一域内无权限的错误码不一致：专用控制器回 404，通用路由回 403 | `http_api/query.py:36-37`；`http_api/routing.py:124-125` | 仍然存在 | 修。与 01-18 同一处 | 否 |
| 02-17 | 「谁来做」有 4 套并存的表达：团队档案分配、由它推出的 Agent 种类、托管专用的机器加 Agent、旧的 `assignee`。另有 3 个派生开关，其中一个没有任何代码读 | `service.py:583-709`、`:1654-1666`；`projection.py:32-52`、`:97`；`service.py:461` | 仍然存在。设计稿第十二节把它列为未覆盖。第一轮任务概况只显示一项「谁在做」，后端仍是四套 | 并。收成一套 | 否（托管一套涉及自动化） |
| 02-18 | 任务状态词有 5 套：存储 4 态、对外 6 态、看板 5 态、`move-task` 把 `ready` 当 `todo`、租约 6 态再加几组取值 | `service.py:160`、`:1110-1111` | 仍然存在。设计稿第十二节把它列为未覆盖；设计稿 4.4 沿用现有五列 | 并。对用户只留一套词；与 07-8 的叫法不一致一起做 | 否 |
| 02-19 | Root 任务是推导出来的：没有下游的任务就是 Root。加一条依赖就可能把一个任务变成 `shared`，它从默认看板消失，也无法被领取 | `domain/graph.py:62-117`；`service.py:171`；`policies/task_collaboration.py:70-77` | 仍然存在。设计稿第十二节把它列为未覆盖 | 修。至少不能让界面上加一条依赖就造出领不了的任务 | 否 |
| 02-20 | 回答问题、下指令各有 3 个入口（Agent 的 Tool、页面路由、中控的转达）；建任务也有 3 个入口，中控那个默认值不同 | `role.py:164-190`；`modules/automation/application/service.py:545-566`、`:483` | 仍然存在。Review 用的是页面那一个入口（设计稿第六节） | 并。中控的入口随自动化那一轮定 | 自动化（中控） |
| 02-21 | Agent 的在场记录只增不减：普通 Agent 自报后永远留在名册里；名册另一半来自账号授权，两处拼接 | `leases.py:1267-1274`、`:1087-1121`；`bootstrap/services.py:562` 与 `:576` | 仍然存在。与 05-F3 是同一件事 | 修。给在场记录一个过期或删除途径 | 连接 |
| 02-22 | 评论分不清是人写的还是 Agent 代写的 | `service.py:1274-1276`；`leases.py:218-228` | 仍然存在 | 修。Activity 要显示「谁」，评论应记来源 | 否 |
| 02-23 | 动作的步骤和实际规则对不上：`work/tidy` 让 Agent 手动标完成，但自动任务会被拒绝；`work/explain` 读不到真正的结果文件；`work/next` 用了低效的读法 | `actions/tidy.md`；`service.py:1114-1118`；`actions.py:20-21` | **第一轮实际：`work/next` 已删（D10）；`work/tidy`、`work/explain` 的步骤没改。** 部分解决。`work/next` 随设计稿 8.2 取消。`work/tidy` 和 `work/explain` 两处仍在；设计稿保留了这两个动作，没有说改写 | 修这两份步骤文档 | 否 |
| 02-24 | 规划提交不是一个事务，任务逐个创建，中途失败靠重试去重；`brief.md` 小节名和实际写入的内容对不上 | `service.py:779-850`、`:783, 927, 1537` | 仍然存在 | 修或写明限制 | 否 |
| 02-25 | 旧时代用语残留：「Task Sessions」、`SPRITE_ONLINE_SECONDS`、`cockpit://work/dispatch`、`task://lease/…` 与 `work://task/…` 两种引用 | `role.py:230-232`；`application/task_context.py:80`；`publication.py:22-25`；`leases.py:54`；`bootstrap/services.py:842`；`domain.yaml:19`；`lease_messages.py:40` | 仍然存在 | 修。放在命名统一那一批里 | 否 |
| 02-26 | 租约事件的种类没有约束：常量定义了 11 种，表里是自由文本，写入不校验 | `policies/task_lease.py:38-41`；`objectdb_leases.py:236-245` | 仍然存在。任务对象的「进展」时间线读这些事件 | 修 | 否 |
| 02-27 | 规划回执和变更证据两张表只有两个只读 Tool 能读，没有任何技能引用，没有页面。等于写了没人看 | 见原文（`work/planning/plan-receipt`、`work/planning/task-change-evidence`） | 仍然存在 | 待定。要么接进 Activity，要么删 | 否 |
| 07-9 | 新建任务表单写「可在“工作 / 任务派发”里看到它的进展」，导航里没有这一项 | WS:157、WS:341 | 仍然存在（不确定）。新建任务改成功能区动作，文案大概率重写，设计稿没有提 | 修。核对新文案 | 否 |
| 07-13 | 依赖图页的写操作失败时页面上看不到原因；看板页有。（全局失败提示的显示位置未核实） | WS:291、WS:226 | 仍然存在（不确定）。设计稿 8.1 写依赖图「原样」保留 | 修 | 否 |

### 4.2 随第一轮消失

| 编号 | 问题 | 证据 | 第一轮之后的状态 | 第二轮建议 | 涉及范围 |
|---|---|---|---|---|---|
| 02-3 | `work_board` 表只写不读 | `objectdb_store.py:284-287` | **第一轮实际：表没删：`work_task`、`work_task_lease` 以外键引用它，且它在客户端升级检查的持久表里；写入保留。见 0.3 节。** 随第一轮消失。设计稿 8.2「残留表：`work_board`」。注意原文说它还是外键目标 | 核对已删，外键已处理 | 否 |
| 02-16 | 13 个上下文 Tool 节点只有 5 个实现，同一个 Tool 挂了 2 到 4 处 | `capabilities/work/execution.py:28-29`；`publication.py:31, 51` | **第一轮实际：只删了 2 个重复的 `read-context` 节点（D10）；普通与 Root 两套执行角色仍各挂 list/read/append-notes 与 write/append-result（10 个节点对应 5 个实现）。** 随第一轮消失。设计稿 8.2「重复的上下文 Tool 节点」 | 核对节点数。普通任务和 Root 任务两套执行角色是否也并了，设计稿没有说 | 否 |

## 五、团队

来源：第 3 章 T5 发现的五张表（5.1 至 5.5，共 45 行），第 7 章 F5 发现中与团队有关的 1 条（07-3）。
第 3 章只有 5.2 有原编号；5.1、5.3、5.4、5.5 的行是本文按顺序自编的。
第 3 章开头说明：结论都来自读代码，没有起服务验证。
5.1 是「哪些必需、哪些是内部用」的判断表，不全是问题；本文照样逐行列出，保留的项写「留」。

### 5.1 仍然存在或部分解决

| 编号 | 问题 | 证据 | 第一轮之后的状态 | 第二轮建议 | 涉及范围 |
|---|---|---|---|---|---|
| 03-5.1-1（自编） | 花名册只读的 5 个 Tool 和 3 条路由是必需的 | `oc_app/modules/work/application/service.py:1402-1404`；`oc_app/capabilities/project/type_role.py:29-33` | 仍然存在。这是保留项，设计稿 5.4 的成员列表靠它 | 留。两种读法是否合并见 03-5.5-9 | 否 |
| 03-5.1-2（自编） | 角色 `area`、`goal` 是必需的，项目类型靠它们解析 | `mod/application/service.py:73-111` | 仍然存在。保留项 | 留。与 01-15 的旧字段兼容层一起看项目类型到底从哪里来 | 否 |
| 03-5.1-3（自编） | 草案的 5 个 Tool 和 5 条路由是「改团队」唯一的受审入口 | 见原文 | **第一轮实际：批准只剩一条路径（S3）。** 部分解决。审核入口并进 Review，要求只留一处批准（设计稿第六节）。Tool 和路由保留 | 留。核对批准确实只剩一处 | 否 |
| 03-5.1-4（自编） | 版本的 4 条路由（`/v1/graph/status`、`history`、`diff`、`revert`）是否必需，取决于团队能不能在运行期改 | `ops/team-versions.tsx` | **第一轮实际：4 条路由保留；页面接入要等 S6 的「历史版本」。** 部分解决。治理页删除，回滚变成成员对象上的「历史版本」动作（设计稿 8.1、8.2）。4 条路由保留 | 留 | 否 |
| 03-5.1-5（自编） | 两个引导动作 `team/consult`、`team/capture` 是必需的 | `cap/actions.py:4-21` | 仍然存在。保留项；`team/consult` 的按钮名改为「问问谁合适」 | 留 | 否 |
| 03-5.1-8（自编） | 用量统计（3 张 `oc_usage_*` 表、2 个后台进程、1 个命令行）没有任何界面或 Agent 入口能读到 | 见原文 | **第一轮实际：表和写入方（定时、遥测接收、命令行）都已删（D10）。** 部分解决。三张表随设计稿 8.2「残留」删除。设计稿没有点名写入方：2 个后台进程、1 个命令行、遥测接收服务 | 删。核对写入方已一并删除，否则会往不存在的表里写 | 否 |
| 03-5.1-10（自编） | 39 个业务角色里有 37 个不是产品必需的，是自带的岗位模板；它们的 116 个工具全部要外部服务才能用 | 见原文 | 部分解决。116 个工具随设计稿 8.2 删除；角色按已定结论保留。设计稿第十一节第 3 点未决：是否还显示「它原本配套的工具」 | 待定。37 个角色之间的近似重复见 03-5.5-7 | 否 |
| 03-5.2-1 | 多数草案在服务器上无法批准：批准前必须做图审查，图审查只接受 `oc.team-graph-draft/1` 格式，而自动产生草案的路径写的都不是这个格式，动作说明也没告诉 Agent 这个格式 | `mod/application/service.py:361-364`；`oc_app/bootstrap/graph_team_drafts.py:192-195`；`mod/application/ops_service.py:256-266`；`mod/application/acquisition.py:571-581`；`oc_app/modules/reconciliation/application/service.py:722-732` | **第一轮实际：S3 已修：托管团队拒收非 `oc.team-graph-draft/1` 的草案（含知识同步的团队落点），`team/capture`、`team/hire`、`team/organize` 的过程写明了格式；没在真实 Agent 上跑过。** 部分解决。设计稿第六节和第十节第 7 点要求 `team/capture` 和「招新成员」产出能通过的格式；演化运行和能力建设两条产生草案的路径随 8.2 删除。剩下：知识同步（对账）产生的团队草案，会话归档后是否还产生、格式是否修了，设计稿没有写 | 修。核对三件事：`team/capture` 的草案能批准、「招新成员」的草案能批准、会话归档不再产生批不了的草案 | 否 |
| 03-5.2-2 | `team/ops/govern` 的说明写「批准不改线上团队」，实际批准后同一请求内就发布到运行图 | `cap/ops.py:60`；`service.py:388-391`；`graph_team_drafts.py:230` | 仍然存在（不确定）。治理页面删除，但这个 MCP 角色和它的说明是否保留，设计稿没有写；批准接口本身保留 | 修说明。Review 里的 Accept 文案也要说清「立即生效」 | 否 |
| 03-5.2-3 | 两处界面批准时不做图审查，选「批准」会报错：建设记录页和手机审阅页 | `frontend/workspace/src/surfaces/operations/team-acquisition.tsx:100`；`frontend/web/src/mobile-next/MobileReviewsSurface.tsx:135`；`team-operations.tsx:295-301` | **第一轮实际：手机审阅已改走同一条批准路径（S3）。** 部分解决。建设记录页随设计稿 8.2 删除；桌面统一到 Review。手机审阅页没有设计（设计稿第十一节第 4 点） | 修手机审阅页，或在手机上暂时去掉批准 | 否 |
| 03-5.2-4 | `list-resources` 的说明多写了一项（MCP connectors），实现只返回 skill 和 cc-plugin | `cap/ops.py:82`；`service.py:113-124` | 仍然存在 | 修说明 | 否 |
| 03-5.2-5 | `create-draft` 的 `project` 默认值写死 `one-creator` | `cap/ops.py:124`；`service.py:205,221`；`mod/domain/ops.py:42`；`mod/application/ops_service.py:153` | 仍然存在。任务集里的 `one-creator-team` 随演化删除，`create-draft` 这处还在 | 修。对别的用户没有意义。与 05-F6 同名问题一起做 | 否 |
| 03-5.2-7 | 界面提交团队意图时的文案还是旧架构，提到已不存在的 `team_upsert` 和 `validate_roster` | `frontend/workspace/src/query/views/routes.ts:126-127` | **第一轮实际：这段文案已随 `query/views/intents.ts` 删除（D1）。** 仍然存在（不确定）。团队页面重做，这段是否还用，设计稿没有提 | 删或改文案 | 否 |
| 03-5.3-5（自编） | 用量采集依赖外部的网关指标端口和宿主机 cron，遥测接收是独立服务，都不在 OC 进程内 | 见原文 | **第一轮实际：已删（D10）。** 部分解决。同 03-5.1-8：表删了，采集方设计稿没有点名 | 删。与 03-5.1-8 一起核对 | 否 |
| 03-5.3-6（自编） | ExpertCompose：服务进程设了相关变量会拒绝启动；614 行的写入器在服务里永远不会被构造 | `services.py:240-242`；`mod/adapters/expertcompose.py:192` | 仍然存在 | 删。只留一次性导入真正需要的读取部分，或者整个删 | 否 |
| 03-5.4-6（自编） | 飞书（lark）绑定：合同、24 个生成类、网关目标都在，没有任何角色引用 | `cap/external_mcp/contracts/lark.json`；`generated/lark.py`；`targets.yaml`；`channel.py:61` | **第一轮实际：`lark.json` 等已随外部工具转发删除（D9）。** 仍然存在（不确定）。设计稿 8.2 删的是「116 个 Tool、7 个外部绑定」，lark 不在这 7 个里 | 删。应该和外部绑定一起清掉 | 否 |
| 03-5.4-7（自编） | 3 个生成的代理模块（29 个类）运行期没人导入 | `cap/external_mcp/generated/context7.py`、`playwright.py`、`github_mcp.py` | **第一轮实际：已删（D9，整个 `external_mcp/`）。** 仍然存在（不确定）。它们不在 116 个运行节点里，设计稿没有点名 | 删。核对 `cap/external_mcp/` 整个目录是否还有存在理由 | 否 |
| 03-5.4-8（自编） | 旧路由对照表和白名单函数没有调用方 | `cap/tools/__init__.py:29-66` | **第一轮实际：已删（D9，整个 `capabilities/team/tools/`）。** 仍然存在（不确定）。`cap/tools/` 是外部工具的手写包装，按理随 116 个工具删除，设计稿没有点名 | 删 | 否 |
| 03-5.4-9（自编） | 角色地图导出只能当命令行跑，产品内没有调用方 | `cap/source_pack.py` | 仍然存在 | 删，或移到开发工具目录 | 否 |
| 03-5.4-10（自编） | Skill `finding-unknowns` 没有角色使用，不出现在节点里 | `cap/skills/knowledge.py:18-31` | 仍然存在 | 删 | 否 |
| 03-5.4-11（自编） | `mod/adapters/` 下 5 个文件只有一行别名，名字叫文件系统，实际指向 SQL 实现 | `filesystem.py`、`ops_filesystem.py`、`acquisition_filesystem.py`、`learning_filesystem.py`、`usage.py` | **第一轮实际：四个已删；只剩 `filesystem.py` 一个别名。** 仍然存在（不确定）。其中几个对应的功能（演化、建设、学习、用量）在第一轮删除，别名文件是否跟着删，设计稿没有说 | 删 | 否 |
| 03-5.4-12（自编） | 产品源清单里有陈旧条目，列着不存在的文件 | `deployment/product-source-manifest.json:77`、`:249` | 仍然存在 | 修。第一轮删了很多文件，清单要整体重对一遍 | 否 |
| 03-5.4-13（自编） | 用量里 4 种「漏斗」事件只在定义和自测里出现，没人写入 | `mod/domain/usage.py:9-11` | **第一轮实际：已删（D10）。** 仍然存在（不确定）。同 03-5.1-8，设计稿只点名了表 | 删 | 否 |
| 03-5.5-2（自编） | 建草案有两个入口 `create_draft` 和 `submit_draft`，字段几乎相同，权限和来源限制不同 | `service.py:203-249` | 仍然存在。`submit_draft` 的来源只允许 construction 或 reconciliation，建设流水线删除后只剩一个来源 | 并 | 否 |
| 03-5.5-7（自编） | 角色之间近似重复：`dev` 与 `dev-codex`、`code-reviewer` 与 `code-reviewer-codex` 只差运行时；4 个 `*-operator` 只差运行时；`team-consult` 角色与 `team/consult` 动作同题 | 见原文 | 仍然存在。内置成员按已定结论保留；去掉外部工具后，这些成员之间的差别更小 | 并。用户在成员列表里会直接看到这些重复 | 否 |
| 03-5.5-8（自编） | 角色地图有两个数据源：静态文件和运行图实时片段，现场拼 | `oc_app/http_api/server_info.py:38-51` | 仍然存在 | 并 | 系统 |
| 03-5.5-9（自编） | 团队树有两种读法：`/v1/team/roster` 和 `/v1/team/tree`，界面两个都用 | 见原文 | 仍然存在 | 并。成员集合页只需要一种 | 否 |

### 5.2 随第一轮消失

| 编号 | 问题 | 证据 | 第一轮之后的状态 | 第二轮建议 | 涉及范围 |
|---|---|---|---|---|---|
| 03-5.1-6（自编） | 能力建设（15 个工具、15 条路由、`acquisition` 记录）是内部或进阶功能，需要外网 | 见原文 | 随第一轮消失。设计稿 8.2「能力建设的整条流水线」 | 核对已删 | 否 |
| 03-5.1-7（自编） | Skill 自动演化（12 个工具、13 条路由、4 类记录）是研发用功能，完全依赖 SkillOpt | 见原文 | 随第一轮消失。设计稿 8.2「能力优化页面，及 SkillOpt、评测任务集、演化运行、例行任务」 | 核对 13 条路由和 4 类记录（run、routine、promotion、taskset）也删了；设计稿只写了「约 12 个 Tool」 | 否 |
| 03-5.1-9（自编） | 建议集 `suggestion` 只写不读 | 见 03-5.4-2 | 随第一轮消失。设计稿 8.2「团队记录里 4 种无用类型」 | 核对写入它的两个命令行也删了 | 否 |
| 03-5.2-6 | 例程状态 `retired` 从不被写入；一个 Skill 建过例程后永远占着名额，也没有删除接口 | `ops_service.py:216,293` | 随第一轮消失。例行任务随设计稿 8.2 删除 | 核对已删 | 否 |
| 03-5.3-1（自编） | 116 个业务角色工具要一个网关进程加一串外部服务；没配时工具节点仍在树里，调用即失败 | `substrate/tool_access/gateway/targets.yaml`；`channel.py:121-128`；`oc_app/bootstrap/services.py:502` | 随第一轮消失。设计稿 8.2「内置成员名下转发到外部服务的工具（116 个 Tool、7 个外部绑定）」 | 核对网关相关代码（`channel.py`、`targets.yaml`）是否一并删除，设计稿没有点名 | 否 |
| 03-5.3-2（自编） | Skill 演化与例程要 `skillopt` 包，而产品打包清单禁止这个依赖，打包安装里必然失败 | `pyproject.toml:14`；`deployment/product-source-manifest.json:242-243`；`mod/providers/skillopt_sleep/client.py:20-26` | 随第一轮消失。同 03-5.1-7 | 核对 `pyproject.toml` 里的依赖也去掉了 | 否 |
| 03-5.3-3（自编） | 候选安全检查要本机可执行文件 `skills-ref`、`skill-scanner`，没装时结论是「不完整」 | `mod/providers/capability_checks.py:88-98` | 随第一轮消失。它是能力建设流水线的一步 | 核对已删 | 否 |
| 03-5.3-4（自编） | 能力搜索与固定要能访问 GitHub、npm、MCP Registry；`sources.yaml` 是否随包未核实 | 见原文 | 随第一轮消失。它是能力建设流水线的一步。「招新成员」里查相近成员由 Agent 自己做 | 核对已删 | 否 |
| 03-5.4-1（自编） | 三类「学习」记录及其仓储没有调用方 | `mod/adapters/sql_state.py:259-280`；`learning_filesystem.py` | 随第一轮消失。设计稿 8.2「团队记录里 4 种无用类型」 | 核对仓储代码也删了 | 否 |
| 03-5.4-2（自编） | 建议集的读取方法没有调用方 | `sql_state.py:285-288` | 随第一轮消失。同上 | 核对已删 | 否 |
| 03-5.4-3（自编） | 建设记录的「补充要求」和「绑定助手运行」没有调用方 | `mod/application/acquisition.py:109`、`:227` | 随第一轮消失。能力建设流水线删除 | 核对已删 | 否 |
| 03-5.4-4（自编） | 执行 provider 注册表永远是空的 | `mod/providers/capability_registry.py:53-116`；`oc_app/bootstrap/services.py:308` | 随第一轮消失。它只服务能力建设 | 核对已删 | 否 |
| 03-5.4-5（自编） | 外部技能集市来源 `skill-hub` 永远不会注册 | `mod/providers/discovery/sources.py:37-41,122,168`；`services.py:329` | 随第一轮消失。它是能力搜索的一部分 | 核对已删 | 否 |
| 03-5.5-1（自编） | 能力建设送审有两条路，界面两条都不调用 | `acquisition.py:595`、`:384`、`:477`、`:539` | 随第一轮消失。能力建设流水线删除 | 核对已删 | 否 |
| 03-5.5-3（自编） | 演化的同一批读数据有三种取法（`overview`、4 条路由、4 个读工具） | 见原文 | 随第一轮消失。演化整体删除 | 核对已删 | 否 |
| 03-5.5-4（自编） | 浏览器工具有三套 | 见原文 | 随第一轮消失。属于 116 个外部工具 | 核对已删 | 否 |
| 03-5.5-5（自编） | 文档查询工具在 9 个角色下各挂一遍，共 18 个节点 | 见原文 | 随第一轮消失。属于 116 个外部工具 | 核对已删 | 否 |
| 03-5.5-6（自编） | GitHub 工具在四个角色下共出现 30 次 | 见原文 | 随第一轮消失。属于 116 个外部工具 | 核对已删 | 否 |
| 07-3 | 团队对象页的 Skill / Tool 分支是死代码；角色页上的按钮「打开 Skill 流程 →」点下去是报错页 | TO:62-90、TO:33；TSf:22、TSf:32、TSf:33 | 随第一轮消失。设计稿 8.2「Skill / Tool 对象页」。成员对象里的「各项能力」怎么打开，以新页面为准 | 核对成员对象里没有再留通向报错页的按钮 | 否 |

## 六、Agent 与托管

来源：第 5 章 T5 发现 14 条，第 8 章 F7 发现中与 Agent 和托管有关的 7 条（08-A3、A4、A5、C4、C5、C9、D1）。

### 6.1 仍然存在或部分解决

| 编号 | 问题 | 证据 | 第一轮之后的状态 | 第二轮建议 | 涉及范围 |
|---|---|---|---|---|---|
| 05-F1 | 默认安装里常驻上报的 Provider 列表是空的，Agent 想上报定时任务会直接报错。三张页面、23 个 MCP 节点、10 条路由、一张表在普通用户那里恒为空。上报权限按账号绑定，分不清是哪个 Agent 报的（对应关系未核实） | `oc_app/capabilities/agent/actions/inventory.md:13-14`；`modules/resident/adapters/configuration.py:19`；`oc_app/runtime/compose.yaml:48`；`ops/compose/stack.yml:193`；`application/service.py:144-150, 180-185` | 部分解决。`agent/inventory` 改写：「会什么、连着什么」写成自述；「外部连接」一类删除（设计稿 5.3、8.2、第九节）。剩下：Provider 默认仍为空，自动化 › 定时页仍然恒空，盘点里「有哪些定时任务」这一步仍然做不成。设计稿第九节第 1 点明确记入第二轮 | 修。定时页既然保留，就要让默认安装里 Agent 能报上来；最直接的做法是去掉「部署者预先登记 Provider」这一层 | 自动化 |
| 05-F2 | 移除托管电脑时吊销凭据的路径写错，服务器回 404，客户端把错误吞掉。机器从名单消失，凭据仍然有效，还会作为一条「未登记」Agent 重新出现。（按代码推断，未实际运行验证） | `http_api/account.py:428-436`；`frontend/workspace/src/query/agent.api.ts:25`；`frontend/client/host/main.cjs:381` | 仍然存在。设计稿第九节第 4 点：不处理，但不应被遗忘 | 修。两处调用改成 `/v1/account/hands/<label>`；客户端不要吞错误。同 06-F4、08-B1 | 连接 |
| 05-F3 | 「一个 Agent」没有单一身份：名单行由凭据加在场记录拼成；换一把凭据就多一行，旧行永远留着。同一批 Agent 显示在五处 | `leases.py:1274`；`agent-connections.tsx`；`provider-surface.tsx`；`system-surface.tsx:195`；`machines.tsx`；`ConnectionApplication.tsx:255`；`capabilities/agent/role.py:3-7` | 部分解决。「外部 Agent」页删除，Agent 集合页成为主入口（设计稿 5.3、8.1、8.2）。剩下：身份仍由两处拼成，在场记录没有删除途径，另外三处（程序访问、托管中的电脑、客户端引导计数）仍各读各的 | 并。先给 Agent 一个稳定的身份，再让各处读同一份。与 02-21、08-A3 一起做 | 连接、自动化 |
| 05-F4 | 「定时任务」有两套互不相通的记录：Agent 自报的显示在定时页；托管程序本机配置里的显示在机器卡片上，只能用命令行配 | `schedules-surface.tsx`；`leases.py:1290-1310` | 部分解决。工作 › 项目自动化页里「机器上的定时」一块删除（设计稿 8.2 最后一行）。两套记录本身都还在；机器卡片在自动化 › 执行页，属于自动化页签之内 | 并。按已定结论，定时只在自动化 › 定时出现，机器卡片上的那套应并进去或删 | 自动化 |
| 05-F6 | 知识同步里的一批残留：没人写的状态 `needs_rebase`；对唯一来源恒拒绝却仍然列出的 `request_changes`；已退役的排程落点；不返回覆盖记录的 `list-sources`；没人读的参数；覆盖记录的来源键；变更事件发在 `work` 域；草稿项目名写死 `one-creator` | `domain/model.py:171`；`service.py:237-241`、`:208`；`domain/model.py:96, 110, 137, 139`；`service.py:66-71, 733-735`；`frontend/workspace/src/surfaces/agent/agent-knowledge.tsx:109-112, 145, 158-160, 189`；`service.py:98-117`、`:162-163`、`:160, 454-457`、`:91-92`；`domain/model.py:93` | **第一轮实际：`needs_rebase`、排程落点、覆盖记录已删（D5）；`request_changes`、`list-sources` 恒空的 `agents`/`sources`、写死的 `one-creator` 还在。** 部分解决。页面、排程、覆盖记录随设计稿 8.2 删除；归档完成后要发 Agent 资源的变更通知（设计稿第七节、第十节第 6 点）。决定接口 `/v1/reconciliation/decision` 保留，会话记录可能在现有运行记录上收窄（设计稿第十节第 4 点），所以 `needs_rebase`、`request_changes`、选择器的无用取值、写死的 `one-creator` 是否还在，取决于实现 | 删。逐项核对；会话记录定型后，把只为旧表单存在的字段全部去掉 | 否 |
| 05-F7 | 常驻上报里的一批残留：永远为空的绑定表；恒返回「不支持」的运行输出接口；没有实现的「受管 Provider」分支；无调用方的函数；一个写 Tool 有 7 到 11 个必填参数；没有任何删除，Agent 删了定时任务，OC 里记录永远留着 | `adapters/reports.py:73`；`schedules-surface.tsx:90`；`adapters/reported.py:102-104`；`application/service.py:467`、`:148-149`；`domain/model.py:28, 33, 40`；`capabilities/resident/domain.yaml:10` | 部分解决。只删「外部连接」一类（设计稿 8.2）。其余都在，因为定时页保留 | 修。定时页要用起来，上报必须简化：减少必填参数，允许删除，去掉空表和假接口。与 05-F1 一起做 | 自动化 |
| 05-F8 | 唤醒阶梯的残留：`WAKE_LEVELS` 和旧值折叠；`reachability` 只是一个布尔值却返回 4 个字段；常量叫 `SPRITE_ONLINE_SECONDS`；一份 README 还在讲三种唤醒和不存在的文件；托管程序多传一个 `detail` 参数（是否被拒绝未核实） | `modules/work/policies/task_lease.py:32, 137-145`；`leases.py:54`；`integrations/desktop-agents/README.md:33-47`；`autopilot/oc_autopilot/oc.py:230`；`capabilities/work/claim.py:17-20` | 仍然存在。Agent 卡片仍显示「领任务方式」（设计稿 5.3） | 修。收成一个布尔值；删 README 里过时的部分；核实 `detail` 参数 | 自动化 |
| 05-F9 | 未登记 Agent 的 `connected_at` 恒为空；种类固定写成 `mcp`，来源里的种类被丢弃 | `leases.py:1118`；`bootstrap/services.py:795-797` | 仍然存在。Agent 卡片会显示这些字段 | 修 | 连接 |
| 05-F10 | Omnigent、Prefect、旧安装器的残留：几张退役表、桌面运行时里触发不到的三个动作、仍在生成的 `oc enroll` 命令、只会报错的 `install.sh`、空目录、与「不用 Docker」不符的 compose 文件（是否仍被引用未核实；无界面安装器是否还用那三个动作未核实）。Omnigent 没有离开产品，它作为托管程序的本机引擎被固定版本带着 | `bootstrap/retired_schemas.py:21-31`；`platform/persistence/object_db.py:209, 233, 387-388`；`modules/automation/adapters/sql_repository.py:51-65`；`desktop/runtime.py:44-47, 575-604, 1055-1094`、`:795-799`；`frontend/client/host/lib/policy.cjs:5-9`；`hands/adapters/catalog.py:35`；`autopilot/omnigent/upstream.json` | 仍然存在 | 删。先核实两处「未核实」，再删 | 自动化、连接 |
| 05-F11 | 同一个词多种意思：`resident` 四种、`machine://` 四种、`hands` / `hand` 四种、托管有五个名字 | `capabilities/automation/router.py:1`；`bootstrap/authentication.py:55`；`autopilot/oc_autopilot/config.py:87-88, 151-153`；`modules/project/domain/workspace.py:33`；`frontend/workspace/src/query/views/routes.ts:189` | 仍然存在。只有 `machine://` 的第四种（项目工作区绑定）随执行工作区删除 | 修。每个词定一个意思。与 04-18、04-19、08-C5、08-D10 一起做 | 自动化、连接、系统 |
| 05-F12 | 托管的状态分散在三处且不同步：本机配置是权威，OC 每 600 秒才收到一次快照，面板显示的是客户端缓存。改完项目映射后 OC 最长 10 分钟才知道。一台机器上每种 Agent 一条在场记录，共用一把凭据 | `driver.py:39`；`cli.py:123` | 仍然存在 | 待定。至少在改完配置后立刻上报一次 | 自动化 |
| 05-F13 | 厂商通知适配器（WorkBuddy、Grok Bot、DuMate、QwenWork）实际没有接线，仓库里没有任何部署配置启用它们；其中一个连投递方法都没有 | `modules/notifications/adapters/agent_plugins.py:16-21`；`integrations/agent_adapters/providers.py:149-164` | 仍然存在 | 删。已定结论是 OC 不触发 Agent | 自动化 |
| 05-F14 | 基础设施机器声明对产品用户没有意义：5 台机器是开发者自己的环境；3 个 Tool 加 1 条路由，没有前端调用 | `substrate/machines/adapters/declaration_data/core/machines.yaml` | 仍然存在 | 删。与 06-F38 一起做 | 系统 |
| 08-A3 | 「已连接的 Agent」有三个口径（Agent 页、客户端引导、系统 › 程序访问），中控候选是第四份 | `agent-connections.tsx:102`；`ConnectionApplication.tsx:255-258`；`system-surface.tsx:195,212`；`router-surface.tsx:154` | 仍然存在。Agent 页重做但仍读同一来源，另外三处没动 | 并。与 05-F3 一起做 | 连接、系统、自动化 |
| 08-A4 | Provider 上报在三处展示（Agent › 外部 Agent、系统 › 信息集成、手机 `/m/chat`），用了两个不同的查询键；定时页再读一次 | `provider-surface.tsx:11`；`information-connections.tsx:65`；`MobileAgentSurface.tsx:5`；`ws/query/views/routes.ts:32,64` | **第一轮实际：已核实：常驻上报后端没删（D6 只删页面），系统 › 信息集成和手机端仍能读到。** 部分解决。「外部 Agent」页删除。**有一处要先确认**：设计稿 8.2 说「外部连接」只有 Agent 能力页读，据此删除 `resident/connections` 的节点和 2 条路由；但本条和 04-13 写明系统 › 信息集成、手机 `/m/chat` 也读它 | 修。第一轮实施时如果只删了路由没改这两页，它们会读取失败；第二轮先核对，再决定这两页的去留 | 系统 |
| 08-A5 | 知识同步的计划审批有两套界面：桌面（批准 / 标记已阅 / 终止 / 继续）和手机审阅（批准 / 驳回 / 重试，多一步确认） | `agent-knowledge.tsx:70-75`；`MobileReviewsSurface.tsx:66-78` | 部分解决。桌面页面删除，批准进 Review（设计稿 8.1、8.2）。手机审阅 ›「精确更新」没有设计 | 修手机端，与手机整体一起定 | 否 |
| 08-C4 | Agent 接入后页面用两个内部状态描述它（「由你提醒」对「自动领取 · 托管中」），并四处重复「在这个 Agent 里说“去 OC 领任务”」。这是让用户理解拉取式领任务的机制 | `agent-connections.tsx:36,83-93,119`；`dispatch.ts:108-110` | 部分解决。「去领任务」登记成动作，有按钮和那句话（设计稿 5.2）。Agent 卡片和概况仍显示「领任务方式」 | 待定。看「领任务方式」能不能换成用户的话，或者不显示 | 自动化 |
| 08-C5 | 「让 Agent 自己干活」有三个名字：托管、自动驾驶、`oc-autopilot`。开启按钮在执行页中部，要先滚过三个任务区块；开启后还必须加项目文件夹才会领任务，只有一行提示 | `machines.tsx:64,92,149,183`；`running-surface.tsx:29,106`；`DeviceSetupApplication.tsx:10` | 仍然存在 | 修。只留「托管」一个名字；把开启放到执行页顶部 | 自动化 |
| 08-D1 | `ProviderObservationSurface` 组件被导出但没有任何地方渲染；同文件的 `providerObservationHref` 也没有调用者 | `ws/surfaces/agent/provider-observation-surface.tsx:5-9,17-19`；`ws/surfaces/agent/index.ts:2` | **第一轮实际：已删（D6）。** 仍然存在（不确定）。Agent 页面重做时可能顺手删掉，设计稿没有点名；同文件的 `automationHref` 仍被定时页使用 | 删 | 否 |

### 6.2 随第一轮消失

| 编号 | 问题 | 证据 | 第一轮之后的状态 | 第二轮建议 | 涉及范围 |
|---|---|---|---|---|---|
| 05-F5 | 同步绑定是空转的：建得出来，但用它发起运行必然失败。连带一张表、两条路由、三个 Tool、页面上的暂停和撤销按钮 | `modules/reconciliation/application/service.py:362-369`、`:448-449`；`capabilities/reconciliation/role.py:140` | 随第一轮消失。设计稿 8.2「同步绑定、排程、覆盖记录（1 张表、3 个 Tool、4 条路由）」 | 核对已删。角色说明第 7 条也要一起改 | 否 |
| 08-C9 | 知识同步页要用户填 Cron、选「Coverage 范围」，有 11 个字段；它做的事与 `project/save`、`team/capture` 重叠 | `agent-knowledge.tsx:182-192`；`actions.md` | 随第一轮消失。设计稿 8.2「知识同步页面及其 11 项表单」，由会话加动作取代 | 核对已删 | 否 |

## 七、自动化与消息

来源：第 4 章 T5 发现 22 条（原文分 A 至 F 六组，编号 1 到 22 连续），第 8 章 F7 发现中与自动化有关的 4 条（08-A1、C10、D2、D8）。
这一节整体在第一轮范围之外。

### 7.1 仍然存在或部分解决

| 编号 | 问题 | 证据 | 第一轮之后的状态 | 第二轮建议 | 涉及范围 |
|---|---|---|---|---|---|
| 04-1 | 「两小时后提醒」对铃铛无效：被推迟的消息仍算「等你」，仍在列表和计数里 | `automation/application/service.py:102`；`automation/domain/model.py:274-306`；`frontend/workspace/src/surfaces/automation/messages-surface.tsx:68`；`frontend/web/src/mobile-next/MobileMessagesSurface.tsx:54` | 仍然存在。盘点 README 0.3 抽查确认过。第一轮的 Review 读同一份数据（设计稿第六节），所以推迟的消息也会出现在 Review 里 | 修。已确认的缺陷 | 自动化 |
| 04-2 | 最需要中控转达的那类消息（Agent 在等你回答）是紧急级，紧急消息一律不进中控，所以中控的收件箱里永远没有它；守则却要求中控转述提问 | `message/domain/catalog.py:28-30`；`model.py:302`；`capabilities/automation/router.py:137-138` | 仍然存在 | 修。和 04-3 一起定中控到底负责什么 | 自动化 |
| 04-3 | 中控实际上没人叫：没有唤醒路由，`RouterWakeGate` 永远空转。对一个不会自己定时的聊天型 Agent，设了中控的唯一效果是每条非紧急消息晚 10 分钟出现在铃铛里 | 见原文（引用 T1-15、T4-5、T4-6） | 仍然存在。已定结论是 OC 不触发 Agent，所以不能靠加唤醒来解决 | 待定。要么中控只对托管的 Agent 开放，要么去掉 10 分钟宽限；删 `RouterWakeGate` | 自动化 |
| 04-4 | 「有任务可领」点亮的「任务」圆点，没有界面动作能清掉；只能等任务被领走，或到消息页手动标已读 | `lease_messages.py:54-66`；`catalog.py:22-24`；`query/hub.seen.ts:18-20` | 仍然存在 | 修。与 08-D8 一起做 | 自动化 |
| 04-5 | 推送文案过时且不含内容：固定写「One Creator 有事项待处理…打开 Cockpit 查看详情」 | `notifications/application/service.py:149-150` | 仍然存在 | 修；如果 04-15 决定删推送，则一并删 | 自动化 |
| 04-6 | 说明书里的选项多于服务端真正识别的：`handling` 四个取值里 `tell` 与 `ask` 等价；`autonomy` 三个取值里 `relay` 与 `ask` 等价。差别只是给中控 Agent 的文字提示 | `model.py:287`；`service.py:465`、`:466` | 仍然存在 | 并。只留服务端真区分的取值 | 自动化 |
| 04-7 | 决定的 `outcome=attach` 被用成两种意思：把消息并入已有任务，以及转达回答或控制任务的留痕 | `service.py:555,564` | 仍然存在 | 修。分成两个取值 | 自动化 |
| 04-8 | 消息有两套并行的归类：写死的 `module`（决定圆点在哪个模块）和可编辑的 `type`（决定怎么处理）。用户能改后者，改不了前者 | `catalog.py:14-16` | 仍然存在 | 并 | 自动化 |
| 04-9 | 人在页面上读「等我处理的」和 Agent 读到的可能不是同一份清单：页面读带归属判断的接口，动作 `automation/review` 读原始消息。另有 `work/next` 与它措辞几乎相同 | `capabilities/automation/inbox.py:15-17,25` | **第一轮实际：`work/next` 已删（D10）。** 部分解决。`work/next` 随设计稿 8.2 取消。`automation/review` 仍读原始消息；设计稿第六节只要求 Review 和页面「等你」同源，没有改这个动作 | 修。让 `automation/review` 读同一个接口 | 自动化 |
| 04-10 | 消息页的读和写走两套路径：读走 `/v1/automation/…`，写（已读、推迟、确认）走 `/v1/messages/{id}/…`。原始读路由前端不用，但被 `/v1/changes` 内部使用，不能直接删 | `frontend/workspace/src/query/message.queries.ts:6`；`http_api/changes.py:118-120` | 仍然存在 | 并。统一到一套路径 | 自动化 |
| 04-11 | 没有前端调用的路由：`GET /v1/automation/definition`、`GET /v1/automation/task-origin`、全部 8 条 `/v1/information/*` | `query/hub.api.ts:38`；`query/hub.queries.ts:27` | 仍然存在 | 删 | 自动化 |
| 04-12 | 信息事件整条管线在原生产品里两头都是空的：入口处理器固定为空，出口进程不启动，前端零调用，默认配置指向旧容器主机名。涉及表 `information_event`、`oc_outbox`、`oc_inbox`，其中 `oc_inbox` 没有写入方 | `bootstrap/services.py:417`；`information/adapters/material_extractor.py:22`；`information/api/facade.py:18`；`outbox.py:11`；`domain/model.py:54`；`application/delivery.py:40` | 仍然存在 | 删。整条管线 | 自动化 |
| 04-13 | 「系统 › 集成」页的组件和查询键叫 `information`，实际读的是常驻上报的接口；真正的 `/v1/information/connections` 没有读者 | `frontend/workspace/src/query/information.queries.ts:5-9` | 仍然存在。**第一轮可能把它读的接口删掉**，见 08-A4 | 修。先核对这一页是否还能读到数据，再决定去留 | 系统 |
| 04-14 | 13 种消息类型里有 3 种在原生运行时没有来源，第 4 种依赖 04-12；两个内置分类因此收不到任何东西。`idea_factory.daily_top3` 连同专用路由、专用凭据类型、专用进程，是写死在产品里的个人工作流 | `model.py:58-63` | 仍然存在 | 删这 4 种类型和两个空分类；个人工作流通道整体移出产品 | 自动化 |
| 04-15 | 浏览器推送整套（6 条路由、1 张表、设置组件）在原生运行时没有密钥，恒为未配置；桌面端还主动隐藏设置入口 | `frontend/workspace/src/app/workspace/SurfaceWorkspace.tsx:68` | 仍然存在 | 待定。要么配好密钥用起来，要么整套删 | 自动化 |
| 04-16 | 迁移遗物仍在代码里：`founder_signal`、`message_cutover_*`、5 张建了即删的旧自动化表、迁移体检和它的命令行、脚本里的旧备份名、注释里的旧名 | `object_db.py:209-270,387-389`；`automation/adapters/sql_repository.py:53-67`；`message/adapters/migration_report.py`；`hosts/cli/message_migration_report.py`；`ops/deploy/reconcile_host_cron.py:19`；`object_db.py:337` | 仍然存在 | 删。与 02-2、05-F10 一起做 | 自动化 |
| 04-17 | 仓储里的方法 `recent_decisions` 没有调用方 | `automation/adapters/sql_repository.py:216`；`application/ports.py:21` | 仍然存在 | 删 | 自动化 |
| 04-18 | 「自动化」在代码里指三样东西：中控与消息、Agent 上报的定时任务、已退役的 OC 自跑自动化表。前端的查询键因此交叉 | `frontend/workspace/src/query/hub.api.ts:2-5`；`query/resource-changes.ts:15-16` | 仍然存在 | 修。每样一个名字 | 自动化 |
| 04-19 | 「消息」有三层：给人的消息表、平台内部的 outbox/inbox（类名也叫 Message）、外部进来的信息事件 | 见原文（`oc_app/platform/messaging`） | 仍然存在。04-12 删除后少一层 | 修。内部那层改名 | 自动化 |
| 04-20 | 「通知」有四条互不相同的通道：铃铛与圆点、浏览器推送、Agent 敲门、页面刷新。铃铛和推送的筛选条件不一样，会出现「推送来了但铃铛里没有」和反过来的情况 | `notifications/application/service.py:100-104` | 仍然存在 | 并。铃铛和推送用同一个条件；Agent 敲门按已定结论应该不存在，核对 | 自动化 |
| 04-21 | 关注计数每次全量重算，只取前 600 条未关闭消息，超过后会少算。消息、处置、回执、决定、说明书五张表只增不删，没有任何清理 | `service.py:98-107`、`:126-127` | 仍然存在。Review 读同一份数据，同样受这个上限影响 | 修。加清理或归档；去掉硬上限 | 自动化 |
| 04-22 | 收件人规则有三套（环境变量指定的人、写入的 Agent 所属的人、唯一活跃 owner）。单人单 OC 下是同一个人 | `bootstrap/message_integrations.py:18-34`；`change_notices.py:67`；`ops/observe/doctor.py:209-213` | 仍然存在 | 并。按已定结论「单人所有」，收成一套 | 自动化 |
| 08-A1 | 「等你处理的事」有五个出口，再加执行页的「等你回答」区块和手机「工作」的「等你回答」 | `ws/app/chrome/AttentionBell.tsx:18`；`ApplicationNavigation.tsx:26`；`messages-surface.tsx:81-83`；`router-surface.tsx:164`；`web/mobile-next/MobileMessagesSurface.tsx:21`；`running-surface.tsx:80,92` | 仍然存在。第一轮又加了一个出口：四个资源页右栏的 Review。它读同一份数据，但出口数变多了 | 并。定下哪个是主入口，其余只显示数字并跳过去 | 自动化 |
| 08-C10 | 中控「说明书」是一张重表单（3 个文本域、单选、每类 3 个字段），带版本和冲突处理。它是给 Agent 读的文字，却由人在页面里维护 | `router-surface.tsx:75-117` | 仍然存在 | 待定。按「看在 OC，做在 Agent」，可改成由 Agent 起草、人在 Review 里确认。与 04-6 一起定 | 自动化 |
| 08-D2 | 几组前端查询没有使用方：`messageQueries`、`hubQueries.taskOrigin`、`hubApi.definition`、`probeQueries.health`（范围外是否使用未核实） | `ws/query/message.queries.ts`；`ws/query/hub.queries.ts:26-29`；`ws/query/hub.api.ts:39-40`；`ws/query/probe.queries.ts:6-11` | 仍然存在 | 删。先全仓搜一遍确认 | 自动化 |
| 08-D8 | 导航给「系统」「自动化」声明了红点，但没有任何页面会去清它；红点一旦出现就一直在 | `navigation.model.ts:26,44,50`；`ws/query/hub.seen.ts:16-27` | 仍然存在。盘点 README 0.3 抽查确认过。第一轮重做了项目、团队、任务页，这三处原有的清红点调用是否保留，需要核对 | 修。已确认的缺陷。与 04-4 一起做 | 自动化、系统 |

### 7.2 随第一轮消失

没有。

## 八、连接与身份

来源：第 6 章 T5 发现 39 条（F1 至 F39，原文分五张表），第 8 章 F7 发现中与连接有关的 10 条（08-A2、B1、B2、C1、C2、C3、C6、C8、D5、D11）。
这一节整体在第一轮范围之外。第 6 章有几条说的是系统层的东西（套餐、Operations），仍按原章节列在这里，在「涉及范围」里标「系统」。

### 8.1 仍然存在或部分解决

| 编号 | 问题 | 证据 | 第一轮之后的状态 | 第二轮建议 | 涉及范围 |
|---|---|---|---|---|---|
| 06-F1 | 同一件事（让设备、Agent 或程序代表这个人）有 4 套互不相同的授权流程、7 种凭据，各自实现了一遍 | `http_api/session/application.py:429-628`；`http_api/oauth.py:213-408`；`modules/account/adapters/device_authorizations.py:97-217`；`http_api/account.py:316-358`；`credentials.py:29` | 仍然存在。设计稿第十二节列为未覆盖 | 并。目标是一套流程 | 连接 |
| 06-F2 | Agent 的凭据有两种并存：`oauth_mcp`（经同意、1 小时过期）和 `hand`（永不过期、不受会话失效影响） | `credentials.py:224-246`；`bootstrap/authentication.py:48`；`bootstrap/services.py:785-798` | 仍然存在 | 并。只留经同意的那种；托管机器怎么过渡要单独定 | 连接 |
| 06-F3 | 人无法单独断开一个经 OAuth 接入的 Agent：自助撤销不含这种凭据；另一条撤销路由不动刷新令牌，Agent 一小时内自动拿到新令牌。唯一有效的办法是「撤销会话」，同时踢掉所有设备和所有 Agent | `http_api/account.py:446-448`；`modules/account/application/service.py:222-232`；`adapters/oauth.py:240-278`；`frontend/workspace/src/surfaces/agent/agent-connections.tsx:80`；`frontend/workspace/src/query/views/routes.ts:262,271` | 仍然存在。第一轮在 Agent 对象上留了「断开」按钮的位置，实现明确留给连接这一轮（设计稿 5.3、第九节第 3 点） | 修。撤销要同时作废刷新令牌和客户端登记，再接上「断开」按钮 | 连接 |
| 06-F4 | 撤销托管机器的凭据走了一个不存在的路径，恒 404，凭据永久有效 | `frontend/workspace/src/query/agent.api.ts:25`；`frontend/client/host/main.cjs:381`；`http_api/account.py:428-437` | 仍然存在。同 05-F2、08-B1 | 修。已确认的缺陷 | 连接 |
| 06-F5 | 设备同意页承诺「可随时在『账号与安全』里单独撤销这台电脑」，但没有任何界面调用对应路由 | `http_api/session/application.py:496`；`http_api/account.py:438-458` | 仍然存在 | 修。补界面，或改掉这句承诺 | 连接 |
| 06-F6 | 「程序访问」页的「其他程序」选项必然失败：前端发 `engine: "other"`，后端不接受 | `frontend/workspace/src/surfaces/system/system-surface.tsx:220`；`credentials.py:28,98` | 仍然存在 | 修。如果 06-F2 决定去掉 `hand`，整个程序访问页一起删 | 连接、系统 |
| 06-F7 | 接入说明有两个来源：服务端 `/api/setup` 生成一套，工作台自己又拼一套。`/api/setup` 声明不需要命令行和令牌，却仍输出一堆备用路径字段 | `distribution/bundle/setup.py:96-114,209-231`；`frontend/workspace/src/query/views/dispatch.ts:142-156,193` | 仍然存在。第一轮的「接入新 Agent」沿用现有接入流程，内容不改（设计稿 5.3） | 并。只留一个来源。与 08-A2 一起做 | 连接 |
| 06-F8 | 安装脚本有 8 个地址，其中 `/oc-codex.ps1`、`/oc-mcp.ps1` 没有调用方 | `http_api/distribution.py:91-96,117-127`；`modules/distribution/application/service.py:61-62` | 仍然存在 | 删没有调用方的；别名能少则少 | 连接 |
| 06-F9 | 认领后的身份绑定多绕一步：本地只写 7 天有效的邮箱预授权，等首次登录再绑定。推断：7 天内没首次登录会得到 `identity_not_linked`，产品内没有补救入口。（读代码推断，未实测） | `deployment/pairing.py:608-626`；`deployment/owner.py:15`；`deployment/native/control.py:709-713`；`modules/account/adapters/users.py:346-352` | 仍然存在 | 修。认领时直接绑定。先实测确认 | 连接 |
| 06-F10 | 验证页地址的默认值写死为一个具体域名；非原生启动会落到这个值 | `http_api/account.py:241-244`；`http_api/distribution.py:112-115`；`deployment/native/services.py:129` | 仍然存在 | 修。与 08-D11 一起做 | 连接 |
| 06-F11 | 账号层仍是多成员：有 `member` 角色、邀请和停用状态、200 人上限、最后一个 owner 保护 | `modules/account/domain/policies.py:16-18,50-62`；`adapters/users.py:181-248,511-530`、`:1-2` | 仍然存在 | 删。按已定结论「单人所有」 | 连接 |
| 06-F12 | 权限层整个模块（7 张表）：租户角色、项目角色、成员状态、角色矩阵、能力档位。单人时每个请求都读这些表，算出同一个答案 | `modules/authorization/adapters/sql_repository.py:16-92`；`domain/roles.py:6-33`；`application/service.py:199-230`；`bootstrap/live_access.py:24-45` | 仍然存在 | 删或大幅收窄。这是连接范围里最大的一块 | 连接 |
| 06-F13 | 成员管理的对外入口：6 个 MCP Tool、13 条路由、工作台的成员页 | `capabilities/account/role.py:37-111`；`http_api/account.py:508-672`；`frontend/workspace/src/surfaces/system/system-surface.tsx:92-192` | 仍然存在 | 删。同 06-F11 | 连接、系统 |
| 06-F14 | 命令行也有成员入口：`identity-invite`、`suspend`、`resume`、`kick` 等 | `adapters/users.py:695-788` | 仍然存在 | 删；`identity-authorize` 是 06-F9 目前唯一的补救手段，要等 06-F9 修了再删 | 连接 |
| 06-F15 | `/v1/me` 仍把人分成 `founder` / `partner` 两种 | `http_api/session/application.py:265` | 仍然存在 | 删这个区分 | 连接 |
| 06-F16 | 权限目录有两份内容相同的拷贝，Agent 和页面读到的是不同的那份，字段名不同 | `modules/account/domain/permissions.py:1-6,42-73`；`modules/authorization/domain/capabilities.py:40-49,100-114`；`http_api/account.py:559-561` | 仍然存在 | 并；如果 06-F12 删了则一起删 | 连接 |
| 06-F17 | 权限存在两处（旧列和新表）；改权限只写新表，旧列继续被读出来展示 | `modules/account/application/service.py:193-216`；`adapters/users.py:147-156,461-508` | 仍然存在 | 并。同上 | 连接 |
| 06-F18 | 8 项可开关能力里多数以已退役或更名的功能命名：`schedule.manage`、`automation.manage`、`runtime.workbench` 等 | `capabilities.py:19,40-49`；`retired_schemas.py:34-36` | 仍然存在 | 删。同 06-F12 | 连接 |
| 06-F19 | `account` 的 10 个 Tool 和 `audit/append` 全部有等价的 HTTP 路由，没有任何 Skill 引用；其中一个 Tool 不做权限检查，一个与 HTTP 版口径不同 | `capabilities/account/role.py:21-34`；`application/service.py:123-138`；`http_api/account.py:673-682` | 仍然存在 | 删这组 Tool，或只留 Agent 真用得到的 | 连接 |
| 06-F20 | 会话有效期的配置读取函数写了两份 | `http_api/account_session_config.py:1-29`；`modules/account/adapters/session_tokens.py:35-49` | 仍然存在 | 并 | 连接 |
| 06-F21 | 4 张账号表在真实库里已被删除，建表语句还留在文件里 | `adapters/sql_store.py:34-37,54-70,87-100` | 仍然存在 | 删建表语句 | 连接 |
| 06-F22 | 4 张退役表没有任何运行时读者：`oc_assistant_session_binding`、`hand_host_link`、`oc_schedule_authority`、`oc_schedule_ownership` | `bootstrap/retired_schemas.py:6-45,48-65` | 仍然存在。与 05-F10 重叠 | 删 | 连接 |
| 06-F23 | `area`、`goal`、`focus` 三张表只被一次性迁移脚本读 | `platform/persistence/object_db.py:16-50`；`bootstrap/project_tree_cutover.py:189-199` | 仍然存在 | 删。与 01-14、01-15 一起做 | 否（实际属于项目） |
| 06-F24 | `oc_authorization_import` 只被离线迁移写，新装的实例永远为空；两个导入器同理 | `sql_repository.py:86-91`；`modules/authorization/adapters/legacy_import.py`、`project_import.py` | 仍然存在 | 删 | 连接 |
| 06-F25 | `oc_app/http_api/oidc/` 目录只剩编译缓存，没有源文件 | 目录列表；`git ls-files` 为 0 | 仍然存在 | 删本地目录。它不在仓库里，只是开发机上的残留 | 连接 |
| 06-F26 | 旧 Panel 登录交接仍在：一条路由加一个文件，没有调用方；它的密钥仍在每个实例生成并注入 | `http_api/account.py:177-206`；`http_api/identity_assertion.py:1-6`；`deployment/native/services.py:107` | 仍然存在 | 删 | 连接 |
| 06-F27 | 旧网关的准入接口仍在：`GET /admission`、`GET /v1/account/admission` 匿名返回全部有效凭据的哈希和归属，没有调用方 | `http_api/account.py:171-175`；`adapters/credentials.py:205-210` | 仍然存在 | 删。匿名可读凭据哈希，应优先处理 | 连接 |
| 06-F28 | 一批没有调用方的路由：两条签发路由、八条读路由和回执路由 | 见原文（引用 T3 #32 #36 #40 #55 #50 #72 #82–84 #71） | 仍然存在 | 删 | 连接、系统 |
| 06-F29 | 旧令牌和旧模式的兼容仍在：会话令牌 v1、`OC_AUTHORIZATION_ENFORCED=0` 回退模式、环境变量令牌校验器、`client_id` 仍叫 `oc-cockpit-panel` | `adapters/session_tokens.py:111,127-130,139-157,160`；`bootstrap/authentication.py:25-43,101-112` | 仍然存在 | 删 | 连接 |
| 06-F30 | 账号适配层里的迁移残留：`users.json`、名叫 `file_lock` 的事务、到处的 `selected` 参数、只会抛错的函数、迁移报告、凭据的 `projects` / `migrated` 列 | `adapters/users.py:48-49,96-98,422-458`；`adapters/credentials.py:22-23,56-63,124-125,158-184,267-290`；`adapters/session_tokens.py:18-19`；`adapters/migration.py` | 仍然存在 | 删 | 连接 |
| 06-F31 | `oc_app/kernel/identity.py` 的 `Identifier`、`Revision` 没有任何使用者 | `kernel/identity.py:8-28` | 仍然存在 | 删 | 连接 |
| 06-F32 | 身份管理的 3 个方法没有任何路由或 Tool；在产品里解绑不了官方身份 | `modules/account/application/service.py:103-121` | 仍然存在 | 待定。要么给入口，要么删 | 连接 |
| 06-F33 | 凭据的 `last_seen` 从不写入，却被名册当作「最近活跃」、被程序访问页显示为「最近使用」 | `adapters/sql_store.py:42`；`adapters/credentials.py:188`；`bootstrap/services.py:745,796` | 仍然存在。第一轮的 Agent 卡片显示「最近调用」，要核对它读的不是这个字段 | 修。写入，或不显示 | 连接 |
| 06-F34 | 账号安全类回执（邀请、停用、撤销会话、撤销凭据）会写入，但读不出来：读取方法没有路由，`GET /v1/receipts` 又明确排除它们 | `modules/audit/application/service.py:24-37`；`adapters/objectdb_repository.py:42-56`；`bootstrap/services.py:866-885` | 仍然存在 | 待定。给一个读的入口，或不再写 | 连接 |
| 06-F35 | 套餐：运行时强制开启，每 60 秒向官方站刷新一次，但套餐状态不限制任何东西，也不展示在任何地方 | `modules/plan/application/access.py:134-156`；`application/refresh.py:39-40,83-87`；`deployment/native/services.py:133`；`http_api/routes.py:32` | 仍然存在 | 待定。先定套餐要不要生效 | 系统 |
| 06-F36 | 凭据表和刷新令牌表只增不删；每次请求都把凭据表整表读出再逐行比对；每个 OAuth Agent 每小时新增 1 行 | `adapters/credentials.py:56-59,213-217,261-264`；`adapters/oauth.py:240-278` | 仍然存在 | 修。清理过期行；按哈希查而不是整表读 | 连接 |
| 06-F37 | 退出登录只清 Cookie；被复制走的会话令牌 12 小时内仍有效 | `http_api/session/application.py:422-425` | 仍然存在 | 修 | 连接 |
| 06-F38 | Operations 三件套（声明文件、健康回执、4 条路由）描述的是研发团队自己的机器和服务，不是用户这个 OC 的状态；目录恒为 `unknown` | `modules/operations/adapters/declarations.py:36-69`；`adapters/health_projection.py:23-24,40-51` | 仍然存在 | 删。与 05-F14、08-C7 一起做 | 系统 |
| 06-F39 | `setup_guide` 的接口声明比实现多一个参数；分发回执只接受 `claude-code`、`codex` 两个目标 | `modules/distribution/api/facade.py:9`；`application/service.py:37`；`domain/policies.py:13` | 仍然存在 | 修 | 连接 |
| 08-A2 | 「接入 Agent」的说明有四份，文字各不相同：Agent 页抽屉、客户端引导与连接设置、网页 `/setup`、中控页空状态 | `agent-connections.tsx:47-68`；`ConnectionApplication.tsx:231-235,463-497`；`DeviceSetupApplication.tsx:51-54,71-76`；`router-surface.tsx:42` | 仍然存在。第一轮把抽屉改成二级页签「接入新 Agent」，内容不改（设计稿 8.1） | 并。同 06-F7 | 连接 |
| 08-B1 | 移除托管机器时撤销凭据的请求路径对不上服务端。网页会提示「部分访问授权未能撤销」；桌面把失败吞掉，凭据仍有效。（按代码推断，没有实际运行验证） | `ws/query/agent.api.ts:25`；`host/main.cjs:381`；`oc_app/http_api/account.py:428-458`；`oc_app/modules/account/adapters/credentials.py:192-202` | 仍然存在。同 05-F2、06-F4 | 修。已确认的缺陷 | 连接 |
| 08-B2 | 未登记 Agent 的详情让人「到「成员与凭证」撤销它的连接」，但没有这个名字的页；最接近的「程序访问」能不能撤销 OAuth 接入的 Agent 未核实 | `agent-connections.tsx:80`；`system-surface.tsx:70-74`；`ws/query/views/routes.ts:233-239` | 仍然存在（不确定）。盘点 README 0.3 抽查确认过文案问题。Agent 页面重做后这句话是否还在，设计稿没有说 | 修。与 06-F3 一起做：有了「断开」就不需要这句指路 | 连接 |
| 08-C1 | 第一屏就分叉成两条路（本地启动 / 连接我的 OC），第二条里再分叉，深链回来还可能多一张确认卡 | `ConnectionApplication.tsx:591-638,410-431`；`host/main.cjs:459-467` | 仍然存在 | 修。减少分叉 | 连接 |
| 08-C2 | 本地启动要在浏览器里连做两件名字不同的事：「认领这个 OC」和「允许这台电脑」，外加一个要人工比对的安全码。对用户来说只是一次「确认是我」 | `cl/connection/phases.ts:3-18`；`ConnectionApplication.tsx:499-536` | 仍然存在 | 并。合成一次确认 | 连接 |
| 08-C3 | 接入 Agent 要先选种类，三种的后续动作不同。用命令接入的 Agent 会停在「已连接 · 尚未登记」，要用户再手动说一句没有复制按钮的话 | `ws/query/views/dispatch.ts:122-140`；`agent-connections.tsx:38,79` | 仍然存在。「接入新 Agent」内容不改（设计稿 5.3） | 修。三种都用「一句话」那条路，或者命令接入后自动登记 | 连接 |
| 08-C6 | 让外部程序连上 OC 的机制，界面上并存四种，在不同页签，名字各不相同：「接入」「程序访问」「允许连接这台机器」「添加没有桌面的电脑」 | `agent-connections.tsx:47`；`system-surface.tsx:193`；`DeviceSetupApplication.tsx:127`；`machines.tsx:160` | 仍然存在 | 并。同 06-F1 | 连接、系统、自动化 |
| 08-C8 | 连接页完成引导后变成一张堆满东西的设置页：两张授权卡、Agent 面板、管理、卸载、应用更新、诊断信息。它和工作区里的几处各有一份重叠功能 | `ConnectionApplication.tsx:660-675` | 仍然存在 | 并。每样东西只留一个位置 | 连接、系统 |
| 08-D5 | 连接页「进入工作区」按钮在 `finish` 阶段渲染出来但恒为不可点 | `ConnectionApplication.tsx:645-647,665` | 仍然存在 | 修 | 连接 |
| 08-D11 | 连接页与本地版地址页把官方站地址写死，而工作区别处用服务端给的地址 | `ConnectionApplication.tsx:57`；`ws/surfaces/system/instance-address.tsx:10`；`ws/app/chrome/official-links.tsx:8-11` | 仍然存在 | 修。与 06-F10 一起做 | 连接 |

### 8.2 随第一轮消失

没有。

## 九、系统与外壳

来源：第 8 章 F7 发现中与系统页签、应用外壳有关的 8 条（08-A6、A8、B5、C7、D3、D6、D7、D10）。
盘点没有单独的「系统」章；系统层的后端发现分散在第 5、6 章，已列在第六节（05-F14）和第八节（06-F35、06-F38）。
这一节整体在第一轮范围之外。

### 9.1 仍然存在或部分解决

| 编号 | 问题 | 证据 | 第一轮之后的状态 | 第二轮建议 | 涉及范围 |
|---|---|---|---|---|---|
| 08-A6 | 应用更新有两个界面、两套原生通道：账户菜单 › 桌面设置 › 应用更新，和连接页 › 应用更新。菜单里的「检查更新…」打开的是后者 | `DesktopSettings.tsx:82-90`；`ConnectionApplication.tsx:702-769`；`ws/app/workspace/commands.ts:58-59` | 仍然存在 | 并。留一个 | 系统 |
| 08-A8 | 账户入口有四处，同一个目的地有两个名字：「账户与设置」「账户与套餐」 | `DesktopWorkspaceShell.tsx:79`；`commands.ts:46`；`ConnectionApplication.tsx:545,620` | 仍然存在 | 并。一个名字 | 系统、连接 |
| 08-B5 | 通知订阅的查询不在变更流里，也不轮询；别的设备改了订阅，这里要手动刷新 | `ws/query/notification-settings.ts:27-28`；`ws/query/resource-changes.ts:7-18` | 仍然存在 | 待定。取决于 04-15 推送的去留 | 系统、自动化 |
| 08-C7 | 系统页签整体是内部视角：健康、基础设施、架构三页的标题、字段名基本是内部词，且全部只读；「信息集成」页自己写着一段话解释它和「接入与权限」的区别。URL 里这个页签叫 `onboarding` | `information-connections.tsx:87`；`infra-surface.tsx`；`architecture-surface.tsx`；`navigation.model.ts:50` | 仍然存在。「信息集成」页读的接口可能被第一轮删掉，见 08-A4 | 删健康、基础设施、架构三页，或移到诊断里；其余收成「设置」 | 系统 |
| 08-D3 | 「模块已隐藏」的分支走不到：启用的组件恒为全部四个，导航里按组件过滤的逻辑是空转 | `ws/app/workspace/useWorkspaceController.ts:11-14`；`SurfaceWorkspace.tsx:40-47`；`navigation.model.ts:66-80` | 仍然存在 | 删 | 系统 |
| 08-D6 | 客户端里的命令面板文件只是把共享组件再导出一次，桌面外壳用的是另一份 | `cl/app/chrome/WorkspaceCommandPalette.tsx:1-2`；`cl/index.ts:2` | 仍然存在 | 删 | 系统 |
| 08-D7 | 命令面板里有两条命令做同一件事：「重新读取」和「刷新」 | `SurfaceWorkspace.tsx:30-33`；`commands.ts:54` | 仍然存在（不确定）。第一轮把命令面板接上动作表（设计稿 4.2），没有提清理现有命令 | 并 | 系统 |
| 08-D10 | 产品名有三种写法同时对用户可见：`OC`、`ContextOctopus`、`One Creator` | `ws/platform/product-entry.ts:1`；`ConnectionApplication.tsx:569`；`web/pwa/sw.js:40` | 仍然存在 | 修。定一个 | 系统 |

### 9.2 随第一轮消失

没有。

## 十、前端通用

来源：第 7 章 F5 发现中跨页签的 7 条（07-4、5、6、7、8、10、14），第 8 章 F7 发现中跨页签的 7 条（08-A7、A9、B3、B4、B6、D4、D9）。
第 7 章的范围正好是第一轮重做的三个页签（项目、工作、团队），所以这里「部分解决」的比例高。
凡是页面重做后可能自然消失、但设计稿没有明说的，都写了「不确定」。

### 10.1 仍然存在或部分解决

| 编号 | 问题 | 证据 | 第一轮之后的状态 | 第二轮建议 | 涉及范围 |
|---|---|---|---|---|---|
| 07-4 | 其他走不到或没人用的前端代码：`ProjectDirectory` 的三个分支；`spaceQueries.documents` 等几个查询；`acquisitionApi.promote`；`operationsApi.drafts` 只有手机用 | PD:19-28、PD:58-93、PD:182；`query/space.queries.ts:19-24`；`query/space.api.ts:28-33`；`query/acquisition.api.ts:26`；MR:131 | **第一轮实际：`acquisitionApi`、`spaceQueries.documents`、`documentTarget` 已删（D3、D4、D8）。** 部分解决。`acquisitionApi.promote` 随能力建设删除；`project-context` 的查询随接口删除（设计稿 8.2）。`ProjectDirectory` 的分支和 `documentTarget` 是否清掉，取决于页面怎么重做 | 删。重做后全仓搜一遍没人用的查询 | 否 |
| 07-5 | 同一件事有多套实现，文案和校验强度不一致：团队草案审批三处；沉淀审核桌面和手机各一套；执行控制桌面和手机各写一遍；任务状态按钮两组；`resources/automation.md` 两个编辑入口；SkillOpt 表单出现两次 | TOp:290-309；TA:99-100；MR:134-135；SS:392；MR:116-122；LP:27-64；MT:58-78；WS:174、WS:271；MT:48；WS:334；TOp:150-190、TOp:625-658 | 部分解决。桌面的草案审批、沉淀审核统一到 Review（设计稿第六节）；任务状态按钮并进任务对象（设计稿 8.1）；SkillOpt 表单删除（设计稿 8.2）。剩下：所有「桌面一套、手机一套」的地方；`automation.md` 的两个编辑入口（工作 › 项目自动化页整体的去留，设计稿只写了删其中「机器上的定时」一块） | 并。手机端与 07-14 一起定；核对工作 › 项目自动化页还在不在 | 否（`automation.md` 涉及自动化） |
| 07-6 | 路由核对结果：这三个页签调用的路径在服务端全部存在，没有发现调用不存在路由的控件 | `oc_app/http_api/project.py:14`；`oc_app/http_api/work.py:26-27`；`oc_app/http_api/team.py:19-20`；`oc_app/bootstrap/graph_http.py:99`；`oc_app/bootstrap/graph_managed.py:857-868`；`query/operations.queries.ts:52`；`oc_app/http_api/distribution.py:95` | 仍然存在。这一条不是问题，是一次核对的结论。第一轮删了很多路由，结论已经过期 | 修。第一轮之后把这个核对重做一遍，范围扩大到全部页签（见 08-A4 的冲突） | 否 |
| 07-7 | `frontend/web/surfaces.yaml` 与代码不符：版式、读取的接口、动作都有写错的 | SS:442-451；SS:174-206；`query/operations.api.ts:105-111` | 仍然存在（不确定）。涉及的几个页面都被第一轮重做或删除，这份登记必须跟着改，设计稿没有提 | 修，或者删掉这份登记改为从代码生成。与 08-D9 一起做 | 否 |
| 07-8 | 三个页签对同一类东西的布局不一致：子导航、详情呈现、「交给 Agent」的位置、成功反馈、危险操作的确认、等待和失败页、叫法 | SS:164；WS:66-68；TSh:40；TP:181；SS:184；WS:221、WS:292；TO:108；WS:93；TSh:43-68；SS:95-104；TSf:29-31；FP:136-151；TSh:39；TOp:530、TOp:566；WS:24；TD:6；SS:387、SS:391；WS:118-119 | 部分解决。统一页面模板解决了子导航、详情呈现、「交给 Agent」的位置、成功反馈（设计稿第四节、第七节）。设计稿没有写的：危险操作要不要确认、等待和失败页用哪一套、任务状态在看板和依赖图上的两套叫法、「自动驾驶」与「托管」混用 | 修。把这四项补进页面模板的规则 | 否（托管叫法涉及自动化） |
| 07-10 | 两个链接用普通 `<a href>`，会整页加载：工作页里指向「自动化 → 执行」的链接，和建设记录里的「查看 Agent 接入」。（在桌面客户端里的表现未核实） | WS:119；`provider-surface.tsx:29`；TA:44 | **第一轮实际：第二个链接随能力建设页删除（D8）；第一个取决于 S6。** 部分解决。建设记录页删除，第二个链接消失。第一个是否还在取决于工作页重做 | 修。核对 | 否 |
| 07-14 | 手机端覆盖面很窄：项目和团队没有浏览页，只有审阅；不能新建任务、改依赖、归档；没有任何「交给 Agent」按钮 | 见原文 | 仍然存在。设计稿第十一节第 4 点：手机端沿用同一套登记表，版式另定，没有设计 | 待定。先定手机要做到什么程度。与 08-A9 一起做 | 否 |
| 08-A7 | 一级页签下的子项重复两次：侧栏导航子项和页内页签是同一组链接（Agent 3、自动化 4） | `navigation.model.ts:26-49`；`agent-surface.tsx:17-21`；`hub-surface.tsx:15-20` | 部分解决。Agent 的子页签重做成「已连接 · 接入新 Agent」（设计稿 4.2）；侧栏是否还列子项，设计稿的版式图里没有。自动化的 4 个没动 | 并。侧栏只列一级 | 自动化 |
| 08-A9 | 手机有两套并行界面：`/cockpit` 的响应式外壳和独立的 `/m`，底栏不同；推送订阅各记一个入口，所以两边各有一个接收通知的开关 | `CockpitNextApplication.tsx:27-36`；`MobileNextApplication.tsx:23`；`notification-setup.tsx:15`；`MobileNotifications.tsx:17` | 仍然存在 | 并。留一套 | 否 |
| 08-B3 | 复制一句话之后没有任何回执：页面不记录复制过，也不等结果 | `ws/surfaces/actions/module-actions.tsx:27-33`；`router-surface.tsx:140-144`；`machines.tsx:163-184` | 部分解决。四个资源页有了「已复制」提示条和 Activity 回执（设计稿 4.2、第七节）。剩下：「Agent 已开始执行」这一段没有设计，OC 是否记录了 Agent 打开动作尚未核实（设计稿第七节）；自动化页签里的动作（如 `automation/review`）仍然没有回执 | 待定。先核实 OC 能不能知道 Agent 打开了动作 | 自动化 |
| 08-B4 | 三处复制失败时没有任何提示：中控句子、安装命令、程序访问的一次性配置。安装命令还绕过平台桥直接用 `navigator.clipboard` | `router-surface.tsx:53`；`machines.tsx:176`；`system-surface.tsx:223` | 仍然存在。三处都在第一轮范围之外 | 修。统一用功能区的复制实现 | 自动化、系统 |
| 08-B6 | 几个不可撤回的写入没有二次确认：知识同步的「终止」和「撤销」、成员「停用」、项目成员「移除」、「暂停全部派发」 | `agent-knowledge.tsx:73,92`；`system-surface.tsx:183,187`；`running-surface.tsx:87` | 部分解决。知识同步页面删除，那两个按钮消失。成员「停用」、项目成员「移除」、「暂停全部派发」仍在 | 修。成员两项如果随 06-F13 删除就不用管，只剩「暂停全部派发」 | 系统、自动化 |
| 08-D4 | 手机「兼容返回」只有读取方，写入函数没有调用者，所以「← 返回对话」条不会出现。`/m/chat` 这个路径现在显示的是 Agent 上报页，不是对话 | `web/mobile-next/mobile-compat.ts:25,46`；`mobile-context.tsx:34,52`；`CockpitNextApplication.tsx:49-51,73` | 仍然存在。另外 `/m/chat` 读的接口可能被第一轮删掉，见 08-A4 | 删 | 否 |
| 08-D9 | `frontend/web/surfaces.yaml` 登记了 25 个页面，内容有陈旧处：路由写法是旧的，还列着旧路由名。（`platforms` 一栏是否与代码一致未核实） | `frontend/web/surfaces.yaml:13-25,237`；`frontend-core/src/surface.ts:57-69` | 仍然存在（不确定）。同 07-7 | 修或删。同 07-7 | 否 |

### 10.2 随第一轮消失

没有。

## 十一、第二轮的重点

下面 15 项是剩余问题里对「用户能不能形成一个简单的心智」影响最大的，按建议的处理顺序排列。
前 3 项是已确认的缺陷，不需要设计讨论，可以直接修。

1. **移除托管电脑时凭据没有被吊销（05-F2、06-F4、08-B1）。** `frontend/workspace/src/query/agent.api.ts:25` 和
   `frontend/client/host/main.cjs:381` 调的是 `/v1/account/hands/hand/<label>`，服务器只认 `/v1/account/hands/<label>`。
   结果是 404，桌面端把错误吞掉，凭据继续有效而且永不过期。盘点 README 0.3 抽查过；实际运行未验证。
2. **无法单独断开一个 Agent（06-F3、08-B2）。** 第一轮在 Agent 对象上留了「断开」按钮，后面没有能用的接口。
   现在唯一有效的办法是撤销会话，把所有设备和 Agent 一起踢掉。页面上的指路文案指向一个不存在的页。
3. **「稍后提醒」无效，红点清不掉（04-1、04-4、08-D8）。** 推迟的消息仍算「等你」；「有任务可领」的圆点和自动化、系统两个页签的红点没有任何页面动作能清。
   第一轮的 Review 读同一份数据，会把这个问题带进四个资源页。
4. **常驻上报后端的去留（05-F1、05-F7、08-A4、04-13）。** 第一轮设计稿最初打算删掉「外部连接」上报，
   整理本文时发现系统 › 信息集成和手机端也在读它，因此设计稿已改为：第一轮只删 Agent 能力页面，常驻上报后端整体不动。
   留给第二轮的问题是：这套后端在默认安装里恒为空（Provider 列表为空），定时页、信息集成页因此都是空的。
   要么给它一个默认可用的 Provider 来源，要么连同这几个页面一起删。
5. **定时页恒空（05-F1、05-F4、05-F7）。** 定时页按已定结论保留，但默认安装里 Provider 列表是空的，Agent 报不上来。
   还有第二套定时记录显示在托管机器卡片上。要让定时页真的有内容，或者承认它现在没用。
6. **「等我处理的」只留一个读法、一个主入口（04-9、08-A1、04-20）。** 现在有五个出口，第一轮又加了 Review。
   Agent 用 `automation/review` 读到的清单和页面上的不是同一份。铃铛和推送的筛选条件也不一样。
7. **定清楚中控是什么（04-2、04-3、04-6、08-C10）。** OC 不触发 Agent，所以中控没人叫；最该它转达的消息绕过了它；说明书里一半的选项服务端不认。
   这是自动化页签的默认页，用户第一眼看到的就是它。
8. **〔已定保留，2026-11-22〕删掉多成员体系（06-F11 至 06-F18、06-F13 的成员页）。** 已定结论是单人所有。现在有 7 张权限表、13 条路由、6 个 Tool、一张成员页和一组命令行。
   这是连接范围里最大的一块，删掉后系统页签也会简单很多。
9. **连接收成一套流程、一种凭据（06-F1、06-F2、08-C1、08-C2、08-C3、08-C6）。** 现在是四套流程、七种凭据，第一屏分叉两次，
   本地启动要过两次名字不同的确认，用命令接入的 Agent 停在「尚未登记」。
10. **工作里「谁来做」、状态词和读法各收成一套（02-17、02-18、02-11、02-20）。** 四套「谁来做」、五套状态词、九种读法、三个回答入口。
    第一轮页面上只显示一套，后端没动。
11. **Root 任务不要靠推导（02-19）。** 现在在界面上加一条依赖，就可能造出一个从看板消失、也领不了的任务。
12. **项目文件：一个名字、一套找回、一处定义可编辑范围、写入带冲突检查（01-5、01-9、01-10、01-8、07-1）。**
    第一轮让正文可以就地编辑，人和 Agent 同时改同一页的机会变多，静默覆盖（01-8）的风险跟着变大。
13. **团队草案必须都能批准（03-5.2-1、03-5.2-3）。** 第一轮要求修 `team/capture` 和「招新成员」；会话归档产生的团队草案和手机审阅页没有覆盖。
14. **整块删除没有活着的两端的东西（04-12、04-14、04-15、05-F13、05-F14、06-F38、06-F35）。** 信息事件管线、没有来源的 4 种消息类型、
    没有密钥的浏览器推送、没接线的厂商通知适配器、研发自己的机器声明和 Operations、不生效的套餐。每一样都要明确：用起来，或者删。
15. **一个东西一个名字（04-18、04-19、05-F11、08-C5、08-D10、07-8）。** 「自动化」三种意思、「消息」三层、`resident` 四种、托管五个名字、产品名三种写法；
    任务状态在看板和依赖图上是两套词。命名最好放在前面几项的结构定下来之后统一做一次。

没有排进这 15 项的，主要是三类：死代码和残留表（01-2、01-3、02-2、04-16、05-F10、06-F21 至 06-F31 等，可以集中一次清掉）；
说明文字和实现对不上的小处（03-5.2-2、03-5.2-4、02-23 等）；手机端（07-14、08-A9、08-A5，要先定手机做到什么程度）。

## 十二、统计

共 216 条发现。按本文的分区和状态统计：

| 分区 | 仍然存在 | 部分解决 | 随第一轮消失 | 合计 |
|---|---|---|---|---|
| 项目 | 14 | 7 | 2 | 23 |
| 工作 | 24 | 3 | 2 | 29 |
| 团队 | 20 | 7 | 19 | 46 |
| Agent 与托管 | 11 | 8 | 2 | 21 |
| 自动化与消息 | 25 | 1 | 0 | 26 |
| 连接与身份 | 49 | 0 | 0 | 49 |
| 系统与外壳 | 8 | 0 | 0 | 8 |
| 前端通用 | 7 | 7 | 0 | 14 |
| **合计** | **158** | **33** | **25** | **216** |

按盘点章节核对总数：

| 章节 | 发现数 | 说明 |
|---|---|---|
| 01 项目 | 19 | 全部在「项目」 |
| 02 工作 | 27 | 全部在「工作」 |
| 03 团队 | 45 | 5.1 表 10 行、5.2 表 7 条、5.3 表 6 行、5.4 表 13 行、5.5 表 9 行；全部在「团队」 |
| 04 自动化与消息 | 22 | 全部在「自动化与消息」 |
| 05 Agent 与托管 | 14 | 全部在「Agent 与托管」 |
| 06 连接与身份 | 39 | 全部在「连接与身份」 |
| 07 前端：项目 / 工作 / 团队 | 14 | 项目 4、工作 2、团队 1、前端通用 7 |
| 08 前端：Agent / 自动化 / 系统 / 客户端 | 36 | Agent 与托管 7、自动化与消息 4、连接与身份 10、系统与外壳 8、前端通用 7 |
| **合计** | **216** | |

几点说明：

- 「仍然存在」的 158 条里，有 19 条标了「不确定」：设计稿没有明说，本文按最保守的归类。它们大多是第一轮重做页面时可能顺手消失的前端问题，
  第二轮开始时先核对这 19 条，数字会往下掉。
- 同一个问题在不同章节各记了一次的，本文没有合并，各算一条。最明显的是凭据吊销路径（05-F2、06-F4、08-B1）。
- 「随第一轮消失」集中在团队（19 条），因为第一轮删掉了能力建设、能力优化和 116 个外部工具。
- 自动化、连接、系统三块加起来 83 条，只有 1 条部分解决。这就是第二轮的主体。
