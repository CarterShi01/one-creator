# 数据 + 动作：第二轮（由内而外）设计

> 状态：已实施（见下方「实施结果」）。设计日期：2026-11-22。基线：master `061b1cc62`（第一轮合并提交 `131dce511` 之后只多两个文档提交）。
> 输入：[第二轮待办](data-action-round2-backlog.md)（已定结论 1.4、范围 1.4a、重点第十一节）；
> 第二轮第一步的四份核实结果（项目与工作、团队与 Agent、连接与身份、系统与前端，均为只读核实、未运行服务）；
> [第一轮设计稿](data-action-outside-in-design.md)（含「实施后的更正」）、[第一轮交接](data-action-round1-handoff.md)、
> [第一轮实施日志](data-action-round1-log.md)、[ADR 0167](../adr/0167-data-and-actions-are-the-one-abstraction.md)。
> 实施步骤见[第二轮实施计划](data-action-round2-implementation-plan.md)。
> 下文的「编号」沿用待办与核实结果的编号；核实时新发现的条目加文件前缀以免重号：
> `PW-N*`（项目与工作）、`TA-N*`（团队与 Agent）、`CN-N*`（连接与身份）、`SF-N*`（系统与前端）。

## 实施结果（2026-11-22）

第二轮已在分支 `feat/data-action-round2` 上实施完（P1–P20，未推送、未合入 master）。各包提交、规模实际值和测试机清单见
[第二轮交接](data-action-round2-handoff.md)；逐包记录见[实施日志](data-action-round2-log.md)；决策见
[ADR 0168](../adr/0168-agents-connect-by-oauth-and-oc-calls-no-model.md)。本稿正文保留为实施前的设计，下面是与正文不一样的地方。

**规模（第十二节的实际值）**：Runtime MCP 节点 273 → 256（67 / 76 / 113，与估计相同）；`HUMAN_ROUTES` 94 → 78（估 79）；
迁移 44 → 49；表 57 → 51（含迁移账本）；动作 44 → 48（27 + 21，全部可用）；界面登记 19 → 16（估约 15：删了信息集成、基础设施、工作 › 项目自动化三个；外部工具原本是页内页签，不是界面登记）。

**第三至十节：全部做了，以下各行与「做法」不同或只做了一部分**

| 编号 | 实际 |
|---|---|
| 01-5 | 输入路径统一（`notes/a.md`、`projects/<slug>/...`、`project://<slug>/context/...` 都接受），返回的 ref 仍是 `project://<slug>/context/...`：MCP Tool、Agent 与沉淀都读这种写法 |
| 01-8 | 另修：etag 不符原来返回 503，现在是 409（`ContextConflict`）；任务上下文的写入保持覆盖语义 |
| 01-9 | 没有接空间历史时（只在测试里）回收就是删除 |
| 01-13 | `catalog.py` 整个删除：`configure_team_view` 除校验器外没有读者，`services.py` 少了两行 |
| 02-5 | `idempotency_key` 仍接受（新建任务表单要发它）；`hand_ref`、`host_selector` 也一并拒收；所有 `_` 开头的字段一律拒收 |
| 02-22 | 不加列：来源写进已有的 `author` 字段（`<principal>\x1f<Agent 标签>`），读出拆成 `author` 与 `via`；「Activity 显示来源」落在任务的补充说明时间线上（空间历史里没有评论） |
| R1-4 | 按钮标题是「换到当前版本」（目录限制标题不超过 8 个字） |
| 03-5.3-6 | 保留 `ExpertNetProfileCatalog`（图导入在用）；四个 expertcompose 检查随功能删除 |
| 03-5.5-9 | 成员集合只读名册；打开一个成员仍读团队树（正文与能力不在名册里） |
| R1-S6-3 | 团队变更通知仍覆盖整个团队（一个红点跨成员）；更早的、不带成员的提交仍算整个团队 |
| 05-F6 | `SourceSelector` 的 `session_ref`、`agent_ref` 留作只能为空的字段，旧运行记录仍能读出 |
| 06-F2 | `POST /v1/account/hands` 没删：托管小助手的配对（`autopilot/oc_autopilot/pairing.py`）和可选命令行 `distribution/client/mcp_registration.py` 还在调 |
| 06-F7 | 新增 `GET /v1/distribution/setup`（登录后，同一份合同）：桌面客户端只能走 `/v1/`。自动化的 `agentApi.autopilotSetup` 仍读 `/api/setup`，在桌面客户端里得到空（本轮之前就如此，属自动化，未改） |
| 06-F29 | 只删了会话令牌 v1 与 `oc-cockpit-panel`。`OC_AUTHORIZATION_ENFORCED=0` 测试模式与 `EnvironmentTokenVerifier` 保留：生产总是强制，但还有子进程测试在用；四个已改为强制（`check_mcp_oauth_http`、`check_resident_surface`、`check_actions`、Hermes `test_report_delivery`），`check_single_facade_host`、`check_runtime_http`、`check_application_root`、`check_distribution_facade` 仍是 0（改强制要为每个测试主机准备账号与授权）；System E2E 栈把它当托管凭据的认证适配器 |
| 08-D5 | 「进入工作区」没有接上，而是删除：工作区在准备好之前进不去，客户端在引导完成后自动进入 |
| 08-D8 | 已接上 `useSeen("system", …)`，但目前没有 `system` 的 update 类消息，暂时清不掉任何东西 |
| 08-D10 | 未改（另记）：推送标题与 `sw.js` 缺省标题（自动化）、安装包作者元数据 `One Creator`（签名证书 CN）、两个内置成员的固定正文、`distribution/render/renderer.py` 作者、Architecture 的一条角色描述、测试夹具里叫 One Creator 的项目 |
| 08-A6 | **延后**：两套更新界面背后是两个更新器（`lib/mac-updater.cjs` 与 `lib/updater.cjs`，后者在 Mac 上为空），去掉 `oc:update` 会拿掉 Mac 唯一的更新路径；要先合并更新器并在 Mac 真机验证 |
| SF-N1 | 另记：`cli-proxy-api` 路由部署单元（8317 端口）没删——Hermes 的定时与对话编排把它当模型地址，Hermes 定时喂自动化 › 定时 |
| 05-F14、06-F38 | `modules/operations` 的 `messages.py`（`OperationsMessages`）留下，除自身检查外没有调用方，属自动化范围；`oc_app/hosts/dmz_proxy` 失去了网关这个使用方，留着 |
| SF-N9 | `oc_app/runtime/compose.yaml`、`ops/compose/stack.yml` 仍被 `ops/` 的 Docker 核心机链路使用，没删 |
| 07-4 等 | 前端 `AuthorityReadSet.infra` 与 `experience.ts` 的 `infra` 字段还在（恒为空），留给下一次死代码清理 |

**范围外的连带修改（设计 2.3 允许）**：托管电脑凭据吊销在服务端兼容 `hand/<label>`；工作租约换用 `_calling_credential`；
`selftest_transactions` 里一处遗留的 `ingress=` 参数；`test_graph_team` 成员数 39 → 38（第一轮起就不对，因为该模块没有被真正运行）。

**留到以后（自动化那一轮或真机）**

- 延后、需要真机：06-F1、06-F9、08-C2（改 ADR 0162 授权模型；先在测试机实测认领后 7 天预授权过期）；08-A6（更新器合并，要 Mac）；R1-16（查测试机上的 `project-git` 旧行）。
- 自动化那一轮：`_automation_actor` 仍调 `_credential_facts`（TA-N8，换掉后删 `_credential_facts`）；托管电脑「移除机器」时由服务端吊销凭据、客户端不再吞错误（CN-N5；本轮服务端已兼容旧调用写法，吊销已生效）；`POST /v1/account/hands` 随托管配对一起改；`autopilotSetup` 读 `/v1/distribution/setup`；11.1 节各项。
- 测试模式：上面四个子进程测试改为强制授权后，删 `OC_AUTHORIZATION_ENFORCED=0` 分支与 `EnvironmentTokenVerifier`。
- 持久表：`work_board`、`project_member`、`oc_team_record` 退役行、`area`/`goal`/`focus` 要先改三份客户端升级脚本并在测试机验证。
- 部署：`cli-proxy-api`、`dmz_proxy`、`ops/` 的 Docker 核心机链路（SF-N9）。

## 一、结论先行

1. **第二轮只做「收口」，不引入新抽象。** 数据 + 动作（ADR 0167）仍是唯一抽象；本轮新出现的页面操作
   （项目暂停/恢复、任务「换到成员的当前版本」、Agent「断开」「改名」、成员上的「沉淀能力」）一律登记成动作。
2. **先修安全问题和已确认的缺陷。** 匿名的 `/admission` 泄露凭据哈希，第一个包就删；托管电脑凭据吊销 404 在服务端兼容；
   Agent 名册显示 client id 只换工作租约那一处调用；Tool 查别人会话代数不查权限、退出登录不让会话失效，一并修。
3. **OC 自己没有模型，这条落到代码。** 信息事件 `enrich` 调 OC 自配的视觉大模型，删掉这条调用路径（提取器及其配置）；
   信息事件管线其余部分属自动化，不动。
4. **「外部连接」上报整类删除。** Agent 连着什么已写进自述（`agent/inventory`），`resident/connections` 的节点、路由、
   上报种类、系统 › 信息集成页和手机 Agent 页签一起删；Provider、定时定义与运行的上报保留（喂自动化 › 定时）。
5. **Agent 只走 OAuth。** 页面不再给 Agent 签发 `hand` 凭据，「程序访问」并进 Agent › 接入新 Agent；
   接入说明只有服务端 `/api/setup` 一个来源；可以按 OAuth client 单独断开和改名。托管电脑仍用 `hand`（属自动化）。
6. **项目文件一套规则。** 不带 etag 只新建、覆盖必须带 etag；回收并进空间历史；可编辑目录只在服务端定义一处。
7. **工作、团队、Agent 的后端遗留按核实建议清掉**：退役字段、重复读法、死代码、旧称谓、坏引用；
   团队成员带来源字段，团队页只读一份名册；自述进 系统 › 文件，有历史。
8. **系统页签收成三项：文件、设置、诊断。** 基础设施、外部工具、信息集成三页连同后端删除；地址从 `v=onboarding` 改为 `v=system`，旧地址跳转。
9. **不动的东西照旧不动**：自动化页签及其后端、多成员体系（只修其中真缺陷）、桌面客户端持久表（不删表、不删行）。
   连接里改授权模型的两项（认领与允许这台电脑合一、认领时绑定身份）延后，需要真机。
10. **规模（粗估）**：Runtime MCP 节点 273 → 约 256；通用 HTTP 路由 94 → 约 79；表 57 → 约 51；第二轮之后两轮一起上测试机。

## 二、范围与规则

### 2.1 范围（产品负责人 2026-11-22 定）

| | 内容 |
|---|---|
| 做 | 项目、工作、团队、Agent 的后端遗留；连接与身份（多成员除外）；系统与外壳；前端通用；文档 |
| 不做 | 自动化一级页签及其后端：中控（router）、消息、执行（含托管小助手）、定时、给消息供料的信息事件管线 |
| 不做 | 多成员体系：授权表、成员、邀请、权限路由、成员页。保留给未来；其中的真缺陷可以修 |
| 不碰（代码） | 桌面客户端持久表：`area`、`focus`、`goal`、`message`、`notification_subscription`、`oc_account_identity`、`oc_account_user`、`oc_scope_membership`、`oc_team_authority`、`oc_team_record`、`oc_tenant`、`project`、`project_member`、`record`、`work_board`、`work_task`、`work_task_comment`、`work_task_dependency`。不删表、不删行；只改不减行数的写入（`UPDATE`、加字段）允许，但要在包里写明 |
| 验证 | 第二轮不做真机测试；两轮完成后一起在测试机上验证（实施计划第十节） |

### 2.2 不变的规则

1. OC 没有模型，也从不触发 Agent。动作由 Agent 经 OC 的 MCP 执行。
2. 会话只存概括和提炼出的资料。
3. 内置团队成员保留。
4. 数据 + 动作是唯一抽象：新的页面操作是登记的动作（直接执行的写 `command`，交给 Agent 的写过程文档）。
5. 删表只追加迁移；删 MCP 节点走固定清单（实施计划第八节）。

### 2.3 协调者对灰色地带的决定（写明理由）

| # | 决定 | 理由 |
|---|---|---|
| 1 | 托管电脑凭据吊销 404（05-F2 / 06-F4 / 08-B1）在服务端修：`DELETE /v1/account/hands/` 接受 `hand/<label>` 写法（去掉前缀再吊销）。不改自动化前端，也不改桌面托管调用 | 两个调用点都在自动化 › 执行；改服务端不碰自动化代码，还能修好已经装在用户电脑上的旧客户端 |
| 2 | `_credential_facts` 恒空（R1-1）：只把工作租约的调用换成 `_calling_credential`，Agent 名册恢复；`_automation_actor` 不动，记录为自动化那一轮的事 | 名册在本轮范围；中控认出调用方会改变自动化行为，属自动化。代价是同一调用方在两处被认成两样，直到自动化那一轮 |
| 3 | 信息事件 `enrich` 调大模型（SF-N1）：只删这条调用路径（`material_extractor`、端口、配置、`enrich` 的服务方法、路由和 Tool）；阶段值 `enriched` 留在状态表里，旧数据可读 | 违反「OC 没有模型」；管线其余部分给消息供料，属自动化 |
| 4 | 常驻上报的「外部连接」一类删除：系统 › 信息集成页、手机 Agent 页签的连接显示、`resident/connections` 节点与路由、上报种类 `connection`。Provider、定时定义与运行的上报保留 | 自述已承载「连着什么」；默认安装里这几页恒空。Provider 等三类喂自动化 › 定时 |
| 5 | 套餐（06-F35）、账号安全回执（06-F34）只记录，不改 | 一个是商业决定，一个的读处在多成员的成员页 |
| 6 | 连接流程：去重和修缺陷（详见第七节）；不做「认领 + 允许这台电脑」合一（08-C2）和认领时绑定身份（06-F9），也不做设备与 Agent 共用一个同意页（06-F1） | 这三项改 ADR 0162 的授权模型，必须真机验证 |
| 7 | 安全优先：第一个包删匿名 `/admission`（06-F27），修会话代数 Tool 的权限（06-F19）和退出登录（06-F37）。退出登录选「会话令牌带 id + 撤销表」，不选「代数 +1」 | 代数 +1 会把这个人的所有 Agent 一起踢掉 |
| 8 | 其余按核实建议；核实写「待定」的，本稿取能消除困惑的最小改动，并写明 | 见各节 |

### 2.4 本稿对「待定」与冲突建议的决定

| 编号 | 核实建议 | 本稿决定 | 理由 |
|---|---|---|---|
| 02-12 | 待定：页面能否改标题和描述 | 不加。标题和描述归 Agent（`work/tidy`、`work/update-task`） | 最小改动；以后要加也是一个直接执行的动作，不恢复旧路由 |
| 06-F34 / 06-F35 | 待定 | 只记录（决定 5） | — |
| 06-F23 | 待定 | 不处理：`area`、`goal`、`focus` 在持久表清单上 | 持久表规则 |
| R1-3、02-3、R1-8、01-2 的 `project_member` | 删表、改客户端升级脚本 | 不处理。本轮不删这些表，也不改三份升级脚本 | 持久表在本轮「不碰」之列；改升级脚本只为以后删表，要等测试机验证升级流程后另开一轮 |
| R1-16 | 删 `project-git` 取值（先在测试机查旧行） | 延后 | 前提是查测试机数据；本轮不上真机。现状无害：旧行可读、批准时要求重新提出 |
| 06-F24 | 删导入器与 `oc_authorization_import` | 不处理 | 表在授权模块里，属保留的多成员体系；留着无害 |
| 08-B6 | 成员两项随多成员删除 | 改为修：「停用成员」「移除项目成员」加二次确认 | 多成员保留；不可撤回的写入没有确认是真缺陷 |
| 04-11、04-12 | 整条信息事件管线删除 | 只删 `enrich` 的模型调用（决定 3）；其余不动 | 管线给消息供料，属自动化 |
| 04-13 | 只删页面，后端留 | 页面与「外部连接」后端一起删（决定 4） | 决定 4 |
| 04-18 | 只改前端查询键命名 | 不处理 | 改键名要动自动化 › 定时页的代码 |
| 08-C3 | OAuth 同意后自动登记，或加复制按钮 | 加复制按钮；登记前的名册用 OAuth 注册时的 client 名作显示名 | 自动登记要替 Agent 猜种类、机器和项目，第一轮已定「不知道的显示为未知，不猜」 |
| R1-S6-2 | 并进「沉淀能力」，成员对象上加入口 | 登记一个对象级动作 `team/capture-member`「给它沉淀能力」 | 一条声明只有一个作用位置（ADR 0167）；不新增 `team/add-skill` |
| 02-17 | 「谁来做」收成一套，`assignee`、`hand` 迁移改写 | 只删无读者的 `requires_default_execution`；`assignee`、`hand` 与托管的 `machine` + `agent` 不动 | `hand` 与托管派发有关，属自动化；改写 `work_task` 行风险大，留到自动化那一轮一起收 |
| 02-11 | 读法收成「列表 + 单个 + 依赖图」 | 服务内部合并（`ready_tasks` 并进 `list_tasks` 的过滤）；MCP Tool 名先查托管小助手是否在用，在用的保留名字只改实现 | 托管小助手属自动化，不能让它断 |
| 01-15 | 迁移改写老行后删兼容层 | 照做，迁移只 `UPDATE`，不删行；`project` 是持久表，包里写明行数不变 | 不减行数的写入在规则内 |
| 07-14、08-A9、08-A5、R1-20 | 手机端 | 不处理 | 手机做到什么程度没有定 |

## 三、项目

| 条目（编号） | 现状 | 决定 | 做法 |
|---|---|---|---|
| 01-2 | `project_member` 无读写但在持久表清单；`project_automation_policy` 已由 `retired.drop.v1` 删表；`project_tree_cutover` 只被一次性迁移命令读写 | 删（部分） | 删迁移命令 `project_tree_cutover`（`oc_app/bootstrap/project_tree_cutover.py`、`oc_app/hosts/cli/project_tree_cutover.py`）和表 `project_tree_cutover`（追加删除迁移）。前提：升级流程不调用它（查 `deployment/`、`distribution/`）；若调用则保留并报告。`project_member` 不动（持久表）；`project_automation_policy` 不动（基线） |
| 01-3 | `documents.py`、`resources.py` 只被懒加载导出；`navigation_producer` 等三项只测试用；`_replace` 无调用 | 删 | 删死代码及其测试用法 |
| 01-4 | `POST /v1/projects`、`POST /v1/project-knowledge/promotions`、`POST /v1/project-resources/ingest-adr` 无前端调用 | 删 | 三条路由删除；前端 `work.ts` 里 `ingest-adr` 的封装删除；`exposure` 参数随 `POST /v1/projects` 消失 |
| 01-5 | 项目文件三条读路径、两种名字（Context / Resource）、两种路径写法 | 并 | 内部统一叫 Resource（`list_context` 等改名，删「短期兼容名」注释）；项目页只走 `/v1/project-resources/*`，空间直读只留给 系统 › 文件和导出；对外路径统一为空间写法 `projects/<slug>/...`，删前端互转 |
| 01-6、PW-N5 | 暂停/恢复有接口没按钮；`organize.md` 说「OC 的工具不能删除」 | 修 | 登记直接执行的动作 `project.pause`、`project.resume`（对象级，Organize 组），前端处理表注册；`organize.md` 改指路到项目页的「移动」「回收」，写明移动和回收只归页面 |
| 01-8、PW-N2 | 文本写入不带 etag 时静默覆盖；「新建一页」不带 etag | 修 | 服务端：不带 etag 一律只新建（与上传一致），覆盖必须带 etag；页面收到冲突时提示「同名页已存在，换个名字」 |
| 01-9、01-19 | 回收有项目回收站与空间历史两套；回收回执 3 态 | 并 | 只留空间历史：回收即删除并进历史，页面「恢复」改走历史；删 `.oc-meta/trash` 回执、配额计入和回执状态机；确认文案只提一处 |
| 01-10、07-1 | 可编辑目录四处定义，查询层只放行 `resources/` | 修 | 以服务端为准（`notes`、`resources`，空间 `paths.py` 一处）；删前端 `WRITABLE_ROOTS` 与查询层路径校验，交服务端判断 |
| 01-11 | 文件改动的 `_emit` / `audit` 路径永不接 | 删 | 删 `_emit` 与 `audit` 参数；Activity 用变更通知和文件历史 |
| 01-12 | 导入预览只在内存，已有项目的 `project.md` 不更新，跳过 `work/` | 修 | 只改说明：导入结果写明「已有项目的卡片不改、任务不导入、预览 30 分钟内有效」 |
| 01-13 | 仓库里有作者个人的 16 个项目 YAML | 删 | 删 `declarations/data/` 下的个人 YAML 与 `labels.yaml`、`declaration_validator.py`、`tools/project/validate_declarations.py`；`catalog.py` 只留 `configure_team_view` 需要的部分 |
| 01-14 | 前端固定读 `focus` 项目的代码已不发请求 | 删 | 删 `assemble.ts` 与 `project.ts` 里的 `focus` 读取 |
| 01-15 | 每次读项目处理七个旧字段 | 删 | 追加一条迁移，把 `project` 行的旧字段一次性改写到 `types` 等现字段（只 `UPDATE`，行数不变），再删读路径上的兼容层 |
| 01-16 | `principal://founder`、`TODO(founder)`、`founder-required`、「Founder-only」 | 修 | 默认负责人为当前用户；描述默认留空；策略名与 Tool 说明去掉 founder 称谓。消息文案「Task 知识等待确认」属自动化，不改 |
| 01-17 | `ingest-adr` 是开发者专用 | 删 | 删 Tool、服务方法、Y-statement 解析、路由 |
| 01-18 | `QueryController` 把无权限映射成 404 | 修 | 改成 403（与 02-15 同一处） |
| 07-11 | 项目列表假分页 | 修 | 去掉分页，一次读完 |
| 07-12、PW-N3 | 概况「就绪」= 就绪 + 待办，且只数 Root 任务 | 修 | 请求带 `level=all`；标签用第 4 节的统一状态词，「可以开始」与「待办」分开显示 |
| PW-N1 | 归档不可撤回、资料变只读，确认框没说 | 修 | 确认框写明「归档后不能撤回，资料变为只读」（不加取消归档） |
| PW-N6 | 存储清单里 `project` / `project_member` 的读者写错 | 修 | 改 `storage/core/oc-owned-resources.json` 的 `readers`，与代码一致 |

## 四、工作

| 条目（编号） | 现状 | 决定 | 做法 |
|---|---|---|---|
| 02-4 | `lane_ref`、`hand_ref`、`host_selector` 每次写空串 | 删 | 从签名、元数据写入和投影白名单删除；已存的空串不清理 |
| 02-5 | HTTP 建任务能传内部参数 | 修 | 通用路由对 `create_task` 等写接口加入参白名单（`_publish_materials`、`plan_receipt_ref`、`lane_ref`、`idempotency_key` 不收） |
| 02-7 | 卡住的任务标完成报「依赖没完成」 | 修 | 手动任务从卡住直接完成；自动任务仍由 Agent 提交；报错区分「依赖未完成」和「当前状态不能直接完成」 |
| 02-9 | 人关任务时租约不结束 | 修 | 任务完成或归档时结束未结租约，记租约事件 |
| 02-10 | 标只读的 `dispatch-status`、`task-lease` 会写 | 修 | 到期收回与未领提醒挪到写入路径（领取、提交、续期）；两个 Tool 真正只读 |
| 02-11 | 任务七种读法 | 并 | 服务内部收成「列表（可过滤，含可以开始）+ 单个 + 依赖图」；`ready_tasks` 并进 `list_tasks`；看板、依赖图、上下文整包仍只给页面。MCP Tool 改名或删除前先查托管小助手（`autopilot/`、`frontend/client/host/`）是否引用 |
| 02-14 | `/v1/work/context` 默认只读 500 字节 | 修 | 给 `/context` 单独默认 262144，与 MCP 一致 |
| 02-15 | 无权限错误码不一致 | 修 | 随 01-18 |
| 02-16 | 普通与 Root 两套执行角色各挂 5 个上下文 Tool | 并 | 5 个 Tool 放在一个共用父角色下，两套执行角色只留说明差异（Tool 节点 10 → 5）。节点路径变化前同样查托管小助手 |
| 02-17 | 「谁来做」四套表达 | 删（部分） | 删无读者的 `requires_default_execution`；`assignee`、`hand`、托管的 `machine` + `agent` 留到自动化那一轮（见 2.4） |
| 02-18 | 任务状态词五套 | 并 | 对用户只一套：待办、可以开始、进行中、卡住、完成、已归档（「可以开始」是派生标记）；看板、依赖图、项目概况、Agent 页统一用这套词。租约内部词表不变 |
| 02-19 | 加一条依赖可能造出领不了的任务 | 修 | `add_dependency` 拒绝会产生 `shared`（无唯一 Root）的边，报错说明原因 |
| 02-21 | Agent 在场记录只增不减 | 修 | 断开 Agent（第七节 06-F3）时一并删除该 client 的在场记录 |
| 02-22 | 评论分不清人写还是 Agent 代写 | 修 | 评论记来源（人 / 哪个 Agent，取自调用凭据）；`work_task_comment` 是持久表，优先放进已有的元数据字段，必须加列时只 `ADD COLUMN`；Activity 显示来源 |
| 02-23 | `tidy.md` 没提自动任务改不了状态；`work/explain` 读不到结果文件 | 修 | 改 `tidy.md`；`work/explain` 的 `uses` 加上 02-16 合并后的读上下文 Tool |
| 02-24 | 规划提交非事务；`brief.md` 小节名不对 | 修 | 小节改名「依赖的任务」；过程文档写明「失败后用同一 digest 重试」 |
| 02-25 | 旧时代用语与坏引用 | 修 | `domain.yaml` 的 `validate_after` 坏引用先改；「Task Sessions」、「automation evidence check」、`SPRITE_ONLINE_SECONDS`、`cockpit://work/dispatch` 改成现在的叫法；`task://lease/` 是消息引用格式（自动化读），不改 |
| 02-26 | 租约事件种类没有校验 | 修 | 写入时校验 `EVENT_KINDS` |
| 02-27 | `plan-receipt`、`task-change-evidence` 两个 Tool 无人引用 | 删 | 删两个 Tool，停写两张表并追加删表迁移（不在持久表清单） |
| 07-9 | 新建任务表单指向不存在的「工作 / 任务派发」 | 修 | 改为「建好后在任务的进展里看到」 |
| R1-4 | `upgrade-profiles` 无调用方，却是清除 `upgrade_required` 的途径 | 并 | 登记直接执行的动作 `work.upgrade-profiles`「换到成员的当前版本」（任务对象，只在派发报 `upgrade_required` 时显示），沿用现有路由 |
| PW-N4 | 页面「补充说明」与 Agent 的 `notes.md` 都叫 notes | 修 | 页面仍叫「补充说明」；代码改名 `addComment` / `TaskCommentPage`，与 `append-notes` 区分 |

## 五、团队

| 条目（编号） | 现状 | 决定 | 做法 |
|---|---|---|---|
| 03-5.1-3、TA-N4 | `/v1/team/draft-graph/review`、`/dispatch`、`/status` 无页面调用 | 删 | 删三条路由；Agent 用的 MCP Tool 保留 |
| 03-5.1-4、TA-N5 | `/v1/graph/status`、`/diff` 只有无人用的前端封装 | 删 | 删前端封装与查询键；后端若 MCP 也不用则一起删 |
| 03-5.1-10、TA-N10 | 成员 `connectors` 输出成 `mcp`、`mcp_grants`，外加恒空 `mcp_bindings` | 修 | `connectors` 保留，页面叫「建议配套的外部工具」；名册输出去掉 `mcp_grants`、`mcp_bindings`（存储里的 `mcp_bindings` 字段不动，托管图元数据要求它） |
| 03-5.2-1、TA-N2 | `TeamCandidatePolicy.body` 默认值必被拒 | 修 | 去掉默认值，`body` 必填 |
| 03-5.2-4 | `list-resources` 说明写 MCP connectors | 修 | 改说明为「Skill 与插件」，connectors 在成员上看 |
| 03-5.2-5 | `create-draft` 的 `project` 默认 `one-creator` | 修 | 去掉默认值，无项目时留空 |
| 03-5.3-6 | ExpertCompose 写入器在服务进程里永不构造 | 删 | 删写入器、服务里的环境变量分支、`TS` 的 `expertcompose` 字段；只留一次性导入要的读取部分 |
| 03-5.4-9 | 角色地图导出只能命令行跑 | 删 | 删 `source_pack.py` 及其检查；需要时移到 `tools/` |
| 03-5.4-10 | Skill `finding-unknowns` 无角色使用 | 删 | 删声明与正文 |
| 03-5.4-11 | 一行别名文件 `filesystem.py` | 删 | 直接导入 `SqlDraftRepository` |
| 03-5.4-12 | 产品源清单有陈旧条目 `oc_app/modules/schedule/**` | 修 | 删这一条 |
| 03-5.5-2、R1-15、TA-N1 | `create_draft` / `submit_draft` 两个入口；`team-construction:` 来源；`capability_material` 无调用方 | 并 | 合成一个入口加 `source` 参数（人建、知识同步两种）；删 `team-construction:`，两处测试种子改用知识同步来源；删 `capability_material` |
| 03-5.5-9、TA-N7、R1-S6-1 | 团队页读三份数据；「我沉淀的」是近似判断 | 并 | 服务端按运行图记录成员来源（种子带入 / 草案新增），名册带出 `origin` 与「培养中」；成员集合页只读 `/v1/team/roster` |
| R1-6 | `team.optimize` 说明过时，只管 `submit_draft` | 并 | 随 03-5.5-2 并进 `team.govern`；从权限目录删去 `team.optimize`（第七节 06-F16 合并目录之后改一处） |
| R1-9 | `windows-vps-operation` 正文让 Agent 进已删子角色 | 修 | 改成「需要的工具由 Agent 自己接入」 |
| R1-S6-2 | 「给它加能力」没登记 | 并 | 新增对象级交给 Agent 的动作 `team/capture-member`「给它沉淀能力」，那句话带成员名，过程同 `team/capture` |
| R1-S6-3 | 成员级 Activity 为空 | 修 | 草案批准时变更通知与空间历史条目带 `profile`，前端据此归到成员 |
| TA-N3 | Team Ops 说明停在「晋升候选」「bindings」 | 修 | 改成：建草案、预览、批准即发布 |
| TA-N12 | `HumanAgentCoIntent` 正文提到 ProjectIntent | 修 | 改掉这个词 |

## 六、Agent

| 条目（编号） | 现状 | 决定 | 做法 |
|---|---|---|---|
| R1-1 | `_credential_facts` 恒空，名册显示 client id | 修（部分） | 工作租约改用 `_calling_credential`（决定 2）；`_automation_actor` 不动 |
| 05-F3、08-A3 | Agent 没有单一身份，「已连接」三四个口径 | 并 | 稳定身份 = OAuth client id；Agent 页名册、Agent 计数、客户端引导的计数都从 `/v1/work/dispatch` 的同一份名单派生（客户端改读它，不再自己数凭据）。中控候选那份属自动化，不改 |
| 05-F6、R1-14 | 知识同步残留字段 | 删 | 删 `request_changes` 选项、`SourceSelector.kind` 的 `session/agent/all`、`overview` 的 `agents`/`sources`/`agent_ref`/`limit`、`one-creator` 默认；`_changed` 改发 `agent`/`project` 域 |
| 05-F9 | 未登记 Agent 种类写死 `mcp` | 修 | 能拿到时用 OAuth 注册的 client 名推出种类，拿不到显示「未知」 |
| 08-C4 | Agent 页「由你提醒 / 托管中」与重复的「去 OC 领任务」 | 修 | 「领任务」一行改用户的话（「有活时你提醒它」/「它自己来领」），说明只留一处；托管开关不动 |
| 08-A4 | 「外部连接」上报三处展示，以后恒空 | 删 | 决定 4：删 `resident/connections` 的 Role、Skill `diagnose-connection`、3 个 Tool、2 条路由、上报种类 `connection`（表的 CHECK 约束不改，旧行留着不读）、`operations` 状态里的连接计数 |
| R1-2、R1-S6-8、TA-N6 | 自述不在 系统 › 文件，没有历史 | 修 | 空间加 `agents` 一块；自述写入走空间的文件历史；`inventory.md` 那句话在此之后成立 |
| TA-N11 | `list_sessions` 只在最近 200 次运行里按 Agent 筛 | 修 | 仓储按 `client_id` 查询 |

## 七、连接与身份

| 条目（编号） | 现状 | 决定 | 做法 |
|---|---|---|---|
| 06-F27 | 匿名 `GET /admission`、`/v1/account/admission` 返回全部凭据哈希与归属 | 删 | 第一个包删除路由、分流和 `credentials` 里的导出函数 |
| 06-F19 | Tool `account-session-epoch` 按任意 `user_id` 读、不查权限 | 修 | 与 HTTP 版一致：查别人要 `account.manage`；成员 Tool 本身保留 |
| 06-F37 | 退出登录只清 Cookie，复制走的令牌 12 小时内有效 | 修 | 会话令牌带 id；退出时把 id 记进撤销表（带到期时间，到期清理），校验时查表。不改账号代数，不踢 Agent |
| 06-F4、08-B1、05-F2 | 吊销托管电脑凭据走 `/v1/account/hands/hand/<label>`，恒 404 | 修 | 决定 1：服务端兼容 `hand/` 前缀。客户端吞错误（`main.cjs`）属自动化，不改 |
| 06-F2 | Agent 凭据 `oauth_mcp` 与永不过期的 `hand` 并存 | 修（部分） | 页面不再给 Agent 签发 `hand`（删「添加程序访问」表单；`POST /v1/account/hands` 若再无调用方一并删）；已有的 `hand` 仍可在合并后的列表里撤销。托管电脑的 `hand` 属自动化 |
| 06-F3、CN-N3、R1-17、08-B2 | 不能单独断开一个 OAuth Agent；「断开」「改名」不可用；指路到不存在的「成员与凭证」 | 修 | 新增「按 OAuth client 断开」：作废该 client 的全部访问令牌与刷新令牌、置 client `revoked`，复用 `oauth.revoke_token` 的连带逻辑；「改名」写 client 的显示名。`agent.disconnect`、`agent.rename` 改为可用；未登记 Agent 详情那句话换成「断开」按钮 |
| 06-F5 | 同意页承诺可在「账号与安全」撤销这台电脑，没有界面 | 修 | 合并后的连接列表里列出本人的设备会话（`app_session`），给撤销按钮；同意页文案指向它 |
| 06-F6 | 「其他程序」发 `engine: "other"` 必然失败 | 删 | 随 06-F2 删表单 |
| 06-F7、08-A2 | 接入说明两到四个来源 | 并 | `/api/setup` 是唯一来源（含各 Agent 的命令与那句话）；工作台 Agent › 接入新 Agent、客户端连接页、网页设备设置页只渲染；去掉 `/api/setup` 里已声明不需要的备用字段 |
| 06-F8 | `/oc-codex.ps1`、`/oc-mcp.ps1` 无外部调用方 | 并 | 两个地址改成跳转到 `oc.ps1?agent=codex|mcp`（已发出的启动器回拉时仍可用），文案只写 `oc.ps1`；`/v1/bootstrap/*` 别名同样处理 |
| 06-F10、08-D11 | 验证页地址默认值、连接页、本地版地址页写死官方站域名 | 修 | 官方站地址由服务端给（已有部署配置），验证页默认由请求 origin 推出 `/link`；前端删写死的常量 |
| 06-F16 | 权限目录两份，MCP 与 HTTP 读到的不同 | 并 | 只留 Authorization 版；Account 版删除，MCP Tool `permission-catalog` 与 HTTP 都读它（多成员内部缺陷） |
| 06-F17 | 权限存两处，展示读旧列 | 并 | 展示一律读 `oc_capability_assignment`；旧列停写停读（列不删） |
| 06-F18、TA-N13 | `schedule.manage`、`automation.manage`、`runtime.workbench`、`runtime.infrastructure` 没有任何代码检查；`runtime.infrastructure` 说明写执行工作区 | 修 | 从权限目录删去这四项（已存的分配行不删，只是不再显示）；成员页勾选不再出现无效开关 |
| 06-F20 | 会话 TTL 读取函数两份 | 并 | `account.py` 从 `session_tokens` 导入，删 `account_session_config.py` |
| 06-F22 | 4 张退役表无运行时读者 | 删 | `RETIRED_DROPS` 追加一条删这 4 张表（不在持久表清单） |
| 06-F25 | `oc_app/http_api/oidc/` 只剩编译缓存 | 删 | 开发机本地删目录，不进提交 |
| 06-F26 | 旧 Panel 登录交接路由与密钥 | 删 | 删 `POST /v1/account/identity-session`、`identity_assertion.py`、密钥生成与注入 |
| 06-F28 | 一批无调用方的签发/读路由 | 删 | 删 `POST /v1/bootstrap/sessions`、`POST /v1/account/architecture-credentials`、`GET /v1/account/projects`、`GET /v1/account/session-epoch`、`POST /v1/distribution/receipts`；`/v1/operations/*` 三条随 06-F38 删。保留 `GET /v1/account/accounts/permissions`（多成员）和 `GET /v1/plan`（决定 5） |
| 06-F29 | 旧令牌与模式兼容 | 删 | 删会话令牌 v1、`OC_AUTHORIZATION_ENFORCED=0` 分支、`EnvironmentTokenVerifier`、`oc-cockpit-panel`；删前确认原生部署总是设 `OC_AUTHORIZATION_ENFORCED=1` |
| 06-F30 | 账号适配层迁移残留 | 删 | 删 `USERS_FILE`、`PLATFORM_DIR`、`permission_migration_report`、`permissions-migration` 子命令、`configure_project_api`、`file_lock`、`selected`、`register_digest`/`register_provisioned`、`reconcile_legacy` 与 `tools/migration/reconcile_account_admission.py`、`adapters/migration.py`；`projects`/`migrated` 两列留着只停写 |
| 06-F31 | `Identifier`、`Revision` 无使用者 | 删 | 删定义与再导出 |
| 06-F33 | 凭据 `last_seen` 从不写入 | 修 | `verify` 成功时按节流（5 分钟一次）写入；Agent 页「最近调用」与连接列表「最近使用」因此有值 |
| 06-F36、CN-N4 | 凭据与刷新令牌只增不删；每请求整表读、owner 读两次 | 修 | 按哈希查一行、去掉重复读取；定期清理已撤销且过期的凭据与刷新令牌行（两张表不在持久表清单） |
| 06-F39 | `setup_guide` 接口多一个参数；分发回执只收两种目标 | 修 | 接口声明对齐实现；`TARGETS` 随分发回执路由删除 |
| 08-C1 | 连接页第一屏两次分叉 | 修 | 不改授权模型：按本机是否已有本地实例决定先显示哪条路，另一条收成一个链接 |
| 08-C3 | 未登记 Agent 要手打一句没有复制按钮的话 | 修 | 加复制按钮；登记前显示名用 OAuth client 名（见 2.4） |
| 08-C6 | 外部程序连上 OC 的机制界面上四种名字 | 并 | 「接入」与「程序访问」并成 Agent › 接入新 Agent 一处（说明 + 已允许的 Agent 与设备 + 断开/撤销）；网页「允许连接这台机器？」只是同意步骤，文案统一；托管那一处属自动化 |
| 08-C8 | 连接页引导完成后变成堆满东西的设置页 | 并 | Agent 面板只留工作区 Agent 页；卸载、更新、诊断只留客户端设置；连接页完成后直接进工作区 |
| 08-D5 | `finish` 阶段「进入工作区」恒不可点 | 修 | 接上 `enterWorkspace` |
| R1-S6-7 | 「Agent 与连接」旧名 | 修 | 改成「Agent」 |
| CN-N1 | 程序访问页列出所有种类凭据，非 `hand` 的撤销 404 | 修 | 合并后的列表按种类分组：OAuth Agent 按 client 合并一行（走按 client 断开），设备会话、旧 `hand` 走 `DELETE /v1/account/credentials/{kind}/{label}`；`bootstrap`、`client` 等内部种类不列 |
| CN-N2 | 撤销提示「网关最多 60 秒」 | 修 | 改成「撤销立即生效」 |

## 八、系统与外壳

| 条目（编号） | 现状 | 决定 | 做法 |
|---|---|---|---|
| SF-N1、04-11、04-12 | 信息事件 `enrich` 调 OC 自配的大模型；其余管线与 8 条 `/v1/information/*` 路由无前端调用 | 删（部分） | 决定 3：删 `material_extractor.py`、端口、`ContentIngressApplication`、`services.py` 里的接线、`POST /v1/information/enrich`、Tool `information/enrich-event`、拓扑里的 `content-enrichment`、`check_information_enrichment`。其余 7 条路由、6 个 Tool 中的另外 5 个、三张表属自动化，不动 |
| 04-13、SF-N7 | 系统 › 信息集成读常驻上报，恒空，文案提「Team agentgateway」 | 删 | 决定 4：删页面、`information.queries.ts` 的这条查询键、导航项 |
| 08-D4 | 手机「兼容返回」只有读取方；`/m/chat` 渲染常驻上报连接页 | 删 | 删 `mobile-compat.ts`、`mobile-context.tsx` 的死代码与读取；手机 Agent 页签只显示连接上报，随决定 4 删除整个页签，`/m/chat` 跳到 `/m` |
| 05-F14 | 研发自己的机器声明、3 个 Tool、校验路由 | 删 | 删 `substrate/machines/` 声明、`infrastructure` 根与 `machines` 角色及 3 个 Tool、`GET /v1/infrastructure/machines/validate`、系统 › 基础设施页 |
| 06-F38 | Operations 三件套描述研发团队的机器，目录恒 `unknown` | 删 | 删 `modules/operations` 的声明与健康投影、`/v1/operations/*` 四条路由、`assemble.ts` 的 `infra` 读取 |
| R1-12、SF-N8 | 系统 › 外部工具恒空，后端恒 `count: 0`，夹具模拟已删绑定 | 删 | 删页内页签、`agent_gateway` 连接器、`/v1/system/external-tools`、夹具；手册里那句一起删 |
| R1-7、03-5.4-6、03-5.3-1、TA-N9 | 部署层的网关变量、令牌准备脚本、`tool_access` 目录、运营声明里的网关单元 | 删 | 删 `OC_GATEWAY_URL/TOKEN`、`provision_external_tools.py`、`substrate/tool_access/`（网关与 github、lark、playwright）、`owners.yaml` 两行、`deployed_units.yaml` 的网关与提供方单元、`_GATEWAY_CONFIG`、`check_product_topology` 的断言；重新生成 `.gen/ops/core/*.json` |
| 08-C7 | 系统页签是内部视角，URL 叫 `onboarding` | 删 / 并 | 系统收成三项：文件、设置（成员与权限、访问地址、版本更新）、诊断（健康、架构）；地址改 `v=system`，`v=onboarding` 各旧地址跳到最近的新位置；「程序访问」已并进 Agent（第七节） |
| 08-D8 | 系统红点没有页面会清 | 修 | 打开系统页签时调用 `useSeen("system", …)`；自动化那半边不动 |
| 08-D3 | 导航按组件过滤空转 | 删 | 删 `enabledComponents`、过滤和各节点的 `component` 字段 |
| 08-A7 | 侧栏子项与页内页签重复 | 并 | Agent、工作的侧栏只列一级；自动化的 4 项不动 |
| 08-D6、SF-N10 | 客户端命令面板只是再导出；`@frontend/client` 包入口没有导入方 | 删 | 删两文件和路径别名 |
| 08-D7 | 「重新读取」与「刷新」做同一件事 | 并 | 留 `app.refresh` |
| 08-D10、SF-N2 | 产品名三种写法（ContextOctopus、OC、One Creator），服务端也有 | 修 | 用户可见的名字统一为 `PRODUCT_NAME`（全称）与「OC」（简称），去掉「One Creator」：前端、OAuth 同意页标题、MCP 资源名。推送标题与 `sw.js` 缺省标题属自动化（推送），记录不改 |
| 08-A6 | 应用更新两个界面、两条原生通道 | 并 | 只留桌面设置里一处和 `oc:desktop` 一条通道；连接页与命令「检查更新…」链过去 |
| 08-A8 | 账户入口四处、两个名字 | 并 | 统一叫「账户与设置」；「从我的账户选择」是连接流程里的步骤，文案不改 |
| 08-B6 | 「停用成员」「移除项目成员」无二次确认；「暂停全部派发」同 | 修 | 成员两项加确认（多成员内的真缺陷）；「暂停全部派发」属自动化，不动 |

## 九、前端通用

| 条目（编号） | 现状 | 决定 | 做法 |
|---|---|---|---|
| 07-4、SF-N3、08-D2 | 走不到的 `ProjectDirectory` 分支；无使用方的 `graphStatus/graphHistory/graphDiff`、`probeQueries.health`；`messageQueries`、`hubQueries.taskOrigin`、`hubApi.definition` 无使用方 | 删（部分） | 删前者及 `query/keys.ts` 对应键；后三项属自动化，不动 |
| 07-5 | 工作 › 项目自动化页与项目页都能编辑 `resources/automation.md`；手机三套审批 | 并 | 删工作 › 项目自动化页（`work-automation.tsx`），说明只在项目页编辑，旧地址跳到项目页；手机部分不处理 |
| 07-7、08-D9 | `surfaces.yaml` 的 `canonical_route`、`floorplan`、`generated_at` 陈旧 | 修 | 修正路由与版式名，由 `check:migration` 校验；不改成生成 |
| 07-8 | 状态词两套；「自动驾驶」与「托管」混用；模板外危险操作无确认 | 修 | 状态词按 02-18；工作页内统一叫「托管」；把「不可撤回写入要确认」「等待与失败显示」写进模板规则（`surfaces/resource/` 的说明） |
| 07-10 | 新建任务表单里指向自动化 › 执行的普通 `<a href>` | 修 | 改走 `onNavigate` |
| 08-B4 | 三处复制失败没提示 | 修（部分） | 系统那一处随 06-F2 删表单而消失；另两处在自动化 |
| R1-S6-6 | 12 个可见动作是占位圆点；窄屏图例截断 | 修 | 补图标（含本轮新动作）；窄屏下图例折行 |
| R1-11 | Playwright 余下失败未在基线上复核 | 修 | 在开发机（无头 Chromium）基线上复核 `managed-team-native`、`resource-stream`、PWA 离线冷启动、`handbook-admission`、`macos-window`，分出环境问题与真问题，真问题修 |
| R1-S6-5、SF-N4 | System E2E 四条旅程操作已删页面 | 修 | 按新页面改写项目资料、任务生命周期、团队草案三条；信息分拣那条只改已删页面的步骤（管线保留）。在测试机上跑 |
| R1-21、SF-N5 | `wire-baseline.json` 缺 reconciliation、agent，多 36 个已不存在的 Tool | 修 | 本轮手工删陈旧条目、补本轮增删；在测试机上用 `sweep.py` 重新生成 |

## 十、文档

| 条目（编号） | 现状 | 决定 | 做法 |
|---|---|---|---|
| R1-10 | `docs/codex-onboarding-runbook.md` 讲已删的绑定流程 | 删 | 删文件，改 `docs/README.md` 与生成文档的引用（生成文档重新生成） |
| R1-18 | SkillOpt 定时、`OTEL_*` 手工清理没进发布说明 | 修 | 写进本次发布说明（`docs/releases/`） |
| SF-N6 | 手册与第一轮之后的界面不一致 | 修 | 改 `08-interactive-work.md`、`10-agent-and-automation.md`、`00-start-here.md`、`14-owner-administration.md`；系统页签、Agent 接入、项目回收的新说法同步进手册 |

另外，第二轮结束时：一条决策记录 ADR 0168（Agent 只走 OAuth 与按 client 断开、「外部连接」上报删除、OC 不调模型落到代码、系统页签三项）；
设计章节（`docs/design/**`）与产品说明同步；交接文档；重新生成盘点骨架（第一轮之后的版本 → 第二轮之后的版本）；待办里本轮解决的行标状态。

## 十一、不处理与延后

### 11.1 自动化范围（1.4a 第 1 条）

| 条目（编号） | 理由 |
|---|---|
| 04-1、04-2、04-3、04-4、04-5、04-6、04-7、04-8、04-9、04-10 | 消息、中控、推送的行为与数据 |
| 04-14、04-15、04-16、04-17 | 无来源消息类型、浏览器推送、迁移遗物、`recent_decisions` |
| 04-18 | 改查询键要动自动化 › 定时页（见 2.4） |
| 04-19、04-20、04-21、04-22 | 消息三层、通知四通道、关注计数、收件人规则 |
| 08-C10 | 中控说明书 |
| 08-B5 | 通知订阅查询；推送去留未定 |
| 02-2 | 4 张自动化旧表的基线建表语句 |
| 02-8 | 「卡住」消息的解决；修法在 `move_task`，与消息一起改 |
| 02-20 | 中控的回答、指令、建任务入口 |
| 05-F1、05-F4、05-F7 | 常驻上报 Provider、定时两套记录、上报残留 |
| 05-F8、05-F10、05-F11、05-F12、05-F13 | 唤醒阶梯残留、Omnigent 残留、托管命名、托管状态、厂商通知 |
| 08-C5 | 托管三个名字、开启按钮 |
| R1-13 | 待批准会话不进 `/v1/attention` |
| R1-S6-4 | 自动化 › 消息的旧 `ModuleActions` |
| CN-N5 | 「移除机器」时凭据吊销应由服务端做；06-F4 兼容修掉后留到自动化那一轮 |

另：R1-5（托管电脑本机定时在页面上无处显示）不在四份核实结果里，同属自动化，记在这里，不计入下面的覆盖数。

### 11.2 多成员体系（1.4a 第 5 条）

| 条目（编号） | 理由 |
|---|---|
| 06-F11、06-F12、06-F13、06-F14 | 成员、权限表、成员管理入口、命令行成员入口，保留给未来 |
| 06-F15 | `founder` / `partner` 是多成员的角色映射 |
| 06-F24 | `oc_authorization_import` 在授权模块里（见 2.4） |
| 06-F32 | 身份管理方法；06-F9 之后再看是否需要入口 |

### 11.3 持久表（不删表、不删行）

| 条目（编号） | 理由 |
|---|---|
| 02-3、R1-3 | `work_board` 及其写入：持久表，且被外键引用 |
| R1-8 | `oc_team_record` 退役行、`project_member`、`work_board`：本轮不改三份客户端升级脚本（见 2.4） |
| 06-F23 | `area`、`goal`、`focus` |

### 11.4 连接里改授权模型、需要真机的项（延后）

| 条目（编号） | 理由 |
|---|---|
| 06-F1 | 设备与 Agent 共用一个同意页改 ADR 0162 的流程，需真机 |
| 06-F9 | 认领时直接写身份，改授权模型；先在测试机实测 7 天预授权过期后的行为 |
| 08-C2 | 「认领」与「允许这台电脑」合一，同上 |

### 11.5 只记录、不改

| 条目（编号） | 理由 |
|---|---|
| 06-F34 | 账号安全回执：读处在成员页（多成员） |
| 06-F35 | 套餐：商业决定 |
| 06-F21 | 已应用迁移的原文，改了比留着危险 |
| 08-A1 | 「等你」主入口牵涉铃铛与消息页（自动化）；Review 与铃铛已同源 |
| 02-6 | 单人由本人点完成；在「改状态」里已说明自动任务由 Agent 提交 |
| 02-12 | 标题与描述归 Agent（见 2.4） |
| 02-13 | 领取与规划归 Agent、看板与依赖图归页面，本来如此 |
| 03-5.1-1、03-5.1-2、03-5.1-5 | 保留项：名册 Tool 与路由、角色 `area`/`goal`、引导动作 |
| 03-5.5-7 | 近似重复的内置成员：内置成员保留 |
| 03-5.5-8 | 角色地图两面本来就是两个来源 |
| 07-6 | 路由核对已重做；`hands/hand` 见 06-F4 |
| 08-B3 | 剩下的都在自动化；「Agent 已开始执行」OC 无从得知 |
| SF-N9 | 编排文件是否还有使用者只做核对（P15 删网关变量时顺带看） |
| R1-16 | 要先查测试机上的旧行（见 2.4） |
| R1-22 | 测试机验收：两轮完成后一起做 |
| TA-N8 | `_credential_facts` 与 `_calling_credential` 两份：自动化那一轮换掉 `_automation_actor` 后删前者 |

### 11.6 手机端（范围未定）

| 条目（编号） | 理由 |
|---|---|
| 07-14、08-A9、08-A5、R1-20 | 手机做到什么程度没有定 |

### 11.7 第一轮已经消失（核实确认）

| 条目（编号） | 说明 |
|---|---|
| 01-1、01-7、07-2 | 执行工作目录、意图图已删；新建项目已有动作 |
| 02-1、07-13 | 骨架读法已改；写操作已不在依赖图上 |
| 03-5.1-6、03-5.1-7、03-5.1-8、03-5.1-9 | 能力建设流水线、Skill 演化、用量统计、建议集 |
| 03-5.2-2、03-5.2-3、03-5.2-6、03-5.2-7 | 治理说明已改、手机批准已走统一路径、例程状态、旧文案 |
| 03-5.3-2、03-5.3-3、03-5.3-4、03-5.3-5 | `skillopt`、候选安全检查、能力搜索、用量采集 |
| 03-5.4-1、03-5.4-2、03-5.4-3、03-5.4-4、03-5.4-5、03-5.4-7、03-5.4-8、03-5.4-13 | 学习记录、建议集读取、建设记录、provider 注册表、技能集市、代理模块、旧路由对照、漏斗事件 |
| 03-5.5-1、03-5.5-3、03-5.5-4、03-5.5-5、03-5.5-6 | 送审两条路、演化取法、浏览器工具、文档工具、GitHub 工具 |
| 07-3 | 团队对象页死分支 |
| 05-F5、08-C9、08-D1 | 同步绑定、知识同步表单、`ProviderObservationSurface` |
| R1-19 | Review 里的团队草案卡与成员「历史版本」 |

## 十二、预计规模变化（粗估）

| | 第二轮前 | 第二轮后（估） | 主要来源 |
|---|---|---|---|
| Runtime MCP 节点（Role / Skill / Tool） | 273（69 / 76 / 128） | 约 256（67 / 76 / 113） | `resident/connections` −5、`infrastructure` −5、Work 上下文 −5 +1 父角色、`plan-receipt` 等 −2、`ingest-adr` −1、`enrich-event` −1；`team/capture-member` +1 Skill，`diagnose-connection` −1 Skill |
| 通用 HTTP 路由（`HUMAN_ROUTES`） | 94 | 约 79 | 项目 −3、团队草案图 −3、`/v1/operations/*` −4、常驻连接 −2、基础设施 −1、外部工具 −1、`enrich` −1 |
| 账号、分发等专用处理里的路由 | — | 约 −8 +2 | 删 `admission` ×2、`identity-session`、`bootstrap/sessions`、`architecture-credentials`、`account/projects`、`session-epoch`、`distribution/receipts`；加按 client 断开、改名 |
| 迁移 | 44 | 约 48–49 | 会话撤销表、`retired.drop.v7`（06-F22 四张表）、Work 两张证据表、`project_tree_cutover`、项目旧字段改写 |
| 表（含迁移账本） | 57 | 约 51 | −4（06-F22）−2（02-27）−1（`project_tree_cutover`）+1（会话撤销） |
| 动作 | 26 交给 Agent + 18 直接执行 | 27 + 21 | `team/capture-member`；`project.pause`、`project.resume`、`work.upgrade-profiles`；`agent.rename`、`agent.disconnect` 由不可用变为可用 |
| 系统页签子项 | 6 + 页内 5 | 3 | 文件、设置、诊断 |
| 界面登记（surfaces） | 19 | 约 15 | 信息集成、基础设施、外部工具（页内）、工作 › 项目自动化 |

数字由执行者在每个包后从角色图谱和测试计数读回；与估计不符时以实际为准，并在交接里写明。

## 十三、覆盖核对

四份核实结果共 292 行（项目与工作 63、团队与 Agent 96、连接与身份 59、系统与前端 74）。同一个 R1 编号在几份里各核实了一次
（R1-1、R1-2、R1-6、R1-7、R1-8、R1-10、R1-17、R1-19、R1-20、R1-S6-5、R1-S6-7、R1-S6-8，共重复 13 行），按编号合并后为
**279 个不同的条目**，每个在本稿第三至十一节表格的第一列里出现且只出现一次（「部分处理」的行算在处理一侧，其不处理的部分在该行「做法」里写明）：

| | 条目数 |
|---|---|
| 第三至十节（处理：删 / 并 / 修，含部分处理） | 172 |
| 第十一节（不处理与延后） | 107 |
| **合计** | **279** |

第十一节内：自动化范围 36、多成员 7、持久表 4、延后 3、只记录 18、手机端 4、第一轮已消失 35。
R1-5 另记在 11.1，不在核实范围内，不计入。
