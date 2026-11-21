## 8. 前端：Agent / 自动化 / 系统 / 外壳 / 客户端连接

范围：`frontend/workspace/src/surfaces/{agent,automation,system}`、`surfaces/operations/{infra-surface,architecture-surface,capability-detail}.tsx`、`frontend/workspace/src/app/**`、`frontend/client/src/**` 与 `frontend/client/host`（只读了 `main.cjs` 的 IPC/菜单/托盘/关闭逻辑、`preload.cjs`、`lib/device-auth.cjs`、`lib/hosting.cjs`、`lib/command-menu.cjs` 的相关段落）、`frontend/web/src/**`、`frontend/workspace/src/query/**`。只读，未运行任何构建、测试或服务。

读表约定：
- 路径省略前缀 `frontend/`；`ws/` = `frontend/workspace/src/`，`cl/` = `frontend/client/src/`，`host/` = `frontend/client/host/`，`web/` = `frontend/web/src/`。
- 「桌面/网页/手机」一列里的"手机"有两种，代码里是两套东西：
  - **手机(PWA)**：把 `/cockpit` 安装到主屏幕后（`ws/platform/browser.ts:51` `kind: "mobile-web"` → `ws/platform/presentation.ts:20` 平台 = `mobile`）。此时只有 6 个 surface 可用：`automation.messages`、`automation.running`、`agent.providers`、`work.board`、`work.dag`、`system.files`（`frontend-core/src/surface.ts:57-59`）。其余显示「请在客户端中使用此功能」（`ws/app/workspace/SurfaceWorkspace.tsx:49-54`）。手机浏览器直接打开（未安装）按"网页"算，全部可用。
  - **手机(/m)**：独立的 `/m` 应用（`web/mobile-next/**`），四个页签「等你 / 工作 / 审阅 / Agent」。
- 所有 `fallbackPoll(n)` 的轮询只在实时流不是 `live` 时才生效（`ws/query/resource-changes.ts:24-26`）。
- 未核实的地方标「未核实」。

---

### F1 视图表

#### F1-A Agent（一级页签 `v=agent`，三个子页签由 `ws/surfaces/agent/agent-surface.tsx:17-21` 定义，与侧栏导航子项重复）

| # | 视图(可见标题) | 所在 | 层级 | 路由参数或阶段名 | 组件文件:行 | 展示哪些数据 | 空状态文案(原文) | 桌面/网页/手机 |
|---|---|---|---|---|---|---|---|---|
| A1 | 「Agent 与连接」（眉题 `Agent`） | Agent | 子页签 1（默认） | `/cockpit?v=agent`，surface `agent.connections` | `ws/surfaces/agent/agent-connections.tsx:97` | `agentQueries.dispatch()` → `GET /v1/work/dispatch`（取 `agents[]`、`observed_at`）；`actionsQueries.all()` → `GET /v1/actions` | 「尚未接入 Agent」「产品可独立使用。接入只需要一个 MCP 地址和你在浏览器里同意一次；你同意之后，Agent 就会出现在这里。」；读取中「正在读取已接入的 Agent」；失败「Agent 连接暂不可达」「已有接入不会因此被删除，也不会被显示成“没有”。」 | 桌面 ✓ / 网页 ✓ / 手机(PWA) ✗ |
| A1a | Agent 卡片（标题 = `agent.label \|\| agent.agent`） | Agent | A1 内列表项 | — | `agent-connections.tsx:27` | 同上 `agents[]`：状态芯片（`reachabilityLabel`：「自动领取 · 托管中」/「由你提醒」，未登记显示「已连接」）、「最近一次调用」「允许连接」「服务的项目」 | 未登记卡片附注「你已经允许它连接。它还没有告诉 OC 自己是哪一种 Agent。」；项目为空显示「全部可见项目」 | 同 A1 |
| A1b | 抽屉「让 Agent 接入 OC」 | Agent | A1 的详情抽屉（本地状态 `showSetup`，无路由参数） | — | `agent-connections.tsx:47` | `agentQueries.setupInstruction()`：不发业务请求，用 `deploymentAddresses()`（`GET /v1/server-info` 的 `public_origin`，取不到用浏览器 origin，`ws/query/views/client.ts:57-64`）在前端拼出两条命令和一句话（`ws/query/views/dispatch.ts:122-154`） | 「正在读取所选 OC 的地址…」；拿不到地址时「当前部署尚未提供这项接入信息。」 | 同 A1 |
| A1c | 抽屉：已登记 Agent 详情（标题 = Agent 名） | Agent | A1 详情抽屉 | `&agent=<agent_key>` | `agent-connections.tsx:70,83-94` | 同一份 dispatch 数据：`agent_key`（原样显示在 `<code>`）、「Agent 种类」「怎样领取任务」「最近一次调用」 | 未选中时「选择一个 Agent」「查看它的种类、最近一次调用和服务的项目。」 | 同 A1 |
| A1d | 抽屉：未登记 Agent 详情（「已连接」+ 名称） | Agent | A1 详情抽屉 | `&agent=<agent_key>`，`agent.registered === false` | `agent-connections.tsx:71-81` | 同上：「允许连接」「最近一次调用」「种类：尚未登记」 | — | 同 A1 |
| A2 | 「Agent 能力」（眉题 `Workspace · External Agents`；页签名「外部 Agent」） | Agent | 子页签 2 | `&agent_view=providers`[`&provider_target=`]，surface `agent.providers` | `ws/surfaces/agent/provider-surface.tsx:7` | `residentApi.connections()` → `GET /v1/resident/providers` + `GET /v1/resident/connections?limit=500`（`ws/query/views/routes.ts:64-65`） | 「尚未连接外部 Agent」「产品可以独立使用。将你选择的 Agent 配置到 OC 的共同 MCP 入口后，在 Agent 中继续工作；不会自动安装执行引擎。」；读取中「正在读取 Provider 上报…」；失败「Provider 上报暂不可达；这不是“没有接入”。」 | 桌面 ✓ / 网页 ✓ / 手机(PWA) ✓ |
| A3 | 「知识同步」（眉题 `Agent / Knowledge`） | Agent | 子页签 3 | `&agent_view=knowledge`[`&agent=`][`&run=`]，surface `agent.knowledge` | `ws/surfaces/agent/agent-knowledge.tsx:97` | `agentKnowledgeQueries.overview()` → `GET /v1/reconciliation/overview?limit=100[&agent_ref=]`（`projects`、`sources`、`runs`、`bindings`） | 来源空「只接受上传的会话；OC 不再读取 Agent 的会话。」；计划空「还没有同步计划。」；读取中「正在读取 Agent 知识覆盖」；失败「知识同步暂不可达」「Coverage 不会因此前移。」 | 桌面 ✓ / 网页 ✓ / 手机(PWA) ✗ |
| A3a | 分栏详情「精确更新计划」 | Agent | A3 详情（split） | `&run=<run_ref>` | `agent-knowledge.tsx:51` | `agentKnowledgeQueries.run()` → `GET /v1/reconciliation/run?run_ref=` | 读取中「正在读取精确计划」 | 同 A3 |
| A3b | 区块「已有的持续同步」 | Agent | A3 内区块（仅 `bindings.length>0`） | — | `agent-knowledge.tsx:81,194` | 同 overview 的 `bindings[]` | 无数据时整块不渲染；说明「持续同步已不能新建；已有的可以暂停或撤销。」 | 同 A3 |

#### F1-B 自动化（一级页签 `v=automation`，四个子页签 `ws/surfaces/automation/hub-surface.tsx:15-20`）

| # | 视图(可见标题) | 所在 | 层级 | 路由参数或阶段名 | 组件文件:行 | 展示哪些数据 | 空状态文案(原文) | 桌面/网页/手机 |
|---|---|---|---|---|---|---|---|---|
| B1 | 「中控」 | 自动化 | 子页签 1（默认） | `/cockpit?v=automation`，surface `automation.router` | `ws/surfaces/automation/router-surface.tsx:120` | `hubQueries.overview()` → `GET /v1/automation/overview`（`seat`、`health`、`candidates`、`sentence`、`counts`、`definition`） | 读取中「正在读取中控」；失败「中控暂时读取不到」 | 桌面 ✓ / 网页 ✓ / 手机(PWA) ✗ |
| B1a | 区块「三步设好中控」（无中控时） | 自动化 | B1 内区块 | `seat == null` | `router-surface.tsx:149-159` | 同 overview：`candidates[]`、`sentence` | 候选为空「还没有接入任何 Agent。去接入一个 →」 | 同 B1 |
| B1b | 区块：值守状态（有中控时；无标题，首行是状态句） | 自动化 | B1 内区块 | `seat != null`，`health ∈ on/paused/waiting/absent` | `router-surface.tsx:160-175` | 同 overview：`counts.you/router/work`、`seat.label`、`seat.last_check_in_at` | — | 同 B1 |
| B1c | 区块「说明书」 | 自动化 | B1 内表单 | — | `router-surface.tsx:75-117` | overview 的 `definition`（`direction`、`talk`、`notes`、`autonomy`、`types[]`、`version`、`saved_at`） | 「还没改过，用的是默认内容」 | 同 B1 |
| B1d | 列表「历史版本」 | 自动化 | B1c 内折叠 | 本地状态 `showHistory` | `router-surface.tsx:111-115` | `hubQueries.definitions()` → `GET /v1/automation/definitions` | 「还没有保存过。」；「正在读取…」 | 同 B1 |
| B2 | 「消息」 | 自动化 | 子页签 2（带等待数徽标） | `&automation_view=messages`[`&f=`][`&tag=`][`&msg=`]，surface `automation.messages` | `ws/surfaces/automation/messages-surface.tsx:75` | `hubQueries.messages(filter, kind)` → `GET /v1/automation/messages?filter=&limit=400[&type=]`；`hubQueries.overview()`（类型列表、计数）；`GET /v1/actions` | `f=you`：「现在没有需要你处理的事」「Agent 需要你决定或回答时，会出现在这里。」；其他筛选：「这里没有消息」「换一个筛选条件看看。」；读取中「正在读取消息」；失败「消息暂时读取不到」 | 桌面 ✓ / 网页 ✓ / 手机(PWA) ✓ |
| B2a | 消息详情（标题 = `message.summary`） | 自动化 | B2 详情 | `&msg=<message_id>` | `messages-surface.tsx:29` | `hubQueries.message(ref)` → `GET /v1/automation/message?message_ref=`（含 `decisions[]`） | 「选一条消息」「这里会显示发生了什么、该做什么，以及它被怎样处理过。」；无处理「还没有人处理过。」/「中控还没处理。超过十分钟没处理，它会直接来找你。」 | 同 B2 |
| B2b | 卡片「关键事项通知」（浏览器推送设置） | 自动化 | B2 列表顶部，仅 `f=you` 且非桌面（`showBrowserPushSetup={!desktop}`，`SurfaceWorkspace.tsx:68`） | — | `ws/surfaces/automation/notification-setup.tsx:3` | `GET /v1/notifications/capabilities`、`GET /v1/notifications/subscriptions`（`ws/query/notification-settings.ts:27-28`）+ 浏览器 `serviceWorker`/`PushManager` | 状态句：「离开 OC 后，仍能收到需要你处理的关键事项。」；不可用时四种：「这个浏览器不支持系统通知。」/「在 iPhone Safari 中点“分享 → 添加到主屏幕”，再从主屏幕打开，就能开启通知。」/「暂时无法确认这个 OC 的通知功能，稍后再试。」/「这个 OC 还没有启用手机通知，需要管理员在服务器上配置后才能使用。」 | 桌面 ✗ / 网页 ✓ / 手机(PWA) ✓ |
| B3 | 「执行」 | 自动化 | 子页签 3 | `&automation_view=running`[`&project=<slug\|none>`]，surface `automation.running` | `ws/surfaces/automation/running-surface.tsx:61` | `agentQueries.dispatch()` → `GET /v1/work/dispatch`；带 `project` 时 `agentQueries.projectDispatch()` → `GET /v1/work/dispatch?project=`（`ws/query/views/dispatch.ts:37-38`） | 正在执行空「现在没有 Agent 在做任务。」(+「等待中的任务会在 Agent 下一次来看时被领走。」)；等待领取空「还没有可以派发的项目。」；读取中「正在读取执行情况」；失败「执行情况暂时读取不到」 | 桌面 ✓ / 网页 ✓ / 手机(PWA) ✓ |
| B3a | 区块「等你回答」/「正在执行」/「等待领取」 | 自动化 | B3 内三个区块 | — | `running-surface.tsx:92-105`（`HeldLease` :18，`ProjectRow` :40） | 同 dispatch：`held[]`（租约）、`projects[]`（等待数、暂停状态） | 见 B3 | 同 B3 |
| B3b | 区块「这台电脑」（本机托管） | 自动化 | B3 内区块，仅 `!project` 且桌面客户端有 `bridge.hosting` | — | `ws/surfaces/automation/machines.tsx:18` | 原生桥 `hosting.state()` / `hosting.observe()`（IPC `oc:hosting`、事件 `oc:hosting-state`，`host/preload.cjs:38-48`）；项目下拉来自 dispatch 的 `projects[]` | 「正在读取托管状态…」；不可用「这个版本的 OC 在这台电脑的系统上还不能托管 Agent。 需要无人值守时，可以用下面的命令把另一台电脑加进来。」；无文件夹「还没有项目文件夹，所以现在不会领取任何任务。」；无项目「这个 OC 里还没有项目。」；无 Agent「没有找到已安装的 Agent。先在这台电脑上安装并登录 Claude Code、Codex 或其他支持的 Agent。」 | 桌面 ✓ / 网页 ✗ / 手机 ✗ |
| B3c | 区块「托管中的电脑」 | 自动化 | B3 内区块，仅 `!project` | — | `machines.tsx:190`（`MachineCard` :138） | dispatch 的 `machines[]`；`agentQueries.autopilotSetup()` → `GET /api/setup`（取 `autopilot` 段，用于 Agent 名称） | 桌面：「只在你想让 Agent 无人值守地干活时才需要托管。在上面开启这台电脑；其他电脑装上 OC 应用后同样只需点一次。」；网页：「只在你想让 Agent 无人值守地干活时才需要托管：在跑 Agent 的电脑上安装 OC 应用，连接这个 OC，然后在「自动化 → 执行」里点「在这台电脑上开启托管」。只用 MCP 接入 Agent 不需要它。」；标题旁「还没有」 | 桌面 ✓ / 网页 ✓ / 手机(PWA) ✓ |
| B3d | 区块「添加一台没有桌面的电脑」 | 自动化 | B3c 内展开（本地状态 `adding`） | — | `machines.tsx:160` | `GET /api/setup`；`POST /v1/account/autopilot/registrations`；等待上线时 dispatch 改为每 3 秒轮询（`machines.tsx:163`） | 「正在读取安装信息…」；「这个 OC 还没有提供无界面电脑的托管安装包。」；「等待机器上线…」 | 同 B3c |
| B4 | 「定时」 | 自动化 | 子页签 4 | `&automation_view=schedules`[`&job=<ref>`]，surface `automation.schedules` | `ws/surfaces/automation/schedules-surface.tsx:103` | `automationQueries.page()` → `GET /v1/resident/providers` + `GET /v1/resident/automations?limit=500`（`routes.ts:32-33`） | 索引空「还没有 Agent 登记定时任务。」/搜索无果「没有匹配的定时任务。」；读取中「正在读取 Agent 上的定时任务」；失败「定时任务暂时读取不到」 | 桌面 ✓ / 网页 ✓ / 手机(PWA) ✗ |
| B4a | 总览（未选任务时）：「N 个 Agent 在线 / 没有 Agent 在线」「下一班次」「即将执行」「需要人工介入」 | 自动化 | B4 主区 | 无 `job` | `schedules-surface.tsx:62-79` | 同 B4 | 「未来 24 小时没有已启用任务」「当前没有启用的自动化。」「没有异常自动化需要处理。」 | 同 B4 |
| B4b | 任务详情（标题 = 任务名；`<code>` 显示 ref） | 自动化 | B4 主区 | `&job=<ref>` | `schedules-surface.tsx:124-131` | `automationQueries.job()` → `GET /v1/resident/automation?automation_ref=` | 「正在读取自动化与运行记录…」；「自动化不存在、不可见或暂时读不到。」；「Agent 没有上报任务正文。」 | 同 B4 |
| B4c | 区块「运行记录」 | 自动化 | B4b 内 | — | `schedules-surface.tsx:87-101` | `GET /v1/resident/automation-runs?automation_ref=&limit=50`；选中一次运行 → `GET /v1/resident/automation-run-output?run_ref=&output_ref=&byte_budget=262144` | 「还没有运行记录。Agent 上报运行后会出现在这里。」；「运行历史暂不可达；这不代表从未运行。」；「Provider 没有返回文本输出。」 | 同 B4 |

#### F1-C 系统（一级页签；路由视图名是 `v=onboarding`，`ws/app/navigation/navigation.model.ts:50-57`）

| # | 视图(可见标题) | 所在 | 层级 | 路由参数或阶段名 | 组件文件:行 | 展示哪些数据 | 空状态文案(原文) | 桌面/网页/手机 |
|---|---|---|---|---|---|---|---|---|
| C0 | 「接入与权限」容器（只渲染三级页签） | 系统 | 子项 1 | `v=onboarding&connection_view=…`，surface `system.connections` | `ws/surfaces/system/system-surface.tsx:57` | `GET /v1/me`（`probeQueries.principal`）、`GET /v1/account/access`、`GET /v1/system/address`、`GET /v1/system/update`（后两者只用来决定是否显示「访问地址」「版本更新」页签） | — | 桌面 ✓ / 网页 ✓ / 手机(PWA) ✗ |
| C1 | 「程序访问」（眉题 `System · Connections`） | 系统 | C0 三级页签 1（默认） | `connection_view=programs` | `system-surface.tsx:193` | `systemQueries.hands()` → `GET /v1/account/hands` | 「没有程序凭据」「这不会影响已经接入的机器或 Agent。」；读取中「READING AUTHORITY」「正在读取系统事实」「不会用上次的结果填补当前未知。」；失败「SOURCE FAILURE」「系统工作面没有到达」 | 同 C0 |
| C1a | 「添加程序访问」表单 + 「<名称> 的一次性配置」 | 系统 | C1 内展开（本地状态 `creating` / `minted`） | — | `system-surface.tsx:219-224` | `POST /v1/account/hands` 的回执（一次性 token，前端拼成 `curl -fsSL <origin>/oc \| OC_TOKEN=<token> sh`，`ws/query/views/routes.ts:207-212`） | — | 同 C0 |
| C1b | 对话框「确认撤销程序访问」 | 系统 | C1 对话框 | 本地状态 `revokeTarget` | `system-surface.tsx:232-237` | — | — | 同 C0 |
| C2 | 「外部工具」（眉题 `System · Connections`） | 系统 | C0 三级页签 2 | `connection_view=external-tools` | `system-surface.tsx:247` | `GET /v1/system/external-tools`（非实时时每 10 秒） | 「没有声明外部工具」「Team 当前没有 McpBinding。」 | 同 C0 |
| C3 | 「成员与权限」（眉题 `System · Authorization`） | 系统 | C0 三级页签 3，仅有 `account.manage` 能力时出现 | `connection_view=members` | `system-surface.tsx:92` | `GET /v1/account/accounts` + `GET /v1/account/permission-catalog`（`routes.ts:245-246`）；`GET /v1/account/access` | 「尚无项目成员关系。」；「当前账号不是任何项目的所有者，因此不能修改项目成员关系。」；无权限「无法管理成员与权限」「当前账号没有 account.manage 权限。」 | 同 C0 |
| C3a | 对话框「确认撤销成员会话」 | 系统 | C3 对话框 | 本地状态 `sessionTarget` | `system-surface.tsx:173-178` | — | — | 同 C0 |
| C4 | 「访问地址」（眉题 `System · Address`） | 系统 | C0 三级页签 4，仅 `address.managed === true` | `connection_view=address` | `ws/surfaces/system/instance-address.tsx:29` | `GET /v1/system/address`（非实时时每 15 秒） | 「正在读取访问地址…」；「没有读到访问地址：…」；本地版：「这是本地版」「OC 只在这台电脑上运行，只有这台电脑上的应用和 Agent 能访问它，不对外开放任何端口。」 | 同 C0 |
| C4a | 对话框「确认更换访问地址」 | 系统 | C4 对话框 | 本地状态 `confirming` | `instance-address.tsx:97-107` | — | — | 同 C0 |
| C4b | 状态页「OC 正在换到新地址」 | 系统 | C4 换址成功后的替换内容 | 本地状态 `moved` | `instance-address.tsx:51-65` | 换址回执 | — | 同 C0 |
| C5 | 「版本更新」（眉题 `System · Update`） | 系统 | C0 三级页签 5，仅 `update.managed === true` | `connection_view=update` | `ws/surfaces/system/instance-update.tsx:28` | `GET /v1/system/update`（非实时时每 5 秒） | 「正在读取版本状态…」；「没有读到版本状态。」 | 同 C0 |
| C6 | 「信息集成」（眉题 `System · Resident integrations`） | 系统 | 子项 2 | `system=integrations`[`&capability=`]，surface `system.integrations` | `ws/surfaces/system/information-connections.tsx:64` | `informationQueries.connections()` → 与 A2 相同的 `GET /v1/resident/providers` + `GET /v1/resident/connections?limit=500` | 读取中「正在读取常驻能力」；失败「Resident 能力目录不可达」；未选「选择一项查看能力依据」「Provider、Offer 和 Connection 都来自统一 Resident 投影。」；无数据时列表区为空，无专门文案 | 桌面 ✓ / 网页 ✓ / 手机(PWA) ✗ |
| C7 | 「数据源健康」/「存储健康」（眉题 `System · Receipt / sources\|storage`） | 系统 | 子项 3，内含两个三级页签「数据源」「存储」 | `system=health`[`&health_view=storage`][`&source=`]，surface `system.health` | `system-surface.tsx:272` | `systemQueries.status()` → `systemStatusPage()`，由 `ws/query/views/assemble.ts:91-105` 聚合多路读取（其中存储 = `GET /v1/storage/health`；本页实际请求哪几路「未核实」） | 「Authority 明确返回了空健康台账。」；详情空「没有可展示的数据源收据」/「没有可展示的存储收据」「Authority 明确没有返回这个视角的健康收据。」 | 桌面 ✓ / 网页 ✓ / 手机(PWA) ✗ |
| C8 | 「基础设施承重图」（眉题 `System · Infrastructure / <axis>`；导航名「基础设施」） | 系统 | 子项 4，内含四个三级页签「能力库存」「拓扑分层」「风险缺口」「能力承载」 | `system=infra`[`&axis=layer\|gap\|backing`][`&q=`][`&bucket=`][`&obj=infra:<name>`]，surface `system.infrastructure` | `ws/surfaces/operations/infra-surface.tsx:58` | `spaceQueries.page()` → `assemble.ts` 聚合（基础设施 = `GET /v1/operations/catalog`，`assemble.ts:105`）；选中对象时 `spaceQueries.resource("infra", id)`（HTTP 路径「未核实」） | 读取中「正在读取承重路径」；失败「基础设施目录没有到达」；来源不可用「目录来源不可用」「Authority 没有返回任何可确认对象。」；详情空「选择一个基础设施对象」「详情会显示声明、断言、波及面和恢复路径。」 | 桌面 ✓ / 网页 ✓ / 手机(PWA) ✗ |
| C9 | 「文件」（眉题 `System · Space`） | 系统 | 子项 5 | `system=files`[`&path=`]，surface `system.files` | `ws/surfaces/system/files-surface.tsx:226` | `GET /v1/space/tree?path=`（根、父目录、当前目录、每个展开目录各一次）；`GET /v1/space/file?path=` | 「这个文件夹是空的。」；读取中「正在读取空间」；失败「空间文件没有到达」；「<path> 不存在或当前身份不可见。」；二进制「二进制文件（…），不在这里预览。」 | 桌面 ✓ / 网页 ✓ / 手机(PWA) ✓ |
| C9a | 文件内容 / 编辑器（标题 = 文件名） | 系统 | C9 主区 | `path` 指向文件 | `files-surface.tsx:101` | `GET /v1/space/file?path=` | 「内容已按读取预算截断，不能在这里编辑。」「这个文件不在项目资料（notes/、resources/）中，在这里只读。」 | 同 C9 |
| C9b | 面板「变更记录」 | 系统 | C9 详情栏 | — | `files-surface.tsx:146` | `GET /v1/space/history?path=&limit=50&cursor=`（无限分页）；版本正文 `GET /v1/space/history/version?id=` | 「这里还没有变更记录。」 | 同 C9 |
| C9c | 对话框「确认恢复」 | 系统 | C9b 对话框 | 本地状态 `confirm` | `files-surface.tsx:162-168` | — | — | 同 C9 |
| C9d | 对话框「导入预览」→「导入完成」 | 系统 | C9 对话框 | 本地状态 `preview` / `receipt` | `files-surface.tsx:193` | `POST /v1/space/import/preview` 的预览、`POST /v1/space/import/commit` 的回执 | — | 同 C9 |
| C9e | 拖放确认「空间压缩包预览」 | 系统 | C9 全页拖放层 | — | `files-surface.tsx:321`（`ws/ui/patterns/FileDropReview` 组件本体「未核实」） | — | 校验文案「请拖入空间 ZIP 压缩包。」「导入包超过 64 MB，请拆分后再导入。」 | 桌面 ✓ / 网页「未核实」 |
| C10 | 「Role 架构与运行边界」（眉题 `System · Architecture / <surface.id>`；导航名「架构」） | 系统 | 子项 6，内含视角切换「声明架构」「运行命令面」 | `system=architecture`[`&role_surface=runtime`][`&role_ref=`]，surface `system.architecture` | `ws/surfaces/operations/architecture-surface.tsx:97` | `operationsQueries.roleMap()` → `GET /v1/system/role-map` | 读取中「正在读取 Role Map」；失败「架构声明没有载入」；「服务端没有声明这个命令面」；搜索无果「没有匹配结果。名称、description、instructions、Skill 和 Tool 都已搜索。」 | 桌面 ✓ / 网页 ✓ / 手机(PWA) ✗ |
| C10a | Role 详情（标题 = Role 名） | 系统 | C10 分栏详情（常驻） | `role_ref=<role ref>`（缺省选第一个） | `architecture-surface.tsx:80` | 同 role-map | 「未声明额外边界。」 | 同 C10 |
| C10b | Skill / Tool 详情 | 系统 | C10 分栏详情 | `role_ref=<skill 或 tool ref>` | `architecture-surface.tsx:89`；`ws/surfaces/operations/capability-detail.tsx:28,126,141` | 同 role-map | 「Catalog 未携带流程正文。」「这个命令面只做结构披露，不发布可执行 schema。」；深链失效「节点深链失效」 | 同 C10 |

#### F1-D 外壳（应用 chrome）

| # | 视图(可见标题) | 所在 | 层级 | 路由参数或阶段名 | 组件文件:行 | 展示哪些数据 | 空状态文案(原文) | 桌面/网页/手机 |
|---|---|---|---|---|---|---|---|---|
| D1 | 桌面外壳（侧栏 + 顶栏） | 外壳 | 顶层 | `/cockpit` | `cl/app/shell/DesktopWorkspaceShell.tsx:23` | `GET /v1/me` 的身份（邮箱/显示名；无身份显示「本机账户」或「本地预览」） | 离线条「当前离线，可继续查看上次读取的内容，写入不会提交。」 | 桌面 ✓ |
| D2 | 网页外壳（顶栏 `SystemTopBar` + 侧栏 + 手机底栏） | 外壳 | 顶层 | `/cockpit`（`/` 也可） | `web/app/shell/CockpitNextApplication.tsx:38`；`web/app/chrome/SystemTopBar.tsx:11` | 同上；`GET /v1/server-info` 的 `official_origin` | 手机离线条「当前离线，可继续查看已读内容，写入不会提交。」 | 网页 ✓ / 手机 ✓ |
| D3 | 业务导航（6 个一级项 + 子项） | 外壳 | 侧栏 | — | `ws/app/navigation/ApplicationNavigation.tsx:12`；模型 `navigation.model.ts:25-58` | `hubQueries.attention()` → `GET /v1/attention`（各模块的 `waiting` 数与 `unseen` 点） | 无数据时不显示标记 | 桌面 ✓ / 网页 ✓ / 手机（底栏 + 抽屉） |
| D3a | 手机底栏「自动化 / Agent / 工作 / 更多」 | 外壳 | 网页外壳在窄屏下 | — | `CockpitNextApplication.tsx:29-36` | — | — | 手机 ✓ |
| D3b | 弹层「业务导航」、弹层「更多产品入口」（标题「项目、团队与系统」） | 外壳 | 手机对话框 | 本地状态 `navigationOpen` / `moreOpen` | `CockpitNextApplication.tsx:23,84-86` | 同 D3 | — | 手机 ✓ |
| D4 | 铃铛弹层「等你处理的事」 | 外壳 | 顶栏弹层 | — | `ws/app/chrome/AttentionBell.tsx:16` | `GET /v1/attention`（`waiting`、`items[]`） | 标题「现在没有事等你」；正文「Agent 需要你决定或回答时，会出现在这里。」；按钮提示「没有事等你处理」 | 桌面 ✓ / 网页 ✓ / 手机 ✓ |
| D5 | 账户菜单（头部「当前账户」+ 邮箱） | 外壳 | 顶栏菜单 | — | `ws/app/chrome/AccountMenu.tsx:5` | 身份邮箱、显示名 | 无邮箱时显示「账户」 | 桌面 ✓ / 网页 ✓ |
| D6 | 命令面板「前往工作面」 | 外壳 | 对话框 | 会话状态 `commandPaletteOpen` | `ws/app/chrome/WorkspaceCommandPalette.tsx:12` | 最近访问（`sessionStorage`，`ws/app/workspace/history.ts:44-77`）、已注册命令、内容搜索（`searchCommandContent`：项目索引 + 5 个看板列 + 全部资料搜索，`ws/query/command-search.ts:20-23`；其中资料搜索 = `GET /v1/project-resources/search`，其余路径「未核实」） | 「没有匹配的可用命令或内容。」；「正在查找内容…」；「内容暂时无法查找，请检查连接。」 | 桌面 ✓ / 网页 ✓（`/m` 不初始化命令，`web/app/bootstrap/main.tsx:32-35`） |
| D7 | 对话框「桌面设置」（三节：系统通知 / 全局唤起 / 应用更新）+ 子对话框「确认安装更新」 | 外壳 | 对话框 | 事件 `cockpit-desktop-settings-open` | `ws/app/chrome/DesktopSettings.tsx:14` | 原生桥 `desktop.state()` / `desktop.observe()`（IPC `oc:desktop`） | 「正在读取桌面设置…」 | 桌面 ✓ |
| D8 | 对话框「设置 › 诊断」+ 子对话框「确认清空日志」 | 外壳 | 对话框 | 事件 `cockpit-diagnostics-open` 或原生 `oc:diagnostics-open` | `ws/app/chrome/DiagnosticsPanel.tsx:24` | 原生桥 `diagnostics.read()`（IPC `oc:diagnostics`） | 「暂无日志。」 | 桌面 ✓ |
| D9 | 状态横幅（离线 / 核对账号 / 确认版本 / 信息过期 / 实时不可用 / 操作错误） | 外壳 | 页面顶部横幅 | 连接状态 | `ws/app/chrome/QueryCacheStatus.tsx:24` | 连接状态 store（`ws/query/connection-state.ts`） | 无问题时不渲染 | 桌面 ✓ / 网页 ✓ |
| D10 | 恢复屏四种：「服务端版本暂不兼容」「正在确认当前账号」「正在恢复工作面」「无法确认当前会话」 | 外壳 | 整页替换 | `connection.compatibilityError` / `transitioning` / `principal.isPending` / `principal.isError` | `ws/app/workspace/WorkspaceApplication.tsx:93-96` | `GET /v1/me` | — | 桌面 ✓ / 网页 ✓ |
| D11 | 登录门「正在登录」/「登录没有完成」 | 外壳（网页生效） | 整页替换 | `login_required && !authed`；`?auth_error=` | `WorkspaceApplication.tsx:35` | — | 「正在前往安全登录页…」「你可以使用 Google 账号或邮箱继续。」 | 网页 ✓（桌面下 `signIn` 被改成跳到 `/connect`，`cl/main.tsx:45-46`） |
| D12 | 错误边界「这个页面暂时无法显示」 | 外壳 | 替换当前 surface | 渲染抛错 | `ws/app/workspace/SurfaceErrorBoundary.tsx:19` | — | 「你可以重试。也可以在设置中导出诊断日志。」/「你可以重试。其他页面仍可使用。」 | 全部 |
| D13 | 「「<模块>」在这个 OC 里已隐藏」 | 外壳 | 替换当前 surface | `!enabledComponents.has(...)` | `SurfaceWorkspace.tsx:40-47` | — | 「数据仍然保留。在账户设置里重新启用后，导航会恢复，你也可以回到这里。」 | 代码上不可达（见 F7-D3） |
| D14 | 「请在客户端中使用此功能」 | 外壳 | 替换当前 surface | surface 不支持当前平台 | `SurfaceWorkspace.tsx:49-54` | — | 「请在客户端中使用此功能」 | 手机(PWA) |
| D15 | 加载占位「正在载入工作面」 | 外壳 | Suspense 占位 | 懒加载 Agent/工作/operations | `SurfaceWorkspace.tsx:61` | — | 「当前位置与服务端权限保持不变。」 | 全部 |
| D16 | 未开放占位（`UnsupportedSurfaceHandoff`） | 外壳 | 替换当前 surface | 未匹配任何 surface 分支 | `SurfaceWorkspace.tsx:71` | — | 「这个产品面尚未开放。当前位置已保留，请从可用导航继续。」 | 全部 |
| D17 | 对话框「当前工作面不接收文件」 | 外壳（桌面） | 对话框 | 拖入文件但无页面接收 | `cl/App.tsx:33-36` | — | 「请进入项目资料目录，或到系统文件页导入空间压缩包。文件没有上传或执行。」 | 桌面 ✓ |
| D18 | 原生应用菜单 / 托盘菜单 / 关闭与退出对话框 | 外壳（Electron host） | 原生 | — | `host/main.cjs:153-175,538-560,633-706`；`host/lib/command-menu.cjs` | 页面通过 `oc:commands` 发布的命令表 | 托盘提示「OC 正在后台运行」 | 桌面 ✓ |

#### F1-E 客户端连接（桌面客户端自己的 `/connect` 应用）

阶段由 `cl/connection/ConnectionApplication.tsx:236-240` 推导：`checking`（没读到状态，或已就绪但 Agent 数未知）→ `choose`（未配置）→ `finish`（已配置但工作区未就绪）→ `agent`（就绪且未完成首次引导）→ `settings`（就绪且已完成）。另有四个并行的诊断相位 `accountPhase / instancePhase / devicePhase / agentPhase`（`cl/connection/phases.ts:11-18`），只出现在「诊断信息」里。

| # | 视图(可见标题) | 所在 | 层级 | 路由参数或阶段名 | 组件文件:行 | 展示哪些数据 | 空状态文案(原文) | 桌面/网页/手机 |
|---|---|---|---|---|---|---|---|---|
| E0 | 页头（品牌按钮 `OC`、角色标签、阶段徽标） | 客户端连接 | 常驻 | `/connect` | `ConnectionApplication.tsx:566-577` | `host.server.invoke("status")` 的 `mode/phase/endpoint`；`host.auth.status()` 的 `account`。角色标签：「在这台电脑上运行」/「已连接其他电脑上的 OC」/「欢迎」。徽标（`PHASE_NAMES` :33-36）：「尚未开始」「运行中」「正在启动」「已停止」「等待你确认」「需要处理」，缺省「正在检查」 | — | 桌面 ✓ |
| E1 | 三步指示条「启动或连接 / 在浏览器确认 / 连接 Agent」 | 客户端连接 | 条 | `choose`→0，`finish` 且 `chained`→1，`agent`→2 | `ConnectionApplication.tsx:109-116,579-581` | — | — | 桌面 ✓ |
| E2 | 两个圆：「本地启动」「连接我的 OC」（隐藏标题「在这台电脑上启动 OC，还是连接我已有的 OC」） | 客户端连接 | 阶段 | `stage=choose`，`showJoin=false` | `ConnectionApplication.tsx:591-603` | — | — | 桌面 ✓ |
| E3 | 「连接我的 OC」：步骤「从我的账户选择」+ 折叠「输入一个 OC 地址」 | 客户端连接 | 阶段 | `stage=choose`，`showJoin=true`，无 `joinTarget` | `ConnectionApplication.tsx:605,615-634` | — | — | 桌面 ✓ |
| E3a | 确认卡「连接到这个 OC？」 | 客户端连接 | 阶段内 | `showJoin=true` 且有 `joinTarget`（来自 `?endpoint=` 深链） | `ConnectionApplication.tsx:607-614` | 目标 host 与 origin | — | 桌面 ✓ |
| E4 | 「在浏览器里确认」（自动串行时）/「你的 OC 已在这台电脑上运行。」/「已找到你的 OC。」（回访时） | 客户端连接 | 阶段 | `stage=finish` | `ConnectionApplication.tsx:640-648` | 运行时状态、登录状态、兼容性 | — | 桌面 ✓ |
| E4a | 步骤卡「认领这个 OC」 | 客户端连接 | E4/E6 内 | `mode=create` 且 `phase=authorization-required` | `ConnectionApplication.tsx:499-515` | `state.authorization.verificationUrl`、`securityCode` | — | 桌面 ✓ |
| E4b | 步骤卡「允许这台电脑连接」 | 客户端连接 | E4/E6 内 | 始终渲染；`data-state` = done/waiting/todo | `ConnectionApplication.tsx:517-536` | `auth.phase`、`auth.account`、`auth.failure`、`compatibility` | — | 桌面 ✓ |
| E5 | 「连接你的第一个 Agent」→「Agent 已连接。」 | 客户端连接 | 阶段 | `stage=agent`（`leaving` 时换标题） | `ConnectionApplication.tsx:650-658` | 已连接 Agent 数：`host.api.request({ path: "/v1/account/hands" })`，数 `kind ∈ {oauth_mcp, hand}` 且未撤销的条目（:255-258） | 「正在等待 Agent 连接…」 | 桌面 ✓ |
| E5a | 面板「选择你的 Agent」/「连接 Agent」 | 客户端连接 | E5/E6 内 | `agentKind ∈ claude/codex/other` | `ConnectionApplication.tsx:463-497` | 由 `state.endpoint` 在前端拼出命令与句子（`agentConnectCommands` / `agentConnectSentence`） | 无 `endpoint` 时整块不渲染 | 桌面 ✓ |
| E6 | 「一切就绪。」（连接设置页） | 客户端连接 | 阶段 | `stage=settings` | `ConnectionApplication.tsx:660-667` | 同 E4b + E5a | — | 桌面 ✓ |
| E7 | 折叠「管理」（含子折叠「卸载应用前」） | 客户端连接 | 折叠块，已配置时出现 | `configured` | `ConnectionApplication.tsx:540-561,771-777` | — | — | 桌面 ✓ |
| E8 | 折叠「应用更新」 | 客户端连接 | 折叠块，`settings` 阶段或 `?updates=1`，仅 win32/darwin | — | `ConnectionApplication.tsx:702-769` | `host.updates.status()` / `onChange`（IPC `oc:update`、事件 `oc:update-state`） | 「当前版本：正在读取。」 | 桌面 ✓（Windows、macOS） |
| E9 | 折叠「诊断信息」 | 客户端连接 | 折叠块，除两圆页外都有 | — | `ConnectionApplication.tsx:672-675` | 四个相位 + 最近一次运行时回答（认领链接的 `#` 之后被替换成 `#…`，`phases.ts:53-57`） | — | 桌面 ✓ |
| E10 | 反馈条（进度句或错误） | 客户端连接 | 条 | `feedback` | `ConnectionApplication.tsx:583-589` | — | — | 桌面 ✓ |
| E11 | 对话框「确认停止 OC」「确认退出登录」「确认断开连接」 | 客户端连接 | 对话框 | `confirmAction` | `ConnectionApplication.tsx:677-698` | — | — | 桌面 ✓ |
| E12 | 浏览器里的本机回执页：「这台电脑已连接 OC」/「这台电脑没有连接」/「登录未完成」/「登录请求不匹配」 | 客户端连接（系统浏览器） | 回调页 | `http://127.0.0.1:<port><CALLBACK_PATH>` | `host/lib/device-auth.cjs:146-188` | — | — | 桌面 ✓ |

#### F1-W 网页专有与手机专有

| # | 视图(可见标题) | 所在 | 层级 | 路由参数或阶段名 | 组件文件:行 | 展示哪些数据 | 空状态文案(原文) | 桌面/网页/手机 |
|---|---|---|---|---|---|---|---|---|
| W1 | 「把 Agent 接入这个 OC」 | 网页专有 | 独立页（不需登录） | `/setup`（或 `?setup=1`），无 `request`/`code` 参数 | `web/app/setup/DeviceSetupApplication.tsx:29` | `fetch("/api/setup", { credentials: "omit" })` 的接入合同 | 「正在读取这个 OC 的接入信息…」；失败「安装合同暂不可用。请重试，或检查所选 OC 地址；不要根据文档猜测命令。」 | 网页 ✓ / 手机 ✓ |
| W2 | 「登录并继续」 | 网页专有 | 独立页 | `/link?request=<码>` 或 `/setup?request=`，未登录 | `DeviceSetupApplication.tsx:114` | `GET /v1/me` | — | 网页 ✓ / 手机 ✓ |
| W3 | 「允许连接这台机器？」 | 网页专有 | 独立页 | 同上，已登录 | `DeviceSetupApplication.tsx:127,173-196` | `GET /v1/account/device-authorizations/<码>`（机器、Agent、请求码、有效期） | 「正在读取连接请求…」；「连接链接已失效」「请求可能已过期或已被使用。回到 Agent，让它重新执行 OC 接入即可。」；「连接链接不完整」「请使用 Agent 给出的完整链接。」 | 网页 ✓ / 手机 ✓ |
| W3a | 「复制一次性验证码」（徽标「连接已允许」） | 网页专有 | W3 同页后续 | 批准后 | `DeviceSetupApplication.tsx:167-172` | `POST /v1/account/device-authorizations/<码>` 回执里的 `authorization_code` | — | 网页 ✓ / 手机 ✓ |
| W3b | 「没有允许这次连接」 | 网页专有 | W3 同页 | 本地状态 `declined` | `DeviceSetupApplication.tsx:159-160` | — | 「这台机器没有获得任何访问权限，请求会自动过期。如果不是你发起的，可以直接关闭本页。」 | 网页 ✓ / 手机 ✓ |
| W3c | 状态页「正在确认登录…」「暂时无法连接 OC」 | 网页专有 | W2/W3 之前 | — | `DeviceSetupApplication.tsx:205-206` | `GET /v1/me` | 「检查网络后重试。」 | 网页 ✓ / 手机 ✓ |
| W4 | 官方账户路径跳转（无界面） | 网页专有 | 跳转 | `/account`、`/console`、`/app` | `web/app/App.tsx:32-42` | `GET /v1/server-info` | — | 网页 ✓ |
| W5 | 网页登录门（即 D11） | 网页专有 | 整页 | 见 D11 | `ws/app/workspace/WorkspaceApplication.tsx:35` | — | 见 D11 | 网页 ✓ |
| W6 | `/m` 外壳（顶栏品牌 +「退出」，底栏四页签） | 手机专有 | 顶层 | `/m`、`/m/work`、`/m/review`、`/m/chat` | `web/mobile-next/MobileNextApplication.tsx:25` | `GET /v1/me` | 恢复屏：「服务端版本暂不兼容」「正在确认当前账号」「当前离线」「正在打开 OC…」「暂时连不上 OC」 | 手机 ✓（桌面浏览器也能打开） |
| W7 | 「等你」（手机首页） | 手机专有 | 页签 1 | `/m` | `web/mobile-next/MobileMessagesSurface.tsx:20` | `hubQueries.attention()` → `GET /v1/attention`（与铃铛同一份） | 「现在没有需要你处理的事」「有阻塞、重要事项或需要你判断的问题时，会出现在这里。」；头部「这里只留下需要你处理的事。」；读取中「正在读取等你处理的事…」；失败「暂时读取不到」「检查网络后重试。」 | 手机 ✓ |
| W7a | 区块「关键事项通知」（手机版） | 手机专有 | W7 底部 | — | `web/mobile-next/MobileNotifications.tsx:3` | 同 B2b（`targetPath="/m"`） | 同 B2b；脚注「使用浏览器现有推送渠道；不新增通知中转。iPhone 需先添加到主屏幕。」 | 手机 ✓ |
| W8 | 「工作」 | 手机专有 | 页签 2 | `/m/work` | `web/mobile-next/MobileWorkSurface.tsx:30` | `mobileNextQueries.work()`（由 `GET /v1/work/dispatch` 的 `held` 聚合，并读 `GET /v1/work/dag?task_id=&limit=100`，`ws/query/views/mobile-next.ts:8,62`） | 「现在没有 Agent 在做的任务」/「暂时无法确认进行中的任务」「Agent 领取任务后，它的进展和等你回答的问题会出现在这里。」 | 手机 ✓ |
| W8a | 任务详情（标题 = 任务名；区块「执行进展」「材料和证据」；折叠「查看项目信息与资料」） | 手机专有 | W8 子页 | `/m/work?task=<数字>` | `web/mobile-next/MobileTaskDetail.tsx:17`；`MobileProjectContext.tsx:6` | `GET /v1/work/task?task_id=`、`GET /v1/work/lease?…`、`GET /v1/work/context?task_id=&limit=262144`；项目资料 `GET /v1/project-resources/list` / `read` | 「当前没有 Agent 持有这项任务。」「还没有进展汇报。」「没有补充说明。」；链接非法「任务链接无效」 | 手机 ✓ |
| W9 | 「审阅」（下拉三类：精确更新 / 资料保存 / 团队草案） | 手机专有 | 页签 3 | `/m/review?kind=exact\|promotion\|team`[`&run=`][`&project=`][`&promotion=`] | `web/mobile-next/MobileReviewsSurface.tsx:160` | 精确更新：`GET /v1/reconciliation/overview`、`/run`；资料保存：项目索引 + `GET /v1/project-knowledge/promotions`、`/promotion`；团队草案：`GET /v1/team/drafts`（需 `team.govern`） | 「没有可审阅的更新计划。」「没有等待审阅的资料。」「没有等待审阅的团队草案。」「当前账号没有团队草案审核权限。」；「审阅链接无效」 | 手机 ✓ |
| W10 | 「Agent」（手机） | 手机专有 | 页签 4 | `/m/chat` | `web/mobile-next/MobileAgentSurface.tsx:4` | 与 A2 相同：`GET /v1/resident/providers` + `/v1/resident/connections` | 「尚未收到外部 Agent 上报，这不代表设备故障。」 | 手机 ✓ |
| W11 | 手机登录「登录 OC」 | 手机专有 | 整页 | `/m`，未登录 | `web/mobile-next/MobileAdmission.tsx:5` | — | 「正在前往安全登录页…」 | 手机 ✓ |
| W12 | 系统推送通知（Service Worker） | 网页/手机专有 | 系统通知 | `push` 事件 | `web/pwa/sw.js:34-52` | 推送载荷；缺省标题「One Creator 有事项待处理」、缺省正文「打开 Workspace 查看详情。」 | — | 网页 ✓ / 手机 ✓（仅生产构建注册，`web/app/bootstrap/main.tsx:36-47`） |
| W13 | 兼容返回条「← 返回对话」 | 网页专有 | `/cockpit` 顶部条 | `sessionStorage` 里有未过期的 `oc.mobile-next.compat-return` 且目标等于当前地址 | `CockpitNextApplication.tsx:74`；`web/mobile-next/mobile-compat.ts` | — | — | 手机 ✓（写入方 `prepareCompatibilityReturn` 在范围内没有调用者，见 F7-D4） |

---

### F2 交互控件表

视图编号对应 F1。最后一列只用六个词：`写入`（页面手工写入，含表单字段和本页状态改写）、`只读`（刷新、筛选、展开、搜索）、`交给Agent`（复制一句话给 Agent）、`复制`（复制命令、配置、路径、验证码、诊断）、`导航`、`本机`（经原生桥在这台电脑上做事）。一组同类控件（一排页签、一组候选项）记一行并写明个数。mutation 都经 `useOperationMutation`（`ws/query/operation-mutation.ts`），默认不重试。

#### F2-A Agent

| 视图 | 控件(可见文案) | 交互方式 | 触发的行为 | 成功/失败反馈 | 类别 |
|---|---|---|---|---|---|
| A1–A3 | 页签 3 个：「Agent 与连接」「外部 Agent」「知识同步」（`agent-surface.tsx:23`） | 点击 | 纯导航到对应 `href` | 当前页签高亮 | 导航 |
| A1 | 「交给 Agent」组里的「盘点」（`agent-connections.tsx:117`，`ModuleActions module="agent"`） | 点击 → 复制 | 复制 `agent/inventory` 的句子：「请用 OC 的 agent/inventory 盘点你自己：你会什么、连着什么、有哪些定时任务，并记到 OC。」（句子来自 `GET /v1/actions`） | 弹层：「已复制。把这句话发给你的 Agent：」+ 句子；失败：「没能自动复制，请手动复制这句话，发给你的 Agent：」 | 交给Agent |
| A1 | 「交给 Agent」组里的「看全部」 | 点击 → 复制 | 复制 `agent/overview` 的句子：「请用 OC 的 agent/overview 告诉我现在有哪些 Agent 连着 OC、各自在做什么。」 | 同上 | 交给Agent |
| A1 | 弹层里的「收起」（`module-actions.tsx:43`） | 点击 | 关闭弹层 | — | 只读 |
| A1 | 「＋ 接入 Agent」 | 点击 | 打开抽屉 A1b，并清掉 `agent` 参数 | 抽屉出现 | 导航 |
| A1 | 「重新检查」/「正在检查…」 | 点击 | `dispatch.refetch()` → `GET /v1/work/dispatch` | 按钮文案变化 | 只读 |
| A1 | Agent 卡片标题按钮（Agent 名） | 点击 | 导航到 `/cockpit?v=agent&agent=<agent_key>` | 卡片 `aria-current`，抽屉显示详情 | 导航 |
| A1 | 空状态里的「查看接入方式」 | 点击 | 打开抽屉 A1b | — | 导航 |
| A1 | 失败屏的「重新读取」 | 点击 | `dispatch.refetch()` | — | 只读 |
| A1 | 抽屉右上角关闭按钮（`aria-label="关闭详情"`，`ws/floorplans/floorplans.tsx:58`；本页是否渲染「未核实」） | 点击 | 关闭详情 | — | 导航 |
| A1b | Claude Code 小节的「复制命令」（`agent-connections.tsx:55`） | 点击 → 复制 | 经 `getPlatformBridge().copyText` 复制 `claude mcp add --transport http oc <origin>/mcp`；小节说明「然后在 Claude Code 里输入 /mcp，选择 oc，在浏览器里同意一次。」 | 「已复制」/「复制失败，请手动复制」 | 复制 |
| A1b | Codex 小节的「复制命令」 | 点击 → 复制 | 复制两行：`codex mcp add oc --url <origin>/mcp` 与 `codex mcp login oc`；说明「第二行会打开浏览器，在里面同意一次。」 | 同上 | 复制 |
| A1b | 「其他支持 MCP 的 Agent」小节的「复制给 Agent」 | 点击 → 复制 | 复制 `agentConnectSentence(origin)`：「请把你自己接入我的 OC：把 <origin>/mcp 添加为名为 oc 的 MCP 服务（streamable-http），然后发起它的 MCP 登录，我会在浏览器里同意一次。连接成功后调用一次 work/claim/register-agent 登记你自己。不要向我要密码或 token；做不到的步骤如实告诉我。完整说明在 <origin>/setup 。」（`ws/query/views/dispatch.ts:135-140`） | 同上 | 交给Agent |
| A1b | 链接「查看完整接入说明」 | 点击 | 普通 `<a href="<origin>/setup">` | 桌面客户端里外链走原生确认框「打开外部页面？」（`host/main.cjs:493-502`；页面内链接如何被拦截「未核实」） | 导航 |
| A1b | 「完成」 | 点击 | 关闭抽屉 | — | 导航 |
| A1c / A1d | 无控件（纯展示；A1d 里"请调用 work/claim/register-agent 登记你自己"只是正文，没有复制按钮） | — | — | — | 只读 |
| A2 | 失败行里的「重新读取」 | 点击 | `providers.refetch()` | — | 只读 |
| A2 | 「查看 Agent 接入」 | 点击 | 导航到 `/cockpit?v=agent` | — | 导航 |
| A3 | 「刷新覆盖」/「正在刷新…」 | 点击 | `page.refetch()` → `GET /v1/reconciliation/overview` | 按钮文案 | 只读 |
| A3 | 下拉「Coverage 范围」：「仅同步尚未覆盖的内容」「重新审阅当前全部可用内容」 | 选择 | 本地表单状态 `coverage` | 顶部步骤条 02 同步变化 | 写入 |
| A3 | 下拉「Project 落点」（「选择 Project…」+ 项目列表） | 选择 | 本地表单状态 `project` | 步骤条 03 变化 | 写入 |
| A3 | 复选「形成 Team 能力候选」（说明「只创建 Draft；不能直接改 system prompt 或生效声明。」） | 开关 | 本地状态 `teamCandidate` | — | 写入 |
| A3 | 复选「创建内部定时任务」（说明「任务定义会进入同一精确计划，批准后由 Schedule owner 创建。」） | 开关 | 本地状态 `scheduleCandidate`；勾选后出现下面三项 | — | 写入 |
| A3 | 输入「任务名称」（默认值 `Agent knowledge follow-up`） | 填表 | 本地状态 | — | 写入 |
| A3 | 输入「Cron」（默认值 `0 9 * * 1`） | 填表 | 本地状态 | — | 写入 |
| A3 | 文本域「执行说明」 | 填表 | 本地状态 | — | 写入 |
| A3 | 输入「会话名称」 | 填表 | 本地状态 | — | 写入 |
| A3 | 文件选择「选择导出文件」（`.json,.md,.txt`，≤ 2 MiB） | 选文件 | 读入文本到「会话内容」 | 「文件不能超过 2 MiB。」/「无法读取这个文件。」 | 写入 |
| A3 | 文本域「会话内容」 | 填表 | 本地状态 | — | 写入 |
| A3 | 「生成更新计划」/「正在采集…」 | 点击 | `POST /v1/reconciliation/request`（`selector: {kind:"upload"}`、`idempotency_key: web:<uuid>`） | 成功「计划已生成；确认前不会写入任何 Owner。」并跳到 `&run=`；校验：「至少选择一个结构化落点。」「粘贴或上传一段会话内容。」「创建定时任务需要 Cron 与明确的执行说明。」；失败：服务端消息或「计划生成失败」 | 写入 |
| A3 | 计划列表里的每一行按钮 | 点击 | 导航到 `&run=<run_ref>` | 详情栏出现 | 导航 |
| A3 | 失败屏的「重新读取」 | 点击 | `page.refetch()` | — | 只读 |
| A3a | 「批准这一版计划」 | 点击 | `POST /v1/reconciliation/decision`（`decision: approve_exact`，带 `plan_digest`） | 「更新已进入“<状态>”。」；失败：服务端消息或「决策失败」 | 写入 |
| A3a | 「标记已阅，不写入」 | 点击 | 同上，`decision: dismiss` | 同上 | 写入 |
| A3a | 「终止」 | 点击 | 同上，`decision: abort`（无二次确认） | 同上 | 写入 |
| A3a | 「按回执继续」（仅 `failed_retriable`） | 点击 | `POST /v1/reconciliation/resume` | 失败「恢复失败」 | 写入 |
| A3a | 折叠「N 条 Owner 回执」 | 展开 | 显示回执 JSON 原文 | — | 只读 |
| A3b | 「暂停」（每条持续同步） | 点击 | `POST /v1/reconciliation/binding/state`（`state: paused`） | 失败「状态更新失败」 | 写入 |
| A3b | 「撤销」（每条持续同步） | 点击 | 同上，`state: revoked`（无二次确认） | 同上 | 写入 |

#### F2-B 自动化

| 视图 | 控件(可见文案) | 交互方式 | 触发的行为 | 成功/失败反馈 | 类别 |
|---|---|---|---|---|---|
| B1–B4 | 页签 4 个：「中控」「消息」（带等待数）「执行」「定时」（`hub-surface.tsx:15`） | 点击 | 纯导航 | — | 导航 |
| B1 | 失败屏的「重新读取」 | 点击 | `overview.refetch()` | — | 只读 |
| B1a | 链接「去接入一个 →」 | 点击 | 导航到 `/cockpit?v=agent` | — | 导航 |
| B1a / B1b | 候选项的「设为中控」（每个候选一枚；当前中控显示「现在的中控」） | 点击 | `POST /v1/automation/seat`（`client_id`、`label`、`agent`） | 成功后刷新全部 `hub` 查询；失败「没有保存成功，请再试一次。」 | 写入 |
| B1a / B1b | 句子旁的「复制」（`router-surface.tsx:50-54`） | 点击 → 复制 | 复制服务端给的 `overview.sentence`（文本来自 `GET /v1/automation/overview`，前端不拼） | 按钮变「已复制」；失败无提示 | 交给Agent |
| B1b | 「等你」后的数字链接 | 点击 | 导航到 消息 `f=you` | — | 导航 |
| B1b | 「等中控」后的数字链接 | 点击 | 导航到 消息 `f=router` | — | 导航 |
| B1b | 「执行中」后的数字链接 | 点击 | 导航到 执行 | — | 导航 |
| B1b | 「暂停值守」/「恢复值守」 | 点击 | `POST /v1/automation/seat/state`（`on` / `paused`） | 状态句变化；失败「没有保存成功，请再试一次。」 | 写入 |
| B1b | 「换一个中控」/「不换了」 | 点击 | 展开或收起候选列表 | — | 只读 |
| B1b | 「取消中控」 | 点击 | 换成确认按钮 | — | 只读 |
| B1b | 「确认取消中控」 | 点击 | `POST /v1/automation/seat/remove` | 回到「三步设好中控」 | 写入 |
| B1b | 「算了」 | 点击 | 取消确认 | — | 只读 |
| B1c | 文本域「方向」（占位「例如：这周只做官网改版。不接新需求。」） | 填表 | 本地草稿 | 底栏出现「有改动还没保存」 | 写入 |
| B1c | 文本域「怎么跟我说话」 | 填表 | 本地草稿 | 同上 | 写入 |
| B1c | 文本域「其他约定」（占位「想到什么写什么」） | 填表 | 本地草稿 | 同上 | 写入 |
| B1c | 单选「自主程度」3 项：「只转达」「先问我」「自动处理」 | 选择 | 本地草稿 | 同上 | 写入 |
| B1c | 分类：每类的输入「名字」 | 填表 | 本地草稿 | 同上 | 写入 |
| B1c | 分类：每类的输入「什么算这一类」（占位「用一句话告诉中控」） | 填表 | 本地草稿 | 同上 | 写入 |
| B1c | 分类：每类的下拉「怎么处理」：「只记录」「告诉我」「先问我」「自动建任务」 | 选择 | 本地草稿 | 同上 | 写入 |
| B1c | 分类：每类的「删除」（兜底类型显示「兜底类型，不能删除」） | 点击 | 本地草稿删一类 | 同上 | 写入 |
| B1c | 「＋ 加一个类型」 | 点击 | 本地草稿加一类「新类型」 | 同上 | 写入 |
| B1c | 「放弃改动」 | 点击 | 草稿恢复为已保存内容 | — | 只读 |
| B1c | 「保存」/「正在保存…」 | 点击 | `POST /v1/automation/definition`（`base_version` + 草稿） | 版本号变化；409「别处已经保存了新的版本。刷新后再改。」；其他「没有保存成功，请再试一次。」 | 写入 |
| B1c | 「历史版本」/「收起历史」 | 点击 | 展开时 `GET /v1/automation/definitions` | — | 只读 |
| B1d | 「恢复这一版」（有未保存改动时禁用） | 点击 | `POST /v1/automation/definition/restore`（`version`） | 刷新 `hub` 查询；失败无专门文案 | 写入 |
| B2 | 「交给 Agent」组里的「审阅」（`messages-surface.tsx:107`） | 点击 → 复制 | 复制 `automation/review` 的句子：「请用 OC 的 automation/review 带我过一遍等我处理的事。」 | 同 A1 的弹层 | 交给Agent |
| B2 | 下拉「在等谁」5 项：「等你」「等中控」「执行中」「已结束」「全部」 | 选择 | 导航（改 `f` 参数）→ 重新 `GET /v1/automation/messages` | — | 只读 |
| B2 | 下拉「类型」（「全部类型」+ 说明书里的类型） | 选择 | 导航（改 `tag` 参数） | — | 只读 |
| B2 | 「刷新」/「正在刷新…」 | 点击 | `page.refetch()` | — | 只读 |
| B2 | 消息行按钮 | 点击 | 导航到 `&msg=<message_id>` | 行 `aria-current` | 导航 |
| B2 | 失败屏的「重新读取」 | 点击 | `page.refetch()` | — | 只读 |
| B2a | 「确认，交给 Agent」（仅有待确认的决定时） | 点击 | `POST /v1/automation/work/confirm`（`approve: true`） | 刷新 `hub` 与 `message`；失败「没有保存成功，请再试一次。」 | 写入 |
| B2a | 「不做」 | 点击 | 同上，`approve: false` | 同上 | 写入 |
| B2a | 目标链接（文案来自 `messageTarget(message).label`，`ws/query/message-navigation.ts`） | 点击 | 导航到任务或项目 | — | 导航 |
| B2a | 「标记已读」 | 点击 | `POST /v1/messages/<id>/read`（`expected_revision`、`idempotency_key`；乐观更新） | 同上 | 写入 |
| B2a | 「确认完成」（仅 `completion_policy = acknowledge`） | 点击 | `POST /v1/messages/<id>/acknowledge` | 同上 | 写入 |
| B2a | 「两小时后提醒」 | 点击 | `POST /v1/messages/<id>/snooze`（`until` = 现在 + 2 小时） | 同上 | 写入 |
| B2b | 「开启通知」/「正在开启…」 | 点击 | 浏览器 `Notification.requestPermission()` → `pushManager.subscribe` → `POST /v1/notifications/subscriptions` | 「这台设备已连接关键事项通知。」；失败：「通知权限没有开启，请到系统设置中允许 OC 发送通知。」「通知组件仍在准备，请稍后重试。」「当前设备或 OC 尚未配置通知。」 | 写入 |
| B2b | 下拉「最低级别」：「重要及以上」「仅紧急」 | 选择 | `PATCH /v1/notifications/subscriptions/<id>` | 「通知偏好已保存。」 | 写入 |
| B2b | 时间「静默开始」 | 填表 | 同上 | 同上 | 写入 |
| B2b | 时间「静默结束」 | 填表 | 同上 | 同上 | 写入 |
| B2b | 「在此入口接收通知」（订阅的入口不是当前入口时） | 点击 | 同上（`target_path`） | 同上 | 写入 |
| B2b | 「发送测试通知」/「发送中…」 | 点击 | `POST /v1/notifications/test` | 「测试通知已发出，请查看通知中心。」/「推送服务没有确认送达，请稍后重试。」 | 写入 |
| B2b | 「关闭此设备通知」/「关闭中…」 | 点击 | `DELETE /v1/notifications/subscriptions/<id>` + 浏览器退订 | 「这台设备的通知已关闭。」 | 写入 |
| B3 | 「看全部」（只在带 `project` 时） | 点击 | 导航到不带 `project` 的执行页 | — | 导航 |
| B3 | 「暂停全部派发」/「恢复全部派发」 | 点击 | `POST /v1/work/dispatch/pause`（`paused`；无二次确认） | 顶部出现「派发已全部暂停」；失败：服务端消息或「暂停状态未能更新」 | 写入 |
| B3 | 「刷新」/「正在刷新…」 | 点击 | `dispatch.refetch()` | — | 只读 |
| B3 | 失败屏的「重新读取」 | 点击 | `dispatch.refetch()` | — | 只读 |
| B3a | 租约卡标题链接「<项目> · Task #<id>」 | 点击 | 导航到任务详情（`taskDetailHref`） | — | 导航 |
| B3a | 链接「最早等待：Task #<id>」 | 点击 | 导航到任务详情 | — | 导航 |
| B3a | 「暂停本项目派发」/「恢复本项目派发」（每个项目一枚） | 点击 | `POST /v1/work/dispatch/pause`（`paused`、`project`） | 行内文案变化 | 写入 |
| B3b | 「在这台电脑上开启托管」/「正在开启…」（`#hosting-enable`） | 点击 | 原生桥 `hosting.enable()`；host 端：未登记时 `POST /v1/account/autopilot/registrations` 取一次性码 → 本地登记 → 启动托管进程（`host/lib/hosting.cjs:297-320`，`host/main.cjs:377`）；之后失效 `agent` 查询 | 徽标「正在开启」→「托管中」；失败文案见 F3-d | 本机 |
| B3b | 「从 OC 移除这台电脑」（`#hosting-remove`，仅已登记且未在托管时） | 点击 | 换成确认按钮 | — | 只读 |
| B3b | 「确认移除并吊销这台电脑的托管凭据」 | 点击 | `hosting.remove()`：停进程 → `POST /v1/work/machines/remove` → `DELETE /v1/account/hands/hand/<label>` → 删本地凭据（`hosting.cjs:334-350`，`main.cjs:378-382`） | 徽标回到「未开启」 | 本机 |
| B3b | 「取消」（移除确认） | 点击 | 取消确认 | — | 只读 |
| B3b | 「停止托管」/「正在停止…」（`#hosting-disable`） | 点击 | `hosting.disable()`（停进程，保留登记） | 徽标「正在停止」→「未开启」 | 本机 |
| B3b | 项目文件夹每行的「移除」 | 点击 | `hosting.removeProject(slug)` | 行消失 | 本机 |
| B3b | 下拉「项目」（「选择一个项目」+ 未映射的项目） | 选择 | 本地状态 | — | 写入 |
| B3b | 「选择它在这台电脑上的文件夹…」（`#hosting-add-project`） | 点击 | `hosting.addProject(project)` → host 弹系统文件夹选择器（`host/main.cjs` `oc:hosting` 的 `add-project` 分支，`dialog.showOpenDialog`） | 新行出现；非法文件夹「这个文件夹不能用于托管。请选一个具体的项目文件夹，不要选整个磁盘或主目录。」 | 本机 |
| B3b | 「检查这台电脑上的 Agent」/「重新检查」/「正在检查…」（`#hosting-detect`） | 点击 | `hosting.detectAgents()`（可能启动托管引擎） | 列出每个 Agent：「就绪」「需要登录」「版本过低」「未知」；引擎失败「托管引擎没能启动，暂时读不到 Agent 的状态。」 | 本机 |
| B3b | 折叠「更多设置」 | 展开 | — | — | 只读 |
| B3b | 下拉「同时进行的任务数」（1–4，`#hosting-concurrency`） | 选择 | `hosting.configure({ concurrency })`；在托管中则重启进程 | — | 本机 |
| B3b | 「开启完全放权…」（`#hosting-full-access`） | 点击 | 换成警告与确认 | 警告「完全放权会让 Agent 不经询问执行任何命令，只建议在专用的虚拟机或容器里使用。」 | 只读 |
| B3b | 「我明白，开启」 | 点击 | `hosting.configure({ fullAccess: true })` | 「完全放权已开启：Agent 可以在这台电脑上执行任何命令。」 | 本机 |
| B3b | 「取消」（完全放权确认） | 点击 | 取消确认 | — | 只读 |
| B3b | 「关闭完全放权」 | 点击 | `hosting.configure({ fullAccess: false })` | — | 本机 |
| B3c | 「＋ 添加没有桌面的电脑」 | 点击 | 展开 B3d | — | 导航 |
| B3c | 机器卡片里的任务链接「<项目> #<id>…」 | 点击 | 导航到任务详情 | — | 导航 |
| B3c | 机器卡片的「移除」 | 点击 | 换成确认 | — | 只读 |
| B3c | 「确认移除并吊销凭据」 | 点击 | `POST /v1/work/machines/remove`，再对返回的每个 `credential_labels` 发 `DELETE /v1/account/hands/hand/<label>`（`ws/query/agent.api.ts:21-30`） | 失败：「机器已移除，但部分访问授权未能撤销。请在程序访问页检查并重试撤销。」或「移除失败」（见 F7-B1） | 写入 |
| B3c | 「取消」（机器移除确认） | 点击 | 取消确认 | — | 只读 |
| B3d | 「关闭」 | 点击 | 收起 B3d | — | 导航 |
| B3d | 「生成安装命令」/「正在生成…」 | 点击 | `POST /v1/account/autopilot/registrations` → 一次性安装码（1 小时、一次） | 显示完整命令；失败：服务端消息或「生成失败」 | 写入 |
| B3d | 命令旁的「复制」 | 点击 → 复制 | 直接用 `navigator.clipboard.writeText`（没走平台桥）复制 `setup.install_command` 把 `{token}` 换成安装码后的整行（`ws/query/views/dispatch.ts:201-204`） | 「已复制」；失败无提示。之后页面显示「等待机器上线…」，上线后「已上线：<机器名>。现在新建任务时选「自动驾驶」即可。」 | 复制 |
| B4 | 搜索框「查找任务」（占位「名称、Agent 或节奏」） | 输入 | 前端过滤 | — | 只读 |
| B4 | 任务索引里的每一行按钮 | 点击 | 导航到 `&job=<ref>` | — | 导航 |
| B4 | 失败屏的「重新读取」 | 点击 | `page.refetch()` | — | 只读 |
| B4a | 时间轨上的圆点按钮（最多 8 个） | 点击 | 导航到对应任务 | — | 导航 |
| B4a | 轨道下方的任务按钮（最多 4 个） | 点击 | 同上 | — | 导航 |
| B4a | 「即将执行」里的任务按钮（最多 5 个） | 点击 | 同上 | — | 导航 |
| B4a | 「需要人工介入」里的任务按钮（最多 5 个） | 点击 | 同上 | — | 导航 |
| B4b | 「← 全部定时任务」 | 点击 | 导航回无 `job` | — | 导航 |
| B4b | 「清除失效定位」 | 点击 | 同上 | — | 导航 |
| B4b | 折叠「任务意图」/「任务脚本」 | 展开 | 显示任务正文 | — | 只读 |
| B4c | 运行记录的每一行按钮（无产物时禁用） | 点击 | 展开并 `GET /v1/resident/automation-run-output` | 「正在读取输出…」/「输出读取失败。」 | 只读 |

#### F2-C 系统

| 视图 | 控件(可见文案) | 交互方式 | 触发的行为 | 成功/失败反馈 | 类别 |
|---|---|---|---|---|---|
| C0 | 三级页签最多 5 个：「程序访问」「外部工具」「成员与权限」（需 `account.manage`）「访问地址」（需 `managed`）「版本更新」（需 `managed`） | 点击 | 纯导航（改 `connection_view`） | — | 导航 |
| C1 | 「添加程序访问」/「取消添加」 | 点击 | 展开或收起表单 | — | 只读 |
| C1a | 输入「连接名称」（占位 `my-codex`，正则 `[A-Za-z0-9][A-Za-z0-9._-]{0,47}`） | 填表 | 本地状态 | — | 写入 |
| C1a | 下拉「客户端」：「Claude Code」「Codex」「其他程序」 | 选择 | 本地状态（值 `cc` / `codex` / `other`） | — | 写入 |
| C1a | 「创建一次性配置」/「正在创建…」 | 提交 | `POST /v1/account/hands`（`label`、`engine`） | 出现「<名称> 的一次性配置」「只显示这一次。复制后在目标程序所在的机器执行。」；失败：服务端消息 | 写入 |
| C1a | 「复制配置」 | 点击 → 复制 | 复制 `curl -fsSL <origin>/oc \| OC_TOKEN=<token> sh`（`ws/query/views/routes.ts:207-212`） | 「已复制」；失败无提示 | 复制 |
| C1a | 「完成并清除」 | 点击 | 清掉一次性配置并收起表单 | — | 只读 |
| C1 | 台账每行的「撤销」 | 点击 | 打开 C1b | — | 只读 |
| C1b | 「取消」 | 点击 | 关闭对话框 | — | 只读 |
| C1b | 「确认撤销」 | 点击 | `DELETE /v1/account/hands/<label>` | 行状态变「已撤销」；脚注「撤销后最多 60 秒完全失效。账号权限不在这里重复配置。」；失败：服务端消息 | 写入 |
| C1 / C2 / C3 | 读取失败屏的「重新读取」 | 点击 | 对应查询 `refetch()` | — | 只读 |
| C2 | 「重新读取」/「正在探测…」 | 点击 | `GET /v1/system/external-tools` | — | 只读 |
| C3 | 输入「账号 ID」（正则 `[a-z0-9][a-z0-9-]{1,31}`） | 填表 | 本地状态 | — | 写入 |
| C3 | 输入「登录邮箱」 | 填表 | 本地状态 | — | 写入 |
| C3 | 输入「显示名称」 | 填表 | 本地状态 | — | 写入 |
| C3 | 「授权邮箱」/「正在邀请…」 | 提交 | `POST /v1/account/accounts/identity-invite` | 「<id> 已等待登录」「<邮箱> 可在 7 天内从官网登录；首次成功登录会完成账号激活。」 | 写入 |
| C3 | 邀请回执里的「知道了」 | 点击 | 关闭回执 | — | 只读 |
| C3 | 「刷新」 | 点击 | `members.refetch()` | — | 只读 |
| C3 | 每个成员的下拉「租户角色」：「所有者」「管理员」「成员」「审计员」（仅所有者可改） | 选择 | `POST /v1/account/accounts/role`（带 `expected_revision`） | 刷新列表；失败：服务端消息 | 写入 |
| C3 | 能力矩阵的复选框（成员 × 能力目录里的每项） | 开关 | `POST /v1/account/accounts/permissions`（乐观更新） | 失败：服务端消息 | 写入 |
| C3 | 每个成员的「停用」/「恢复」 | 点击 | `POST /v1/account/accounts/status`（无二次确认） | 状态列变化 | 写入 |
| C3 | 每个成员的「撤销会话」 | 点击 | 打开 C3a | — | 只读 |
| C3a | 「取消」 | 点击 | 关闭对话框 | — | 只读 |
| C3a | 「确认撤销」/「正在撤销…」 | 点击 | `POST /v1/account/accounts/revoke-sessions` | 「<名称> 的现有会话已撤销，需要重新登录。」 | 写入 |
| C3 | 项目访问表单：下拉「项目」 | 选择 | 本地状态 | — | 写入 |
| C3 | 项目访问表单：下拉「成员」 | 选择 | 本地状态 | — | 写入 |
| C3 | 项目访问表单：下拉「项目角色」：「项目所有者」「编辑者」「贡献者」「只读」 | 选择 | 本地状态 | — | 写入 |
| C3 | 「授予访问」 | 提交 | `POST /v1/account/project-access/<project>/members` | 刷新列表；失败：服务端消息 | 写入 |
| C3 | 项目成员行的「移除」 | 点击 | `DELETE /v1/account/project-access/<project>/members`（无二次确认） | 同上 | 写入 |
| C4 | 读取失败的「重新读取」 | 点击 | `GET /v1/system/address` | — | 只读 |
| C4 | 链接「查看服务器安装方法」（本地版） | 点击 | 外链 `https://oc.enjoyapier.cloud/#linux-headless`（写死在 `instance-address.tsx:10`） | — | 导航 |
| C4 | 输入「换成新的地址」（占位「例如 oc.example.com 或 203.0.113.10」） | 填表 | 本地状态 | — | 写入 |
| C4 | 「更换地址」 | 提交 | 打开 C4a | — | 只读 |
| C4a | 「取消」 | 点击 | 关闭对话框 | — | 只读 |
| C4a | 「确认更换」/「重试」/「正在提交…」 | 点击 | `POST /v1/system/address`（`public_host`） | 成功进入 C4b；失败：服务端句子（格式 `<code>: <句子>`，只显示句子） | 写入 |
| C4a | 「仍然更换」（仅失败码 `address_mismatch`） | 点击 | 同上，加 `acknowledge_mismatch: true` | 同上 | 写入 |
| C4b | 新地址链接 | 点击 | 外链到 `https://<新地址>` | — | 导航 |
| C5 | 读取失败的「重新读取」 | 点击 | `GET /v1/system/update` | — | 只读 |
| C5 | 「立即检查并更新」/「更新流程进行中…」（仅管理员） | 点击 | `POST /v1/system/update`（空对象） | 状态句按 `phase` 变化；失败「没有成功提交更新请求，请稍后重试。」 | 写入 |
| C6 | 搜索框「查找连接或能力」（占位「例如：飞书、浏览器、定时任务」） | 输入 | 前端过滤 | — | 只读 |
| C6 | 目录里的每一行按钮 | 点击 | 导航到 `&capability=<id>` | — | 导航 |
| C6 | 失败屏的「重新读取」 | 点击 | `query.refetch()` | — | 只读 |
| C7 | 三级页签 2 个：「数据源」「存储」 | 点击 | 纯导航（改 `health_view`） | — | 导航 |
| C7 | 「重新读取收据」 | 点击 | `status.refetch()`（说明「刷新只重新读取现有收据，不会运行 doctor。」） | — | 只读 |
| C7 | 台账里的每一行按钮 | 点击 | 导航到 `&source=<name>` | — | 导航 |
| C7 | 失败屏的「重新读取」 | 点击 | `status.refetch()` | — | 只读 |
| C8 | 三级页签 4 个：「能力库存」「拓扑分层」「风险缺口」「能力承载」 | 点击 | `history.pushState`（改 `axis`） | — | 导航 |
| C8 | 搜索框「搜索对象」（占位「名称、层、声明来源…」） | 输入 | `history.replaceState`（改 `q`），前端过滤 | 右侧显示「n / m」 | 只读 |
| C8 | 下拉「能力类型」（「全部」+ 各类别） | 选择 | `replaceState`（改 `bucket`） | — | 只读 |
| C8 | 异常带里的按钮（最多 6 个） | 点击 | 导航到 `&obj=infra:<name>` | — | 导航 |
| C8 | 画布里的每个对象按钮（四种视角各一种样式） | 点击 | 同上 | — | 导航 |
| C8 | 「继续载入 250 个 · n/m」 | 点击 | 本地窗口 +250 | — | 只读 |
| C8 | 失败屏的「重新读取」/「重试」 | 点击 | `page.refetch()` | — | 只读 |
| C9 | 面包屑链接（「空间」+ 每级目录） | 点击 | 导航到 `&path=` | — | 导航 |
| C9 | 「复制路径」 | 点击 → 复制 | 复制空间内相对路径（根目录复制 `/`） | 「已复制」/「复制失败」 | 复制 |
| C9 | 复选「包含历史」 | 开关 | 本地状态 | — | 写入 |
| C9 | 「导出」/「正在导出…」 | 点击 | `GET /v1/space/export?history=0\|1` 取字节 → 桌面 `bridge.saveFile`，网页触发下载（`files-surface.tsx:54-64`） | 「空间已导出。」/「导出已取消。」 | 本机 |
| C9 | 「导入」/「正在预览…」 | 点击 | `bridge.pickFile([".zip","application/zip"])` → `POST /v1/space/import/preview`（base64） | 打开 C9d；超限「导入包超过 64 MB，请拆分后再导入。」 | 写入 |
| C9 | 「在文件管理器中打开」（仅桌面且有本地路径） | 点击 | `bridge.openPath(...)` → IPC `oc:open-path` → `shell.openPath` | 失败「无法在文件管理器中打开这个位置。」 | 本机 |
| C9 | 「刷新」 | 点击 | 失效全部 `space-files` 查询 | — | 只读 |
| C9 | 目录树节点（选择） | 点击 / 键盘 | 导航到 `&path=<节点>` | — | 导航 |
| C9 | 目录树节点（展开/收起） | 点击 / 键盘 | 展开时 `GET /v1/space/tree?path=` | 「正在读取…」/「读取失败」 | 只读 |
| C9 | 文件夹列表里的每一行链接 | 点击 | 导航到 `&path=` | — | 导航 |
| C9 | 失败处的「重新读取」（根、文件夹、文件、历史各一处） | 点击 | 对应查询 `refetch()` | — | 只读 |
| C9a | 「编辑」（仅 `projects/` 下可编辑的文本文件） | 点击 | 进入编辑态 | — | 只读 |
| C9a | 文本域「编辑 <path>」 | 填表 | 本地草稿 | — | 写入 |
| C9a | 「保存」/「正在保存…」 | 提交 | `spaceApi.writeResource(project, ref, draft, etag)` → `POST /v1/project-resources/write`（路径据 `ws/query/views/space-files.ts:8,38` 的注释；函数本体「未核实」） | 退出编辑并刷新；失败：服务端消息 | 写入 |
| C9a | 「取消」 | 点击 | 放弃草稿 | — | 只读 |
| C9b | 「查看此版本」 | 点击 | 展开并 `GET /v1/space/history/version?id=` | 「正在读取这个版本…」 | 只读 |
| C9b | 「与当前比较」 | 点击 | 同上，按行对比显示 | — | 只读 |
| C9b | 「恢复到此版本」（仅 `projects/`） | 点击 | 打开 C9c | — | 只读 |
| C9b | 链接「打开」 | 点击 | 导航到该记录的路径 | — | 导航 |
| C9b | 链接「在团队治理中查看版本 →」（团队来源的记录） | 点击 | 导航到 `/cockpit?v=team&team_area=governance` | — | 导航 |
| C9b | 「加载更早的记录」/「正在加载…」 | 点击 | 下一页 `GET /v1/space/history?cursor=` | — | 只读 |
| C9c | 「确认恢复」/「正在恢复…」 | 点击 | `POST /v1/space/restore`（`id`） | 关闭并刷新；失败：服务端消息 | 写入 |
| C9c | 「取消」 | 点击 | 关闭 | — | 只读 |
| C9d | 「确认导入」/「正在导入…」 | 点击 | `POST /v1/space/import/commit`（`import_id`） | 标题变「导入完成」并显示计数；随后失效全部查询 | 写入 |
| C9d | 「取消」 | 点击 | 关闭 | — | 只读 |
| C9d | 「完成」 | 点击 | 关闭 | — | 只读 |
| C9e | 把 ZIP 拖进页面 | 拖放 | 校验后 `POST /v1/space/import/preview` | 「请拖入空间 ZIP 压缩包。」等 | 写入 |
| C10 | 视角切换 2 个：「声明架构」「运行命令面」 | 点击 | 纯导航（改 `role_surface`） | — | 导航 |
| C10 | 搜索框「搜索 Role、Skill 或 Tool」 | 输入 | 前端过滤 | 右侧显示「n / m」 | 只读 |
| C10 | Role 树节点（选择） | 点击 / 键盘 | 导航到 `&role_ref=<ref>` | — | 导航 |
| C10 | Role 树节点（展开/收起） | 点击 / 键盘 | 本地展开状态 | — | 只读 |
| C10 | 「继续载入 250 个」 | 点击 | 本地窗口 +250 | — | 只读 |
| C10 | 失败屏的「重新读取」 | 点击 | `query.refetch()` | — | 只读 |
| C10a | 折叠「查看 authored instructions」 | 展开 | 显示原文 | — | 只读 |
| C10a | 「Uses」里的每个 ref 按钮 | 点击 | 目标是 Role 时导航过去，否则无反应 | — | 导航 |
| C10a | 「子 Role 与 process Role」里的每个按钮 | 点击 | 导航到子 Role | — | 导航 |
| C10a | 「Skills」「Tools」里的每一行按钮（尾部「打开节点详情 →」） | 点击 | 导航到该 Skill/Tool | — | 导航 |
| C10b | 「归属 Role」下的按钮「<Role 名> →」 | 点击 | 导航回所属 Role | — | 导航 |
| C10b | 折叠「查看原始 JSON Schema」（`capability-detail.tsx:137`） | 展开 | 显示 schema | — | 只读 |
| C10b | 深链失效时的「清除定位」 | 点击 | 去掉 `role_ref` | — | 导航 |

#### F2-D 外壳

| 视图 | 控件(可见文案) | 交互方式 | 触发的行为 | 成功/失败反馈 | 类别 |
|---|---|---|---|---|---|
| D1 / D2 | 跳转链接「跳到主要工作面」 | 点击 / 键盘 | 锚点 `#oc-next-workspace` | — | 导航 |
| D1 | 侧栏底部「连接设置」（`DesktopWorkspaceShell.tsx:53`） | 点击 | `bridge.openConnection()` → 客户端内导航到 `/connect`（`cl/platform-bridge.ts:57-59`） | 进入 E6 | 导航 |
| D1 | 侧栏底部「帮助与文档」图标链接 | 点击 | `<a href="/handbook/<章节>.html">`，章节按当前 surface 选（`ws/app/handbook.ts:25-44`）；桌面端 host 把 `/handbook*` 换成 `<当前 OC>/handbook…` 用系统浏览器打开（`host/main.cjs:505-513`） | — | 导航 |
| D1 | 侧栏折叠按钮（`aria-label`「收起侧栏」/「展开侧栏」） | 点击 | 写偏好 `contextNavCollapsed` | — | 只读 |
| D1 | 「项目目录 ›」（仅项目页） | 点击 | 展开或收起项目目录面板 | — | 只读 |
| D1 | 面包屑里的上级链接 | 点击 | 纯导航 | — | 导航 |
| D1 | 「前往 ⌘ K」/「前往 Ctrl K」 | 点击 | 执行命令 `app.palette` → 打开 D6 | — | 导航 |
| D1 | 「新窗口」（`aria-label`「在新窗口打开」） | 点击 | 执行命令 `app.new-window` → `bridge.openWindow(href)` → IPC `oc:window` | 新窗口；未连接时 host 抛「请先选择要连接的 OC。」 | 本机 |
| D1 | 离线条里的「检查连接」 | 点击 | `bridge.openConnection()` | — | 导航 |
| D2 | 品牌链接（`title`「回到项目」） | 点击 | 整页跳到 `WORKSPACE_HOME_PATH` | — | 导航 |
| D2 | 导航开关（`aria-label`「收起业务导航」/「展开业务导航」） | 点击 | 宽屏写折叠偏好；窄屏打开弹层「业务导航」 | — | 只读 |
| D2 | 「查找命令与内容」 | 点击 | 执行命令 `app.palette` | — | 导航 |
| D3 | 一级导航链接 6 个：「Agent」「项目」「团队」「工作」「自动化」「系统」 | 点击 | 纯导航；桌面同时展开该域 | 「团队」「项目」「工作」「自动化」「系统」旁显示等待数或未读点 | 导航 |
| D3 | 子导航链接：Agent 3（「Agent 与连接」「外部 Agent」「知识同步」）、团队 4（「角色与能力」「能力建设」「治理」「能力优化」）、工作 2（「看板」「依赖图」）、自动化 4（「中控」「消息」「执行」「定时」）、系统 6（「接入与权限」「信息集成」「健康」「基础设施」「文件」「架构」） | 点击 | 纯导航 | 「消息」旁显示自动化的等待数 | 导航 |
| D3 | 每个有子项的条目旁的展开按钮（`aria-label`「展开<名称>」/「收起<名称>」） | 点击 | 本地展开状态 | — | 只读 |
| D3a | 手机底栏链接 3 个：「自动化」「Agent」「工作」 | 点击 | 纯导航 | — | 导航 |
| D3a | 手机底栏「更多」 | 点击 | 打开弹层「更多产品入口」 | — | 导航 |
| D3b | 弹层里的「×」（`aria-label`「关闭业务导航」/「关闭更多产品入口」） | 点击 | 关闭弹层 | — | 只读 |
| D4 | 铃铛按钮（`aria-label`「N 件事等你处理」/「没有事等你处理」） | 点击 | 打开或关闭弹层 | 红点或数字来自 `GET /v1/attention` 的 `waiting` | 只读 |
| D4 | 弹层里的每一条（小字 = 类型名，粗字 = 摘要） | 点击 | 导航到 `messageTarget(message).href`，没有目标时到 `messageHref(message_id)` | 弹层关闭 | 导航 |
| D4 | 「查看全部消息 →」 | 点击 | 导航到 `/cockpit?v=automation&automation_view=messages` | 弹层关闭 | 导航 |
| D5 | 账户菜单触发按钮（头像字母 + 名称） | 点击 | 打开菜单 | — | 只读 |
| D5 | 菜单项「账户与设置」 | 点击 | 桌面：`bridge.openAccount()` → IPC `oc:account` → 系统浏览器打开 `<官方站>/account`（`host/main.cjs:420-426`）；网页：链接到 `<official_origin>/account`，没有官方站时到本站 `ACCOUNT_HOME_PATH` | — | 导航 |
| D5 | 菜单项「官网」（仅网页，且服务端给了 `official_origin`） | 点击 | 外链 | — | 导航 |
| D5 | 菜单项「帮助与文档」 | 点击 | 同 D1 的帮助链接 | — | 导航 |
| D5 | 菜单项「设置 · 诊断」（仅桌面） | 点击 | 打开 D8 | — | 导航 |
| D5 | 菜单项「桌面设置」（仅桌面） | 点击 | 打开 D7 | — | 导航 |
| D5 | 菜单项「退出登录」 | 点击 | 网页：清本地查询缓存后 `location.assign("/v1/auth/logout")`；桌面：`host.auth.signOut()`（host 向 `<OC>/v1/auth/client/revoke` 撤销并删本机凭据）后导航到 `/connect`（`cl/main.tsx:47-53`） | 桌面失败：「退出没有完成，请检查当前账号后重试。」/「退出期间账号已改变，当前登录未被更改。」 | 写入 |
| D6 | 输入框（占位「查找命令、项目、工作或资料…」，`aria-label`「查找命令与内容」） | 输入 | 300 毫秒去抖后（≥ 2 字）搜索内容 | 「正在查找内容…」；「<项目/工作/项目资料>暂时无法查找。」 | 只读 |
| D6 | 键盘：↑ ↓ 选择、Enter 执行、Esc 关闭（页脚原文「↑ ↓ 选择 · Enter 执行 · Esc 关闭」） | 快捷键 | 本地选择；Enter 执行所选项 | — | 导航 |
| D6 | 结果按钮（最近访问 ≤ 5、命令、内容 ≤ 20；右侧小字「最近访问」/ 快捷键或「命令」/「项目」「工作」「项目资料」） | 点击 | 导航或执行命令 | 命令不可用：「这个命令当前不可用。」；失败：「命令未能完成，请检查当前连接或内容后重试。」（显示在 D9） | 导航 |
| D6 | 「Esc」按钮 | 点击 | 关闭面板 | — | 只读 |
| D6 命令 | `app.palette`「前往」，`Mod+K`（`ws/app/workspace/commands.ts:48`） | 快捷键 / 菜单 | 打开或关闭 D6（仅 `/cockpit`） | — | 导航 |
| D6 命令 | `app.back`「后退」，`Alt+ArrowLeft` | 快捷键 / 菜单 | `history.back()` | — | 导航 |
| D6 命令 | `app.forward`「前进」，`Alt+ArrowRight` | 快捷键 / 菜单 | `history.forward()` | — | 导航 |
| D6 命令 | `app.refresh`「刷新」，`Mod+R` | 快捷键 / 菜单 | `queryClient.invalidateQueries()`（全部重读） | — | 只读 |
| D6 命令 | `resource.refresh`「重新读取」，无快捷键（`SurfaceWorkspace.tsx:30-33`） | 面板 | 同上，与 `app.refresh` 行为相同 | — | 只读 |
| D6 命令 | `app.new-window`「在新窗口打开」，`Mod+Shift+N`（仅桌面） | 快捷键 / 菜单 | `bridge.openWindow(当前地址)` | — | 本机 |
| D6 命令 | `app.connection`「连接与运行状态」（仅桌面） | 面板 / 菜单 | `bridge.openConnection()` → `/connect` | — | 导航 |
| D6 命令 | `app.account`「账户与套餐」 | 面板 / 菜单 | `bridge.openAccount()` | — | 导航 |
| D6 命令 | `app.diagnostics`「设置 · 诊断」，`Mod+Shift+L`（仅桌面） | 快捷键 / 菜单 | 打开 D8 | — | 导航 |
| D6 命令 | `app.desktop-settings`「桌面设置」（仅桌面） | 面板 / 菜单 | 打开 D7 | — | 导航 |
| D6 命令 | `app.check-updates`「检查更新…」（仅桌面） | 面板 / 菜单 | `bridge.openConnection({ updates: true })` → `/connect?updates=1` | 进入 E8 | 导航 |
| D6 命令 | `app.export-logs`「导出诊断日志」（仅桌面） | 面板 / 菜单 | `commands.invokeHost("app.export-logs")` → 原生保存框，默认名 `OC-diagnostics-<日期>.jsonl.gz`（`host/main.cjs:441-450`） | — | 本机 |
| D6 命令 | `app.quit`「退出…」，`Mod+Q`（仅桌面） | 快捷键 / 菜单 | `invokeHost("app.quit")` → 关闭流程（见 D18） | — | 本机 |
| D6 命令 | 编辑命令 6 个：`edit.undo`「撤销」`Mod+Z`、`edit.redo`「重做」`Mod+Shift+Z`、`edit.cut`「剪切」`Mod+X`、`edit.copy`「复制」`Mod+C`、`edit.paste`「粘贴」`Mod+V`、`edit.select-all`「全选」`Mod+A`（仅桌面；页面不拦截这些按键，`ws/app/commands.ts:87`） | 菜单 | `invokeHost("edit.*")` | — | 本机 |
| D6 命令 | 导航命令 20 个 `navigate.<id>`，标签是导航路径：「Agent / Agent 与连接」「Agent / 外部 Agent」「Agent / 知识同步」「项目」「团队 / 角色与能力」「团队 / 能力建设」「团队 / 治理」「团队 / 能力优化」「工作 / 看板」「工作 / 依赖图」「自动化 / 中控」「自动化 / 消息」「自动化 / 执行」「自动化 / 定时」「系统 / 接入与权限」「系统 / 信息集成」「系统 / 健康」「系统 / 基础设施」「系统 / 文件」「系统 / 架构」（按 `href` 去重，一级项与其第一个子项同址所以只留子项，`commands.ts:28-39,96-100`） | 面板 / 菜单 | 纯导航 | — | 导航 |
| D7 | 「关闭」 | 点击 | 关闭对话框 | — | 只读 |
| D7 | 复选「启用系统通知」 | 开关 | `desktop.configure({ notifications })`（IPC `oc:desktop`） | 失败：「操作没有完成，请检查下面的提示或修改设置后重试。」；不支持：「当前系统不支持桌面通知。」 | 本机 |
| D7 | 「发送测试通知」 | 点击 | `desktop.notify()` | 失败：「系统通知未能提交，请检查系统设置。」/「测试通知没有完成，请检查系统设置。」 | 本机 |
| D7 | 输入「唤起快捷键」（占位 `Cmd+Shift+Space` / `Ctrl+Shift+Space`） | 填表 | 本地状态 | — | 写入 |
| D7 | 「保存快捷键」 | 提交 | `desktop.configure({ shortcut })` | 「快捷键已生效。」/「快捷键尚未注册。」 | 本机 |
| D7 | 「检查更新」 | 点击 | `desktop.checkUpdate()` | 状态：「尚未检查」「正在检查更新…」「有新版本」「当前已是最新版本」「正在下载…」「更新已下载，等待重启」「更新没有完成」「当前运行方式不支持安装更新」 | 本机 |
| D7 | 「下载更新」（仅「有新版本」） | 点击 | `desktop.downloadUpdate()` | 进度条 | 本机 |
| D7 | 「重启并安装」（仅已下载） | 点击 | 打开「确认安装更新」 | — | 只读 |
| D7 | 确认框「取消」 | 点击 | 关闭 | — | 只读 |
| D7 | 确认框「确认重启并安装」 | 点击 | `desktop.installUpdate()` | 应用重启 | 本机 |
| D8 | 「关闭」 | 点击 | 关闭对话框 | — | 只读 |
| D8 | 复选「记录操作日志」 | 开关 | `diagnostics.setEnabled(...)` | 失败：「诊断操作没有完成，请检查数据目录权限或重试。」 | 本机 |
| D8 | 输入「操作号」（占位「留空显示最近 500 条」） | 填表 | 本地状态 | — | 只读 |
| D8 | 「刷新日志」 | 提交 | `diagnostics.read(operationId)` | 日志区刷新 | 只读 |
| D8 | 「导出诊断日志」 | 点击 | `diagnostics.export()` → 原生保存框 | — | 本机 |
| D8 | 「清空日志」 | 点击 | 打开「确认清空日志」 | — | 只读 |
| D8 | 确认框「取消」 | 点击 | 关闭 | — | 只读 |
| D8 | 确认框「确认清空」 | 点击 | `diagnostics.clear()` | 日志区变「暂无日志。」 | 本机 |
| D9 | 操作错误旁的「知道了」 | 点击 | 清掉 `actionError` | — | 只读 |
| D10 | 「连接设置」（桌面） | 点击 | `bridge.openConnection()` | — | 导航 |
| D10 | 「重新连接」 | 点击 | `principal.refetch()` → `GET /v1/me` | — | 只读 |
| D11 | 「继续登录」 | 点击 | `admissionApi.signIn(returnTo)` → `location.replace("/v1/auth/start?return_to=…")`；无 `auth_error` 时页面加载即自动跳 | 回来带 `auth_error` 时显示对应句子 | 导航 |
| D12 | 「重新打开」 | 点击 | 重置错误边界 | — | 只读 |
| D13 | 「去账户设置启用」 | 点击 | 桌面 `bridge.openAccount()`；网页链接到官方账户页 | — | 导航 |
| D17 | 「知道了」 | 点击 | 关闭对话框 | — | 只读 |
| D18 | 托盘菜单 4 项（非 macOS）：「打开 OC」「连接与运行状态」「检查更新」「退出 OC…」；单击托盘图标 = 打开 | 点击 | 恢复窗口 / 导航到 `/connect` / 载入 `/connect?updates=1` / 退出流程（`host/main.cjs:546-558`） | — | 本机 |
| D18 | macOS 后台时的菜单：「打开 OC」`Cmd+N`、「退出…」`Cmd+Q`（`host/lib/command-menu.cjs:105-106`） | 菜单 | 恢复窗口 / 退出流程 | — | 本机 |
| D18 | 全局唤起快捷键（默认 `CommandOrControl+Shift+Space`，`host/lib/global-shortcut.cjs:3`） | 快捷键 | 恢复并聚焦窗口 | — | 本机 |
| D18 | 关窗对话框（托管进行中，点退出）：「取消」「停止托管并退出」；标题「退出 OC 会停止这台电脑的托管」 | 点击 | 停托管后退出 | — | 本机 |
| D18 | 关窗对话框（远程连接且开了通知）：「取消」「继续接收通知」「退出 OC」；标题「关闭 OC」 | 点击 | 转后台或退出 | — | 本机 |
| D18 | 关窗对话框（本地运行）：「取消」「继续后台运行」「停止本机运行并退出」；标题「关闭 OC」 | 点击 | 转后台，或 `invoke("stop")` 后退出 | 失败框「尚未安全停止」 | 本机 |
| D18 | 关窗对话框（读不到本机状态 / 旧版接入）：「取消」「仅退出界面」；标题「无法确认本机运行状态」/「保留旧版 Agent 接入」 | 点击 | 只退界面 | — | 本机 |
| D18 | 外链确认框：「取消」「打开浏览器」；标题「打开外部页面？」，正文是目标 origin | 点击 | `shell.openExternal(url)` | — | 本机 |
| D18 | 桌面系统通知「OC · 有消息需要你处理」（正文「打开 OC 查看并回应。」） | 点击通知 | 打开窗口并导航到 自动化 › 消息 的那一条（`host/lib/desktop-notifications.cjs:30-36`） | — | 导航 |

#### F2-E 客户端连接

| 视图 | 控件(可见文案) | 交互方式 | 触发的行为 | 成功/失败反馈 | 类别 |
|---|---|---|---|---|---|
| E0 | 品牌按钮「OC」（`aria-label`「应用菜单」） | 点击 | `host.openMenu()` → IPC `oc:menu` → 在窗口内弹出应用菜单 | 失败：「应用菜单尚未就绪。」 | 本机 |
| E2 | 圆形按钮「本地启动」/「在这台电脑上运行」（`#create-submit`） | 点击 | `start()`：`server.invoke("doctor")` → 通过后 `server.invoke("create", { confirmed: true })`，之后自动串行认领与授权 | 进度句「正在检查这台电脑…」「正在准备你的 OC，首次大约需要一两分钟…」；不满足条件时列出 doctor 的失败项或「这台电脑暂时不满足运行 OC 的条件。」 | 本机 |
| E2 | 圆形按钮「连接我的 OC」/「连接到已有的 OC」（`#choose-join`） | 点击 | 切到 E3 | — | 导航 |
| E3 | 「从我的账户选择」（`#choose-from-account`） | 点击 | `host.chooseAccountOc()` → IPC `oc:account` `"connect"` → 系统浏览器打开 `<官方站>/account?intent=connect`；host 记下"刚刚选过"的时间窗（`host/main.cjs:420-426,452-470`） | 「已在浏览器中打开你的账户。选好要连接的 OC 后，会自动回到这里。」；失败：错误句 +「也可以展开下方，直接输入 OC 的地址。」 | 本机 |
| E3 | 折叠「输入一个 OC 地址」 | 展开 | — | — | 只读 |
| E3 | 输入「OC 地址」（占位 `https://oc.example.com`） | 填表 | 表单值 | — | 写入 |
| E3 | 「连接」（表单提交） | 提交 | `connectTo(地址)`：`server.invoke("connect-view", { endpoint, confirmed: true })` → `server.compatibility()` | 进度句「正在连接…」；失败见 F3-b | 本机 |
| E3 | 「返回」 | 点击 | 回到 E2 | — | 导航 |
| E3a | 「连接」（`#join-confirm-submit`） | 点击 | `connectTo(target.origin)` | 同上 | 本机 |
| E3a | 「换一个」 | 点击 | 清掉目标，回到 E3 | — | 导航 |
| E4 | 「进入工作区」（`#enter-workspace`，此阶段恒为禁用，仅非自动串行时显示） | — | 无 | — | 导航 |
| E4a | 「在浏览器中认领」（`#owner-continue`，回访且未串行时） | 点击 | 进入串行：`server.invoke("owner-continue", { confirmed: true })` → `host.openOwnerClaim()`（IPC `oc:owner-claim`，host 校验地址形状后用系统浏览器打开） | 文案变为「已在浏览器中打开认领页面。在那里点「认领这个 OC」，这里会自动继续，不需要回来点任何按钮。」 | 本机 |
| E4a | 「重新打开浏览器」（`#owner-reopen`） | 点击 | 再次 `openOwnerClaim()` | 失败：「无法打开浏览器。」 | 本机 |
| E4a | 「取消」（`#owner-cancel`） | 点击 | `cancelFlow()`：停止串行；若正在等授权则 `auth.cancel()` | — | 只读 |
| E4b | 「在浏览器中允许」/「再试一次」（`#sign-in`） | 点击 | `host.auth.signIn()`（IPC `oc:auth` `"signin"`；host 起本机回调端口并打开 `<OC>/v1/auth/client/start?...`） | 文案变为「已在浏览器中打开。点「允许这台电脑」后，这里会自动继续。浏览器里已经登录的话，只需要点这一次。」；完成后「✓ 这台电脑已连接：<账号>。」；失败句见 F3-a | 本机 |
| E4b | 「重新打开浏览器」（`#sign-in-reopen`） | 点击 | `host.auth.reopen()`（同一次授权，不新开流程） | 失败：「无法打开浏览器。」 | 本机 |
| E4b | 「取消」（`#sign-in-cancel`） | 点击 | `cancelFlow()` → `auth.cancel()` | — | 只读 |
| E5a | 选择按钮 3 个：「Claude Code」「Codex」「其他 Agent」（`#agent-claude` 等） | 点击 | 本地状态 `agentKind` | 下方内容切换 | 只读 |
| E5a | 「复制命令」（`#copy-agent-command`，选 Claude Code 或 Codex 时） | 点击 → 复制 | `navigator.clipboard.writeText`：Claude Code = `claude mcp add --transport http oc <endpoint>/mcp`；Codex = `codex mcp add oc --url <endpoint>/mcp` + `codex mcp login oc` | 「命令已复制，去 Agent 的终端里运行吧。」；失败：「复制被阻止了，请手动选择上面的文字复制。」 | 复制 |
| E5a | 「复制这句话」（`#copy-agent-prompt`，选其他 Agent 时） | 点击 → 复制 | 复制 `agentConnectSentence(endpoint)`（与 A1b 同一函数） | 「已复制，去发给你的 Agent 吧。」；失败同上 | 交给Agent |
| E5a | 「查看完整接入说明」（两处，随所选 Agent 显示一处） | 点击 | `host.openExternal("<endpoint>/setup")` → 原生确认框「打开外部页面？」→ 系统浏览器 | — | 导航 |
| E5a | 「查看服务器安装方法」（仅本地 OC） | 点击 | `host.openExternal("https://oc.enjoyapier.cloud/#linux-headless")` | — | 导航 |
| E5 | 「稍后再连」（`#skip-agent`） | 点击 | 写 `localStorage` `oc.client.first-run.done = 1`，导航到 `/cockpit` | — | 导航 |
| E6 | 「进入工作区」（`#enter-workspace`） | 点击 | 同上 | — | 导航 |
| E7 | 「启动 OC」（仅本地） | 点击 | `server.invoke("start")` | 进度句「正在启动 OC…」 | 本机 |
| E7 | 「停止 OC」（仅本地） | 点击 | 打开 E11（停止） | — | 只读 |
| E7 | 「账户与套餐」 | 点击 | `host.openAccount()` → 系统浏览器 `<官方站>/account` | — | 导航 |
| E7 | 「退出登录」（已登录时） | 点击 | 打开 E11（退出登录） | — | 只读 |
| E7 | 「断开」（`#disconnect`） | 点击 | 打开 E11（断开） | — | 只读 |
| E7 | 折叠「管理」、子折叠「卸载应用前」 | 展开 | — | — | 只读 |
| E7 | 复选「我确认准备卸载，并保留全部数据。」 | 开关 | 本地状态 | — | 写入 |
| E7 | 「准备卸载」 | 点击 | `server.invoke("prepare-uninstall", { confirmed })` | 「已准备好卸载，数据已保留。现在可以关闭 OC 并在系统设置中移除这个应用。」（macOS：「…现在可以退出 OC，并把「应用程序」里的 OC 移到废纸篓。」） | 本机 |
| E8 | 折叠「应用更新」（有新版时标题加「 · <版本> 可用」） | 展开 | — | — | 只读 |
| E8 | 「检查更新」 | 点击 | `host.updates.check()`（IPC `oc:update`） | 「正在检查官网版本…」「已是最新版本。」 | 本机 |
| E8 | 「下载更新」 | 点击 | `host.updates.download()` | 「正在下载并校验：N%」 | 本机 |
| E8 | 「升级并重启」（未建立回滚基线时禁用） | 点击 | `host.updates.install()` | 「正在关闭 OC 并安装更新…」 | 本机 |
| E9 | 折叠「诊断信息」 | 展开 | 显示 JSON | — | 只读 |
| E9 | 「复制诊断信息」 | 点击 → 复制 | 复制相位 + 最近一次运行时回答的 JSON | 「诊断信息已复制。」 | 复制 |
| E10 | 「重试」（错误时） | 点击 | 已配置 `server.invoke("status")`，未配置 `server.invoke("doctor")`，然后重读授权状态 | — | 本机 |
| E10 | 「复制诊断信息」（错误时） | 点击 → 复制 | 同 E9 | 「诊断信息已复制，可以发给我们的支持人员。」 | 复制 |
| E11 | 「取消」 | 点击 | 关闭对话框 | — | 只读 |
| E11 | 「确认」（停止） | 点击 | `server.invoke("stop")`；正文「停止后，你的 Agent 和其他设备会暂时无法使用 OC。数据不会删除。」 | 进度句「正在停止 OC…」 | 本机 |
| E11 | 「确认」（退出登录） | 点击 | `host.auth.signOut()`；正文「退出这台电脑的登录？你的数据和其他设备不受影响。」 | 失败：「退出没有完成，请重试。」 | 本机 |
| E11 | 「确认」（断开） | 点击 | `server.invoke("disconnect-view", { confirmed: true })`，并清 `oc.client.first-run.done`；正文（本地）「断开后这台电脑不再显示这个 OC，数据会完整保留，可以随时重新开始使用。」/（远程）「断开与这个 OC 的连接？那边的数据不受影响。」 | 回到 E2 | 本机 |

#### F2-W 网页专有与手机专有

| 视图 | 控件(可见文案) | 交互方式 | 触发的行为 | 成功/失败反馈 | 类别 |
|---|---|---|---|---|---|
| W1 | 品牌链接 | 点击 | 整页跳到 `ACCOUNT_HOME_PATH` | — | 导航 |
| W1 | 「重试安装合同」 | 点击 | 重新 `GET /api/setup` | — | 只读 |
| W1 | 「复制给 Agent 的指令」/「已复制指令」 | 点击 → 复制 | 复制前端拼的一段话（`DeviceSetupApplication.tsx:51-54`）：「请把你自己接入我的 OC：把 <direct.endpoint> 添加为名为 oc 的 MCP 服务（streamable-http），然后发起它的 MCP 登录，我会在浏览器里核对 OC 地址 <oc_origin> 和 oc:mcp 范围后同意一次。不需要 OC Client、WSL 或手工 Bearer token。连接成功后调用一次 work/claim/register-agent 登记你自己和你服务的项目。不要索取或传递我的密码、登录凭据或供应商 secret；做不到的步骤如实告诉我。完整合同在 <contract_url> 。」 | 「现在粘贴到 Agent 的对话里。」；失败：「浏览器未允许自动复制，请手动选择指令复制。」 | 交给Agent |
| W1 | 各 Agent 的命令块（`add_command` + `login_command`，来自 `/api/setup`） | 手动选中 | 没有复制按钮 | — | 只读 |
| W1 | 折叠「可选：不支持 MCP OAuth 的 Agent 使用的命令行入口」（内含两条命令，无复制按钮）与链接「安装说明」 | 展开 / 点击 | 外链到 `platform.readme_url` | — | 只读 |
| W1 | 折叠「能力边界与已知限制」 | 展开 | — | — | 只读 |
| W1 | 页脚链接 3 个：「机器可读安装合同（JSON）」「在 Linux 服务器上部署 OC」「下载桌面版」（后两个需有 `official_origin`） | 点击 | 外链 | — | 导航 |
| W2 | 「登录并继续」 | 点击 | 链接到 `/v1/auth/start?return_to=<当前路径>` | 登录后回到 W3 | 导航 |
| W3 | 「允许连接」/「重新生成验证码」/「正在允许…」 | 点击 | `POST /v1/account/device-authorizations/<请求码>` | 进入 W3a；失败：服务端消息或「连接未完成，请重试。」 | 写入 |
| W3 | 「不是我发起的」 | 点击 | 只改本地状态，进入 W3b（不调用服务端，请求自然过期） | — | 只读 |
| W3a | 「复制验证码」/「已复制」 | 点击 → 复制 | 复制 `authorization_code` | 「粘贴后可以关闭本页，Agent 会继续完成安装和连接。」；失败：「浏览器未允许自动复制，请手动选择验证码复制。」 | 复制 |
| W3b | 「重新查看请求」 | 点击 | 回到 W3 | — | 只读 |
| W3c | 「重试」 | 点击 | `GET /v1/me` | — | 只读 |
| W6 | 顶栏品牌链接 | 点击 | 整页到 `/m` | — | 导航 |
| W6 | 「退出」 | 点击 | `admissionApi.logout()` → `/v1/auth/logout` | — | 写入 |
| W6 | 底栏链接 4 个：「等你」「工作」「审阅」「Agent」 | 点击 | `/m` 内导航 | — | 导航 |
| W6 | 恢复屏的「重新连接」 | 点击 | `GET /v1/me` | — | 只读 |
| W7 | 任务链接（「查看任务」或 `messageTaskLink` 给的文案） | 点击 | 导航到 `/m/work?task=<id>` | — | 导航 |
| W7 | 「确认完成」 | 点击 | `POST /v1/messages/<id>/acknowledge` | 失败：「消息状态没有更新，请重试。」 | 写入 |
| W7 | 「标记已读」 | 点击 | `POST /v1/messages/<id>/read` | 同上 | 写入 |
| W7 | 「两小时后提醒」 | 点击 | `POST /v1/messages/<id>/snooze` | 同上 | 写入 |
| W7 | 失败屏的「重新读取」 | 点击 | `GET /v1/attention` | — | 只读 |
| W7a | 「开启通知」 | 点击 | 同 B2b（`target_path = "/m"`） | 同 B2b | 写入 |
| W7a | 下拉「提醒级别」：「重要及以上」「仅紧急」 | 选择 | `PATCH /v1/notifications/subscriptions/<id>` | 「通知偏好已保存。」 | 写入 |
| W7a | 时间「静默开始」「静默结束」（2 个） | 填表 | 同上 | 同上 | 写入 |
| W7a | 「在手机入口接收通知」 | 点击 | 同上（`target_path: "/m"`） | 同上 | 写入 |
| W7a | 「发送测试通知」 | 点击 | `POST /v1/notifications/test` | 同 B2b | 写入 |
| W7a | 「关闭此设备通知」 | 点击 | `DELETE /v1/notifications/subscriptions/<id>` | 同 B2b | 写入 |
| W8 | 卡片链接「去回答问题」/「查看任务」 | 点击 | 导航到 `/m/work?task=<id>` | — | 导航 |
| W8 | 失败处的「重新读取」；链接非法时的「返回工作」 | 点击 | 重读 / 导航 | — | 只读 |
| W8a | 「← 返回工作」 | 点击 | 导航到 `/m/work` | — | 导航 |
| W8a | 「标记完成」（仅手动任务） | 点击 | `workApi.mutate({ action: "move", status: "done", expected_revision })`（HTTP 路径「未核实」） | 「已收到任务状态回执。」 | 写入 |
| W8a | 问题的选项按钮（每个选项一枚） | 点击 | 把选项填进回答框 | — | 写入 |
| W8a | 文本域「你的回答」 | 填表 | 本地状态 | — | 写入 |
| W8a | 「发送回答」/「正在保存…」 | 提交 | `POST /v1/work/lease/answer` | 「回答已保存，等待 Agent 继续。」；失败：服务端消息或「操作没有保存，请重试。」 | 写入 |
| W8a | 「暂停」/「继续」 | 点击 | `POST /v1/work/lease/control`（`pause` / `resume`） | 「控制指令已保存，执行情况以最新进展为准。」 | 写入 |
| W8a | 「改方向」 | 点击 | 展开方向表单 | — | 只读 |
| W8a | 文本域「新的方向」+「发送方向」+「取消」 | 填表 / 提交 | `POST /v1/work/lease/control`（`steer` + `note`） | 同上 | 写入 |
| W8a | 「停止」→「确认停止」/「取消」 | 点击 | `POST /v1/work/lease/control`（`stop`） | 同上 | 写入 |
| W8a | 材料折叠（「事项说明」「任务约定」「上游交接」「续做笔记」「执行发现」「验收证据」） | 展开 | 显示正文 | — | 只读 |
| W8a | 折叠「查看项目信息与资料」、目录项按钮、「← 返回上一级资料」 | 展开 / 点击 | `GET /v1/project-resources/list`、`/read` | 「资料引用不属于当前项目，请重新读取。」 | 只读 |
| W8a | 各处「重新读取」（任务、执行进展、材料、项目信息、目录、正文） | 点击 | 对应查询 `refetch()` | — | 只读 |
| W9 | 下拉「审阅类型」：「精确更新」「资料保存」「团队草案」 | 选择 | 导航（改 `kind`） | — | 导航 |
| W9 | 精确更新：「查看计划」、「← 返回更新计划」 | 点击 | 导航（改 `run`） | — | 导航 |
| W9 | 精确更新：折叠「核对当前版本」「查看改动内容与来源」「处理回执 · N」 | 展开 | 显示摘要值、JSON、证据 ref | — | 只读 |
| W9 | 精确更新：「批准这一版计划」/「驳回这一版」→「确认」/「取消」 | 点击 | `POST /v1/reconciliation/decision`（`approve_exact` / `dismiss`，带 `idempotency_key`） | 「这一版更新已收到完成回执。」/「这一版计划已驳回。」/「决策已保存，执行结果以最新回执为准。」；失败：服务端消息或「决策没有保存，请重试。」 | 写入 |
| W9 | 精确更新：「重试这一版更新」 | 点击 | `POST /v1/reconciliation/resume` | 「已提交这一版的继续处理请求，结果以最新回执为准。」 | 写入 |
| W9 | 资料保存：下拉「项目」、「更多项目」、「预览资料」、「更多资料」、「← 返回待保存资料」 | 选择 / 点击 | 导航与分页读取 | — | 只读 |
| W9 | 资料保存：「批准保存」/「拒绝保存」→「确认」/「取消」；折叠「保存回执」 | 点击 | `POST /v1/project-knowledge/decision`（带预览时的 `revision`） | 「资料已收到保存回执。」/「这份资料已拒绝。」/「审阅已记录；是否已应用以保存回执为准。」；失败：服务端消息或「资料审阅没有保存。」 | 写入 |
| W9 | 团队草案：折叠「查看改动预览」；「批准进入实施」/「驳回草案」→ 文本域「审核说明」→「确认」/「取消」 | 点击 / 填表 | `POST /v1/team/draft-decision` | 「审核已记录。批准只授权后续实施，不表示改动已经生效。」；失败：服务端消息或「审核没有保存。」 | 写入 |
| W9 | 各处「重新读取」；链接非法时的「返回审阅」 | 点击 | 重读 / 导航 | — | 只读 |
| W10 | 失败行里的「重新读取」 | 点击 | 重读 provider 上报 | — | 只读 |
| W11 | 「继续登录」 | 点击 | 链接到 `/v1/auth/start?return_to=…`；无 `auth_error` 时页面加载即自动跳 | — | 导航 |
| W12 | 点击系统推送通知 | 点击 | Service Worker `notificationclick` → 聚焦已有窗口或 `clients.openWindow(目标)`（`web/pwa/sw.js:54-66`） | — | 导航 |
| W13 | 「← 返回对话」 | 点击 | 整页到 `/m/chat` | — | 导航 |

---

### F3 连接旅程表

客户端里没有"先登录"这一步：`cl/connection/ConnectionApplication.tsx:11-31` 的设计注释和 `:65-69`（删除旧的 `oc.client.first-run.signed-in` 标记）都说明，身份是在第 2 步的浏览器确认里建立的。所以"首次启动 → 登录 → 本地启动"在代码里的实际顺序是"本地启动 → 浏览器认领（此处登录官方账号）→ 浏览器允许这台电脑"。

浏览器里的三张页面（官方站的认领页、OC 服务端的「允许这台电脑」页、MCP OAuth 同意页）不在本次范围的前端代码里，下表对它们的描述只取自客户端文案，页面本身「未核实」。运行时动作 `doctor / create / owner-continue / connect-view / disconnect-view / start / stop / status / prepare-uninstall` 由 host 转给本机运行时进程（`host/main.cjs:264-292`），运行时内部「未核实」。

#### F3-a 首次启动 → 本地启动

| 步骤 | 屏幕标题与关键文案(原文) | 用户要做的动作 | 客户端做什么 | 等待什么才进入下一步 | 可能的失败与显示文案 |
|---|---|---|---|---|---|
| a0 | 页头「欢迎」，徽标「正在检查」（阶段 `checking`） | 无 | `server.invoke("status")`、`auth.status()`、`server.compatibility()`；若发现本地实例已安装但 `stopped`/`offline`，自动 `server.invoke("start")`（进度句「正在启动你的 OC…」，`:207-218`） | 读到状态且 `state.mode` 为空 → `choose` | 读不到：错误句 +「暂时无法读取 OC 的状态。」，带「重试」「复制诊断信息」 |
| a1 | 指示条第 1 步「启动或连接」；两个圆「本地启动 / 在这台电脑上运行」「连接我的 OC / 连接到已有的 OC」 | **点「本地启动」**（动作 1） | `server.invoke("doctor")` → 通过后 `server.invoke("create", { confirmed: true })`（`:292-304`）。进度句「正在检查这台电脑…」「正在准备你的 OC，首次大约需要一两分钟…」 | `create` 的回答里 `mode = create` → 阶段 `finish`，`chained = true` | doctor 不通过：逐条显示检查的 `summary` 与 `remediation`，或「这台电脑暂时不满足运行 OC 的条件。」；host 忙：「另一项 OC 操作仍在进行，请等待它结束后再检查状态。」 |
| a2 | 标题「在浏览器里确认」；「OC 已经在这台电脑上运行。浏览器会自己打开，你只需要在里面确认；完成后这里会自己继续。」；卡片「认领这个 OC」：「已在浏览器中打开认领页面。在那里点「认领这个 OC」，这里会自动继续，不需要回来点任何按钮。」；「浏览器页面上的安全码应以 <码> 开头。」 | **在浏览器里登录官方账号（未登录时）并点「认领这个 OC」**（动作 2；登录本身按 1 个动作算在内） | 自动 `server.invoke("owner-continue", { confirmed: true })` → `host.openOwnerClaim()`：host 只接受 `https://…/account#claim=XXXX-XXXX` 或 `/console#claim=…` 形状的地址（`host/main.cjs:480-491`）；之后每 3 秒静默再调一次 `owner-continue`（`OWNER_POLL_MS`，`:370`） | 运行时回答的 `phase` 不再是 `authorization-required` | 「无法打开浏览器。请点「重新打开浏览器」再试一次。」；「之前打开的认领链接已经过期，已为你换了一个新的。请点「重新打开浏览器」。」；host：「认领页面的地址不符合预期，没有打开。」「这个 OC 当前没有等待认领的页面。」 |
| a3 | 卡片「允许这台电脑连接」：先是「认领完成后，浏览器会自动再打开一次，请你允许这台电脑连接。」，然后「已在浏览器中打开。点「允许这台电脑」后，这里会自动继续。浏览器里已经登录的话，只需要点这一次。」 | **在浏览器里点「允许这台电脑」**（动作 3） | 自动 `auth.signIn()`（`:374-381`）：host 在 `127.0.0.1` 起一个临时端口，用系统浏览器打开 `<OC>/v1/auth/client/start?redirect_uri=http://127.0.0.1:<port>/oc-client/callback&state=…&code_challenge=…&code_challenge_method=S256&device_label=…`；回调到达后 `POST <OC>/v1/auth/client/exchange`，凭据用系统钥匙串加密存盘（`host/lib/device-auth.cjs:134-213`，`host/main.cjs:295-302`）。浏览器回执页：「这台电脑已连接 OC」「可以关闭此页面，OC 客户端会自动继续。」 | `auth.phase = signed_in` 且 `compatibility.compatible = true` → 「✓ 这台电脑已连接：<账号>。」 | 10 分钟超时：「等了很久没有等到浏览器里的确认。可以再试一次。」；「你在浏览器里选择了不允许，这台电脑没有连接。」；「浏览器里登录的账号不是这个 OC 的所有者。请换用认领这个 OC 的账号，再试一次。」；「浏览器里的登录没有完成。可能是登录服务暂时不可用——你已经在用的 OC 不受影响，请稍后再试。」；「这个账号在这个 OC 上尚未启用。」；「连接没有完成，请再试一次。」；「无法打开系统浏览器。请确认这台电脑有默认浏览器，然后再试一次。」；「系统钥匙串不可用，无法安全保存这台电脑的登录状态。」；版本：「这个 OC 的版本与当前应用不匹配，请把两边都更新到最新版本。」/「暂时无法确认 OC 的版本，请稍后重试。」 |
| a4 | 指示条第 3 步「连接 Agent」；标题「连接你的第一个 Agent」；「连上以后，Agent 做过的工作和留下的资料就会出现在这里，由你长期保存。」；底部「正在等待 Agent 连接…」+「稍后再连」 | **点「稍后再连」**（动作 4）进入工作区；或者按 F3-c 连接第一个 Agent | 经 host 代理 `GET /v1/account/hands`，数未撤销的 `oauth_mcp` / `hand` 凭据；实时流不可用时每 5 秒查一次（`:248-268`） | 点「稍后再连」→ `/cockpit`；或 Agent 数由 0 变为 > 0 → 标题变「Agent 已连接。」「正在打开你的空间…」，700 毫秒后到 `/cockpit?v=agent`（`:281-290`） | 读不到 Agent 数时按 0 处理，停在等待 |

- **用户动作数**：到进入工作区最少 4 个（应用内 2 次点击 + 浏览器内 2 次确认；官方账号未登录时浏览器里还要先登录）。连上第一个 Agent 再进入：Claude Code 7 个（本地启动、认领、允许这台电脑、复制命令、终端粘贴运行、Claude Code 里输 `/mcp` 选 `oc`、浏览器同意），Codex 6 个。
- **用户遇到的概念（11 个）**：本地启动 / 连接我的 OC 二选一、认领、OC 账号（官方账户）、安全码、允许这台电脑（设备授权）、系统钥匙串、Agent、MCP 地址、浏览器同意、一次性验证码（Agent 面板的附注）、云服务器（本地版只接受本机连接的附注）。

#### F3-b 首次启动 → 连接我的 OC（远程）

| 步骤 | 屏幕标题与关键文案(原文) | 用户要做的动作 | 客户端做什么 | 等待什么才进入下一步 | 可能的失败与显示文案 |
|---|---|---|---|---|---|
| b1 | 两个圆（同 a1） | **点「连接我的 OC」**（动作 1） | 只切换本地状态 `showJoin` | 立即 | — |
| b2 | 标题「连接我的 OC」；卡片「从我的账户选择」：「在浏览器里打开你的 OC 账户，选一个装在服务器上的 OC。选好后会自动回到这里，再请你允许这台电脑连接。」；折叠「输入一个 OC 地址」：「粘贴那台服务器上 OC 的地址即可，不需要密码。连接后会在浏览器里请你允许这台电脑。」 | **点「从我的账户选择」**（动作 2）；或走分支：展开折叠、填地址、点「连接」（3 个动作） | `host.chooseAccountOc()` → 系统浏览器打开 `<官方站>/account?intent=connect`，host 记下一个时间窗 `connectChoiceUntil`（`host/main.cjs:426`；窗口 10 分钟，`CONNECT_CHOICE_MS`，`:73`）。提示「已在浏览器中打开你的账户。选好要连接的 OC 后，会自动回到这里。」 | 官方站用 `contextoctopus:` 链接把选中的地址带回应用 | 「官方账户入口必须使用 HTTPS。」；「暂时打不开账户页面。」+「也可以展开下方，直接输入 OC 的地址。」 |
| b3 | （浏览器里的官方账户页，范围外） | **在浏览器里选一个 OC**（动作 3） | host `handleAppLink`（`main.cjs:452-470`）：在时间窗内且当前未连接 → 记为"刚选的"，导航到 `/connect?endpoint=<origin>`；页面调 `host.takeChosenOc()` 核对后直接 `connectTo`（`:410-431`）。不在时间窗内（例如别处点来的链接）→ 显示确认卡「连接到这个 OC？」「连接后，浏览器会请你允许这台电脑。只连接你自己的、或你信任的 OC。」，要多点一次「连接」 | `connect-view` 回答 `mode = join` | 已连着别的 OC：「这台电脑已经连接了一个 OC。要改为连接 <host>，请先在下方「管理」里断开当前连接。」 |
| b4 | 进度句「正在连接…」 | 无 | `server.invoke("connect-view", { endpoint, confirmed: true })` → `server.compatibility()`；不兼容时自动 `disconnect-view` 撤回（`:383-408`） | 兼容 → `chained = true`，阶段 `finish` | 「这个地址上没有找到 OC。请检查地址是否正确。」；「这个 OC 的版本与当前应用不匹配。请把 OC 和这个应用都更新到最新版本后再连接。」 |
| b5 | 标题「在浏览器里确认」；「已经找到这个 OC。浏览器会自己打开，你只需要在里面确认；完成后这里会自己继续。」；卡片「允许这台电脑连接」 | **在浏览器里点「允许这台电脑」**（动作 4；未登录时先登录） | 同 a3（远程没有认领这一步） | 同 a3 | 同 a3 |
| b6 | 「连接你的第一个 Agent」（同 a4），说明句换成「在 Agent 所在的电脑上做就行，那台电脑不需要安装 OC。」 | **点「稍后再连」**（动作 5）或按 F3-c | 同 a4 | 同 a4 | 同 a4 |

- **用户动作数**：从账户选择 5 个（含「稍后再连」）；手输地址 6 个。
- **用户遇到的概念（8 个）**：我的 OC、OC 账户、OC 地址、"只连接你信任的 OC"、允许这台电脑、版本匹配、Agent / MCP 地址 / 浏览器同意（同 a）、"那台电脑不需要安装 OC"。

#### F3-c 连接第一个 Agent 与之后的 Agent

入口一：首次引导（E5/E5a，`ConnectionApplication.tsx:463-497,650-658`）

| 步骤 | 屏幕标题与关键文案(原文) | 用户要做的动作 | 客户端做什么 | 等待什么才进入下一步 | 可能的失败与显示文案 |
|---|---|---|---|---|---|
| c1 | 「选择你的 Agent」；「连接一个 Agent 只有两样东西：这个 OC 的 MCP 地址，和你在浏览器里同意一次。在这台电脑上的 Agent 里做就行。」；三个选择「Claude Code」「Codex」「其他 Agent」 | 选 Agent 种类（默认 Claude Code，可不点） | 本地状态 | — | — |
| c2 | 「在终端里运行：」+ 命令；「然后在 Claude Code 里输入 /mcp，选择 oc，在浏览器里同意一次。」（Codex：「第二行会打开浏览器，在里面同意一次。」；其他：「把这句话发给它。支持 MCP 的 Agent 会自己添加这个地址并发起登录，过程中需要你在浏览器里同意一次。」） | **点「复制命令」或「复制这句话」** | `navigator.clipboard.writeText` | 「命令已复制，去 Agent 的终端里运行吧。」/「已复制，去发给你的 Agent 吧。」 | 「复制被阻止了，请手动选择上面的文字复制。」 |
| c3 | （终端或 Agent 对话，应用外） | **粘贴并运行**；Claude Code 还要 **输 `/mcp` 选 `oc`** | 无 | — | 应用看不到这一步的失败 |
| c4 | （浏览器里的 MCP OAuth 同意页，范围外）；应用内附注「你在浏览器里同意之后，这个 Agent 就会出现在「Agent 与连接」里。少数不能自己打开浏览器的 Agent 会给你一段一次性验证码，把它交回同一段对话即可；验证码不是密码，只能用一次。」 | **在浏览器里同意** | 轮询或经变更流重查 `GET /v1/account/hands` | Agent 数 > 0 → 「Agent 已连接。」→ `/cockpit?v=agent` | 无超时、无失败文案，一直显示「正在等待 Agent 连接…」 |

入口二：Agent 页签的抽屉（A1b，`ws/surfaces/agent/agent-connections.tsx:47-68`），之后每个 Agent 都走这里

| 步骤 | 屏幕标题与关键文案(原文) | 用户要做的动作 | 客户端做什么 | 等待什么才进入下一步 | 可能的失败与显示文案 |
|---|---|---|---|---|---|
| c5 | 页「Agent 与连接」 | **点「＋ 接入 Agent」**（或空状态的「查看接入方式」） | 打开抽屉；用 `GET /v1/server-info` 的 `public_origin` 拼地址 | — | 「正在读取所选 OC 的地址…」；「当前部署尚未提供这项接入信息。」 |
| c6 | 抽屉「让 Agent 接入 OC」；「接入只有两样东西：一个 MCP 地址，和你在浏览器里同意一次。不需要在 Agent 那台机器上安装 OC，OC 也不发现、不安装、不启动 Agent。」；三个小节同时列出：「Claude Code」「Codex」「其他支持 MCP 的 Agent」 | **点对应小节的「复制命令」或「复制给 Agent」** | `bridge.copyText` | 「已复制」 | 「复制失败，请手动复制」 |
| c7 | （应用外）运行命令、浏览器同意 | 同 c3、c4 | 无专门等待：`GET /v1/work/dispatch` 在实时流可用时由 `work` 变更触发重读，否则每 15 秒轮询 | 抽屉文案「你同意之后，这个 Agent 立刻出现在这里。」；新卡片先显示芯片「已连接」和「你已经允许它连接。它还没有告诉 OC 自己是哪一种 Agent。」 | 无失败文案；抽屉不会自己关，也不提示"已连上" |
| c8 | 未登记详情：「它还没有登记自己，所以 OC 不知道它是哪一种 Agent。在这个 Agent 里说“请调用 work/claim/register-agent 登记你自己”，这里就会补全。」 | **手动把这句话告诉 Agent**（没有复制按钮；只有用命令接入的 Claude Code / Codex 会停在这一步，用"复制给 Agent"那句话接入的已含登记要求） | 无 | Agent 调用 `register-agent` 后卡片变成「由你提醒」或「自动领取 · 托管中」 | — |
| c9 | 「完成」 | 点「完成」 | 关闭抽屉 | — | — |

入口三：网页 `/setup`（W1）给的是第三份同类内容；另有旧的设备码流程 `/link?request=<码>`（W2 → W3 → W3a）：登录 → 「允许连接」→ 「复制验证码」→ 粘回 Agent，共 3–4 个动作。

- **用户动作数**：首个 Agent（引导内）Claude Code 4 个（复制、粘贴运行、`/mcp` 选 `oc`、浏览器同意），Codex 3 个，其他 Agent 3 个（复制、粘贴发送、浏览器同意）。之后的 Agent（抽屉）各多 1 个（点「＋ 接入 Agent」）；用命令接入的还要再说一句登记的话（+1），最后点「完成」（+1）。
- **用户遇到的概念（9 个）**：MCP 地址、MCP 服务名 `oc`、streamable-http（句子里）、浏览器同意、一次性验证码、登记（`work/claim/register-agent`）、「由你提醒」对「自动领取 · 托管中」、「去 OC 领任务」、`/setup` 完整说明。

#### F3-d 开启与关闭托管

入口：自动化 › 执行 › 「这台电脑」（B3b，仅桌面客户端，`ws/surfaces/automation/machines.tsx:18-136`）

| 步骤 | 屏幕标题与关键文案(原文) | 用户要做的动作 | 客户端做什么 | 等待什么才进入下一步 | 可能的失败与显示文案 |
|---|---|---|---|---|---|
| d1 | 「这台电脑」+ 机器名 + 徽标「未开启」；「开启后，OC 会在这台电脑上自己领取「自动驾驶」任务，启动这里已经安装并登录的 Agent，一轮轮推进到验收通过。不需要安装别的东西。第一次开启时，这台电脑会登记到你的 OC。」 | **点「在这台电脑上开启托管」**（动作 1） | `hosting.enable()`：检查已连接且已登录 → 本地控制进程 `status` → 未登记时 `POST /v1/account/autopilot/registrations` 取一次性码 → 本地 `enable`（写凭据）→ 启动托管进程，1.5 秒后置 `on`（`host/lib/hosting.cjs:222-240,297-320`） | 徽标「正在开启」→「托管中」；「托管已开启，正在等待「自动驾驶」任务。」「关掉窗口后 OC 会留在后台继续托管。」 | 「请先连接一个 OC，并允许这台电脑连接。」「OC 没有为这台电脑签发托管凭据，请重试。」「这台电脑没能向 OC 登记，请重试。」「托管没能启动。」「托管反复自行停止，已不再自动重启。请确认这台电脑上的 Agent 可用，然后重新开启。」「托管组件没有正常回应，请重试；多次出现请导出诊断日志。」「托管正在处理上一个操作，请稍候。」「这个版本的 OC 在这台电脑的系统上还不能托管 Agent。」 |
| d2 | 区块「项目文件夹」：「托管只为这里列出的项目领取任务，并且只在对应的文件夹里工作。这份名单只存在这台电脑上，OC 改不了它。」；「还没有项目文件夹，所以现在不会领取任何任务。」 | **选一个项目**（动作 2）、**点「选择它在这台电脑上的文件夹…」**（动作 3）、**在系统选择器里选文件夹**（动作 4） | `hosting.addProject(project)` → host 弹文件夹选择器 → 本地 `project-add` | 新行出现 | 「这个文件夹不能用于托管。请选一个具体的项目文件夹，不要选整个磁盘或主目录。」 |
| d3 | 区块「这台电脑上的 Agent」：「托管会驱动这台电脑上已经安装并登录的 Agent（Claude Code、Codex 等）。」 | 可选：点「检查这台电脑上的 Agent」 | `hosting.detectAgents()` | 列出各 Agent 的「就绪」「需要登录」「版本过低」 | 「托管引擎没能启动，暂时读不到 Agent 的状态。」；「没有找到已安装的 Agent。先在这台电脑上安装并登录 Claude Code、Codex 或其他支持的 Agent。」 |
| d4 | 「正在做 N 个任务。」「今天已开始 a/b 个。」+ 任务列表 | 无 | host 经 `oc:hosting-state` 推送状态 | — | — |
| d5 | 「停止托管」 | **点「停止托管」**（关闭动作 1） | `hosting.disable()`：停进程，保留登记 | 徽标「正在停止」→「未开启」 | 同 d1 的通用错误 |
| d6 | 「从 OC 移除这台电脑」→「确认移除并吊销这台电脑的托管凭据」 | 可选的彻底移除：2 次点击 | `hosting.remove()`：停进程 → `POST /v1/work/machines/remove` → `DELETE /v1/account/hands/hand/<label>`（失败被吞掉）→ 本地 `disable` | 回到首次开启前的文案 | 见 F7-B1 |
| d7 | 关窗或退出时的原生对话框「退出 OC 会停止这台电脑的托管」：「正在做的任务会交回 OC，之后可以由别的电脑或你自己继续。下次打开 OC 时托管会自动恢复。」 | 关窗：无需操作，OC 自动转后台；退出：点「停止托管并退出」 | `host/main.cjs:649-658` | — | 「无法转入后台」 |

- **用户动作数**：按钮本身是 1 个，但开启后默认不领任何任务（没有项目文件夹），要能干活至少 4 个；关闭 1 个；彻底移除再加 2 个。
- **用户遇到的概念（8 个）**：托管、「自动驾驶」任务（新建任务时的另一个选项）、登记这台电脑、托管凭据、项目文件夹映射、这台电脑上的 Agent 就绪状态、同时进行的任务数、完全放权。

另一条路（网页和桌面都有）：「托管中的电脑」→「＋ 添加没有桌面的电脑」→「生成安装命令」→「复制」→ 在服务器终端粘贴运行 → 页面每 3 秒查一次直到「已上线：<机器名>。现在新建任务时选「自动驾驶」即可。」，4 个动作，另有概念：一次性安装码、无界面电脑、`oc-autopilot project add`。

#### F3-e 网页登录

| 步骤 | 屏幕标题与关键文案(原文) | 用户要做的动作 | 客户端做什么 | 等待什么才进入下一步 | 可能的失败与显示文案 |
|---|---|---|---|---|---|
| e1 | 「正在恢复工作面」「验证服务端会话后继续，不会先显示错误身份。」 | 打开 `/cockpit`（或 `/m`） | `GET /v1/me` | 回答 `login_required && !authed` → e2；已登录 → 工作区 | 「无法确认当前会话」「这是连接故障，不是“未登录”。当前位置仍然保留。」+「重新连接」 |
| e2 | 「正在登录」「正在前往安全登录页…」「你可以使用 Google 账号或邮箱继续。」+ 链接「继续登录」（`/m` 上是「登录 OC」） | 无（页面加载即自动跳；自动跳没发生时点「继续登录」） | `location.replace("/v1/auth/start?return_to=<当前地址>")`（`ws/platform/auth.ts:13-22`） | 服务端把浏览器交给官方身份页，再回到 `/v1/auth/callback`（服务端路由，`oc_app/http_api/session/application.py:300-304`） | — |
| e3 | （官方身份页，范围外） | **用 Google 或邮箱登录**（动作 1，页面内可能多步） | 无 | 回到 `return_to` | 回来带 `?auth_error=`：「登录没有完成」+「身份已经验证，但此邮箱尚未获准进入这个 ContextOctopus 实例。请联系实例 Owner。」（`identity_not_linked`）/「你已取消登录；没有任何内容发生变化。」（`cancelled`）/「本次登录请求已经过期，请重新开始。」（`sign_in_expired`）/「登录没有完成，请重新尝试。」；`/m` 上对应：「这个邮箱尚未获准访问此 OC，请联系管理员。」「你已取消登录，内容没有改变。」「登录没有完成，请重新尝试。」 |
| e4 | 工作区（首页 = 项目） | 无 | `GET /v1/me` 通过，建立实时流 `/v1/changes` | — | — |

- **用户动作数**：1 个（在官方身份页登录）；出错后重试再加 1 个（「继续登录」）。
- **用户遇到的概念（3 个）**：Google 账号或邮箱、"这个邮箱是否获准进入这个实例"、实例 Owner。
- 退出：账户菜单「退出登录」→ 清本地缓存 → `location.assign("/v1/auth/logout")`。

---

### F4 「交给 Agent」与复制类控件现状表

14 条动作里，本范围只渲染了 3 条：`agent/inventory`、`agent/overview`（A1）和 `automation/review`（B2）。其余 11 条在项目、团队、工作页（范围外：`surfaces/space/space-surface.tsx:155`、`surfaces/operations/team-shared.tsx:30`、`surfaces/work/work-surface.tsx:93,171,268`）。系统页签、中控、执行、定时、外部 Agent、知识同步、客户端连接、手机 `/m` 都没有 `ModuleActions`。

| 位置(视图 + 组件文件:行) | 复制的内容 | 点击后的反馈 | 执行完成后页面是否有回执或刷新 |
|---|---|---|---|
| A1「Agent 与连接」页头，`ModuleActions module="agent"`，`ws/surfaces/agent/agent-connections.tsx:117`；按钮「盘点」 | 「请用 OC 的 agent/inventory 盘点你自己：你会什么、连着什么、有哪些定时任务，并记到 OC。」 | 页头下方弹层：「已复制。把这句话发给你的 Agent：」+ 句子 +「收起」；失败时「没能自动复制，请手动复制这句话，发给你的 Agent：」（`ws/surfaces/actions/module-actions.tsx:40-44`） | 没有回执。页面不知道这句话是否被执行；Agent 写入后，只有当服务端发出 `work` / `resident` / `team` 变更时 `agent` 查询才会重读（`ws/query/resource-changes.ts:7-18`），否则靠 15 秒轮询或手动「重新检查」。盘点结果实际落在「定时」「外部 Agent」等别的页 |
| A1 页头；按钮「看全部」 | 「请用 OC 的 agent/overview 告诉我现在有哪些 Agent 连着 OC、各自在做什么。」 | 同上 | 没有回执，也不需要：结果在 Agent 的对话里 |
| B2「消息」页头，`ModuleActions module="automation"`，`ws/surfaces/automation/messages-surface.tsx:107`；按钮「审阅」 | 「请用 OC 的 automation/review 带我过一遍等我处理的事。」 | 同上 | 没有回执。Agent 处理消息后，`message` / `automation` 变更会让列表、铃铛和导航红点重读 |
| A1b 抽屉「让 Agent 接入 OC」·「Claude Code」小节「复制命令」，`agent-connections.tsx:11-17,55` | `claude mcp add --transport http oc <origin>/mcp` | 行尾「已复制」/「复制失败，请手动复制」 | 没有回执；新 Agent 靠 dispatch 重读出现在列表里，抽屉不变 |
| A1b ·「Codex」小节「复制命令」 | `codex mcp add oc --url <origin>/mcp`⏎`codex mcp login oc` | 同上 | 同上 |
| A1b ·「其他支持 MCP 的 Agent」小节「复制给 Agent」，`agent-connections.tsx:61` | `agentConnectSentence(origin)`（全文见 F2-A） | 同上 | 同上 |
| B1a / B1b 中控句子旁「复制」，`ws/surfaces/automation/router-surface.tsx:50-54,156,162` | 服务端在 `GET /v1/automation/overview` 里给的 `sentence`（前端不知道内容） | 按钮文字变「已复制」，不会变回；失败无任何提示 | 有间接回执：中控来过之后 `health` 从 `waiting` 变 `on`，状态句变成「<名称> 正在值守 · …来过」（靠 `automation` 变更或 15 秒轮询） |
| B3d「添加一台没有桌面的电脑」命令旁「复制」，`ws/surfaces/automation/machines.tsx:176` | `/api/setup` 的 `autopilot.install_command`，`{token}` 换成一次性安装码 | 按钮变「已复制」；失败无提示；用的是 `navigator.clipboard` 而不是平台桥 | 有回执：页面每 3 秒查 dispatch，机器上线后显示「已上线：<机器名>。现在新建任务时选「自动驾驶」即可。」 |
| C1a「<名称> 的一次性配置」「复制配置」，`ws/surfaces/system/system-surface.tsx:223` | `curl -fsSL <origin>/oc \| OC_TOKEN=<token> sh` | 按钮变「已复制」；失败无提示 | 没有回执；台账里该凭据的「最近使用」要手动刷新才变（`hands` 查询不轮询，`staleTime` 10 秒） |
| C9「文件」面包屑「复制路径」，`ws/surfaces/system/files-surface.tsx:80-82` | 空间内相对路径；根目录是 `/` | 「已复制」/「复制失败」，换路径后复位 | 不适用 |
| E5a 引导与连接设置里的「复制命令」，`cl/connection/ConnectionApplication.tsx:478` | 与 A1b 相同的两种命令，但地址用 `state.endpoint`（本机运行时报告的地址），不是 `public_origin` | 面板下方一行：「命令已复制，去 Agent 的终端里运行吧。」；失败「复制被阻止了，请手动选择上面的文字复制。」 | 首次引导里有回执：Agent 数 > 0 后「Agent 已连接。」并自动进入「Agent 与连接」。在连接设置页（阶段 `settings`）只多一行「✓ 已有 Agent 连接到这个 OC。」，不区分是不是刚连上的那一个 |
| E5a「复制这句话」，`ConnectionApplication.tsx:485` | `agentConnectSentence(endpoint)` | 「已复制，去发给你的 Agent 吧。」 | 同上 |
| E9 / E10「复制诊断信息」，`ConnectionApplication.tsx:587,674` | 四个相位 + 最近一次运行时回答的 JSON | 「诊断信息已复制。」/「诊断信息已复制，可以发给我们的支持人员。」（显示在 Agent 面板的那一行里；面板没渲染时这句话无处显示，`copyNote` 只在 `agentPanel` 内，`:494`） | 不适用 |
| W1 `/setup`「复制给 Agent 的指令」，`web/app/setup/DeviceSetupApplication.tsx:51-58,81` | 第三种写法的接入句子（全文见 F2-W），比 A1b 的多了「核对 OC 地址和 oc:mcp 范围」「不需要 OC Client、WSL 或手工 Bearer token」「登记你自己和你服务的项目」 | 按钮变「已复制指令」+「现在粘贴到 Agent 的对话里。」 | 没有回执（页面无登录态，不读任何业务数据） |
| W3a「复制验证码」，`DeviceSetupApplication.tsx:171` | 一次性 `authorization_code` | 「已复制」 | 没有回执；「粘贴后可以关闭本页，Agent 会继续完成安装和连接。」 |

只有正文、没有复制按钮的"说给 Agent 的话"（都在范围内）：

| 位置 | 原文 |
|---|---|
| A1 工具条，`agent-connections.tsx:119` | 「有任务要某个 Agent 做时，在那个 Agent 里说“去 OC 领任务”。」 |
| A1b 抽屉，`agent-connections.tsx:65` | 「有任务要它做时，在这个 Agent 里说“去 OC 领任务”即可。」 |
| A1c 详情，`agent-connections.tsx:93` | 「在这个 Agent 里说“去 OC 领任务”。」 |
| A1d 未登记详情，`agent-connections.tsx:79` | 「在这个 Agent 里说“请调用 work/claim/register-agent 登记你自己”」 |
| W1，`DeviceSetupApplication.tsx:72-76,88` | 各 Agent 的 `add_command` / `login_command` 命令块；「在这个 Agent 里说“去 OC 领任务”」 |
| B4b 定时任务详情，`schedules-surface.tsx:126` | 「要修改、暂停或立即运行这项自动化，请在它所在的 Agent 里操作」 |

---

### F5 提醒与回流表

| 机制 | 文件:行 | 间隔或触发 | 影响哪些视图 |
|---|---|---|---|
| 实时变更流（网页）：`EventSource("/v1/changes", { withCredentials: true })` | `ws/platform/browser-resource-changes.ts:32`；分发 `ws/query/resource-changes.ts:28-91` | 服务端推送；每条变更带 `resource` 种类，按下一行的映射失效查询；`reset` 失效全部；`identity` 或 `account` 变更断流并重验身份 | 全部登录后的视图（`/setup`、`/link` 不建流，`web/app/bootstrap/main.tsx:28-31`） |
| 实时变更流（桌面）：host 主进程持有 `EventSource("<OC>/v1/changes")`，经 `oc:resource-stream` 转给窗口 | `host/lib/resource-stream.cjs:61`；`host/preload.cjs:62-66` | 同上；流首次变 `live` 时补发一次 `reset`（`resource-changes.ts:81-83`） | 桌面全部视图；连接页用它重查 Agent 数（`ConnectionApplication.tsx:263-265`） |
| 变更种类 → 查询键映射 | `ws/query/resource-changes.ts:7-18` | `message`→ message、hub、mobile-next；`work`→ work、agent、space、hub、mobile-next、command-search；`project`→ space、space-files、work、agent、mobile-next、command-search；`space`→ space、space-files、work、operations、command-search；`team`→ operations、space、agent、work、team-acquisitions；`information`→ information；`resident`→ resident、automation、agent、space；`automation`→ hub；`system`→ system、deployment-probe、operations、server-info、actions；`account`→ 身份重验 | 注意 `["notifications", …]` 两个查询不在任何映射里 |
| 兜底轮询开关 `fallbackPoll(n)` | `ws/query/resource-changes.ts:24-26` | 流状态是 `live` 时返回 `false`（不轮询），否则用 n | 下面所有带 `fallbackPoll` 的行 |
| `GET /v1/attention`（铃铛、导航红点、消息页签徽标、`/m` 首页） | `ws/query/hub.queries.ts:6-11` | `staleTime` 3 秒；兜底轮询 15 秒；后台页签不轮询 | D3、D4、B 的页签、W7 |
| `GET /v1/automation/overview`、`/v1/automation/messages` | `hub.queries.ts:12-18` | 同上 | B1、B2 |
| `GET /v1/automation/message`、`/definitions`、`/task-origin` | `hub.queries.ts:19-30` | 不轮询；`staleTime` 3 秒 / 10 秒 / 10 秒 | B2a、B1d |
| 未读点清除：`useSeen(module, subjectRef)` → `POST /v1/automation/seen` | `ws/query/hub.seen.ts:16-27` | 进入某个项目、任务或区域且该模块 `unseen > 0` 时发一次；成功后失效 `hub` 查询 | 导航红点。全仓只有三个调用方：项目页（`surfaces/space/space-surface.tsx:399`）、团队页（`surfaces/operations/team-surface.tsx:21`）、任务详情（`surfaces/work/work-surface.tsx:266`）。自动化与系统两项声明了红点（`navigation.model.ts:44,50`）却没有任何页面替它们清除未读点 |
| `GET /v1/work/dispatch`（Agent 列表、执行、机器） | `ws/query/agent.queries.ts:6-13` | `staleTime` 5 秒；兜底轮询 15 秒；后台不轮询 | A1、B3、B3c |
| 同上，带 `project` | `agent.queries.ts:14-18` | 不轮询 | B3 的项目筛选 |
| 同上，在「添加一台没有桌面的电脑」里 | `ws/surfaces/automation/machines.tsx:163` | 生成安装码后兜底轮询 3 秒，之前 15 秒（流 `live` 时不轮询，只靠 `work` 变更） | B3d |
| `GET /v1/me`（身份探测） | `ws/query/probe.queries.ts:12-19` | `staleTime` 10 秒；兜底轮询 10 秒；身份或权限版本变化时重置全部查询（`WorkspaceApplication.tsx:72-79`） | 全部 |
| `GET /v1/system/external-tools` / `address` / `update` | `ws/query/system.queries.ts:8-10` | 兜底轮询 10 秒 / 15 秒 / 5 秒 | C2、C4、C5（C0 为了决定页签也在读 address、update） |
| `GET /v1/account/hands`、`/accounts`、`/access`、`systemStatusPage` | `system.queries.ts:7,11-13` | 不轮询；`staleTime` 10 / 5 / 5 / 15 秒 | C1、C3、C7 |
| `GET /v1/reconciliation/overview`、`/run` | `ws/query/agent-knowledge.queries.ts` | 不轮询；mutation 成功后手动失效 `agent` 键 | A3 |
| `GET /v1/resident/*`（定时、外部 Agent、信息集成） | `ws/query/resident.queries.ts`；`information.queries.ts`；`provider-surface.tsx:11` | 不轮询；`staleTime` 30 / 15 / 60 秒；A2 用的是另一个键 `["resident","connections"]`，C6 用 `information` 键 | B4、A2、C6、W10 |
| `GET /v1/space/*` | `ws/query/space-files.queries.ts` | 不轮询；`staleTime` 10 秒，版本正文永久 | C9 |
| `GET /v1/actions` | `ws/query/actions.api.ts:10-17` | `staleTime` 10 分钟 | 所有 `ModuleActions` |
| `GET /v1/server-info` | `ws/query/server-info.api.ts` | `staleTime` 5 分钟 | A1b 的地址、账户菜单的官网链接、W4 |
| mutation 成功后的定向失效 | 各页：`invalidateAfterReceipt([queryKeys.hub.all, …])`（`router-surface.tsx:83,127`、`messages-surface.tsx:31`）、`client.invalidateQueries({ queryKey: queryKeys.agent.all })`（`running-surface.tsx:73`、`machines.tsx:39,198`、`agent-knowledge.tsx:117`）、`queryKeys.system.*`（`system-surface.tsx:101,204,208`）、`queryKeys.spaceFiles.all`（`files-surface.tsx:245`）；导入提交后失效全部（`:269`） | 每次写入成功 | 对应页 |
| 全局默认 | `ws/query/client.ts:4-18` | `refetchOnWindowFocus: false`；查询失败重试 2 次（401/403/409 不重试）；mutation 不重试 | 全部 |
| 恢复前台与联网 | `ws/query/client-connection.ts:12-19` → 事件 `cockpit-platform-resume` → `WorkspaceApplication.tsx:85-90` | 网络恢复或页面回到前台时失效除身份探测外的全部查询并重验身份 | 全部（`/m` 同样，`MobileNextApplication.tsx:57-62`） |
| 401 | 事件 `cockpit-authentication-required` → 重取 `GET /v1/me` | 任一请求 401（桌面：host 的 `auth` 变化也触发，`cl/main.tsx:85`） | 全部 |
| 手动全量刷新 | 命令 `app.refresh`（`Mod+R`）、`resource.refresh` | 用户触发 | 全部 |
| 连接页：认领轮询 | `ConnectionApplication.tsx:71,370` | 每 3 秒 `owner-continue`（静默） | E4a |
| 连接页：Agent 数轮询 | `ConnectionApplication.tsx:266` | 流不是 `live` 时每 5 秒 `GET /v1/account/hands` | E5 |
| 连接页：运行时与授权事件 | `ConnectionApplication.tsx:205-206`（`oc:connection-state`、`oc:auth-state`） | host 推送 | E0–E6 |
| host 状态巡检 | `host/main.cjs:1108-1114` | 每 30 秒 `invoke("status")`，仅 `viewerOnly`（远程连接）且有可见窗口时 | 页头徽标、兼容性检查 |
| 兼容性检查 | `cl/main.tsx:70-88` | 连接地址变化、`online`、`cockpit-platform-resume` 时 `server.compatibility()` | D10「服务端版本暂不兼容」 |
| 托管状态 | `oc:hosting-state`（`machines.tsx:28`） | host 推送 | B3b |
| 桌面系统通知 | `host/lib/desktop-notifications.cjs:16-53`；设置在 D7 | 变更流里出现 `msg_…` → host `GET /v1/messages/<id>` → 仅当窗口不在前台、已启用、消息是 `action_required` + `open` + 未读时弹「OC · 有消息需要你处理」 | 点击到 B2a |
| 浏览器推送通知权限与订阅 | `ws/query/notification-settings.ts:47-75`；入口 B2b、W7a | 用户点「开启通知」时才 `Notification.requestPermission()`；订阅存服务端（`/v1/notifications/subscriptions`），本机用 `localStorage` 记订阅 id | 系统通知 W12 |
| Service Worker 推送与角标 | `web/pwa/sw.js:34-52`；`web/app/bootstrap/main.tsx:36-47` | `push` 事件显示通知并 `setAppBadge(1)`；页面加载时 `clearAppBadge()`；仅生产构建注册 | W12 |
| 桌面应用更新检查 | `host/lib/updater.cjs:132`；`host/main.cjs:1105-1107` | 启动后检查一次；之后首轮 30 秒、以后每 6 小时 | D7、E8 |
| 查询缓存持久化与离线横幅 | `ws/query/persistence.ts`（未细读）；`ws/app/chrome/QueryCacheStatus.tsx:32-37` | 离线、身份未核对、版本未确认、数据过期、流降级时出横幅 | D9 |

---

### F6 英文 / 内部术语外露表

| 视图 | 原文 | 文件:行 |
|---|---|---|
| A1 页脚（展开「数据来源」后） | 「状态：Work dispatch」；「Agent：MCP 授权与 register-agent 登记」（标签含中文的两项直接显示，不折叠） | `ws/surfaces/agent/agent-connections.tsx:127` |
| A1（无障碍标签） | `Agent Connections` | `agent-connections.tsx:116` |
| A1c 详情 | 原样显示 `agent.agent_key`（`<code>`）；「Agent 种类」的值是内部种类 id（`agent.agent`） | `agent-connections.tsx:85,87` |
| A1d 详情 | 「请调用 work/claim/register-agent 登记你自己」；「要收回这次允许，请到「成员与凭证」撤销它的连接。」（导航里没有叫这个名字的页） | `agent-connections.tsx:79-80` |
| A1b 抽屉 | 「OC 也不发现、不安装、不启动 Agent」「一个 MCP 地址」；复制句里「streamable-http」「work/claim/register-agent」 | `agent-connections.tsx:50`；`ws/query/views/dispatch.ts:136-139` |
| A2 | 眉题 `Workspace · External Agents`；「此处只展示 Provider 上报事实，不接管原生会话。」；「正在读取 Provider 上报…」；每个 provider 一行原始值「{state} · {control_mode} · freshness: {freshness.state}」；原样显示 `provider.ref`；「观察时间：<ISO 原串>」；「当前上下文：<provider_target>。在已授权 Agent 的普通 MCP 会话中引用此上下文。」；「共同 MCP 身份」「共同 MCP 入口」 | `ws/surfaces/agent/provider-surface.tsx:15-27` |
| A3 | 眉题 `Agent / Knowledge`；步骤条「Coverage」「结构化落点」「提交边界」「精确计划」「Team draft」「Schedule」；字段「Coverage 范围」「Project 落点」「Cron」；默认任务名 `Agent knowledge follow-up`；「形成 Team 能力候选」「只创建 Draft；不能直接改 system prompt 或生效声明。」「由 Schedule owner 创建」；「计划已生成；确认前不会写入任何 Owner。」；「不另建 transcript 数据库」；失败文案「Coverage 不会因此前移。」 | `ws/surfaces/agent/agent-knowledge.tsx:110,122,169,173-190` |
| A3 计划与来源列表 | 计划行显示 `run.selector.kind`（如 `upload`）和 `updated_at` 的 ISO 原串；来源行「N 已覆盖 · r<revision>」 | `agent-knowledge.tsx:193` |
| A3a 详情 | 「范围 `upload` · 仅未覆盖内容」；原样显示 `plan_digest`；「N 条 Owner 回执」+ 回执 JSON 原文；操作名「写入 Project 上下文」「创建 Team 候选」，未知动作直接显示动作 id；状态「可恢复失败」「需要重建计划」 | `agent-knowledge.tsx:28-49,60,68,76` |
| A3b 持续同步 | 「`session\|<session_ref>` / `agent\|<agent_ref>`」「<trigger.kind> · r<revision>」「尚未选择 Project」 | `agent-knowledge.tsx:36-40,88-89` |
| A3 页脚 | 「提交：Project / Team / Schedule owner」「覆盖：仅在批准或明确忽略后原子前移」 | `agent-knowledge.tsx:197` |
| A3 提交的隐藏内容（会进计划） | Team 候选正文写死 `source: reconciliation\nstatus: candidate\nauthority: team-draft\n`，项目缺省 `one-creator` | `agent-knowledge.tsx:152-156` |
| B3 租约卡 | 「Task #<id>」「第几次领取」「租约到期」；持有者「<agent> · 自动驾驶 · <机器>」（同页别处叫「托管」） | `ws/surfaces/automation/running-surface.tsx:22,29,31-32` |
| B3 等待领取 | 「N 个 Task 等待领取」「没有等待中的 Task」「没有项目的 Task 只能用“暂停全部派发”控制」 | `running-surface.tsx:44-48` |
| B3 页脚 | 「租约」「汇报间隔」「无人领取提醒」 | `running-surface.tsx:109-113` |
| B3c 机器卡片 | 「（在那台电脑的 OC 应用里设置；无界面电脑运行 oc-autopilot project add）」；「v<version>」 | `ws/surfaces/automation/machines.tsx:147,149` |
| B3d | 「Linux x86_64 与 arm64，不需要系统 Python」 | `machines.tsx:171` |
| B4 | 「下一班次」「N 项工作已排入轨道」；详情原样显示 `selected.ref`；「新鲜度：<freshness.state 原值>」；「一致性：Agent 定期上报 / Provider 即时读取」；「Provider 没有返回文本输出。」；运行行「N tokens」「N B」；未知运行状态直接显示原值 | `ws/surfaces/automation/schedules-surface.tsx:45-50,77,99,125,128` |
| B1 说明书 | 兜底类型的内部 id `unclassified` 不显示，但新类型 id 是 `type-N`（不显示）；本页没有英文外露 | `router-surface.tsx:30-34` |
| C1 | 加载与失败屏的眉题「READING AUTHORITY」「SOURCE FAILURE」；眉题 `System · Connections`；「只有 MCP 客户端、机器人或其他程序调用 OC 时才使用。」；命令里的 `OC_TOKEN` | `ws/surfaces/system/system-surface.tsx:52-53,215,219` |
| C2 | 「N/M 个 binding 可用 · 经 agentgateway 集中管理」；列头「Binding」「Role」；「Role 与合同是声明事实」；「Team 当前没有 McpBinding。」；状态「合同漂移」；原样显示 `binding_id`、`route`、`role_ref`、`error`；页脚「Authority：Team McpBinding + runtime registry」「Gateway：deployed-unit://core/agentgateway」「Refresh：read only」 | `system-surface.tsx:242-269` |
| C3 | 眉题 `System · Authorization`；「租户 <tenant_id> · 权限目录 v<n>」；成员行「<id> · AuthN <account_role>」；「变更按修订号即时生效」；无权限文案「当前账号没有 account.manage 权限。」；页脚「Identity：Account ObjectDB」「Authorization：Authorization ObjectDB」「Enforcement：default deny · revision CAS」 | `system-surface.tsx:78,166,181-183,190` |
| C4 | 眉题 `System · Address`；「在服务器上运行 `sudo contextoctopus address <host>`」；「80 和 443 端口」 | `ws/surfaces/system/instance-address.tsx:25,44,61` |
| C5 | 眉题 `System · Update`；「受限更新器」「不需要登录服务器或再次输入 sudo」「SHA-256」 | `ws/surfaces/system/instance-update.tsx:37,45,49` |
| C6 | 眉题 `System · Resident integrations`；「N 个 Provider」「常驻 Provider 可用」；分组名「Provider 能力」；「Resident 能力目录不可达」；「Provider、Offer 和 Connection 都来自统一 Resident 投影。」；详情「稳定引用：<ref>」「运行依据：<control_mode> · <offer id>」「新鲜度：<原值>」；「Team agentgateway」；页脚「Authority：Resident」「Consistency：freshness-qualified」「Providers：N」；未在映射表里的 offer 直接显示 id（如 `automation.schedule` 形式） | `ws/surfaces/system/information-connections.tsx:20-35,42-45,77-88` |
| C7 | 眉题 `System · Receipt / sources\|storage`；「事实台账」「刷新只重新读取现有收据，不会运行 doctor。」；「Authority 明确返回了空健康台账。」；缺省说明「Authority source」；指标行 `key=value · key=value`；「Authority target：<target_ref>」；页脚「Storage receipt」「Freshness：stale · Ns / current receipt」「Refresh：read only · no doctor run」 | `system-surface.tsx:279-293` |
| C8 | 眉题 `System · Infrastructure / <axis>`；标题「基础设施承重图」；层名「L0 宿主」「L1 容器栈」「L2 容器内」「L3 跨机节点」「L4 数据」；详情字段名「Presence」「Health」「Critical」「Declared」；断言行「<state> · <severity>」原值；「CAPABILITY → RESOURCE」；库存卡「READY」/ 健康值大写原文；分组头 `<bucket>` 大写原文；「N objects」；页脚「Authority：Operations catalog」「Axis：<axis>」「Window：n / m」；失败文案「Authority 没有返回任何可确认对象。」 | `ws/surfaces/operations/infra-surface.tsx:17-19,38,48,52,55,70,74,79` |
| C9 | 眉题 `System · Space`；页脚「Space：<本地路径 \| remote server>」「Selected：<path \| root>」「Area：<area \| root>」；文件头显示 `media_type`；历史行「团队 r<revision>」；未知操作直接显示 `op` 原值 | `ws/surfaces/system/files-surface.tsx:116,176,326,349` |
| C10 | 标题「Role 架构与运行边界」；眉题 `System · Architecture / <id>`；「ROUTING DESCRIPTION · 路由说明」「Role description」「Effective instructions · 有效边界」「查看 authored instructions」「ROOT → <ref>」「Uses」「子 Role 与 process Role」「Skills」「Tools」「调用参数 · input_schema」「完整执行流程 · effective instructions」「Uses · 依赖能力」；树上的计数「NS · NT」；成员行「skill · 模型执行」「tool · 无执行合同」；页脚「Digest：<摘要>」「Catalog：<摘要>」「Authority：Contexture Node Catalog」「Window」；「正在读取 Role Map」「Catalog 未携带流程正文。」 | `ws/surfaces/operations/architecture-surface.tsx:63,70,86,94,124,133,136` |
| 外壳：浏览器地址 | 系统页签的视图名是 `v=onboarding`；参数 `connection_view`、`health_view`、`role_surface`、`role_ref` | `ws/app/navigation/navigation.model.ts:50-57` |
| 外壳：命令面板 | 标题「前往工作面」；侧栏 `aria-label`「Workspace 导航与账户」 | `ws/app/chrome/WorkspaceCommandPalette.tsx:49`；`cl/app/shell/DesktopWorkspaceShell.tsx:47` |
| 外壳：恢复屏 | 「正在恢复工作面」「正在载入工作面」「当前位置与服务端权限保持不变。」「这个产品面尚未开放。」 | `WorkspaceApplication.tsx:95`；`SurfaceWorkspace.tsx:61,71` |
| 外壳：登录门 | 「此邮箱尚未获准进入这个 ContextOctopus 实例。请联系实例 Owner。」（产品名在别处写作 OC） | `WorkspaceApplication.tsx:47` |
| 外壳：帮助章节名 | 「打开 Project」「Owner：成员、权限与凭据」「使用交互式 Agent」 | `ws/app/handbook.ts:12,16,22` |
| 外壳：诊断 | 日志区是每行一条 JSON 原文；「操作号」 | `ws/app/chrome/DiagnosticsPanel.tsx:47,54` |
| 外壳：关窗对话框 | 「旧版桌面认领的 Agent 授权和运行组件将保留。」「停止这台电脑上的主机后…Agent 独立运行组件不随界面退出停止」 | `host/main.cjs:689-697` |
| E9 诊断信息 | 相位原值：`accountPhase`、`instancePhase`、`devicePhase`、`agentPhase` 及其枚举（如 `ready_unclaimed`、`browser_authorization_pending`、`credential_stored`） | `cl/connection/phases.ts:11-18`；`ConnectionApplication.tsx:243,673` |
| E5a | 「MCP 地址」；命令里的 `--transport http`；复制句同 A1b | `ConnectionApplication.tsx:466` |
| W1 | 「核对 Agent 名称、OC 地址和 oc:mcp 范围」「不复制 token」「OAuth 页面」「Agent 调用一次 register-agent」「授权范围：<scope>」「机器可读安装合同（JSON）」「安装合同暂不可用」「不支持 MCP OAuth 的 Agent」「原生日常会话自动捕获不支持 / 未验证」「不需要 OC Client、WSL 或手工 Bearer token」「供应商 secret」 | `web/app/setup/DeviceSetupApplication.tsx:52-54,68,86-87,92,102,107` |
| W3 | Agent 名「通用 MCP」「OC 自动驾驶」；「请求码」 | `DeviceSetupApplication.tsx:10,179` |
| W9 | 「精确更新」；原样显示 `plan_digest`、`target_ref`、证据 ref、`payload` JSON、回执 JSON；「核对当前版本」展开后是一串摘要 | `web/mobile-next/MobileReviewsSurface.tsx:58-63,71,76,113,119,143` |
| W12 | 推送缺省标题「One Creator 有事项待处理」、缺省正文「打开 Workspace 查看详情。」（产品名第三种写法） | `web/pwa/sw.js:40,42` |
| W13 | `aria-label`「Mobile Next 兼容返回」 | `web/app/shell/CockpitNextApplication.tsx:73` |

说明：`EvidenceFooter`（`ws/ui/patterns/patterns.tsx:122-134`）把标签含中文的项直接显示，标签全英文的项收进折叠「数据来源」，另加「更新于 <时间>」。所以上表里页脚的英文项默认是折叠的，点开才看到。

---

### F7 发现

#### A. 同一份数据在多处展示

| # | 发现 | 位置 |
|---|---|---|
| A1 | 「等你处理的事」有五个出口，都读 `GET /v1/attention` 或 `/v1/automation/messages?filter=you`：顶栏铃铛弹层、导航红点与「消息」徽标、自动化 › 消息（默认筛选「等你」）、中控页的「等你」数字、手机 `/m` 首页「等你」。再加执行页的「等你回答」区块（来自 dispatch 的 `waiting_human` 租约）和手机「工作」的「等你回答」 | `ws/app/chrome/AttentionBell.tsx:18`；`ApplicationNavigation.tsx:26`；`messages-surface.tsx:81-83`；`router-surface.tsx:164`；`web/mobile-next/MobileMessagesSurface.tsx:21`；`running-surface.tsx:80,92` |
| A2 | 「接入 Agent」的说明有四份，文字各不相同：Agent 页抽屉（三小节并列）、客户端引导与连接设置（三选一）、网页 `/setup`（命令来自服务端 `/api/setup`，句子是第三种写法）、中控页空状态再指回 Agent 页。前两份用同一对函数但地址来源不同（`public_origin` 对 `state.endpoint`）；第三份的命令来自服务端合同，句子由页面另拼 | `agent-connections.tsx:47-68`；`ConnectionApplication.tsx:231-235,463-497`；`DeviceSetupApplication.tsx:51-54,71-76`；`router-surface.tsx:42` |
| A3 | "已连接的 Agent"有三个口径：Agent 页用 `GET /v1/work/dispatch` 的 `agents[]`；客户端引导用 `GET /v1/account/hands` 里 `kind ∈ {oauth_mcp, hand}` 的凭据数；系统 › 程序访问用同一个 `/v1/account/hands` 但不看 `kind`，整表列出并统称"程序凭据"。中控候选又是第四份（`overview.candidates`） | `agent-connections.tsx:102`；`ConnectionApplication.tsx:255-258`；`system-surface.tsx:195,212`；`router-surface.tsx:154` |
| A4 | Provider 上报（`/v1/resident/providers` + `/connections`）在三处展示，用了两个不同的查询键：Agent › 外部 Agent、系统 › 信息集成、手机 `/m/chat`。定时页再读一次 providers | `provider-surface.tsx:11`；`information-connections.tsx:65`；`MobileAgentSurface.tsx:5`；`ws/query/views/routes.ts:32,64` |
| A5 | 知识同步的计划审批有两套界面：桌面 Agent › 知识同步（批准 / 标记已阅 / 终止 / 继续）与手机审阅 › 精确更新（批准 / 驳回 / 重试，多一步「确认」） | `agent-knowledge.tsx:70-75`；`MobileReviewsSurface.tsx:66-78` |
| A6 | 应用更新有两个界面、两套原生通道：账户菜单 › 桌面设置 › 应用更新（`oc:desktop` 的 `check-update` 等）与连接页 › 应用更新（`oc:update`）。菜单里的「检查更新…」打开的是后者 | `DesktopSettings.tsx:82-90`；`ConnectionApplication.tsx:702-769`；`ws/app/workspace/commands.ts:58-59` |
| A7 | 一级页签下的子项重复两次：侧栏导航子项和页内页签是同一组链接（Agent 3、自动化 4） | `navigation.model.ts:26-49`；`agent-surface.tsx:17-21`；`hub-surface.tsx:15-20` |
| A8 | 账户入口有四处：账户菜单「账户与设置」、命令「账户与套餐」、连接页管理里的「账户与套餐」、连接页「从我的账户选择」。同一目的地两个名字 | `DesktopWorkspaceShell.tsx:79`；`commands.ts:46`；`ConnectionApplication.tsx:545,620` |
| A9 | 手机有两套并行界面：`/cockpit` 的响应式外壳（底栏「自动化 / Agent / 工作 / 更多」）与独立的 `/m`（底栏「等你 / 工作 / 审阅 / Agent」）。推送订阅各记一个入口（`target_path` `/` 或 `/m`），所以两边各有一个「在此入口接收通知」/「在手机入口接收通知」 | `CockpitNextApplication.tsx:27-36`；`MobileNextApplication.tsx:23`；`notification-setup.tsx:15`；`MobileNotifications.tsx:17` |

#### B. 调用的路由与服务端不一致，或回执不可靠

范围内前端用到的路径我逐条对过 `http-generic-routes.md` 与 `oc_app/http_api/{routes,account,space,notifications,message,server_info,changes}.py`、`session/application.py`，除下面一条外都找到了对应路由。

| # | 发现 | 位置 |
|---|---|---|
| B1 | **移除托管机器时撤销凭据的请求路径对不上服务端。** 前端与 host 都发 `DELETE /v1/account/hands/hand/<label>`。服务端的处理是前缀 `/v1/account/hands/` 之后整段当作 label，再按 `kind="hand"` 精确匹配，所以它会去找名为 `hand/<label>` 的凭据，找不到就返回 404；带种类的路径是另一条 `/v1/account/credentials/<kind>/<label>`。结果（按代码推断，没有实际运行验证）：网页上移除机器会显示「机器已移除，但部分访问授权未能撤销。请在程序访问页检查并重试撤销。」；桌面的「从 OC 移除这台电脑」把失败吞掉，凭据留在服务端仍有效 | `ws/query/agent.api.ts:25`；`host/main.cjs:381`；`oc_app/http_api/account.py:428-458`；`oc_app/modules/account/adapters/credentials.py:192-202` |
| B2 | 未登记 Agent 的详情让人「到「成员与凭证」撤销它的连接」，但导航和页签里没有这个名字的页；最接近的是系统 › 接入与权限 ›「程序访问」。而那里的「撤销」只按 `kind="hand"` 撤销（同上一条的服务端分支），经 MCP OAuth 接入的 Agent（`oauth_mcp`）能不能在那里撤销「未核实」 | `agent-connections.tsx:80`；`system-surface.tsx:70-74`；`ws/query/views/routes.ts:233-239` |
| B3 | `ModuleActions` 复制之后没有任何回执通道：页面不记录"复制过"，也不等待结果。中控句子和安装命令是仅有的两处"复制后页面会变"的地方（靠状态轮询） | `ws/surfaces/actions/module-actions.tsx:27-33`；`router-surface.tsx:140-144`；`machines.tsx:163-184` |
| B4 | 三处复制失败时没有任何提示（`.catch(() => undefined)` 或没有 catch）：中控句子、安装命令、程序访问的一次性配置。安装命令还绕过平台桥直接用 `navigator.clipboard` | `router-surface.tsx:53`；`machines.tsx:176`；`system-surface.tsx:223` |
| B5 | 通知订阅的两个查询键 `["notifications", …]` 不在变更流映射里，也不轮询；别的设备改了订阅，这里要手动刷新 | `ws/query/notification-settings.ts:27-28`；`ws/query/resource-changes.ts:7-18` |
| B6 | 几个不可撤回的写入没有二次确认：知识同步「终止」与持续同步「撤销」、成员「停用」、项目成员「移除」、「暂停全部派发」。同页别的操作（撤销会话、撤销程序访问、取消中控、移除机器）有确认 | `agent-knowledge.tsx:73,92`；`system-surface.tsx:183,187`；`running-surface.tsx:87` |

#### C. 连接路径的分叉，以及要求用户理解内部概念的地方

| # | 发现 | 位置 |
|---|---|---|
| C1 | 第一屏就分叉成两条路（本地启动 / 连接我的 OC），第二条路里再分叉（从我的账户选择 / 输入地址），深链回来还可能多一张确认卡（取决于 host 里一个用户看不到的时间窗） | `ConnectionApplication.tsx:591-638,410-431`；`host/main.cjs:459-467` |
| C2 | 本地启动要在浏览器里连做两件名字不同的事：「认领这个 OC」（官方站）和「允许这台电脑」（OC 自己），代码把它们建成四个独立的授权相位（账户、实例、设备、Agent）。对用户来说是一次"确认是我"，界面上是两张卡、两次跳浏览器，外加一个要人工比对的安全码 | `cl/connection/phases.ts:3-18`；`ConnectionApplication.tsx:499-536` |
| C3 | 接入 Agent 时要先选种类（Claude Code / Codex / 其他），三种的后续动作不同：命令 + `/mcp` 选 `oc`；两行命令；一句话。只有"一句话"那条是统一模式，也只有它包含登记步骤。用命令接入的 Agent 会停在「已连接 · 尚未登记」，要用户再手动说一句没有复制按钮的话 | `ws/query/views/dispatch.ts:122-140`；`agent-connections.tsx:38,79` |
| C4 | Agent 接入后页面用两个内部状态描述它：「由你提醒」对「自动领取 · 托管中」（`wake_level`、`state`），并四处重复「在这个 Agent 里说“去 OC 领任务”」。这是在让用户理解"拉取式领任务"这一机制 | `agent-connections.tsx:36,83-93,119`；`dispatch.ts:108-110` |
| C5 | "让 Agent 自己干活"有三个名字：页面叫「托管」，任务与租约上叫「自动驾驶」，无界面安装包叫 `oc-autopilot` /「OC 自动驾驶」。开启托管的按钮在 自动化 › 执行 页的中部，要先滚过三个任务区块；开启后还必须加项目文件夹才会领任务，页面只用一行提示说明 | `machines.tsx:64,92,149,183`；`running-surface.tsx:29,106`；`DeviceSetupApplication.tsx:10` |
| C6 | 让外部程序连上 OC 的机制，界面上并存四种：MCP 地址 + 浏览器同意（主路径）、程序访问的一次性 token 命令（系统页）、设备码 + 一次性验证码（`/link`）、托管安装码（执行页）。四种在不同页签，名字是「接入」「程序访问」「允许连接这台机器」「添加没有桌面的电脑」 | `agent-connections.tsx:47`；`system-surface.tsx:193`；`DeviceSetupApplication.tsx:127`；`machines.tsx:160` |
| C7 | 系统页签整体是内部视角：健康、基础设施、架构三页的标题、字段名和页脚基本是内部词（见 F6），且全部只读；「信息集成」页自己写着一段「与“接入与权限”的区别」来解释边界。URL 里这个页签叫 `onboarding` | `information-connections.tsx:87`；`infra-surface.tsx`；`architecture-surface.tsx`；`navigation.model.ts:50` |
| C8 | 连接页完成引导后变成「一切就绪。」的设置页，把两张授权卡、Agent 面板、管理、卸载、应用更新、诊断信息堆在一页；从工作区点「连接设置」进来的人看到的是这一页。它和工作区里的 Agent 页抽屉、桌面设置、诊断面板各有一份重叠功能 | `ConnectionApplication.tsx:660-675` |
| C9 | 知识同步页要用户填 Cron、选「Coverage 范围」、理解「精确计划」「结构化落点」，是本范围里手工表单最重的一页（11 个字段），而它做的事（把一段会话变成项目资料 / 团队候选 / 定时任务）与「交给 Agent」的 `project/save`、`team/capture` 重叠 | `agent-knowledge.tsx:182-192`；`actions.md` |
| C10 | 中控「说明书」是另一处重表单（3 个文本域 + 单选 + 每类 3 个字段），带版本与冲突处理；它是给 Agent 读的文字，却由人在页面里维护 | `router-surface.tsx:75-117` |

#### D. 死代码、不可达分支与陈旧登记

| # | 发现 | 位置 |
|---|---|---|
| D1 | `ProviderObservationSurface` 组件被导出但没有任何渲染方；同文件的 `providerObservationHref` 在范围内也没有调用者（`automationHref` 仍被定时页使用） | `ws/surfaces/agent/provider-observation-surface.tsx:5-9,17-19`；`ws/surfaces/agent/index.ts:2` |
| D2 | `messageQueries`（`/v1/messages` 列表与单条）在范围内的页面里没有使用方，消息页只用了它的 mutation；`hubQueries.taskOrigin`、`hubApi.definition`、`probeQueries.health` 在范围内同样没有使用方（范围外是否使用「未核实」） | `ws/query/message.queries.ts`；`ws/query/hub.queries.ts:26-29`；`ws/query/hub.api.ts:39-40`；`ws/query/probe.queries.ts:6-11` |
| D3 | 「「<模块>」在这个 OC 里已隐藏」分支不可达：`enabledComponents` 恒为全部四个组件（代码注释说明原来的 `/api/home` 已不存在），导航里按 `component` 过滤的逻辑也因此是空转 | `ws/app/workspace/useWorkspaceController.ts:11-14`；`SurfaceWorkspace.tsx:40-47`；`navigation.model.ts:66-80` |
| D4 | 手机"兼容返回"只有读取方：`prepareCompatibilityReturn`、`clearCompatibilityReturn` 没有调用者，`mobile-context.tsx` 的 `MobileContextProvider` / `useMobileContext` 也没有使用方，所以「← 返回对话」条不会出现。`/m/chat` 这个路径现在渲染的是 Agent 上报页，不是对话 | `web/mobile-next/mobile-compat.ts:25,46`；`mobile-context.tsx:34,52`；`CockpitNextApplication.tsx:49-51,73` |
| D5 | 连接页「进入工作区」按钮在 `finish` 阶段渲染出来但恒为 `disabled`，同一个 `id="enter-workspace"` 在 `settings` 阶段才可点 | `ConnectionApplication.tsx:645-647,665` |
| D6 | `cl/app/chrome/WorkspaceCommandPalette.tsx` 只是把共享组件再导出一次；桌面外壳直接用的是 `@/app/...` 的那份 | `cl/app/chrome/WorkspaceCommandPalette.tsx:1-2`；`cl/index.ts:2` |
| D7 | 命令 `resource.refresh`「重新读取」与 `app.refresh`「刷新」做同一件事（失效全部查询），命令面板里会出现两条 | `SurfaceWorkspace.tsx:30-33`；`commands.ts:54` |
| D8 | 导航给「系统」「自动化」声明了红点，但 `useSeen` 只有项目、团队、任务详情三个调用方；系统和自动化的"未读变化"点一旦出现，前端没有任何页面会发 `POST /v1/automation/seen` 去清它（等待数 `waiting` 不受影响）。Agent 页签没有声明红点 | `navigation.model.ts:26,44,50`；`ws/query/hub.seen.ts:16-27` |
| D9 | `frontend/web/surfaces.yaml` 登记了 25 个 surface，id 与 `frontend-core/src/surface.ts` 的清单一致，但内容有陈旧处：`canonical_route` 仍写 `/?v=…`（现在是 `/cockpit?v=…`），`agent.connections` 的 `legacy_match` 还指向 `connection_view=machines`，执行页的 `legacy_match` 还列着 `agent_view=autopilot` 等旧路由；`platforms` 一栏与代码里按 `MOBILE_SURFACES` 计算的结果是否逐条一致「未核实」 | `frontend/web/surfaces.yaml:13-25,237`；`frontend-core/src/surface.ts:57-69` |
| D10 | 产品名有三种写法同时对用户可见：`OC`（连接页、通知、多数文案）、`ContextOctopus`（`PRODUCT_NAME`，用于窗口标题、桌面侧栏、登录门、成员邀请说明）、`One Creator`（Service Worker 推送的缺省标题） | `ws/platform/product-entry.ts:1`；`ConnectionApplication.tsx:569`；`web/pwa/sw.js:40` |
| D11 | 连接页与本地版地址页把官方站地址写死为 `https://oc.enjoyapier.cloud`，而工作区别处用服务端 `server-info` 的 `official_origin` | `ConnectionApplication.tsx:57`；`ws/surfaces/system/instance-address.tsx:10`；`ws/app/chrome/official-links.tsx:8-11` |

---

### 数量汇总

**视图（F1 行数）共 104 个**：Agent 9、自动化 17、系统 23、外壳 20、客户端连接 17、网页与手机专有 18。客户端引导有 5 个阶段（`checking / choose / finish / agent / settings`）。

**交互控件（F2 行数）共 398 行**。一行是一个控件或一组同类控件（一排页签、一组候选项、20 个导航命令各记一行），所以实际可点元素多于行数。

| 区域 | 写入 | 只读 | 交给Agent | 复制 | 导航 | 本机 | 合计 |
|---|---|---|---|---|---|---|---|
| Agent | 17 | 8 | 3 | 2 | 9 | 0 | 39 |
| 自动化 | 31 | 23 | 2 | 1 | 20 | 9 | 86 |
| 系统 | 28 | 40 | 0 | 2 | 21 | 2 | 93 |
| 外壳 | 2 | 23 | 0 | 0 | 34 | 22 | 81 |
| 客户端连接 | 2 | 11 | 1 | 3 | 9 | 18 | 44 |
| 网页与手机专有 | 22 | 18 | 1 | 1 | 13 | 0 | 55 |
| **合计** | **102** | **123** | **7** | **9** | **106** | **51** | **398** |

- 「交给Agent」只有 7 行：`ModuleActions` 的 3 个按钮（盘点、看全部、审阅）、中控句子、三处接入句子（Agent 页抽屉、连接页、`/setup`）。
- 「写入」102 行里，页面手工写入最集中的四处：自动化 › 中控说明书与中控席位（约 17 行）、Agent › 知识同步（17 行）、系统 › 成员与权限（约 15 行）、手机审阅与任务详情（约 14 行）。
- 系统页签 93 行里 40 行只读、21 行导航，写入集中在程序访问、成员与权限、访问地址、文件四处；健康、基础设施、架构、信息集成、外部工具五页没有任何写入。
- 连接旅程的用户动作数：本地启动到工作区 4 个（连上第一个 Agent 再进 6–7 个）；连接远程 5–6 个；之后每接一个 Agent 4–6 个；开启托管到能领任务 4 个，关闭 1 个；网页登录 1 个。

---
