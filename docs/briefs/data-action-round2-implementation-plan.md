# 数据 + 动作：第二轮（由内而外）实施计划

> 状态：计划，尚未实施。日期：2026-11-22。基线：master `061b1cc62`（第一轮合并提交 `131dce511` 之后两个文档提交）。
> 设计：[第二轮设计](data-action-round2-design.md)（每个条目的决定与理由以它为准）。输入：[第二轮待办](data-action-round2-backlog.md)。
> 第一轮的做法可参照：[第一轮实施计划](data-action-outside-in-implementation-plan.md)、[实施日志](data-action-round1-log.md)（附录是操作手册）、
> [交接](data-action-round1-handoff.md)、[ADR 0167](../adr/0167-data-and-actions-are-the-one-abstraction.md)。
> 本文的文件路径来自四份核实结果（只读核实，未运行服务）；动手前每一步对照当时的代码，按函数名、路由、表名搜索，不按行号。

## 〇、开始前已确认的事项（2026-11-22）

- 第一轮已合入 master（`131dce511`）；第二轮核实已完成，基线 `061b1cc62`。
- 范围（产品负责人定）：做项目、工作、团队、Agent 的后端遗留，连接与身份（多成员除外），系统与外壳，前端通用，文档。
  不做自动化一级页签及其后端；不做多成员体系（只修其中真缺陷）；桌面客户端持久表不删表、不删行。
- 协调者对八个灰色地带的决定已写进设计稿 2.3，设计稿 2.4 写了对「待定」与冲突建议的决定。
- 第二轮不做真机测试。两轮完成后一起在测试机上验证（本文第十节）。
- 被删功能的现有数据按测试数据处理，不迁移（持久表除外：持久表只允许不减行数的写入）。
- 不为验证触发 CI：提交带 `[skip ci]`，不推送；推送由协调者做。

## 一、原则

1. **安全与已确认缺陷先做。** 第一批不做任何重构，只修设计稿 2.3 第 1、2、3、7 条点名的问题。
2. **一个包一次提交，可以单独回退。** 提交信息 `<type>(<area>): <做了什么> [skip ci]`，正文说清做了什么和为什么，最后一行
   `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`。只 `git add` 本包改过的路径。
3. **页面和后端一起删。** 不留只有接口没有入口、或只有入口没有接口的半截。被删页面的旧地址跳到最近的新位置。
4. **新的页面操作是登记的动作。** 直接执行的写 `command` 并在前端处理表注册；交给 Agent 的写过程文档并走第八节清单。
5. **不碰范围外。** 自动化页签及其后端、多成员体系、持久表。某一步若会碰到它们，停下来报告，不要绕过。
6. **生成物只在「改 MCP 节点」的批次里重生成**，这些批次依次进行（第三节）。

## 二、阶段总览

| 批次 | 名称 | 包 | 依赖 | 能否与别的批次并行 |
|---|---|---|---|---|
| B0 | 基线 | — | 无 | — |
| B1 | 安全与已确认缺陷 | P1、P2、P3 | B0 | 否（迁移、MCP 节点、路由数） |
| B2 | 项目与工作 | P4、P5、P6、P7 | B1 | 可与 B4 并行（不同工作树） |
| B3 | 团队与 Agent 后端 | P8、P9、P10 | B2、B4 | 否（MCP 节点） |
| B4 | 连接与身份 | P11、P12、P13、P14 | B1 | 可与 B2 并行；不能与 B3、B5 并行 |
| B5 | 系统与外壳 | P15、P16 | B3、B4 | 否（MCP 节点、界面登记） |
| B6 | 前端通用与测试 | P17、P18 | B5 | 否（界面登记、路由夹具） |
| B7 | 文档、决策记录、交接 | P19、P20 | B6 | 否 |

执行顺序：B0 → B1 → （B2 ∥ B4）→ B3 → B5 → B6 → B7。每个批次一个执行者一次会话可以完成（1–4 个包）。

## 三、并行规则

- **改 MCP 节点的批次依次进行**：B1（P3）、B2（P4、P6）、B3（P8、P9）、B5（P15）。它们都会重写图种子、角色图谱、能力清单、
  `capabilities.yaml` 的 Tool 数和测试里的节点计数，两个工作树同时改必然冲突。
- **追加迁移的包也只在这条顺序链上**：P1（会话撤销表、`retired.drop.v7`）、P4（`project_tree_cutover`）、P5（项目旧字段改写）、
  P6（Work 两张证据表）。迁移序号、`storage.py` 末尾与 `selftest_relational.py` 的计数都是共享的。
- **改 `HUMAN_ROUTES` 条数的包也只在这条链上**（`check_single_facade_host.py` 的路由数）：P2/P3、P4、P8、P15。
- **B4 可以和 B2 并行**，前提是 B4 遵守三条：不改 MCP 节点、不追加迁移、不改 `oc_app/http_api/routes.py` 的 `HUMAN_ROUTES`
  （B4 删的路由都在账号、分发、公开面的专用处理里；若发现某条在 `HUMAN_ROUTES`，移到 P15）。
  已知的文本合并点：`oc_app/bootstrap/services.py`、`oc_app/modules/work/application/leases.py`（B2 改 P6/P7，B4 改 P12 的名册与在场记录），
  动作数（`frontend/web/migration/action-inventory.yaml`、`npm run check:migration` 的动作计数、动作目录测试的计数：B2 加三个直接执行动作，B4 把两个设为可用）。
  后合入的一方重跑这些检查并改计数，不需要重生成图。
- **B4 必须在 B3 之前合入**：P8 把 `team.optimize` 并进 `team.govern` 时，要改的是 P11 合并后只剩一份的权限目录。
- **B5、B6 都改界面登记**（`frontend-core/src/surface.ts`、`route.ts`、`frontend/web/surfaces.yaml`、`frontend/web/migration/route-fixtures.json`），依次进行。

## 四、B0：基线

- 在 master 上用主检出目录的 `.venv/bin/python` 跑一遍后端检查，记下失败清单（第一轮结束时是 9 个已知失败，见第一轮交接第四节）。
  第一轮的 `run_checks.py`、`compare.py` 在会话临时目录（`.../scratchpad/impl/`），可能已被清理；不在就按实施日志附录重建。
- 记下当前数字：Runtime MCP 273（Role 69 / Skill 76 / Tool 128）、`HUMAN_ROUTES` 94、迁移 44、表 57、动作 26 + 18、界面 19。
- 前端：`frontend/workspace` 类型检查与单元测试（115）、两处 lint、`frontend/web` 脚本测试与 `check:migration`、`frontend/client` 类型检查。
- 存储自测 `selftest_relational`、`selftest_oc_owned_preflight`、`selftest_transactions`（后者基线 4 个失败）。

## 五、批次与包

### B1 安全与已确认缺陷

**P1 安全：匿名准入、会话代数、退出登录，顺带退役账号表**

| | |
|---|---|
| 做什么 | 06-F27 删匿名 `GET /admission`、`/v1/account/admission`（路由、`application.py` 的分流、`credentials` 里只为它存在的导出）。06-F19 Tool `account-session-epoch` 查别人时要求 `account.manage`。06-F37 会话令牌带 id；退出登录把 id 记进新表（带到期时间，到期清理），校验时查表；不改账号代数。06-F22 `RETIRED_DROPS` 追加 `retired.drop.v7` 删 4 张退役表 |
| 主要文件 | `oc_app/http_api/account.py`、`http_api/application.py`、`modules/account/adapters/credentials.py`、`adapters/session_tokens.py`、`application/service.py`、`capabilities/account/role.py`、`http_api/session/application.py`、`bootstrap/retired_schemas.py`、`bootstrap/storage.py`、`storage/storage-ops/selftest_*.py`、`storage/core/oc-owned-resources.json` |
| 注意 | 准入路由删前再 grep 一次 `deployment/`、`distribution/`、`frontend/` 与已发出的启动器脚本，确认无调用方。会话撤销表不在持久表清单，是新表。旧会话令牌没有 id 的（12 小时内签发的）照常通过，过期自然消失。退出登录不能让 Agent 的 `oauth_mcp` 失效 |
| 完成标准 | 两个准入地址返回 404；退出后用旧 Cookie 值请求返回 401，同一人的 Agent 令牌仍可用；没有 `account.manage` 的调用方用 Tool 查别人代数被拒；后端检查不比 B0 差；存储自测计数已更新 |

**P2 已确认的缺陷（后端为主）**

| | |
|---|---|
| 做什么 | 06-F4 / 08-B1 / 05-F2：`DELETE /v1/account/hands/` 接受 `hand/<label>`（去前缀再吊销）。R1-1：`WorkLeaseApplication(credential=...)` 改用 `_calling_credential`，`_automation_actor` 不动。01-18 / 02-15：`QueryController` 无权限回 403。02-7：卡住的手动任务可直接完成，报错区分两种原因。01-8 / PW-N2：不带 etag 的文本写入只新建，覆盖必须带 etag；项目页「新建一页」收到冲突时提示换名。02-5：写接口入参白名单。02-9：完成或归档任务时结束未结租约。02-14：`/v1/work/context` 默认 262144。02-26：租约事件写入时校验种类 |
| 主要文件 | `oc_app/http_api/account.py`、`bootstrap/services.py`、`http_api/query.py`、`http_api/routing.py`、`modules/work/application/service.py`、`application/leases.py`、`adapters/objectdb_leases.py`、`http_api/work.py`、`modules/project/adapters/project_files.py`、`platform/context_storage.py`、`frontend/workspace/src/surfaces/space/project-page.tsx` |
| 注意 | 不改 `frontend/workspace/src/query/agent.api.ts` 与 `frontend/client/host/main.cjs`（自动化）。01-8 改语义后，Agent 侧写 Tool 的说明要写清「覆盖要带 etag」，这会改指令正文 → 走第八节清单（只改说明、不增删节点，图种子会变）。403 改动后核对前端是否有按 404 判断「无权限」的地方 |
| 完成标准 | 每条有一个后端检查覆盖（hands 前缀、租约名册 label 不再是 client id、403、卡住任务完成、同名新建冲突、白名单拒收内部参数、关任务后租约已结束、context 默认值、非法事件种类被拒）；后端检查不比 B0 差 |

**P3 OC 不调模型**

| | |
|---|---|
| 做什么 | SF-N1（及 04-11、04-12 中 `enrich` 的部分）：删 `material_extractor.py`、`enrichment_ports.py`、`enrichment.py`（`ContentIngressApplication`）、`services.py` 的接线和模型地址配置、`InformationService.enrich`、`POST /v1/information/enrich`、Tool `information/enrich-event`、拓扑 `content-enrichment`、`check_information_enrichment` |
| 主要文件 | `oc_app/modules/information/`、`oc_app/capabilities/information/tools.py`、`oc_app/http_api/routes.py`、`oc_app/bootstrap/services.py`、部署配置里的视觉模型地址（grep `cli-proxy-api`、`8317`） |
| 注意 | 状态值 `enriched` 留在 `STAGES` 与转移表里，旧事件可读。信息事件的其余路由、Tool、表不动（自动化）。改 MCP 节点 → 第八节清单 |
| 完成标准 | 全仓 grep 不到 `material_extractor`、视觉模型地址；Tool 数 −1、`HUMAN_ROUTES` −1；其余信息事件检查通过 |

### B2 项目与工作

**P4 项目：删除**

| | |
|---|---|
| 做什么 | 01-3 死代码；01-4 删 `POST /v1/projects`、`POST /v1/project-knowledge/promotions`、`POST /v1/project-resources/ingest-adr` 及前端封装；01-17 删 `ingest-adr` 的 Tool 与服务方法；01-11 删 `_emit`/`audit`；01-13 删个人项目 YAML 与校验器；01-14 删前端 `focus` 读取；01-2 删 `project_tree_cutover` 命令与表；01-16 去掉 `TODO(founder)`、`principal://founder`、`founder-required` 与 Tool 说明里的 Founder |
| 主要文件 | `oc_app/modules/project/`、`oc_app/capabilities/project/knowledge_tools.py`、`oc_app/http_api/routes.py`、`oc_app/bootstrap/project_tree_cutover.py`、`oc_app/hosts/cli/project_tree_cutover.py`、`tools/project/validate_declarations.py`、`frontend/workspace/src/query/views/{work,assemble,project}.ts` |
| 注意 | `project_tree_cutover`：先 grep `deployment/`、`distribution/`、客户端升级脚本是否调用；调用就保留命令和表并报告。`area`、`goal`、`focus`、`project_member` 是持久表，不碰。`catalog.py` 只留团队视图需要的部分 |
| 完成标准 | 三条路由与一个 Tool 消失；`HUMAN_ROUTES` −3；迁移 +1；第八节清单做完；项目相关检查通过 |

**P5 项目：合并与修**

| | |
|---|---|
| 做什么 | 01-5 内部统一叫 Resource、路径一种写法（`projects/<slug>/...`），删前端互转；01-9 / 01-19 回收并进空间历史（删项目回收站回执、配额计入、回执状态），页面「恢复」走历史；01-10 / 07-1 可编辑目录只在服务端定义（`notes`、`resources`），删前端两处校验；01-6 / PW-N5 登记直接执行动作 `project.pause`、`project.resume` 并注册处理，改 `organize.md`；01-12 导入结果写明限制；01-15 追加迁移改写 `project` 行旧字段、删兼容层；PW-N1 归档确认文案；07-11 去分页；07-12 / PW-N3 概况带 `level=all`；PW-N6 修存储清单 `readers` |
| 主要文件 | `oc_app/modules/project/application/service.py`、`adapters/project_files.py`、`adapters/objectdb_repository.py`、`oc_app/modules/space/`、`oc_app/capabilities/project/actions.py`、`actions/organize.md`、`frontend/workspace/src/surfaces/space/project-page.tsx`、`query/views/{space,space-files,work}.ts`、`frontend/contract/project-documents.ts`、`storage/core/oc-owned-resources.json` |
| 注意 | 01-15 的迁移只 `UPDATE`，不删行，迁移前后 `project` 行数相同（持久表），迁移可重复执行。回收改走历史后，`.oc-meta/trash` 下已有的回执不迁移（测试数据），但不能让列目录报错。改 `organize.md` 是指令正文 → 第八节清单（会改 pins 与图种子） |
| 完成标准 | 在 `notes/` 下建目录、移动、回收、恢复都成功；回收后在历史里能找回；暂停/恢复按钮出现在项目对象的 Organize 组；旧字段迁移有检查覆盖；前端单元测试通过 |

**P6 工作：删除与合并（改 MCP 节点）**

| | |
|---|---|
| 做什么 | 02-27 删 `plan-receipt`、`task-change-evidence` 两个 Tool、停写两张表并追加删表迁移；02-16 五个上下文 Tool 放到一个共用父角色下（节点 10 → 5）；02-23 改 `tidy.md`、`work/explain` 的 `uses` 加读上下文 Tool；02-25 修 `domain.yaml` 的坏引用与旧用语（`task://lease/` 不改）；02-4 删退役字段；02-10 到期与提醒挪到写入路径；02-11 服务内部合并读法；02-17 删 `requires_default_execution` |
| 主要文件 | `oc_app/capabilities/work/`（`role.py`、`planning_role.py`、`publication.py`、`actions.py`、`actions/tidy.md`、`domain.yaml`）、`oc_app/modules/work/application/{service,leases,task_context}.py`、`adapters/projection.py`、`adapters/objectdb_store.py` |
| 注意 | Tool 改路径或删除前，grep `autopilot/`、`frontend/client/host/`、`oc_app/modules/automation/` 是否按名字调用（托管小助手属自动化，不能断）；在用就保留原名只改实现，并在报告里列出。两张证据表先查不在持久表清单。`work_task`、`work_task_dependency`、`work_board` 是持久表，不碰 |
| 完成标准 | Tool 数按估计变化（−2、−5）；`dispatch-status`、`task-lease` 调用前后数据库无写入；第八节清单做完；Work 检查通过 |

**P7 工作：修**

| | |
|---|---|
| 做什么 | 02-19 `add_dependency` 拒绝产生无唯一 Root 的边；02-22 评论记来源并在 Activity 显示；02-24 `brief.md` 小节名与重试说明；R1-4 登记直接执行动作 `work.upgrade-profiles`「换到成员的当前版本」（只在 `upgrade_required` 时显示）；07-9 新建任务表单文案；PW-N4 前端 `addNote` → `addComment` 等改名 |
| 主要文件 | `oc_app/modules/work/domain/graph.py`、`application/service.py`、`adapters/objectdb_store.py`、`oc_app/capabilities/work/actions.py`、`frontend/workspace/src/surfaces/work/{work-page,create-task}.tsx`、`query/work.api.ts`、`query/views/resource-activity.ts` |
| 注意 | `work_task_comment` 是持久表：来源优先放进已有字段；必须加列时只 `ADD COLUMN`，在提交说明里写明，并同步到 P6 之后的迁移序号（本包若追加迁移，B4 并行也不受影响，但要排在 P6 之后） |
| 完成标准 | 加一条会造出 `shared` 的依赖被拒且有原因；Agent 写的评论在 Activity 显示 Agent 名；动作出现在目录（`kind=all`）里；检查与前端测试通过 |

### B3 团队与 Agent 后端

**P8 团队：删除与合并**

| | |
|---|---|
| 做什么 | 03-5.1-3 删三条 `/v1/team/draft-graph/*` 路由；03-5.1-4 删 `/v1/graph/status`、`/diff` 的前端封装与查询键（后端 MCP 不用则一起删）；03-5.1-10 名册输出去掉 `mcp_grants`、`mcp_bindings`，页面叫「建议配套的外部工具」；03-5.2-1 草案正文必填；03-5.2-4、TA-N3 改说明；03-5.2-5 去 `one-creator` 默认；03-5.3-6 删 ExpertCompose 写入器与分支；03-5.4-9、03-5.4-10、03-5.4-11 删；03-5.4-12 删清单陈旧条目；03-5.5-2 / R1-15 / TA-N1 合并建草案入口、删 `team-construction:` 与 `capability_material`；R1-6 `team.optimize` 并进 `team.govern` 并从权限目录删去；R1-9、TA-N12 改正文 |
| 主要文件 | `oc_app/modules/team/`、`oc_app/capabilities/team/`（`ops.py`、`source_pack.py`、`skills/knowledge.py`、`profiles/`）、`oc_app/modules/reconciliation/`（`RM`、`RS` 里的默认值与调用）、`oc_app/http_api/routes.py`、`oc_app/modules/authorization/domain/capabilities.py`、`deployment/product-source-manifest.json`、`e2e/system/seed.py`、`frontend/workspace/src/query/operations.*` |
| 注意 | 存储里的 `mcp_bindings` 字段保留。两个 expertcompose 外部检查本来就是基线失败，改后仍可能失败，比对名字。`oc_team_record` 是持久表：不删退役类型的行 |
| 完成标准 | `HUMAN_ROUTES` −3；节点按估计变化；权限目录里没有 `team.optimize`；知识同步的团队落点能建出可批准的草案（检查覆盖）；第八节清单做完 |

**P9 团队：成员来源与页面**

| | |
|---|---|
| 做什么 | R1-S6-1 / 03-5.5-9 / TA-N7 服务端记录成员来源，名册带 `origin` 与「培养中」，团队页只读 `/v1/team/roster`；R1-S6-3 草案批准的变更通知与历史条目带 `profile`；R1-S6-2 新增对象级动作 `team/capture-member`「给它沉淀能力」及过程文档 |
| 主要文件 | `oc_app/modules/team/api/types.py`、`application/service.py`、`oc_app/capabilities/team/actions.py`、`actions/capture-member.md`、`frontend/workspace/src/surfaces/operations/team-page.tsx`、`query/views/{team,resource-activity}.ts` |
| 注意 | 来源由运行图推出，不新建表。新动作是交给 Agent 的 → 新 Skill 节点 → 第八节清单 |
| 完成标准 | 批准一个内置成员的编辑草案后它仍在「内置」组；成员 Activity 有条目；团队页网络请求只剩名册一份 |

**P10 Agent 后端**

| | |
|---|---|
| 做什么 | R1-2 / R1-S6-8 / TA-N6 空间加 `agents` 一块，自述写入走文件历史；05-F6 / R1-14 删知识同步残留字段、`_changed` 改发 `agent`/`project` 域；05-F9 未登记 Agent 种类由 client 名推出或显示「未知」；TA-N11 会话按 `client_id` 查询 |
| 主要文件 | `oc_app/modules/space/domain/paths.py`、`oc_app/modules/space/application/service.py`、`oc_app/modules/reconciliation/application/{self_description,service}.py`、`domain/model.py`、`adapters/`、`oc_app/modules/work/application/leases.py` |
| 注意 | 自述的存放路径不变（`content/agents/connection-<24 位>/self.md`），只是纳入空间目录、历史与导出；导出与导入要能处理 `agents/`（导入时跳过或按 Agent 归属，写明）。05-F6 删字段若改 Tool 入参说明 → 第八节清单 |
| 完成标准 | 系统 › 文件能看到 `agents/` 与自述的历史；导出包含它；会话列表能翻到 200 次运行之前的会话 |

### B4 连接与身份

**P11 身份：残留清理与多成员内的真缺陷**

| | |
|---|---|
| 做什么 | 06-F20 合并 TTL 读取；06-F26 删旧 Panel 登录交接；06-F28 删无调用方路由（保留 `GET /v1/account/accounts/permissions`、`GET /v1/plan`；`/v1/operations/*` 留给 P15）；06-F29 删旧令牌与模式兼容；06-F30 删迁移残留；06-F31 删 `Identifier`、`Revision`；06-F39 接口对齐、删 `TARGETS`；06-F16 权限目录只留 Authorization 版；06-F17 展示只读 `oc_capability_assignment`；06-F18 / TA-N13 从目录删去四个无效能力；06-F36 / CN-N4 按哈希查一行、清理已撤销且过期的行；06-F33 节流写 `last_seen`；06-F25 本地删 `oidc/` 缓存目录（不进提交） |
| 主要文件 | `oc_app/http_api/account.py`、`account_session_config.py`、`identity_assertion.py`、`public_surface.py`、`distribution.py`、`oc_app/modules/account/`（`adapters/{credentials,users,session_tokens,migration,oauth}.py`、`domain/permissions.py`）、`oc_app/modules/authorization/domain/capabilities.py`、`oc_app/bootstrap/{authentication,runtime,services}.py`、`deployment/native/services.py`、`oc_app/kernel/`、`tools/migration/reconcile_account_admission.py` |
| 注意 | 不追加迁移：旧列（`projects`、`migrated`、旧权限列）只停写停读。06-F29 删前确认原生部署总是设 `OC_AUTHORIZATION_ENFORCED=1`（grep `deployment/`）。`oc_authorization_import` 与成员相关路由、Tool、成员页都保留。06-F36 的清理在运行时做，不在迁移里；两张表不在持久表清单。删能力项后，已存的分配行留着，读取时忽略未知能力 |
| 完成标准 | 成员页的权限开关只剩有效的几项；MCP 与 HTTP 的权限目录一致；连接列表的「最近使用」有值；账号检查通过 |

**P12 Agent 的身份、断开与改名**

| | |
|---|---|
| 做什么 | 06-F3 / CN-N3 新增按 OAuth client 断开（作废全部访问与刷新令牌、置 client `revoked`，复用 `oauth.revoke_token` 的连带逻辑）与改名（client 显示名）；R1-17 `agent.disconnect`、`agent.rename` 设为可用并实现前端处理；08-B2 未登记 Agent 详情的那句话换成「断开」按钮；02-21 断开时删该 client 的在场记录；05-F3 / 08-A3 名册与计数只从 `/v1/work/dispatch` 派生，客户端引导改读它；08-C3 登记那句话加复制按钮，登记前用 client 名作显示名；08-C4 Agent 页文案 |
| 主要文件 | `oc_app/modules/account/adapters/oauth.py`、`application/service.py`、`oc_app/http_api/account.py`（或 `oauth.py`）、`oc_app/capabilities/agent/actions.py`、`oc_app/bootstrap/services.py`（`_authorized_agents`）、`oc_app/modules/work/application/leases.py`、`frontend/workspace/src/surfaces/agent/agent-page.tsx`、`query/agent.api.ts`（只加新函数，不改托管那一个）、`frontend/client/src/connection/ConnectionApplication.tsx` |
| 注意 | 显示名不加列：放进 client 行已有的存储；若必须改表，停下报告协调者（会把本包挪进迁移链）。断开不改账号代数，不影响其他 Agent 与设备。`_agent_connections`（中控候选）与 `_automation_actor` 不动 |
| 完成标准 | 断开一个 Agent 后它的访问令牌与刷新令牌都失效、名册上消失，另一个 Agent 不受影响；改名后名册显示新名；客户端引导与 Agent 页数字一致 |

**P13 接入说明与页面合并**

| | |
|---|---|
| 做什么 | 06-F7 / 08-A2 `/api/setup` 输出各 Agent 的命令与那句话，三处只渲染，去掉备用字段；06-F2 删「添加程序访问」表单（06-F6、08-B4 随之消失），`POST /v1/account/hands` 若再无调用方一并删；08-C6 「程序访问」并进 Agent › 接入新 Agent：说明 + 已允许的 Agent（按 client 一行）与设备会话（06-F5）+ 断开/撤销；CN-N1 按种类走对应撤销路径；CN-N2 文案「撤销立即生效」；06-F8 `/oc-codex.ps1`、`/oc-mcp.ps1`、`/v1/bootstrap/*` 改跳转到 `oc.ps1?agent=…` |
| 主要文件 | `distribution/bundle/setup.py`、`oc_app/http_api/distribution.py`、`http_api/application.py`、`http_api/public_surface.py`、`modules/distribution/`、`frontend/workspace/src/query/views/{dispatch,routes}.ts`、`surfaces/agent/agent-page.tsx`、`surfaces/system/system-surface.tsx`（只删程序访问页签及其组件）、`frontend/web/src/app/setup/DeviceSetupApplication.tsx`、`frontend/client/src/connection/ConnectionApplication.tsx`、`http_api/session/application.py`（同意页文案） |
| 注意 | 托管电脑的安装码与 `hand`（`account.py` 的安装码分支）不动。系统页签的其余重排留给 P16，本包只删「程序访问」页内页签并让 `connection_view=programs` 跳到 Agent › 接入新 Agent（改 `route.ts`、`surface.ts`、`surfaces.yaml`、`route-fixtures.json`）。不改 `HUMAN_ROUTES` |
| 完成标准 | 三处显示的接入说明逐字一致且来自 `/api/setup`；页面上没有签发 `hand` 的入口；每一行都能撤销成功（没有 404）；旧地址跳转正确；`check:migration` 通过 |

**P14 客户端连接流程**

| | |
|---|---|
| 做什么 | 08-C1 第一屏按是否已有本地实例只显示一条主路；08-C8 完成后直接进工作区，Agent 面板、卸载、更新、诊断各留一处；08-D5 接上「进入工作区」；06-F10 / 08-D11 官方站地址由服务端给、验证页默认由 origin 推出；R1-S6-7 「Agent 与连接」改「Agent」；08-A6 更新只留桌面设置一处与 `oc:desktop` 通道；08-A8 账户入口统一叫「账户与设置」 |
| 主要文件 | `frontend/client/src/connection/{ConnectionApplication.tsx,phases.ts}`、`frontend/client/host/{preload,main}.cjs`（只动更新通道，不动托管）、`frontend/workspace/src/app/chrome/DesktopSettings.tsx`、`app/workspace/commands.ts`、`frontend/client/src/app/shell/DesktopWorkspaceShell.tsx`、`frontend/web/src/app/chrome/SystemTopBar.tsx`、`frontend/workspace/src/surfaces/system/instance-address.tsx`、`oc_app/http_api/account.py`、`http_api/distribution.py` |
| 注意 | 不改认领与允许这台电脑的步骤和授权模型（08-C2、06-F9 延后）。删掉 `oc:update` 通道前确认已安装的旧客户端不依赖新服务端的这条通道（它是客户端本地 IPC，随客户端版本走） |
| 完成标准 | 客户端界面合同用例（`frontend/client/ui-contract/`）里连接流程相关的用例更新并在无头 Chromium 下通过；没有写死的官方站域名（grep） |

### B5 系统与外壳

**P15 系统：后端与页面删除（改 MCP 节点）**

| | |
|---|---|
| 做什么 | 08-A4 删 `resident/connections`（Role、Skill、3 个 Tool）、`/v1/resident/connections`、`/connection`、上报种类 `connection`、`operations` 状态里的连接计数；04-13 / SF-N7 删系统 › 信息集成页与查询键；08-D4 删手机兼容返回死代码与手机 Agent 页签，`/m/chat` 跳 `/m`；05-F14 删机器声明、`infrastructure` 节点、校验路由、系统 › 基础设施页；06-F38 删 Operations 声明、健康投影、`/v1/operations/*` 四条路由、`assemble.ts` 的 `infra`；R1-12 / SF-N8 删外部工具页内页签、`agent_gateway` 连接器、路由、夹具；R1-7 / 03-5.4-6 / 03-5.3-1 / TA-N9 删网关部署残留并重生成 `.gen/ops/core/*.json` |
| 主要文件 | `oc_app/capabilities/resident/connections.py`、`oc_app/modules/resident/`、`oc_app/modules/operations/`、`substrate/machines/`、`substrate/tool_access/`、`oc_app/platform/connectors/agent_gateway/`、`oc_app/http_api/routes.py`、`oc_app/runtime/compose.yaml`、`ops/`、`tools/architecture/contracts/system/owners.yaml`、`frontend/workspace/src/surfaces/system/information-connections.tsx`、`surfaces/operations/infra-surface.tsx`、`frontend/web/src/mobile-next/`、`frontend/web/ui-contract/fixtures.ts` |
| 注意 | `oc_resident_report` 表的 CHECK 约束不改（不重建表），代码不再接受 `connection`，旧行不读。Provider、定时定义与运行的上报和自动化 › 定时页不受影响（检查覆盖）。`/v1/storage/health` 保留（诊断用）。SF-N9：顺带核对 `compose.yaml`、`stack.yml` 还有没有使用者，只报告不删 |
| 完成标准 | 节点 −10（`resident/connections` −5、`infrastructure` −5）；`HUMAN_ROUTES` −8；自动化 › 定时页的数据不变；第八节清单做完 |

**P16 系统页签与外壳**

| | |
|---|---|
| 做什么 | 08-C7 系统收成文件、设置（成员与权限、访问地址、版本更新）、诊断（健康、架构）三项，地址 `v=system`，`v=onboarding` 各旧地址跳转；08-D8 打开系统页签时清红点；08-D3 删组件过滤；08-A7 Agent、工作侧栏只列一级；08-D6 / SF-N10 删客户端再导出与包入口；08-D7 只留 `app.refresh`；08-D10 / SF-N2 产品名统一（前端、OAuth 同意页标题、MCP 资源名；推送标题不动）；08-B6 成员两项加确认 |
| 主要文件 | `frontend/workspace/src/app/navigation/navigation.model.ts`、`surfaces/system/system-surface.tsx`、`surfaces/operations/architecture-surface.tsx`、`app/workspace/{SurfaceWorkspace.tsx,useWorkspaceController.ts,commands.ts}`、`platform/product-entry.ts`、`frontend/frontend-core/src/{surface,route}.ts`、`frontend/web/surfaces.yaml`、`frontend/web/migration/route-fixtures.json`、`frontend/workspace/src/app/handbook.ts`、`frontend/client/src/{index.ts,app/chrome/WorkspaceCommandPalette.tsx}`、`oc_app/http_api/oauth.py` |
| 注意 | 自动化的 4 个侧栏子项、自动化红点、推送标题不动。成员页内容不变，只是挪进「设置」。旧地址表要覆盖所有 `v=onboarding&...` 组合 |
| 完成标准 | 侧栏系统下只有三项；所有旧系统地址落到新位置（路由夹具）；用户可见文字里没有「One Creator」（推送除外）；前端测试与界面合同用例通过 |

### B6 前端通用与测试

**P17 前端通用**

| | |
|---|---|
| 做什么 | 07-4 / SF-N3 / 08-D2 删 `ProjectDirectory` 死分支、无使用方的查询与键（自动化三项不动）；07-5 删工作 › 项目自动化页，旧地址跳项目页；07-7 / 08-D9 修 `surfaces.yaml`；07-8 / 02-18 状态词一套（待办、可以开始、进行中、卡住、完成、已归档）用在看板、依赖图、项目概况、Agent 页，工作页统一叫「托管」，模板规则写明危险确认与等待/失败显示；07-10 改走 `onNavigate`；R1-S6-6 补图标、窄屏图例折行 |
| 主要文件 | `frontend/workspace/src/surfaces/{space,work,resource}/`、`query/`、`frontend/web/surfaces.yaml`、`frontend/frontend-core/src/`、`frontend/web/migration/` |
| 注意 | `surfaces/automation/` 下的文件不动 |
| 完成标准 | 同一个任务在看板、依赖图、项目概况上用同一个词；`check:migration` 通过；无头 Chromium 下截图检查窄屏图例 |

**P18 测试与基线**

| | |
|---|---|
| 做什么 | R1-S6-5 / SF-N4 按新页面改写 System E2E 的项目资料、任务生命周期、团队草案三条旅程，信息分拣那条只改已删页面的步骤，同步 `e2e/coverage-manifest.json`；R1-11 在基线上复核 Playwright 余下失败并修真问题；R1-21 / SF-N5 `wire-baseline.json` 手工删 36 个陈旧条目并补两轮增删 |
| 主要文件 | `frontend/web/e2e-system/journeys/`、`e2e/coverage-manifest.json`、`frontend/web/ui-contract/`、`frontend/client/ui-contract/`、`tools/verification/deployment_contract/wire-baseline.json` |
| 注意 | System E2E 需要真实服务，本轮只改写并通过 `check-system-e2e.mjs` 的静态核对，真正运行在测试机上 |
| 完成标准 | `node frontend/web/scripts/check-system-e2e.mjs` 通过；Playwright 失败清单分成「环境」「已修」两类写进报告 |

### B7 文档、决策记录、交接

**P19 现行文档**

| | |
|---|---|
| 做什么 | R1-10 删 `docs/codex-onboarding-runbook.md` 并改引用、重新生成生成文档；R1-18 发布说明写手工清理项；SF-N6 手册改 `00`、`08`、`10`、`14` 等章；设计章节（`docs/design/**`）与产品说明按两轮结果同步：系统三项、Agent 只走 OAuth 与断开、项目回收走历史、状态词 |
| 注意 | 不改历史文档：`docs/adr/*`（新增除外）、`docs/briefs/*`（本轮文档除外）、`docs/handoff/*`、`docs/research/*`、`docs/evidence/*` |
| 完成标准 | ADR 校验（严格）、当前系统文档检查、新人验收检查通过 |

**P20 决策记录与交接**

| | |
|---|---|
| 做什么 | ADR 0168（Agent 只走 OAuth、按 client 断开与改名；「外部连接」上报删除；OC 不调模型落到代码；系统页签三项；持久表规则延续）；设计稿开头加「实施后的更正」；交接文档 `data-action-round2-handoff.md`（各包提交、与计划不同处、规模实际值、未跑的检查、测试机清单）；重新生成盘点骨架（第二轮之后版本）；待办里本轮解决的行标状态 |
| 完成标准 | 交接写明第十节测试机清单；协调者能据此推送与发布 |

## 六、每个包的检查

- 后端：主检出 `.venv/bin/python` 跑全量检查，失败集合是 B0 基线的子集（随功能一起删掉的检查除外）。存储自测手动跑。
- 前端：三处类型检查、workspace 单元测试与 lint、web 脚本测试与 `check:migration`；动了界面就跑相关的界面合同用例（无头 Chromium，见开发机浏览器测试的做法）。
- 每个包报告：提交号、删了/改了什么、节点数与路由数前后、没做的和原因、检查结果。

## 七、持久表规则

桌面客户端每次升级后核对一批表是否存在、行数是否减少，任何一项不符就判为数据丢失并回退升级
（`frontend/client/host/scripts/windows-apply-update.ps1` 的 `$script:DurableTables`，另两份脚本 `windows-field-upgrade.ps1`、`mac-apply-update.sh` 相同）。清单：

`area`、`focus`、`goal`、`message`、`notification_subscription`、`oc_account_identity`、`oc_account_user`、`oc_scope_membership`、
`oc_team_authority`、`oc_team_record`、`oc_tenant`、`project`、`project_member`、`record`、`work_board`、`work_task`、`work_task_comment`、`work_task_dependency`。

- 不删这些表，迁移里也不删它们的行。
- 允许不减行数的写入（`UPDATE`、`ADD COLUMN`），用到时在提交说明里写明（本轮：P5 的项目旧字段改写，P7 可能的评论来源）。
- 删任何别的表之前先查这份清单；被外键引用的表用前置 SQL 先重建引用方（第一轮 `retired.drop.v5` 的做法）。
- 本轮不改三份升级脚本（设计稿 2.4）。

## 八、改动 MCP 节点或指令正文后的固定清单

与第一轮相同（实施日志附录「After adding/removing/renaming any MCP Role, Skill or Tool」有每一步的具体文件和当时的数值）：

1. `oc_app/bootstrap/runtime_instruction_reviews.py` 的 `_PINS` 与 `_NAVIGATION`；Architecture 一侧在 `oc_app/architecture/instruction_reviews.py`。
2. `PYTHONPATH=. .venv/bin/python tools/architecture/generate_graph_seed.py --write`。
3. `PYTHONPATH=. .venv/bin/python tools/architecture/generate_mcp_role_map.py`。
4. `PYTHONPATH=. .venv/bin/python tools/distribution/compile_capability_manifest.py`。
5. `tools/architecture/contracts/oc_app/capabilities.yaml`（含 `expected_tool_count`）及 `dependencies.yaml`、`facts.yaml`。
6. `tools/verification/deployment_contract/wire-baseline.json`（手工增删，P18 统一清理）。
7. 写死计数的测试：`test_runtime_instruction_reviews*.py`（含 `NEW_FIXTURE_IDS`）、`test_graph_managed.py`、`check_routing_surface.py`、
   `check_mcp_presentation.py`、`check_application_root.py`、`check_single_facade_host.py`（`HUMAN_ROUTES` 条数）、
   `oc_app/tests/fixtures/runtime-authored-inventory.json`。
8. 已有实例：被删的种子节点由 `graph_admin compatibility` 自动报告为 `core_nodes_retired`，不需要代码。
9. 迁移：`oc_app/bootstrap/retired_schemas.py` 的 `RETIRED_DROPS` 追加；`storage/storage-ops/selftest_relational.py`、
   `selftest_oc_owned_preflight.py`、`selftest_transactions.py`、`oc_app/tests/test_work_objectdb_store.py` 的计数；
   `storage/core/oc-owned-resources.json` 删对应行。
10. 删页面：`frontend-core/src/{surface,route}.ts`、`frontend/web/surfaces.yaml`、`frontend/web/migration/{route-fixtures.json,action-inventory.yaml}`、
    `frontend/workspace/src/app/handbook.ts`、`frontend/web/ui-contract/core.spec.ts`、`frontend/client/ui-contract/desktop-workspace.spec.ts`、
    `frontend/workspace/tests/app/navigation.test.mjs`；System E2E 用 `check-system-e2e.mjs` 核对。
11. 相关的现行文档（P19 统一收尾，包内只改直接受影响的段落）。

## 九、最终验收（开发机，面向使用者）

1. 匿名访问拿不到任何凭据信息；退出登录后旧会话不能再用，Agent 不受影响。
2. 移除托管电脑后它的凭据确实失效（服务端检查）。
3. Agent 页每个 Agent 显示真实名字；可以单独断开或改名一个 Agent；接入说明在三处一致。
4. 系统页签只有文件、设置、诊断；旧系统地址都能跳到新位置。
5. 项目：同名新建不覆盖；笔记里的建目录、移动、回收、恢复都能用；回收后在历史里找回。
6. 工作：状态词一套；卡住的手动任务能直接完成；加依赖不会造出领不了的任务。
7. 团队：内置与我沉淀的分组正确；成员有 Activity；成员上能「给它沉淀能力」。
8. 自述出现在 系统 › 文件，有历史。
9. 自动化页签（中控、消息、执行、定时）的行为与第二轮之前一致。
10. 后端检查失败集合不超出 B0 基线；前端检查全部通过；规模数字写进交接。

## 十、交给测试机的事项（两轮一起）

开发机没有真实 Agent、真实部署和桌面客户端运行环境。两轮完成后在测试机上做，并记录结果：

1. **第一轮遗留**（第一轮交接第五节）：每个交给 Agent 的动作在 Claude Code 和 Codex 里各执行一次（含第二轮新增的 `team/capture-member`）；
   桌面客户端四个资源页的版式、悬停、复制与直接执行处理；已有实例从旧版本升级（`retired.drop.v2`–`v6`）。
2. **第二轮迁移**：`retired.drop.v7` 及之后的删表、会话撤销表、项目旧字段改写；升级前后持久表行数不变，客户端升级不回退。
3. **连接**：OAuth 接入 → 名册显示真名 → 改名 → 断开后该 Agent 的访问与刷新都失效、其他 Agent 正常；
   退出登录后复制走的会话令牌失效；托管电脑移除后凭据失效（含已安装的旧桌面客户端）；
   `/oc-codex.ps1`、`/oc-mcp.ps1` 跳转后旧启动器仍能更新；连接页第一屏与完成后进入工作区。
4. **认领与身份**：实测认领后 7 天邮箱预授权过期的行为（为延后的 06-F9、08-C2 提供依据）；查一次是否有 `project-git` 的旧沉淀候选（R1-16）。
5. **System E2E**：P18 改写的四条旅程在真实服务上跑通。
6. **`wire-baseline.json`**：用 `sweep.py` 对活服务重新生成。
7. **新旧版本互通**：旧客户端连新服务端（被删接口的页面读取失败是预期的；程序访问页、信息集成页、基础设施页、外部工具页会失败）；
   新客户端连旧服务端（功能区退化）。
8. **手工清理**：主机上 SkillOpt 的定时条目、Agent 机器上的 `OTEL_*` 设置（发布说明已写）。
9. **自动化不变**：中控、消息、执行、定时页在两轮之后与之前一致。

## 十一、风险与未决

| 项 | 说明 |
|---|---|
| 托管小助手按名字调用 Work Tool | P6 改节点前必须查；在用就保留名字 |
| `project_tree_cutover` 是否还在升级流程里 | P4 先查，调用就保留 |
| 会话令牌撤销表 | 新表；校验每次多查一次，按 id 索引 |
| OAuth client 显示名的存放 | 不加列；必须加列时 P12 挪进迁移链 |
| 退出登录与旧令牌 | 无 id 的旧令牌照常有效到过期（最多 12 小时） |
| B2 与 B4 并行的合并点 | `services.py`、`leases.py`、动作计数；后合入的一方重跑检查 |
| 持久表规则限制的清理 | `work_board`、`project_member`、`oc_team_record` 退役行、`area`/`goal`/`focus` 要等改升级脚本并在测试机验证后另开一轮 |
| 延后的连接项 | 06-F1、06-F9、08-C2 改 ADR 0162 的授权模型，测试机结果出来后再定 |
