---
doc: design
title: "Cockpit 人类界面"
status: current
summary: "Client 与 Web 复用 Workspace 路由、查询和业务工作面；人类操作经 /v1 到 owner，界面声明、交付产物和实例可用性分别验证。"
canon_ref: interfaces
last_reconciled: "2026-11-26"
owns: [cockpit]
---

# Cockpit 人类界面

术语索引：[Project](../glossary.md#project)、[Team](../glossary.md#team)。

术语：[principal](../glossary.md#principal)、[owner Module](../glossary.md#owner-module)、
[Projection](../glossary.md#projection)、[Task DAG](../glossary.md#task-dag)、
[Task Lease](../glossary.md#task-lease)、[Role](../glossary.md#role)、
[Capability](../glossary.md#capability)、[Skill](../glossary.md#skill)、
[Application](../glossary.md#application)。

## 组成与请求边界

`frontend/client` 是原生客户端的 React 入口，`frontend/web` 提供浏览器、移动入口和接入确认页面；
二者复用 `frontend/workspace` 的导航、路由控制、查询、视图组装与实体工作面。
纯路由和 surface 清单位于 `frontend/frontend-core`，跨端 DTO 位于 `frontend/contract`。
业务事实和授权不归 React，查询组合是面向当前 principal 的 Projection，不是新的 owner。

| 路径 | 页面和身份 | 数据请求 |
|---|---|---|
| Client | 安装包内页面由 `oc-app://workspace` 加载；连接页负责选择 OC、认领、登录及本机服务控制 | Renderer 的 `nativeFetch` 经 `window.oc.api.request` 到主进程，由主进程访问当前实例 |
| Web `/cockpit` | 实例工作区，先查询 `/v1/me`；未认证走 `/v1/auth/start` | 共享 `ApiClient` 请求实例 `/v1`，默认同源凭据 |
| Web `/setup`、`/link` | 所选 OC 的接入合同和设备确认 | `/api/setup` 与显式设备授权接口 |
| Web `/m` | 独立轻量工作面：待处理、工作、资料、用户中心 | 共享身份、查询、领域和平台端口；完整治理审阅转桌面，不导入桌面业务工作面 |
| 官网 `/account` | 官方账户/实例列表，不是私有工作区 | 官方账户边界；工作区只提供跳转 |

客户端 `main.tsx` 注入原生传输，不让页面持有设备秘密；本地协议将页面限制在包内文件，
路径逃逸与未知静态文件拒绝。工作区不通过通用 Tool RPC 执行业务。
连接页要求可达、登录完成及 API 合同兼容；本机启动是否成功还取决于宿主实际运行时。
连接页首屏只有一条主路（本机 OC），连接服务器上的 OC 是其下的链接，不存在独立的账号登录步骤；完成后直接进工作区（无 Agent 时到 Agent › 接入新 Agent）；“登录完成”仅指实例已用一次性
code 换出设备凭据且宿主已封存。
认领页由宿主按该 OC 自己报告的地址打开，连接页自动复查直到 OC 报告已认领，随后自动发起本机设备授权。
连接页的可复制诊断分别给出 `accountPhase`、`instancePhase`、`devicePhase`、`agentPhase`，不含一次性认领码。
普通 MCP Agent 接入、客户端设备登录和独立自动驾驶注册是三条不同链。

代码锚点：
`frontend/client/src/main.tsx:24`、
`frontend/client/host/lib/app-protocol.cjs:31`、
`frontend/workspace/src/query/api-client.ts:27`、
`frontend/web/src/app/App.tsx:10`。

## 导航与当前工作面

桌面导航来自单一 `navigationBranches`，没有按组件偷偷隐藏模块。Agent保留连接/接入，项目有全部/类型管理，
团队有我的团队/专家市场，自动化四个子项，运行中心有概览/文件/成员/运行状态，用户中心有分享收发/账号/绑定。
工作保持一套看板及选中Task/DAG，不为对称再造二级Tab。桌面直接链接仍经`SurfaceWorkspace`检查，
打开运行中心清除该域未看改动点。私有Web/手机是独立轻量renderer，不挂完整桌面Surface树；
重型旧地址保留目标并明确交接客户端，不等于撤销HTTP/MCP能力。

窗口的三个角各管一个对象：左上是主机标识（这个窗口连的是哪台主机、是否连着，点开是下拉：连接详情、换一台主机、断开）；
左下是这个应用（「应用设置」，更新下载好后带「有更新」角标；「帮助与文档」）；右上是人的身份与用户中心，官方账号为明确外链，
退出登录先确认，写明只撤销这台电脑对这台主机的登录。应用设置（`v=settings`：通用 · 外观 · 关于与更新 · 诊断；
浏览器里只有外观）与连接（`v=connection`，只在应用里：这台电脑 → 连接 → 主机 三段状态）是主内容区的页面，
不在侧栏，面包屑就是它们的名字。
服务端仍负责权限判定，导航可见不是访问授权。

首页是「项目」。页头的铃铛汇总等用户处理的事，每行直接到办事的地方；导航项上带数字的红点表示那里有事等用户，
不带数字的小点表示有 Agent 的改动还没看过。两者都来自 `GET /v1/attention`（见 [Automation](../20-modules/automation.md)）。

| 域 | 当前页面与动作 | 不承担什么 |
|---|---|---|
| Agent | 已连接 · 接入新 Agent（接入说明来自 `/api/setup`，「已允许」列出 Agent、设备与旧程序访问，可断开或撤销）；一个 Agent 的概况、会话与自述，可改名、断开；归档方案在 Review | 普通接入按钮不扫描/启动 Agent；只回答谁能连进这个空间 |
| 项目 | 全部项目/标签筛选、类型管理；项目概况与内容；沉淀在Review；原功能区生成私有分享草稿 | Type绑定required Team成员，不另建Goal；类型修改走revision/CAS及新旧并集解析 |
| 工作 | 三种推进方式创建 Task、Root 看板、依赖图；租约问答与控制（项目自动化说明在项目页 `resources/automation.md` 编辑） | 自动 Task 不靠人点“完成”绕过验收 |
| 自动化 | 中控（指定、说明书、自主程度、暂停）、消息（每条写明在等谁，含处理经过）、执行（正在做的任务、等待领取、派发暂停、自动驾驶机器）、定时（Agent 上报的排期） | 排在五个资源之后，不设置也可用；已读不替代来源完成；OC 不运行中控的循环，也不控制 Agent 的原生 cron；派发暂停不停止已有租约 |
| 团队 | 我的团队、精选专家市场及精确节点；typed draft保留原治理，朋友/市场包预览接受后加入；已接纳成员可生成分享草稿 | 不带凭据、不执行方法、同名不隐式覆盖；手机不再提供定义审阅页 |
| 运行中心 | 内部仍为`v=system`：概览、文件、实例成员、运行状态；更新检查/移除等保留各自确认。旧`v=onboarding`和`system=settings`继续解析 | 架构树是结构读取；空间ZIP不是全实例备份；不在此更新OC应用 |
| 用户中心 | 与Automation独立的收发、私有草稿/附件副本与人工Send、账号信息和绑定；接收先预览导入 | 未Send不上官方；Agent只能准备/编辑；官方信件与本实例下载/导入状态分开 |

独立自动驾驶程序会在执行机器启动 Agent 会话；“服务端不启动 Agent”不能扩成所有交付组件均不启动。
OC App 不托管 Agent 本机排期，独立工具则可按本机定时创建 Task。该工具不在默认客户端本机服务列表，
公开安装产物也不能由页面存在推出。安装引导依赖实例实际下载配置、一次性注册、受支持系统、
Agent 登录与项目目录。机器在线与真正完成一次验收分别证明。

代码锚点：
`frontend/workspace/src/app/navigation/navigation.model.ts:23`、
`frontend/workspace/src/app/workspace/SurfaceWorkspace.tsx:16`、
`frontend/workspace/src/surfaces/work/work-page.tsx`、
`frontend/workspace/src/surfaces/automation/hub-surface.tsx:1`、
`frontend/workspace/src/surfaces/automation/machines.tsx:38`、
`frontend/workspace/src/app/chrome/HostMark.tsx:1`、
`frontend/workspace/src/app/chrome/AppCorner.tsx:1`、
`frontend/workspace/src/surfaces/app/app-settings-surface.tsx:1`、
`frontend/workspace/src/surfaces/app/connection-surface.tsx:1`。

### 页面骨架

所有页面同一个骨架，自上而下四行，顺序固定，中间两行没有就不出现：

1. **顶栏**：模块 / 页面（面包屑），后面一句摘要。页名只在这里出现一次；页面用 `IdentityBand` 给出标题与摘要，
   标题成为只给读屏与焦点恢复用的 `h1`，摘要放进外壳的 `#oc-page-summary`（没有这个位置的手机版仍在页内显示）。
2. **页签**：同一份数据的不同视图（三级导航）。一个页面最多一行；侧栏已列出的二级页不在页内重复（窄屏除外）。
3. **操作行**：对当前视图做什么；搜索与筛选在右端。资源页是功能区，框架页是 `toolbar` 槽，高度一致。
4. **内容**。

层级判断：不同的数据是二级（侧栏子项），同一份数据换个角度是三级（页签），再往下是打开对象（对象名接在内容里，不是导航）。

## 查询、对象与写入

`query/views` 通过有界资源查询组装页面，不提供新的后台聚合服务。
看板各列以 `level=root` 和游标读取；单 Task 直接按 ID 恢复，选择后才读取 DAG、上下文与租约。
Project 目录按页读取；资料正文按选择读取。来源不可达、部分成功与确认空数据保留不同状态。

写入用明确业务 API 和其修订/摘要/幂等合同。界面收到成功回执后重读相关查询，
不以按钮点击代替持久化。会话归档先生成精确方案，在 Review 里批准特定摘要；
没有持续同步，也不自动捕获原生日常对话。
文件编辑只在允许的项目资料文本范围开放；工作记录只读，团队写入经草稿批准。

“交给 Agent”读取 `/v1/actions` 目录、生成带对象上下文的指令并复制。它不在浏览器执行 Skill，
也不自动派发或创建会话。没有动作目录时按钮不显示，其他页面功能不因此失效。
当前页面的按钮只取交给 Agent 的动作：项目目录与项目页、工作页头与任务详情、团队页头各显示该位置登记的动作；
Agent 页的动作都登记在单个 Agent 上，当前页面没有选中 Agent 的位置，所以暂不显示。

资源页模板（`frontend/workspace/src/surfaces/resource/`）的功能区读 `/v1/actions?kind=all`：按选中的
集合或对象取动作，按 New / Use / Organize / Review 分组排成三排；目录用 `requires` 声明动作在什么对象上适用，
页面报告选中对象的事实（`query/views/resource-facts.ts`），不适用的不显示，暂时做不了的直接操作变灰并说明原因；
交给 Agent 的动作从不变灰。点击复制那句话并浮出「已复制」；直接执行的命令经 `command` 查处理表，没有处理的命令不出现。
右栏 Review 读 `/v1/attention` 的同一份数据（归档方案、团队草案读各自列表），Activity 读空间改动历史并以 Agent 改动通知标出回执。
命令面板同时收录当前选中对象的动作（有多种做法的，每种一条）。

代码锚点：
`frontend/workspace/src/query/views/work.ts:59`、
`frontend/workspace/src/surfaces/resource/resource-page.tsx`、
`frontend/workspace/src/surfaces/agent/agent-page.tsx`、
`frontend/workspace/src/surfaces/system/files-surface.tsx:102`。

## 资源页模板

Agent、项目、工作、团队四个资源共用一个页面模板，只有两种状态。

- **版式。** 页签（只有工作的「看板 · 依赖图」）在上，其下功能区，再下内容与右栏。**集合态**：Agent、项目、团队是排序卡片墙
  （等你处理的在前，其余按最近使用、再按最近活动——「最近使用」来自本实例的使用账本 `/v1/usage`，打开对象时上报 `/v1/usage/views`；每批 24 张，显式「加载更多」；一次浏览中顺序不变，有变化时提示「排序有更新」），
  工作是看板（每列独立加载）。**详情态**：左侧是返回所属集合的箭头（「全部项目」「全部团队」「全部 Agent」「返回看板」）、
  一个只过滤树的搜索框和一棵树，右侧是对象。返回后恢复离开前的批次、滚动位置和那张卡片的焦点。不用抽屉、弹窗或独立页面。
  右侧的对象四页同一套部件（`surfaces/resource/resource.css` 的 `.oc-object*`）：标题与状态（一个点和一个词，与卡片一致）、事实行、小节、框内分行的列表；
  能点的行悬停用与树相同的浅选中色、当前项用选中色、焦点环在行内；指向另一个对象的值是链接。
  首屏没有搜索框；筛选（项目的标签、团队的来源、工作的项目）是视图工具，不改变动作作用的范围。
  Agent 的「接入 Agent」是功能区里的集合动作，打开接入页（当前 OC 的地址、复制到 Agent、在浏览器确认）。
- **功能区。** 108px 高、三排，最左是范围标识（作用于 · 全部项目 / 对象名称）。读 `GET /v1/actions?kind=all`，按模块与 `target`
  取出当前选中数据的动作，按 `group` 分成 New / Use / Organize / Review，组内大动作（`prominent`）在前、小动作三个一列，
  危险操作（`danger`）排在组尾；空组不出现。有 `variants` 的动作是拆分按钮：点主体用默认做法，点 ▾ 选别的做法，
  菜单底部显示所选做法将复制的那句话。悬停卡片写明交给 Agent 还是直接执行、`hint` 和将复制的原句（待填的空标出来）。
  右端是视图区：筛选，以及「等你决定」「改动记录」两个右栏入口。宽度不够时高度不变，按固定顺序让步：筛选收成一个按钮 → 组内排在最后的动作收进该组右下角的「更多」→ 大动作变小 → 直接操作只留图标 → Review、Organize 整组收成按钮 → Agent 动作只留图标 → Use、New 收起（`query/views/ribbon-layout.ts`）。
  选中对象的动作同时进入命令面板。
- **Review（右栏上半）。** 等你决定的改动，就地 Accept、Reject 或回答：项目的沉淀候选、Agent 会话的归档方案、
  团队草稿、任务提问，以及自动化中控待你确认的工作。数据来自 `GET /v1/attention`，Agent 页另读
  `GET /v1/reconciliation/sessions` 里待批准的会话，团队页另读 `/v1/team/drafts`；各卡片调用各自 owner 已有的决定接口，
  不新建第三套「等我处理的」读法。
- **Activity（右栏下半）。** 谁、何时、做了哪个动作、改了什么；Agent 写入后顶部出现回执，对象里新增或改动的内容带「新」标记。
  数据来自 `GET /v1/space/history` 与变更消息（`project.change`、`work.change`、`team.change`、`agent.change`），不建新表。
- **空状态。** 不放插图，直接给出集合上最早的那句交给 Agent 的话和复制按钮。

各资源在模板里的对象内容：项目是概况与一棵目录树加正文；工作是任务概况、协作材料与进展时间线（含补充说明）；
Agent 是概况、会话列表与自述；团队是成员概况、正文与能力。各位置登记的动作见
[能力声明](../10-application/capabilities.md) 第 2 节。

代码锚点：
`oc_app/capabilities/actions.py:60`、
`oc_app/capabilities/action_catalog.py:19`、
`oc_app/http_api/routes.py:31`。

## 身份恢复、帮助与可用性

### 统一控件与输入方式

菜单、右键菜单、弹层、对话框、提示和组合选择统一封装于 `ui/primitives`，只由这里导入
锁定版本的 Radix；业务工作面不得直接导入行为库或重新手写浮层。项目目录、Work、
消息、团队审核、运行中心文件与成员确认、连接页及应用 chrome 均使用同一层。看和设用主内容区的页面，选用下拉，
只有不可撤销或会打断别人的动作（退出登录、断开、停止本机 OC、重启并更新、恢复旧版本）用小确认框。
确认窗保留焦点和取消路径；读取详情仍是画布内的非模态检查面，不遮挡刷新工具栏，
也不阻断跨工作面导航。异步内容就绪不会抢走用户已经放在导航或输入上的焦点。

列表与树复用 TanStack Virtual，超过 100 条才虚拟化，保留当前焦点行、逻辑键盘位置、
禁用项跳过和完整集合的读屏位置。共享索引、项目/团队树、Work 列和消息长列表接同一
实现；虚拟滚动容器有稳定位置键，前进后退恢复其真实滚动位置，而非只恢复外层页面。
分栏复用 react-resizable-panels；仅在精细指针和足够宽的画布上提供键盘/拖动调整，
触控回到堆叠布局。宽度属于作用域内 UI 状态，不写业务资源。
行内编辑组件在服务端确认后结束编辑，失败保留草稿，Escape 取消，不代替 owner 裁决。

三端已移除 PatternFly 依赖、基础样式和主题适配；最小重置规则在共享样式中，
Inter（标题与正文）与 Red Hat Mono（代码）通过独立 Fontsource 可变字体本地打包，颜色用语义令牌，四套色调的数值见视觉系统文档。
架构检查同时禁止工作面直接导入 Radix 子包、绕过封装或重建手写模态窗口。
本地浏览器控件验收覆盖深浅色 axe、键盘分栏、触控降级与 1000/10000 行连续滚动；
测试配置和测量边界见 `frontend/client/ui-contract/primitives.spec.ts`，不是所有硬件的性能保证。

代码锚点：
`frontend/workspace/src/ui/primitives/overlays.tsx:1`、
`frontend/workspace/src/ui/primitives/VirtualList.tsx:1`、
`frontend/workspace/src/ui/primitives/SplitPane.tsx:1`。

### 手机内读取、审阅与回应

手机入口按需加载自己的页面；不会为 `/m` 加载桌面 Shell、Work 图或业务 Surface。
消息到任务问答使用 `/m/work?task=…`，手机直接显示任务说明、进展、当前问题、材料与证据，
并可按当前问题标识回答、按控制修订暂停/继续/改方向或明确确认停止。人工任务的完成仍走
Work 现有接口；自动任务不提供绕过 Agent 提交与验收的完成按钮。项目说明和普通资料可在
手机内按需读取，不依赖跳到桌面页获取必要上下文。

当前手机页签为待处理、工作、资料和用户中心；用户中心承载私有草稿、收发和账号必要入口，
资料页按权限轻量读取。旧 `/m/review` 与 `/m/desktop` 进入桌面交接页，保留原工作面地址，
不在隐藏审阅页时提交任何治理决定。完整 Team 治理和精确审阅在桌面继续；原 HTTP/MCP/OAuth
授权协议不因界面收缩而删除。分享的最终 Send 仍由人工确认，权限、并发与最终状态由后端裁决。

浏览器通知行为抽到共享查询层，Web 与手机使用各自呈现。订阅标记按服务器和账号隔离，
权限请求与浏览器异步步骤后的写入继续绑定原操作/身份。访问页面不再自动修改通知落点；
开启、调整与测试均需显式动作。沿用已有浏览器推送与服务端投递，不增加中转。

Workbox 从真实构建依赖图预缓存静态手机壳和公共资源，不预取桌面动态页面；API、MCP、
健康和接入合同不进入 Service Worker 缓存。业务读取仍由带身份提示与版本隔离的
IndexedDB 查询缓存负责。生产包本地验收已覆盖：关闭页面后断网再启动 `/m`，
零成功数据响应仍显示已读消息；移除账号提示后不恢复该消息；离线操作不提交、不排队。
代码边界检查追踪别名、相对路径、barrel 和 JS 中转，不只检查直接 Surface 导入；
唯一共享 UI 例外是无业务依赖的品牌几何组件。

代码锚点：
`frontend/web/src/mobile-next/MobileTaskDetail.tsx:1`、
`frontend/web/src/mobile-next/MobileNextApplication.tsx:1`、
`frontend/web/src/mobile-next/MobileUserSurface.tsx:1`、
`frontend/web/src/mobile-next/mobile-router.ts:1`、
`frontend/web/src/pwa/sw.js:1`。

### 单页外壳、多窗口与位置

客户端连接页与工作区复用同一文档、平台桥和 QueryClient，通过受控本地路由切换。
项目、Work 与文件可在独立窗口打开；不增加标签页。主进程注册每个窗口并逐次检查 IPC
来源主帧，按发起窗口选择对话框和命令。多个窗口共享唯一 SSE 与落盘缓存；单独关窗
不终止其他窗口。LowDB 保存服务器与账号作用域内的合法资源路由、位置和最大化状态，
恢复时检查当前屏幕范围；作用域不一致不恢复旧资源链接。

命令的 ID、中文名称、快捷键、可用条件与执行函数在共享内核注册，统一驱动键盘、面板和
活动窗口原生菜单。原生侧只接收闭合的展示元数据，不能接收执行代码或任意主机动作。
工作面可注册并注销自己的命令；内容搜索组合现有 Project、Work 与 [Resource](../glossary.md#resource) 授权读取，
有界、可取消，并明确标出不可达来源，不新增搜索服务。

选择与筛选留在规范 URL；前进后退的滚动、焦点和输入选区留在当前浏览器历史条目，
不写回业务资源。恢复等待内容到达，用户主动操作会取消未完成的自动定位。
最近访问（最多 20 项）、目录展开与分栏宽度按服务器、账号和权限修订保存在当前窗口会话存储，
退出或身份重置清除这些派生元数据，旧 UI continuation 不能重新写回；主题等非私有偏好另存。
不保存输入正文，不把资源名称广播成原生命令。禁用或损坏存储明确记录静态错误，
仍可继续操作。工作面错误边界随资源路由复位，不因同类页面的前一个错误持续阻断新资源。

### 本机读取缓存与实时失效

共享查询通过 TanStack 官方持久化接口恢复已确认的成功结果。客户端主进程用 LowDB 保存按
服务器、账号和访问修订隔离的派生缓存；浏览器与 PWA 使用 IndexedDB。缓存有整体版本，
不迁移旧合同，不保存进行中的写入或尚未确认的乐观数据。缓存正文不是诊断日志的一部分。
恢复内容立即展示并标为待刷新；网络失败保留已读内容，身份与合同未确认时只读。
浏览器的 IndexedDB 访问可能直接抛错，存储探测延后到适配器内的错误路径，
不能在平台桥初始化时让整个界面卡在启动页。缓存不可用时仍允许联网读取并明确报告错误；
断网后同时显示离线状态，不能用缓存身份/存储错误盖住离线提示。

退出、换服务器、换账号或访问修订变化清理旧作用域；本机 epoch 与请求身份阻止迟到结果和
旧回滚重新污染新作用域。浏览器还核对不具备认证能力的账号提示 Cookie，避免先恢复另一个
账号的数据再等待网络确认。身份提示缺失时不恢复私有缓存，不把提示本身当授权。

`GET /v1/changes` 是人类会话的单向 SSE 出口。各 owner 在成功写入处发布资源类型与标识，
Space 另以 watchfiles 观察普通内容目录；外部文件变化只失效读取，不自动导入 `project.md`
或发布 Team。发布口属于单个应用实例，队列有界，无事件历史，不拦截存储写入。

对外 `change` 仅有 `resource`、`id`、`sequence`，序号按当前授权连接递增，不暴露被过滤事件的
全局计数。控制器通过正在服务的 HTTP owner 读取面重新验证可见性，不占用整条连接期间的
受管图租约。心跳与事件处理重新核对身份；撤销、权限变化、队列溢出和观察源失效会关闭或重置
连接。观察源不可用返回明确失败，客户端降级检查，不能以仍有 TCP 连接声称实时可用。

客户端主进程独占 EventSource、设备凭据与退避重连，经已校验的 IPC 广播元数据；
通用数据代理拒绝认证命名空间和 SSE 路径，页面不能另开带设备凭据的流。网页与 PWA 由页面持有
同一事件合同。首次连接和重连后重取当前读取；连接正常时关闭业务查询轮询，降级时恢复。
推送只能使读取失效、恢复缓存或显示状态，不提交业务命令。

写入统一经过 `useOperationMutation`：点击时绑定操作号和身份 epoch，离线或身份/合同未确认时
拒绝提交；错误由共享状态提示，不自动重试业务写入。多次 await 后的确认动作使用作用域的
`run`，旧身份的继续操作、回调和回滚不能作用于新账号。

| 写入种类 | 当前本地反馈 | 事实确认 |
|---|---|---|
| 消息已读、稍后提醒、确认处理；成员能力开关 | 共享乐观查询 patch，立即显示意图；同类写入串行 | 用后端收据替换临时视图，再失效读取；失败只回滚仍由本次 patch 持有的版本 |
| Task 状态、依赖与新建；审批、角色、访问范围和文档保存规则 | 立即进入待确认状态，不伪造完成、派生就绪、审批、服务端 ID 或收据 | 后端 CAS/幂等/权限裁决与确认读取；冲突明确显示，不能自动重发 |
| 文本、上传、移动、回收、恢复、导入、连接与本机运行控制 | 保留本地编辑草稿和明确进行中状态；破坏性动作保留现有确认 | 对应 owner 的结果和版本；不能把本地草稿当服务器事实落盘 |

乐观事务按查询版本保护回滚和收据覆盖；较新的推送读取不能被旧请求的成功或失败覆盖。
持久层不保存进行中的乐观值。曾落盘的查询后来被拒绝授权时，清除派生持久缓存并重新确认身份，
避免多窗口合并缓存保留已从当前内存移除的旧条目；重复拒绝不形成清理/重试循环。

代码锚点：
[`persistence.ts`](../../../frontend/workspace/src/query/persistence.ts)、
[`resource-changes.ts`](../../../frontend/workspace/src/query/resource-changes.ts)、
[`query-persistence.cjs`](../../../frontend/client/host/lib/query-persistence.cjs)、
[`resource-stream.cjs`](../../../frontend/client/host/lib/resource-stream.cjs)、
[`changes.py`](../../../oc_app/http_api/changes.py)、
[`watcher.py`](../../../oc_app/modules/space/application/watcher.py)。

本地验证包括缓存恢复、身份切换、授权过滤、取消清理、文件变化与退避重连。
[`resource-stream.spec.ts`](../../../frontend/client/ui-contract/resource-stream.spec.ts) 使用本地真实
MCP 协议、测试专用 producer Role、Message owner、生产 SSE 控制器和客户端浏览器入口，
断言写入到可见低于两秒、健康连接连续十六秒没有周期数据请求。其余 API 是夹具，
不代表完整受管部署或公开发行已验收。
Web 与手机另有[浏览器实时旅程](../../../frontend/web/ui-contract/resource-stream.spec.ts)，
已在开发机通过真实 Python 临时后端与 Chromium：两秒更新、十六秒无业务轮询、
断网期间强制关闭真实流后的缺口补读，以及无自动业务写入。它不依赖 Electron，
可以交由 Linux 测试机复跑，但开发机结果不等于 Linux 部署、HTTPS edge 或原生能力验收。
[`resource-stream.spec.cjs`](../../../frontend/client/host/ui-tests/resource-stream.spec.cjs) 另外覆盖真实
Electron 主进程 EventSource、IPC 与界面：同样断言两秒可见和十六秒无业务轮询，并检查设备凭据
不进入页面、重连期间遗漏事件通过整体重取恢复。普通目录直接改动到文件阅读面的两秒刷新，
以及外部 `project.md` 修改不会自动更新 SQL Project，也由该本地旅程验证。
主进程 HTTP 耗时和 renderer 等待 IPC 的耗时分别记录，不能把夹具生产包的请求数当真实延迟。

身份探测失败与匿名分开显示；401 触发身份重读，不盲目重放业务写入。账号或访问修订改变时清理业务查询。
返回前台/原生恢复也刷新当前事实。URL、历史和焦点恢复合同见[页面结构](cockpit-floorplan-system-v1.md)。

帮助链接由 surface 与路由视角映射到 `docs/handbook` 的当前旅程。Web 构建将 17 篇固定源文件
生成 HTML、CSS 与带摘要的 manifest，检查集合、唯一 H1、页面链接和章节锚点。
客户端不内嵌这份手册：宿主把 `/handbook` 链接打开到当前 OC 的浏览器地址，所以独立发布时可能有版本差异。

源码清单的 `complete` 只是声明状态。平台清单当前 26 面支持 desktop/web，mobile 子集为 7 面；
`/m` 另为三页精简入口。公开产物包含什么、实例部署了什么、外部依赖是否就绪、指定身份能否完成旅程，
必须另外核验，不能从 manifest 或夹具测试推出“已上线可用”。

代码锚点：
`frontend/workspace/src/app/workspace/WorkspaceApplication.tsx:54`、
`frontend/frontend-core/src/surface.ts:65`、
`frontend/workspace/src/app/handbook.ts:48`、
`frontend/client/host/main.cjs:197`、
`frontend/web/scripts/build-handbook.mjs:9`。

## 验证边界

- `frontend/workspace/tests/app/navigation.test.mjs`：导航、路由、平台裁剪、逐面帮助和关键视角映射。
- `frontend/web/scripts/build-handbook.test.mjs`：固定源集合、渲染安全、生成物、真实帮助标题、断链/断锚点拒绝。
- `frontend/web/ui-contract/handbook-admission.spec.ts`：浏览器帮助入口、认证返回与邮箱授权表单合同。
- `frontend/client/ui-contract/first-run.spec.ts`：客户端首次启动或连接、浏览器确认的自动衔接、拒绝/失败/取消、
  连接链接、首个 Agent 引导和可跳过条件；并断言不存在可由点击或本地标记宣告完成的步骤。

这些测试的存在定义可复验合同，不是一次真实下载、安装、线上身份或远程执行的验收证明。
具体用户步骤与完成标准见[Handbook](../../handbook/README.md)。
