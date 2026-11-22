# 数据 + 动作：第二轮交接

> 日期：2026-11-22。分支 `feat/data-action-round2`，从 master `a6476098a`（第二轮设计与计划的提交）拉出，未合入 master，未推送。
> 设计：[第二轮设计](data-action-round2-design.md)（开头有「实施结果」）。计划：[实施计划](data-action-round2-implementation-plan.md)。
> 决策：[ADR 0168](../adr/0168-agents-connect-by-oauth-and-oc-calls-no-model.md)。输入与结果：[第二轮待办](data-action-round2-backlog.md)（开头有「第二轮实施结果」）。
> 逐包记录：[实施日志](data-action-round2-log.md)（附录是操作手册）。第一轮：[第一轮交接](data-action-round1-handoff.md)。

## 一、结论

第二轮 P1–P20 全部完成，代码在开发机上验证通过：后端检查的失败集合是基线的子集（基线 9 个，现在 6 个，没有新失败），
前端检查全部通过。设计稿第三至十节的 132 行全部处理；其中 14 行做法与设计不同、10 行只做了一部分、1 行（08-A6）延后，
理由都写在设计稿的「实施结果」里。

产品负责人决定**两轮一起上测试机**。开发机没有真实 Agent、真实部署和桌面客户端运行环境，第五节是两轮合在一起的测试机清单。

## 二、做了什么

| 批次 | 包 | 提交 | 内容 |
|---|---|---|---|
| B0 | — | `a6476098a` | 第二轮设计与实施计划；基线：后端 142 个检查，9 个本来就失败 |
| B1 | P1 | `8274082e6` | 删匿名 `/admission`；会话代数 Tool 查权限；退出登录按令牌 id 撤销（`account.v6` 撤销表）；`retired.drop.v7` 删 4 张退役表 |
| B1 | P2 | `95cd4ca00` | 已确认缺陷：托管电脑凭据吊销 404（服务端兼容 `hand/` 前缀）、名册认不出 Agent、403、卡住任务完成、同名页覆盖、建任务收内部字段、关任务不结束租约等 |
| B1 | P3 | `f42270086` | OC 不调用模型：删信息事件 `enrich` 与材料抽取器 |
| B2 | P4 | `d810d4035` | 项目死代码、三条无调用方路由、`ingest-adr`、项目类型声明、`project_tree_cutover`（`retired.drop.v8`） |
| B2 | P5 | `7f2f98a08` | 项目文件一个名字 Resource；回收进空间历史；可编辑目录只在服务端定义；暂停/继续动作；`project.v3` 改写旧字段 |
| B2 | P6 | `62d4dc506` | Work 删计划收据与变更证据（`retired.drop.v9`）；共用 `work/task-context`；状态读取真正只读 |
| B2 | P7 | `534cfcf4e` | 拒绝造出领不了的依赖；评论记来源；「换到当前版本」 |
| B4 | P11 | `656d6825e` | 身份残留、权限目录只留一份、凭据单行校验与 `last_seen` |
| B4 | P12 | `cf74e3ecb` | 按 OAuth client 断开、改名一个 Agent |
| B4 | P13 | `1ee2ac55a` | 接入说明一个来源（`oc.agent-setup/3`）；「程序访问」并进 Agent › 接入新 Agent；旧启动器地址跳转 |
| B4 | P14 | `e4ab77b57` | 客户端连接页一条主路，完成后直接进工作区；地址由服务端给 |
| B4 | 合并 | `8ae422353` | B4（另一个工作树）并入第二轮分支，无文本冲突 |
| B3 | P8 | `f7d9ee280` | 团队草案一个入口、只留 `team.govern`、删 ExpertCompose 写入器与无用路由 |
| B3 | P9 | `bbb65f3f3` | 成员来源（内置 / 我沉淀的 / 培养中）、团队页只读名册、成员 Activity、「给它沉淀能力」 |
| B3 | P10 | `622a34658` | Agent 自述进空间 `agents/`，有历史；知识同步残留 |
| B5 | P15 | `426a74dfe` | 删「外部连接」上报、机器与 Operations 声明、外部工具与网关部署 |
| B5 | P16 | `249a4ef11` | 系统 = 文件 · 设置 · 诊断（`v=system`）；删组件过滤、客户端再导出、「重新读取」 |
| B6 | P17 | `83cfb0d6c` | 删 工作 › 项目自动化与死分支；状态词一套；`check:migration` 校验界面登记 |
| B6 | P18 | `f87a219e0` | 改写 System E2E 旅程；修 Playwright 界面合同；重写 `wire-baseline.json` |
| B7 | P19 | `6000f0c37` | 手册、设计、产品说明与代码一致；删 `codex-onboarding-runbook.md`；发布说明草稿（含手工清理） |
| B7 | P20 | 本提交 | ADR 0168；设计稿与待办的「实施结果」；第二轮之后的骨架；实施日志；本交接 |

**规模变化（第二轮开始 → 结束；第一轮开始的值见第一轮交接）**

| | 开始（第一轮之后） | 结束 |
|---|---|---|
| Runtime MCP 节点（Role / Skill / Tool） | 273（69 / 76 / 128） | 256（67 / 76 / 113） |
| Architecture MCP 节点（Role / Skill / Tool） | 17 / 1 / 5 | 16 / 1 / 5 |
| 通用 HTTP 路由（`HUMAN_ROUTES`） | 94 | 78 |
| 迁移 | 44 | 49（`account.v6`、`retired.drop.v7`–`v9`、`project.v3`） |
| 表（含迁移账本） | 57 | 51 |
| 界面登记（surfaces） | 19 | 16 |
| 动作 | 44（交给 Agent 26，直接执行 18，其中 2 个不可用） | 48（交给 Agent 27，直接执行 21，全部可用） |
| 页面写接口登记（`action-inventory.yaml`） | 46 | 49 |
| 旧地址夹具（route fixtures） | 110 | 139 |
| 前端单元测试（workspace） | 115 | 116 |
| web 脚本测试 | 19 | 18（一个手机测试并进另一个） |

骨架全表：[11-skeletons-after-round2.md](oc-data-action-inventory/11-skeletons-after-round2.md)。

## 三、与计划不一样的地方

逐条在设计稿「实施结果」，要点：

1. **测试模式没删干净**（06-F29）。`OC_AUTHORIZATION_ENFORCED=0` 与 `EnvironmentTokenVerifier` 仍在：生产总是强制，但
   `check_single_facade_host`、`check_runtime_http`、`check_application_root`、`check_distribution_facade` 四个子进程测试靠它，
   System E2E 栈把它当托管凭据的认证适配器。另外四个测试已改成强制授权。
2. **`POST /v1/account/hands` 保留**（06-F2）：托管配对和可选命令行在调。页面已不签发。
3. **桌面客户端多了一条接口** `GET /v1/distribution/setup`：桌面渲染进程只能走 `/v1/`，`/api/setup` 走不通。
4. **更新入口没合并**（08-A6，延后）：两个界面背后是两个更新器，Mac 只有其中一个能用，要先合并再上 Mac 真机。
5. **`cli-proxy-api` 路由部署单元保留**：Hermes 的定时与对话编排把它当模型地址；OC 代码本身不再调用模型。
6. **评论来源不加列**：写进已有的 `author` 字段；**Agent 改名不加列**：写进 OAuth client 的 `extra` 字段。迁移链因此没有为 B4 加东西。
7. **etag 冲突从 503 改成 409**，「新建一页」同名时提示换名。
8. **System E2E 多改了两条**（J02 项目资料、J16 租约控制），它们也在操作第一轮删掉的页面。
9. **界面登记 16 个**（估 15）：外部工具原本是页内页签，不占界面登记。

## 四、在开发机上验证过什么

- 后端全量检查（`run_checks.py`，P19 之后最后一次运行，130 个；14 个随功能删除，新增 2 个）：失败 6 个，都在基线里（`check_distribution_facade`、`test_runtime_instruction_reviews_native`、
  `check_oc_app_architecture`、`check_vertical_ownership`、`check_domain_layout`、`check_product_entrypoints`），没有新失败。
  基线的另外 3 个：两个 expertcompose 外部检查随功能删除，`test_distribution_entrypoints` 由 P13 修好。
- 存储自测：relational、preflight 通过；transactions 的 4 个失败与基线相同（最后一次迁移改动 P6 之后跑过，P15 改存储清单后又跑过）。
- 部署：`generate_runtime --check`、`selftest_deploy_plan`、`selftest_startup_catalog`、`selftest_host_cron`、`test_external_agent_separation`、`test_native_runtime` 通过。
- 前端：workspace / web / client 类型检查，116 个单元测试，两处 lint（4 条基线警告），18 个 web 脚本测试（含手册构建），
  `check:migration`（16 个界面、49 个写接口、139 条旧地址；现在还核对 `surfaces.yaml` 与代码的漂移），`check-system-e2e.mjs`。
- 浏览器界面合同（无头 Chromium）：网页 166 个用例除 `release` ×2、PWA（用自己的配置另跑通过）、`managed-team-native`（缺原生 wire 目录）外全部通过；
  客户端 93 通过、3 跳过、0 失败。失败的分类（第二轮造成并已修 / 原有并已修 / 环境）见实施日志 P18。
- 文档：ADR 校验（严格模式）、文档生命周期自测、当前系统文档检查（67 篇）、新人验收检查通过。

**没有跑的**：真实 Agent、真实部署、桌面客户端安装与升级、System E2E 真实运行、`wire-baseline.json` 对活服务重新生成。

## 五、交给测试机的事项（两轮一起）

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
7. **`wire-baseline.json`**：用 `sweep.py` 对活服务重新生成，和手工版（113 个 Tool）对比。
8. **新旧版本互通**：旧客户端连新服务端（程序访问、信息集成、基础设施、外部工具、外部 Agent 等已删页面读取失败是预期的）；
   新客户端连旧服务端（功能区退化为只有交给 Agent 的按钮；旧服务端没有 `/v1/distribution/setup`，核对 Agent › 接入新 Agent 的显示）。
9. **认领与身份**：实测认领后 7 天邮箱预授权过期的行为（为延后的 06-F9、08-C2 提供依据）；查一次是否有 `project-git` 的旧沉淀候选（R1-16）。
10. **手工清理**：主机上 SkillOpt 的定时条目、Agent 机器上的 `OTEL_*` 设置（`docs/releases/unreleased.md` 已写）。
11. **自动化不变**：中控、消息、执行、定时四页在两轮之后与之前一致（两轮都没有改它们，只有托管凭据吊销在服务端兼容）。

## 六、合入与发布前要定的事

1. **合入方式**：master 在分支拉出之后没有新提交，可以快进合入；分支里有一个合并提交（B4），建议保留逐包历史（快进或合并提交都可以）。
   第一轮已于 `131dce511` 合入 master。
2. **推送**：所有提交都带 `[skip ci]`。Actions 分钟数紧张，推送与是否触发 CI 由协调者决定。
3. **发布**：服务端删了接口，服务端与客户端一起发布（或先发客户端）；版本号与发布说明（`docs/releases/unreleased.md` 是草稿）待定；
   测试机第五节通过之后再发。
4. **范围外的已知缺陷**（自动化那一轮）：`_automation_actor` 仍用 `_credential_facts`（中控认不出调用方）；托管「移除机器」时客户端吞掉错误；
   自动化的 `autopilotSetup` 在桌面客户端里读不到接入合同。

## 七、已知未处理

- 设计稿第十一节的各项（自动化 36、多成员 7、持久表 4、需要真机 3、只记录 18、手机端 4）不变。
- 测试模式（第三节第 1 条）、`POST /v1/account/hands`、更新器合并（08-A6）。
- 持久表的清理（`work_board`、`project_member`、`oc_team_record` 退役行、`area`/`goal`/`focus`）要先改三份客户端升级脚本并在测试机验证。
- 部署遗留：`cli-proxy-api`、`oc_app/hosts/dmz_proxy`（网关删后无使用方）、`ops/` 的 Docker 核心机链路与其编排文件。
- 死代码：`modules/operations` 的 `OperationsMessages`（只剩自身检查）；前端 `AuthorityReadSet.infra` 与 `experience.ts` 的 `infra` 字段（恒空）。
- 产品名：推送标题、`sw.js` 缺省标题、安装包作者 `One Creator`（签名 CN）、两个内置成员的固定正文、`renderer.py` 作者、一条 Architecture 角色描述。
- 08-D8：系统页签已调用 `useSeen("system", …)`，但目前没有 `system` 的 update 消息，红点由来源自己清。
- 基线就失败的 6 个后端检查、`selftest_transactions` 的 4 个、Hermes `integration/check_resident_domain`（缺 `validate_automation`）、
  `distribution/tests/check_windows_claude_wsl_bootstrap.py`（`cmd_agent()` 断言），都与本轮无关。

## 八、改这块代码要注意

- **迁移**：`oc_app/bootstrap/retired_schemas.py` 的 `RETIRED_DROPS` 是唯一的追加尾链，删表与只改结构的迁移都加在这里
  （`("<owner>.v<N>", (), "<owner>:<SQL 名>")` 是只改结构的条目）；不要在 `storage.py` 里另加迁移，拓扑排序会让后面的条目抢先。
  下一个可用编号：`retired.drop.v10`、`account.v7`、`project.v4`。每加一条同步 `storage/storage-ops/selftest_relational.py` 等的计数（实施日志附录有清单）。
- **持久表**：删任何表、在迁移里删任何行之前先查 `frontend/client/host/scripts/windows-apply-update.ps1` 的 `$script:DurableTables`。
- **Agent 身份**：稳定身份是 OAuth client id；工作租约用 `_calling_credential`，`_credential_facts` 只剩中控在用。断开走
  `AccountApplication.disconnect_agent`，它会调 `agent_disconnected`（= `work_lease_api.forget_client`）。
- **HTTP**：`ApiRoute.accepts` 限制请求体字段，`_` 开头的字段一律拒收；名字以 `Conflict` 结尾的异常映射为 409；
  `QueryController` 无权限返回 403。改 `HUMAN_ROUTES` 条数要同步 `check_single_facade_host.py` 的两处断言（现在 78）。
- **项目资源**：可编辑目录只在 `oc_app/kernel/references.py` 的 `PROJECT_EDITABLE_COLLECTIONS`；不带 etag 的文本写入只新建。
- **界面登记**：`check:migration` 现在核对 `surfaces.yaml` 与 `frontend-core/src/surface.ts` 的 id、顺序、版式、参数、平台和 `canonical_route`，
  以及每条旧地址夹具；系统的旧地址在 `route.ts` 的 `onboardingToSystem()` 里统一改写。
- **动作**：加动作的步骤与第一轮相同（第一轮交接第八节）；对象级动作是单独一条声明；按钮标题不超过 8 个字；
  每个目录里的动作都要有图标（workspace 单元测试会查）。
- **MCP 节点**：改节点或指令正文后的固定清单在实施日志附录；`pins.py`、`bump.py` 这类辅助脚本是临时的，没有进仓库。
