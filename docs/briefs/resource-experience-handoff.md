# 资源页统一交互与动作带：交接

> 日期：2026-11-25。分支 `feat/resource-experience`，从 master `d2874d8c5` 拉出。
> 设计：[规格](../work/wi_20261125-resource-experience-unification/context/spec.md)（第二版，18.4 节记了实现时的调整）。
> 决策：[ADR 0174](../adr/0174-the-action-ribbon-is-a-three-row-band-availability-is-declared-one-public-origin.md)。
> 设计稿：预览分支 `preview/resource-experience`（README 里六张图）。实现后的截图：同一分支的 `implemented/` 目录。

## 一、结论

规格的五个阶段都已实现：E（Agent 接入地址）、A（共享壳与返回恢复）、R（动作带）、B（三类卡片墙）、C（四类详情树）。
开发机能跑的检查见第三节；测不了、必须在测试机或真机上看的见第四节。

做了什么，一句话一条：

- **一个对外地址**：`oc_app/http_api/public_origin.py`。server-info 的 `public_origin` 与接入合同的 `oc_origin` 出自同一个函数；
  请求推出的地址对非本机主机一律用 HTTPS；合同拒绝发布的地址以 422 返回并写明是哪一个；两个环境变量不一致时启动日志警告。
- **接入页**：只显示当前 OC 的地址；一个推荐的复制入口（上次用过的 → 服务端列出的第一条命令 → 通用一句话），
  其余方式与「已允许的访问」默认折叠；地址读不到、不是 HTTPS、两处不一致时分别说明原因，不给复制按钮。
- **动作目录**：每行多了 `icon`、`prominent`、`variants`、`requires`、`danger`。条件词汇表在
  `frontend/contract/actions.ts` 的 `ACTION_CONDITIONS`，`check_actions` 读它。`team/organize` 有三种真实的做法
  （全面整理 / 只查重叠 / 只查过时），procedure 第 3 步写明了收窄时怎么做（`_PINS` 与角色图已刷新）。
  分组修正：归档这次会话 → Organize，历史版本 → Review。
- **动作带**：`surfaces/resource/ribbon.tsx` + `query/views/ribbon-layout.ts`（纯函数排布，单元测试）。
  三排 108px、范围标识、大小两种尺寸、拆分按钮与做法菜单（菜单底部显示所选做法的原句）、组内「更多」、整组收起、
  悬停卡片（原句、待填的空标出）、复制后浮出的提示、方向键在带子里移动（Tab 进出一次）。
- **页面模板**：集合态是卡片墙（工作是看板），详情态是「返回箭头 + 只过滤树的搜索 + 树」加对象。
  卡片墙排序（`query/views/resource-ranking.ts`）：等你处理的在前，其余按使用账本的衰减分、再按最近活动；一次浏览冻结顺序，每批 24 张，返回时恢复批次、滚动和焦点。
- **使用账本（热度）**：按所有者的意见做成框架能力——Contexture 的 `contexture.usage`（contexture-mcp master `202b414`，框架 ADR 026），
  OC 的锁文件已升到这个提交。Agent 的 Tool 调用由框架记录（Tool 声明碰到的对象），页面写入由路由声明后记录，
  打开一个对象由页面上报 `POST /v1/usage/views`；`GET /v1/usage?prefix=` 给页面排序。数据在存储根下 `state/usage.sqlite`，
  `OC_USAGE_LEDGER=off` 关闭。设计与出入见 `docs/briefs/usage-ledger-design.md` 第七节。
- **详情的统一解剖**（所有者在实现中途提出）：`resource.css` 的 `.oc-object*` 与 `.oc-status`，四个对象页共用标题与状态、事实行、小节、框内分行的列表；
  能点的行悬停、当前、焦点三种反应四页一致且与树一致；卡片上的状态也改成同一个点和词；各页旧的同类样式和不再渲染的侧栏列表样式已删除。
- **四个页面**：项目（标签筛选；树 = 项目层级 + 当前项目的概况与目录）、团队（来源筛选；树 = 来源分组 + 团队树里的上下级）、
  Agent（两台以上机器有归属时按机器分组，否则平铺）、工作（树 = 项目 → 一件完整工作 → 要先完成的任务）。

## 二、与设计不同的地方

| # | 规格 | 实际 | 原因 |
|---|---|---|---|
| 1 | 7.4「一个任务有多个上游时只挂在一个上游下面」 | 树往下列的是「要先完成的任务」；一个任务同时是几个任务的前置时挂在离 root 最近的那个下面，行尾「⤴ 也在 #x」 | root 是没有任务等它的终点，原文方向写反；规格 18.4 已改 |
| 2 | 5.1 工作列内「等你回答在前、最近活动」，卡片写「阻塞 2 小时」 | 列内顺序沿用服务端；卡片说明只用状态与规模（「卡住了 · 3 个任务」） | 看板列接口不带时间和租约状态，加字段是服务端改动，本轮没做（第五节） |
| 3 | 5.1 团队「成员最近变更时间」 | 取自右栏改动记录里该成员的最近一条 | 名册接口不带时间 |
| 4 | 7.2 团队树「没有父级的放未分组」 | 第一层按来源（培养中 / 我沉淀的 / 内置），其内按已接纳团队树的上下级嵌套；没有上级的就在来源下第一层 | 来源是名册给的真实事实；团队树只在打开成员时读取，读到之前是平铺 |
| 5 | 8.1「桌面端经本地通道访问时的 Host 头」需先在真机复现 | 没有复现条件；后端改成无论 Host 头如何都不会再拼出非本机的 `http://` | 见第四节 T1 |
| 6 | 9.6「去领任务」在筛选后写明范围 | 句子未改（它本来就说「去 OC 领一个任务」）；筛选时范围标识仍是「全部工作」，副行写「看板只显示「X」」 | 改句子要改 procedure 与 pin；现在的说法已经是全局 |
| 7 | 8.1 「查看连接详情」 | 桌面端打开连接设置；网页版去「主机 › 概览」 | 连接页只在桌面端存在 |
| 8 | — | `account.py` 里登录回调用的 `_request_origin` 没有改成同一个函数 | 它不是 Agent 接入地址；改它会影响登录，本轮不动 |
| 9 | 5.2「热度以后再考虑」、16「不采集使用数据」 | 做了：使用统计由 Contexture 账本提供，OC 只是应用；规格 5.2、16 与 ADR 0174 第 5 条已改 | 所有者决定这是框架的通用能力 |
| 10 | 使用账本设计「客户端给后台请求打标」 | HTTP 读取一律不记，只记写入与页面上报的「打开」 | 列表读取不是对每一项的使用；不记读就不必给每个后台请求打标 |

## 三、开发机上的检查

2026-11-25，开发机（Linux，无头 Chromium）。「master 上同样失败」都在 master `30996cfca` 的干净工作树上复跑确认过。

| 检查 | 结果 |
|---|---|
| 工作区单元测试 `frontend/workspace` `npm test` | 147 / 147 |
| 工作区 `tsc -b`、`npm run lint`；网页 `npm run lint` | 通过 |
| 网页 UI 合同（actions、layout、smoke、a11y、agent-adapters、setup、managed-team） | 130 通过；setup.spec 第 4、5 条失败，master 上同样失败 |
| 新的 `ui-contract/object-anatomy.spec.ts`（四页同一解剖、行悬停与树一致、卡片与详情同一状态词） | 2 / 2 |
| 桌面端 UI 合同（desktop-workspace、management-scope、command-system） | 52 / 53；「离线不冒充可用 Agent」一条 master 上同样失败 |
| 系统旅程 `bash e2e/run.sh check`（按改动选出 7 条） | J02、J03、J07、J08、J10、J16 通过；J01 失败，master 上同样失败（邀请后的状态提示没出现，与本次无关） |
| OC 后端：`test_usage_ledger`、`test_graph_*`、`test_http_diagnostics`、`test_public_origin` 等 92 条 | 通过；另有 `test_graph_team` 的「38 个 Profile」一条在 master + 旧 Contexture 上同样失败（实际 34） |
| `check_oc_app_architecture`、`check_oc_app_contracts`、`check_http_api`、`check_actions`、`check_routing_surface`、`ops/generate_runtime.py --check` | 通过 |
| Contexture 全量（`contexture-mcp` `202b414`）：pytest、ruff、pyright | 2793 通过；ruff、pyright 0 错误 |

截图：预览分支 `preview/resource-experience` 的 `implemented/`（12 张，含暖黑配色与 1100 宽）。

## 四、测试机和真机要看的

开发机上的界面合同用的是假数据（`frontend/web/ui-contract/fixtures.ts`），真实服务端、真实 Agent、桌面客户端窗口都没跑过。

### T1 Agent 接入地址（最优先）

1. **本机 OC**（桌面客户端「本地启动」）：Agent › 接入 Agent，「当前接入到」应是 `http://127.0.0.1:<端口>`，标签「这台电脑上的 OC」；
   推荐的那条命令里的地址与它一致。
2. **私有云 OC（域名）**与**私有云 OC（IP + Let's Encrypt IP 证书）**：「当前接入到」是 `https://…`，标签「你的私有云」，
   所有可复制内容都用这个地址。
3. 在私有云上**故意不传 `X-Forwarded-Proto`**（或去掉 `OC_APP_PUBLIC_URL` 与 `OC_PRIVATE_PUBLIC_ORIGIN` 再启动）：
   地址仍是 `https://<主机>`，不再出现「当前部署尚未提供这项接入信息」。
4. 把 `OC_PRIVATE_PUBLIC_ORIGIN` 设成与 `OC_APP_PUBLIC_URL` 不同：启动日志出现一条 `differ` 警告，页面只用前者。
5. 真复现一次原来的「读不到地址」，确认是不是规格 1.3 列的原因；如果是别的原因，记下来（第二节第 5 条）。
6. 用推荐的那条命令真的接入一个 Agent（Claude Code 或 Codex），同意后回到「全部 Agent」能看到它。

### T2 动作带（真实系统字体和真实数据）

1. Windows（微软雅黑）与 macOS（苹方）下，项目详情 1440 / 1280 / 1100 / 900 宽各看一次：带子 108px、不横向滚动、
   大动作两行名字不被截断、组名在底部居中。
2. 13 寸屏（1280×800 左右）上，带子加高后内容区是否够用（规格 18.3）；觉得挤就记下来，退路是把组名行并入下边线。
3. 悬停卡片：交给 Agent 的显示原句，待填的空（「整理会话」的「项目：＿」）标成提醒色；直接执行的不显示原句。
4. 团队 › 整理团队 ▾：三种做法，菜单底部的原句随高亮变化；选「只查重叠」后把复制的话发给一个真实 Agent，
   确认它只给重叠项的方案（procedure 第 3 步）。
5. 键盘：Tab 进入带子只停一次，方向键在动作间移动，▾ 用 Enter 打开、Esc 关上焦点回到 ▾，再 Tab 离开。
6. 变灰的操作：项目详情没打开页面时「编辑 / 移动 / 回收」变灰，悬停说明原因；打开「笔记」里的一页后可用。
   工作任务没有 Agent 在做时「暂停 / 停止」变灰。暂停的项目只显示「继续」。

### T3 首屏卡片墙与返回

1. 真实数据下的排序是否讲得通（等你决定的在前；项目按最近改动；Agent 按最近调用）。卡片下沿那一行原因是否准确。
2. 项目超过 24 个时：「已显示 24 / N」与「加载更多」；点两次后打开第 60 个，返回箭头回来，仍显示 72 个、第 60 个有焦点。
3. 浏览中让 Agent 改一个项目：卡片不跳位，顶部出现「排序有更新 · 刷新查看」。
4. 从别的模块进来（例如从工作进项目）：顺序重新排，不是上次的。

### T3b 四页一致（所有者重点）

1. 依次打开项目、团队成员、Agent、任务：标题字号、状态点、事实行、小节标题、列表框是否一眼看出是同一套。
2. 鼠标悬停：项目的目录行、团队的做法行、Agent 的会话里的项目链接、任务的协作材料行——悬停色与左侧树一致，键盘 Tab 到行上焦点环在行内。
3. 四套配色（含深色）下以上都看得清；Windows 与 Mac 的系统字体下事实行不挤。

### T4 详情树

1. 项目：树里只有项目层级和当前项目的概况与目录；打开很深的一页，祖先目录都展开；树搜索只过滤项目。
2. 团队：已接纳团队树里真有上下级的成员挂在上级下面；培养中的成员在「培养中」组。
3. Agent：有两台以上托管电脑的实例里，树按机器分组；只有直接 MCP 接入的实例是平铺的。
4. 工作：多层依赖的一件事（规划出来的 5 个以上任务）——树的层次是否和依赖图一致；一个任务是两个任务的前置时只出现一次并写「⤴ 也在 #x」。

### T5 系统级旅程

`bash e2e/run.sh check` 会按改动选出 7 条旅程（见第三节）。开发机上跑的结果见第三节；测试机跑一遍完整的 `check --all`。

### T6 使用账本（真实实例）

账本在存储布局里登记为 `oc.usage-ledger`（`<存储根>/state/usage.sqlite`，缓存性质，不进备份）。

1. 升级后第一次启动：存储根下出现 `state/usage.sqlite`；`GET /v1/usage?prefix=project://` 返回 `enabled: true`。
2. 在页面上打开项目 A 三次（间隔超过 10 分钟算三次，10 分钟内只算一次）；回到项目卡片墙（重新进入模块），A 排到没有待决定的项目最前，卡片写「今天打开过」。
3. 让一个真实 Agent（不是所有者的 Claude 账号）读写项目 B 的资料：B 的 `counts` 里 `write` 增加，`last_actor` 是 `agent`。
4. 桌面端（`app_session`）打开的记为 `human`，不是 `system`。
5. `OC_USAGE_LEDGER=off` 重启：接口返回 `enabled: false`，卡片墙照常，只是按最近活动排。
6. 多进程部署（若有）：两个进程写同一个 SQLite 文件不报锁错误（WAL，批量写入；如有问题记下进程数和错误）。
7. 托管电脑（`hand` 凭据）跑的任务：任务的使用记为 `agent`。

## 五、没做的

- 看板列的「等你回答 / 最近活动」排序与卡片说明：需要看板列接口返回租约状态与最近活动时间（服务端改动）。
- 使用账本里人和 Agent 的分开说明（「Agent 本周用了 4 次」）：账本已按 actor 记录、可按 actor 查询，卡片说明暂时合在一起写。
- Space 文件夹导入/导出、看板拖动以外的少数写入没有声明对象，不进账本（不影响排序正确性，只少计）。
- 三类卡片墙的服务端分页：现在一次读全量、前端分批显示；规格 6.1 写了什么时候再改。
- 除 `team/organize` 外的其他做法：每加一种都要先改 procedure。
- `account.py` 的 `_request_origin` 统一（第二节第 8 条）。

## 六、以后改这块要注意

- 新增动作：在所属模块的 `actions.py` 加声明，`icon` 必须是 `ui/enterprise/ActionIcon.tsx` 里有的名字，条件取自 `ACTION_CONDITIONS`；
  改了动作的 procedure 要刷新 `oc_app/bootstrap/runtime_instruction_reviews.py` 的 `_PINS`、重新生成角色图
  （`tools/architecture/generate_mcp_role_map.py`），并重新导出界面合同用的目录夹具
  `frontend/web/ui-contract/action-catalog.fixture.json`（`ActionCatalog().list_actions(kind="all")`）。
- 新增条件：`ACTION_CONDITIONS` 加一行，`query/views/resource-facts.ts` 里对应的页面报告它；页面里不要再写「藏哪个按钮」。
- 动作带的排布只改 `planRibbon`（有单元测试）；量宽度的屏外副本在 `MeasureLayer`，不带 `data-action`，选择器只会找到真按钮。
- 首屏的「记住位置」存在工作区界面状态（`state/workspace-ui`，按 OC 地址与账号隔离）；从别的模块进来时由 `ResourcePage` 清掉该模块的记忆。
- 字号与字重只用 token（六档字号、400/600 两档），见 ADR 0170。

## 七、2026-11-26 修订

> 分支 `fix/ribbon-surface-colours`，从 master `a3078b54a` 拉出。决策：[ADR 0175](../adr/0175-resource-pages-paper-frame-region-bars-task-graph-is-a-detail-state.md)。
> 方案图与实现截图：预览分支 `preview/ribbon-colours`（根目录是四套配色，`design/` 是横条设计，`implemented/` 是真实页面）。

所有者看了上一轮后要求的改动，全部已实现：

| 改动 | 做法 | 代码 |
|---|---|---|
| 颜色：功能区暖纸、正文与顶栏一样亮 | 四套方案中选了「纸框」：动作带 = 左侧导航的 `canvas`，树 / 正文 / 右栏 = `instrument`，大动作是白键，卡片 `workspace` | `surfaces/resource/resource.css` |
| 不写「作用于 XXX」 | 范围标识删除，`planRibbon` 不再给它留宽度 | `ribbon.tsx`、`query/views/ribbon-layout.ts` |
| Agent 不要卡片墙 | 打开就是树 + 排在最前的 Agent；「接入 Agent」在树的横条上，打开弹窗，关掉回原处 | `surfaces/agent/agent-page.tsx` |
| 每个区域顶上一条横条 | 树：`← 返回` + 查找（只写「返回」）；正文：当前打开的是什么 + 它自己的切换 / 搜索 / 集合筛选；右栏不加横条 | `explorer.tsx`、`resource-page.tsx` 的 `bar` |
| 右栏 | 上下两块：改动记录在上，一条线，等你决定在下 | `resource-page.tsx` |
| 工作去掉「看板 \| 依赖图」 | 依赖图是打开任务后的第二种状态（「详情 \| 依赖图」），树不动；任务链接改指向详情；旧的带 `sel` 的依赖图链接打开详情 | `surfaces/work/work-page.tsx`、`query/views/dispatch.ts`、`agent-sessions.ts` |
| 项目里的搜索 | 从正文「内容」旁挪到正文横条 | `surfaces/space/project-page.tsx` |
| Windows 右上角三个按钮比顶栏低 | 按钮带高度跟随当前页面顶栏（减 1px，让分隔线贯穿）；原来固定 48px | `client/host/lib/mac-chrome.cjs`、`main.cjs` |

开发机上：workspace 类型检查、lint、单测 151/151；受影响的界面合同（web 的 actions / layout / smoke / a11y / object-anatomy / human-wait-message，desktop 的 desktop-workspace / management-scope）通过；
宿主单测与改动前相同（11 条原有失败）。仍然失败、与本次无关的：web `core.spec` 界面清单、`setup.spec` 两条、`agent-adapters`「其他 Agent」、desktop「离线不冒充可用 Agent」。

测试机要看的：

- **W1 Windows 窗口按钮**：工作区里最小化 / 最大化 / 关闭三个按钮与顶栏同高、垂直居中，顶栏底线从按钮下面贯穿；进连接页（48px 顶栏）再回来，按钮带跟着变；四个配色主题下按钮带底色与顶栏一致。
- **W2 颜色**：四个配色主题下，动作带与左侧导航是同一种纸色，带下全亮；暖黑、深海里动作带文字可读。
- **W3 Agent**：首次进入就是一个 Agent 的详情；「接入 Agent」弹窗可以复制、展开其他方式和已允许的访问，关掉回到原来的 Agent。
- **W4 工作**：看板 → 打开任务 → 切到依赖图 → 点另一个节点 → 切回详情，树的选中始终跟着；从消息「去回答问题」进来是详情。
