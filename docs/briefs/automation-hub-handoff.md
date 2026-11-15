# 自动化（中控、消息、执行）：交接

> 状态：代码已提交并推送远端 master（两个提交：后台与文档、前端与交接）。推送的提交带 `[skip ci]`，
> 没有触发 GitHub Actions，是为了不占用额度；需要 CI 时在测试机上手动触发。
> 开发机上后台检查、前端单测、类型检查和浏览器界面用例已跑；
> 真实部署、真实 Agent 和 Electron 客户端没有跑，交部署测试机接力。
> 设计见 [automation-hub-design.md](automation-hub-design.md)，决策见
> [ADR 0161](../adr/0161-automation-router-seat-and-message-as-its-inbox.md)，
> 终态说明见 [Automation 设计章节](../design/20-modules/automation.md)。
> 日期：2026-11-15。开发与验证基于 master `3a574557`；推送前变基到 `9bb3247e`（0.4.9 预览发布的两个提交，只动了发布和文档文件，没有冲突）。

## 一、这次做了什么

「消息」不再是一级导航。新增一级模块「自动化」，用户可以把自己的一个常驻 Agent 指定为**中控**：
它读进到 OC 的每件事，把要紧的告诉用户，把活派给干活的 Agent。OC 仍然没有模型、不跑循环。

**用户能看到的变化：**

- 导航变为 Agent · 项目 · 团队 · 工作 · 自动化 · 系统。首页是项目。
- 自动化有四页：
  - **中控**：三步设置（选一个 Agent、设为中控、复制一句话给它）；说明书（方向、怎么跟我说话、其他约定、自主程度、分类）可改并留版本；暂停、更换、取消。
  - **消息**：每条消息写明在等谁（等你、等中控、执行中、已结束），详情里有处理经过。
  - **执行**：等你回答的任务、正在执行的任务、等待领取的队列、自动驾驶机器。合并了原来的三个页面。
  - **定时**：原来的 Agent › 自动化，只读。
- 页头多了一个铃铛，显示等你处理的条数；点开后每行直接去办事的地方。
- 导航项上带数字的红点表示那里有事等你；不带数字的小点表示 Agent 改了东西而你还没看过，打开那个项目或任务后消失。
- Agent 只剩三页：Agent 与连接（默认）、外部 Agent、知识同步。工作只剩看板和依赖图。
- 所有旧地址都会跳到新位置。
- 手机 `/m` 的首页改名「等你」，内容就是铃铛里的列表。

**后台的变化：**

- 新模块 `oc_app/modules/automation`：席位、说明书（带版本）、处理记录，三张新表。
- 新 MCP 根角色 `automation`，取代 `message`：原来的五个消息工具搬到它下面；子角色 `automation/router` 有九个中控工具。
- 被设为中控的连接只能看到 `automation` 这一棵角色树，也不能用普通 HTTP 路由。
- Work 的回答和控制记录了"经哪个 Agent 连接"，中控代答和本人回答能区分了。
- 项目、团队、任务内容被 Agent 改动后，给用户留一条"有改动"的消息（同一对象在看过之前只留一条）。
- Information 每收到一个外部事件，发一条"外部消息"；从未可用的 `process` 操作删除。
- 新增 `GET /v1/attention` 和 `/v1/automation/*` 共 14 条人用路由。
- 清理：四个退役的消息类型；迁移 `retired.drop.v1` 删除五张退役表；若干只剩缓存的空目录和两处过时引用。

## 二、和设计稿不一样的地方

设计稿写的是终态。落地时有四处收窄，都记在 ADR 0161 里：

| 设计稿 | 实际 | 原因 |
|---|---|---|
| Resident 并入 Automation，路径改为 `automation/*` | Resident 原样保留，只是界面归到「自动化 › 定时」 | 搬动不带来用户价值，还会让已在上报的 Agent 失效 |
| Information 删掉判断阶段和处理器 | 只删了 `process`；判断阶段和处理器端口还在 | 连接目录依赖处理器的身份信息，拆掉要重做那部分 |
| 「外部 Agent」并进「Agent 与连接」 | 仍是 Agent 下的一个子页 | 两个页面的数据来源不同，合并要重排版式 |
| 唤醒路由从席位读取 | 仍用部署时配置的路由文件；只加了"值守期间只叫一次" | 路由带厂商凭据，放进界面需要单独设计 |

另外三个设计稿没写清、落地时定下来的：

- **首页地址**保持短的 `/cockpit`（显示项目目录），`/cockpit?v=projects` 仍然有效。
- **类型筛选**的地址参数用 `tag`，不是 `kind`（`kind` 是被禁用的旧参数）。
- **变更消息的收件人**是写入的那个 Agent 的所有者，不是部署指定的收件人。

## 三、在开发机上验证过什么

| 检查 | 结果 |
|---|---|
| 后台全部检查（`oc_app/tests` 下 155 个） | 与基线相比没有新增失败。基线本身有 8 项因环境失败，见第五节 |
| 新增的后台检查 `check_automation`、`check_automation_mcp`、`check_change_notices` | 通过 |
| 存储自检 `selftest_relational` 等 | 通过（迁移数 37 → 39，表数 72 → 70） |
| 种子图、角色图、能力清单、网关配置的 `--check` | 通过（441 个节点，297 个工具） |
| ADR 与设计文档校验 | 通过 |
| 前端 workspace：类型检查、98 个单测、lint、架构边界 | 通过 |
| 前端 web、client：类型检查 | 通过 |
| 前端迁移校验（25 个页面、56 个动作、102 条路由夹具） | 通过 |
| 网页端浏览器用例（Playwright，headless Chromium） | 见第四节 |
| 桌面端浏览器用例（`frontend/client/ui-contract`） | 见第四节 |

## 四、浏览器用例的结果

用无 root 的 headless Chromium 跑的，后端是测试夹具里的模拟数据（只有"实时性"三条用的是真实的 OC 后台进程）。

| 套件 | 结果 | 说明 |
|---|---|---|
| 网页端界面用例（`frontend/web/ui-contract`，15 个文件） | 193 通过，1 失败 | 失败的那条是"帮助入口"，基线上就失败，见第七节 |
| 网页端与手机端实时性（`resource-stream.spec.ts`） | 2 通过 | 真实后台：MCP 写入一条消息，2 秒内出现在「自动化 › 消息」和手机「等你」；健康时 16 秒内没有业务请求；断线期间的消息在重连后补上 |
| 桌面端界面用例（`frontend/client/ui-contract`，浏览器里跑的客户端外壳） | 74 通过，3 跳过 | 含同一条实时性用例。跳过的 3 条需要原生宿主 |
| Electron 宿主的节点测试（`frontend/client/host/tests`） | 105 通过，11 失败 | 11 条失败与基线完全相同，是开发机缺宿主依赖；通知点击目标那条已按新地址改好并通过 |

没跑的：`mobile-pwa.spec.ts`（要先构建）、`public-release.spec.ts`、`managed-team-native.spec.ts`、
`frontend/client/host/ui-tests`（要 Electron）、`frontend/web/e2e-system`（要完整部署）。

跑实时性用例时要指定带依赖的 Python：
`OC_STREAM_FIXTURE_EXEC='["<venv>/bin/python"]' npm run test:client-first-live`。

新页面都截过图核对：中控（未设置与值守中）、消息（列表与详情）、执行、铃铛、手机「等你」、桌面客户端的中控页。
`frontend/client/output/desktop-workspace/` 里的截图已随用例更新。

## 五、没有验证的，需要测试机做

### 必须做

- **T1 真实升级。** 在一个有数据的 master 实例上升级到本版本。确认：
  - 迁移 `automation.v1`、`retired.drop.v1` 执行成功，三张新表存在，五张退役表消失。
  - 种子图走核心迁移：少 7 个 `message*` 节点，多 17 个 `automation*` 节点。
  - 已连接的 Agent 不重连就能看到 `automation`，旧的 `message/*` 工具不再出现。
  - `storage/storage-ops/preflight_oc_owned.py` 对升级后的库通过（登记表里去掉了四个退役数据集，加了 `sql.automation`）。
- **T2 中控三个回路。** 用 Hermes 当中控（它只是先顶替常驻 Agent 走通流程）：
  1. 在「自动化 › 中控」把 Hermes 的连接设为中控，把那句话发给它。页面应从"还没来过"变成"正在值守"。
  2. **下达**：对 Hermes 说一件要做的事。它应调用 `automation/router/open-work`，任务出现在「执行」的等待领取里，被干活的 Agent 领走。
  3. **问答**：让干活的 Agent 提一个问题。Hermes 应把问题转给你，你回答后它调用 `relay-answer`；任务详情里显示"经 Hermes 回答"。
  4. **上报**：任务完成或阻塞后，Hermes 应告诉你；「消息」里每一步都有处理经过。
- **T3 限权。** 用中控的凭据试三件事，都应被拒绝：打开 `project` 或 `work` 角色；调用 `/v1/work/tasks` 等普通 HTTP 路由；`automation/router` 之外任何写工具。再用一个没被设为中控的 Agent 调 `automation/router/check-in`，应得到"这个连接不是中控"。
- **T4 降级。** 停掉 Hermes 超过 30 分钟：中控页应显示它没来，期间的新消息直接显示为「等你」并正常推送。暂停值守后同样。
- **T5 红点。** 让一个 Agent 改项目资料、建任务、提团队草稿：项目、工作、团队上各出现一个小点；打开对应项目或任务后消失。自己在界面上改同样的东西不应出现小点。
- **T6 外部事件。** 用有 `information.manage` 权限的凭据调 `information/ingest-event`：「消息」里出现一条「外部消息」。让中控基于它建任务：任务应停在"等你确认"，在消息详情里点确认后才派发。
- **T7 Electron 客户端。** 跑 `frontend/client/host` 的 `npm run test:ui`。其中 `cache-recovery.spec.cjs` 和 `resource-stream.spec.cjs` 按新页面改过，但在开发机上没法运行 Electron，是盲改。重点看：冷启动恢复到「自动化 › 消息」；系统通知点击后到达该消息；页头铃铛不遮挡 Windows 的窗口控制按钮。
- **T8 实时性。** 跑 `npm run test:client-first-live`（web 与 client 各一份）。测试用的后台夹具已加上 `/v1/attention` 和 `/v1/automation/*`。确认健康时 16 秒内没有业务轮询、新消息 2 秒内出现。
- **T9 手机。** `/m` 首页标题是「等你」，离线冷启动能显示上次的列表（缓存键从 `message` 变成了 `hub`）。
- **T10 真实常驻 Agent。** 查清 Meta Muse 和 Grok Bot 能否接入自定义 MCP、能否被外部事件叫醒。调研时没有查到确认。如果只能定时拉取，中控的反应是分钟级，页面文案不用改。

- **T10b 完整部署的端到端用例。** `frontend/web/e2e-system/journeys` 下的 `information/triage-lifecycle`、
  `mobile/mobile-control`、`direction` 等几条仍按旧页面写（其中手机那条在基线上就已过时）。
  它们要完整拓扑才能跑，开发机没法验证，所以这次没有改。按新页面重写：外部消息从「自动化 › 消息」看，
  方向在「自动化 › 中控」的说明书里，手机首页是「等你」。

### 应该做

- **T11 唤醒合并。** 配好一条 Agent 通知路由后，连续发三条消息：中控只被叫一次；它签到之后再来消息才叫第二次。
- **T12 说明书并发。** 两个窗口同时改说明书：后保存的那个应提示"别处已经保存了新的版本"，不覆盖。
- **T13 每日上限。** 中控一天内建第 51 个任务应被拒绝。

## 六、还没做的工作项

按价值排序。

| 编号 | 工作项 | 说明 |
|---|---|---|
| R1 | 中控值守时延后推送 | 现在需要行动的消息仍然立即推送和弹系统通知，中控在线时用户会被叫两次。应在宽限时间过后、仍在等用户时才推送 |
| R2 | 唤醒路由进界面 | 现在要部署时配路由文件和环境变量。应能在中控页选唤醒方式；厂商凭据的存放要单独设计 |
| R3 | 多人收件规则 | 确定性生产者仍发给 `OC_MESSAGE_RECIPIENT_REF` 指定的一个人。多人共用时按项目成员分发还没设计 |
| R4 | Information 彻底清理 | 删除判断阶段、处理器端口和界面上残留的 Officer 字样；连接目录不再依赖处理器身份 |
| R5 | Resident 并入 | 代码移入 automation，路径改名。只有在确定要统一命名时才做 |
| R6 | 「外部 Agent」并入「Agent 与连接」 | 让 Agent 只剩两页 |
| R7 | 订阅直达 | 消息指向的任务正在执行时，除了回答以外的跟进（外部评论、CI 结果）直接送到那个租约，不经中控 |
| R8 | 任务栏角标 | 桌面客户端的任务栏或 Dock 图标显示等你的数 |
| R9 | 任务页显示来由 | 任务详情里显示"中控按你的话建的"及原话。接口 `GET /v1/automation/task-origin` 已有，界面没接 |
| R10 | 「交给 Agent」的那句话对谁说 | 有中控后，各页的动作按钮是对中控说还是对干活的 Agent 说，没有改动 |
| R11 | 死代码 | `frontend/workspace/src/query/views/experience.ts` 的 `overviewOf` 和合同里的 `CockpitOverview` 已无人使用 |
| R12 | 其余退役表 | `hand_host_link`、`oc_assistant_session_binding`、`oc_schedule_*` 还在。它们在存储登记表和备份清单里牵连较多，这次没动 |

## 七、已知问题（不是这次引入的）

这些在基线 `3a574557` 上就失败，本次没有处理：

- 后台：`check_resident_surface`、`check_single_facade_host`、`check_team_expertcompose_external`、
  `check_team_expertcompose_governance_external`、`test_architecture_instruction_reviews`、
  `test_reconciliation_applying_recovery`、`test_reconciliation_target_versions`、
  `test_runtime_instruction_reviews_native`（最后一个需要原生存储环境变量）。
- `tools/verification/check_domain_layout.py`：模块清单里没有 `space`（本次已把 `automation` 加进去）。
- `tools/architecture/check_oc_app_architecture.py`：两条（`http_api/changes.py` 直接引用 space 领域；`bootstrap/graph_admin.py` 用了 argparse）。
- `frontend/web/scripts` 的 5 个脚本测试（手机端断言与客户端优先改造后的代码不符）和 `check-release.mjs` 的 HSTS 检查。
- `frontend/web/ui-contract/handbook-admission.spec.ts` 的"帮助入口"用例：账户菜单里的帮助是菜单项，用例按链接找。

## 八、改这块代码要注意

- **改任何 Role、Skill 的说明文字**都要刷新审阅指纹：`oc_app/bootstrap/runtime_instruction_reviews.py` 的 `_PINS`，
  然后重新生成种子图、角色图、能力清单，并改三处测试里的节点数（现在是 144 个程序、441 个节点、297 个工具）
  和 `oc_app/tests/fixtures/runtime-authored-inventory.json`。
- **加消息类型**要在 `oc_app/modules/message/domain/catalog.py` 写明所属模块和是否来自外部；
  想让它不经中控判断，就把类型名加进 `oc_app/modules/automation/domain/model.py` 里某个内置类型的 `sources`。
- **加迁移**只能追加在 `oc_app/bootstrap/storage.py` 的列表末尾，并同步 `storage/storage-ops/selftest_relational.py` 里的数量和顺序。
- **加导航项或页面**要同时改 `frontend/frontend-core/src/surface.ts`、`route.ts`、`frontend/web/surfaces.yaml`、
  `frontend/web/migration/route-fixtures.json`，页面清单的顺序必须和 `surface.ts` 一致。
- **导航上的红点**放在链接旁边而不是里面，这样链接的名字保持不变。
- **开发机跑检查**：后台用主检出的虚拟环境 `.venv/bin/python`，要先装 `watchfiles` 和 `sse-starlette`（master 新增的依赖）。
  浏览器用例需要无 root 的 Chromium 和字体，做法见上一轮的记录。
