---
doc: plan
title: "Cockpit 跨模块关系导航：产品规格、UE 规则与实施计划"
status: active
owner: cockpit
summary: "不改变 Cockpit 一级导航与既有 Tab，只把权威数据中已存在的稳定关系编译为可分享、可返回、可降级的站内路径。"
design_refs: [cockpit, runtime-topology, project-intent]
last_reconciled: "2026-08-31"
---

# Cockpit 跨模块关系导航

## 0. 结论

Cockpit 已经有稳定的信息架构，本轮不新增一级入口、不移动 Tab、不把页面改成关系图。
本轮只做一件事：把页面中原本以文本、计数、标签或语义 URI 存在的**权威关系**，编译成
可达的 Cockpit 位置。完成后，用户可以沿下面的主链路连续下钻，并用浏览器返回逐级退出：

```text
今日消息 ──→ 领域 / 目标 / 项目 / 团队 / 基建 / 知识
领域 ──→ 目标 ──→ 项目 ──→ Task ──→ Session
                     ├──→ Project Intent
                     └──→ Project Memory

团队 Role ──→ Team Resource ──→ Infra Backend
      ├────→ Project
      └────→ Runtime Hand 类型 ──→ 使用该 Hand 的团队身份

Runtime Runner ──→ Machine / Hand / Agent / Host

系统 Source Health ──→ 对应 owner 页面
自动化 Job ──→ Project / Profile / Skill / Run
```

关系不是新的业务事实。浏览器只使用页面契约里已经授权离境的 ref、slug、id 和显式关联，
不根据标题、描述、恢复说明或正文猜关系，不在前端创建第二份索引。

## 1. 产品目标与完成定义

### 1.1 目标

1. 用户在一个对象上看到另一个对象的名称时，可以判断它是否可达、会去哪里。
2. 可达关系最多一次点击进入目标模块的具体对象或具体子资源，而不是只到模块首页。
3. 所有站内目标都可刷新、收藏、复制链接、前进/后退。
4. 站内、站外、仅复制三种动作视觉和行为不同，不制造假链接。
5. 新关系不改变现有注意力排序、权限、业务写面和数据权威。
6. 桌面、390px 移动端、键盘和读屏路径都可用。

### 1.2 不做

- 不新增“关系”“图谱”一级页面；关系服务当前任务，不与任务争夺导航位置。
- 不把 Central Desk 当仓库浏览器或 Project 文件系统。
- 不把 Resident Hermes native Session 与 Omnigent Session 合并。
- 不从自由文本自动识别项目、角色、机器或恢复动作。
- 不因找不到目标而降级到一个看似相关的错误对象。
- 不让库存计数进入左栏异常徽标。

### 1.3 完成门槛

- 下文 P0/P1 中所有拥有稳定目标的关系都已接通。
- 缺稳定目标的关系有明确的 additive contract 或保持诚实的纯文本/复制状态。
- 站内引用不会打开新窗口；站外 HTTP(S) 仍新窗口；不可达协议仍复制。
- 精确对象、Task、Note、Intent node、Cron job、Session、Role-map node 均可深链。
- 浏览器 Back 一次撤销一次“打开对象/详情”；筛选输入不污染历史。
- 无权限、对象消失、来源不可达分别呈现，不伪装为空或跳到同名对象。
- TypeScript build、lint、契约测试、Playwright 核心旅程与多视口验证全部通过。

## 2. 关系类型：先判断，再渲染

| 类型 | 判据 | 行为 | 示例 |
|---|---|---|---|
| A 精确对象 | 有 owner kind + stable id | 同标签页打开对象页 | `project://one-creator` |
| B 精确子资源 | 有父对象 + 子资源 stable id | 打开父对象正确 Tab 并选中子资源 | `task://one-creator/410` |
| C 筛选落点 | 只有闭集维度，没有唯一对象 | 打开目标模块并应用可见筛选 | Division、source kind |
| D 外部资源 | HTTP(S) 或显式配置的外部 origin | 新标签页，显示 `↗` | GitHub、Workbench 独立打开 |
| E 语义引用 | 有 ref，但 Cockpit 无读取面 | 复制，显示 `⧉` 和用途说明 | `repo://`、`resource://common/...` |
| X 普通文本 | 名称/描述/路径不能证明身份 | 不可点击 | `recovery_how` 自然语言 |

硬规则：A/B/C/D/E 都必须来自显式字段或协议；任何字符串相似度、标题匹配、正文关键词都属于 X。

## 3. 导航与历史规则

### 3.1 URL 是视图位置的唯一真相

已存在的 `v/kind/obj/ptab/...` 继续使用。新增选择参数：

| 参数 | 所属页面 | 含义 |
|---|---|---|
| `msg` | 今日 | 精确消息 |
| `task` | Project / 工作 | 精确 Task |
| `note` | 知识 / 笔记 | 精确文档或目录 |
| `desk_path` | 系统 / 文件 | 精确 Desk 文件或目录 |
| `doc` | Memory | 精确记忆文档 ref |
| `intent` | Project / 意图 | 精确意图节点 ref |
| `job` | 助理 / 自动化 | 精确 Cron Job |
| `runtime_resource` | 工作台 / 运行中心 | Runner/Hand/Agent/Host 行 |
| `role_surface`、`role_ref` | 系统架构 | 命令面与 Role 节点 |
| `source` | 系统健康 | 数据源行 |

打开页面、对象、抽屉、子资源使用 `pushState`；搜索、排序、筛选和同一列表的展示维度使用
`replaceState`。跨页面导航生成完整目标参数，不携带来源页面的无关参数。

### 3.2 返回路径

- 浏览器 Back 是通用返回路径，必须可靠。
- Object Page 的“返回域总览”保留，语义是回到对象所在域，不假装回到任意来源。
- Session 顶部保留显式“返回 Task”，因为 iframe/外部执行现场会打断普通页面感知。
- 不增加 `from=` 参数；来源历史已由浏览器栈表达，复制链接不应携带另一个人的历史。

### 3.3 目标消失与无权限

- Deep Link 对象不存在：显示“对象不存在或当前身份不可见”并提供返回模块总览。
- Source 不可达：显示 unavailable，不跳到空列表。
- 子资源不存在：保留父对象页，子资源区显示明确 not found，并允许清除选择。
- 不尝试用同名对象、第一条记录或模块首页替代精确目标。

## 4. 统一引用路由

### 4.1 支持闭集

| ref | Cockpit 目标 |
|---|---|
| `cockpit://inbox` / `cockpit://today` | 今日 |
| `project://<slug>` | Project 对象概览 |
| `area://<slug>` / `goal://<slug>` | 领域 / 目标对象（保留的 index 资源除外） |
| `task://<project>/<id>` | Project → 任务 → Task |
| `kanban://<project>/<board>/<card>` | Project → 任务 → Task |
| `memory://project/<slug>` | Project → 记忆 |
| `project-memory://<slug>/<path>` | Project → 记忆 → 文档 |
| `notebook://<path>` | 知识 → 笔记 → 文档/目录 |
| `desk://<path>` | 系统与设置 → 文件 → 文件/目录 |
| `project-intent://<project>/<node>` | Project → 意图 → 节点 |
| `machine://<id>` | 基础设施 → Machine |
| `infra://<id>` | 基础设施对象 |
| `deployed-unit://core/<id>` / `hand://<id>` | 基础设施部署对象 / 旧 Infra Hand 实例 |
| `team://role/<id>` / `team://resource/<id>` | 团队 Role / Team Resource |
| `omnigent-session://<id>` | 工作台 → 执行台 → Session |
| 同站 `/\?v=...` | 对应 Cockpit 位置 |

`repo://`、`resource://`、`oc-app://`、未知 scheme 默认不导航。未来只有在对应读取面正式存在后，
才能加入闭集。

### 4.2 安全边界

- 只解析闭集 scheme 和闭集参数，不执行 URI，不交给操作系统协议处理器。
- 同站相对 URL 只消费 query，不接受任意 path 作为应用路由。
- URL 只携带已允许离境的 opaque ref；不放 token、绝对 workspace、正文或凭证。
- 服务器仍是授权裁决者；前端能构造 URL 不代表能读目标。

## 5. UE 规范

### 5.1 视觉语义

- 站内对象：对象名称 + `→`，使用现有 link/accent 语义。
- 站外页面：`↗`，并明确“独立打开”。
- 仅复制引用：`⧉`，tooltip 解释交给哪个工具。
- 筛选落点：文字动词采用“在团队中查看”“查看对应消息”，避免名称看似对象链接。
- 关系 chip 不使用 severity 色；关系不是异常。

### 5.2 点击区域

- 表格行可打开详情时，键盘 Enter 必须等价；行内有其他按钮时不让整行吞掉按钮事件。
- 有多个动作的 Message/Card 不整卡点击，保留明确主动作与关系链接。
- 数字只有在旁边出现目标语义时可点，例如“查看 3 个阻塞 Task”，不让裸数字承担导航。
- 移动端交互目标不小于现有 `oc-btn/oc-chip` 基线；长 ref 省略但 title/accessible name 完整。

### 5.3 到达反馈与焦点

- 精确列表目标进入视口并显示 selected 状态。
- 抽屉打开后使用现有 focus trap；关闭后焦点回到触发项。
- 完整页面跳转把主内容滚动到顶部；浏览器 Back 尽量恢复来源滚动位置。
- 颜色之外同时使用文字、图标或 `aria-current/aria-selected` 表达状态。

## 6. 页面关系清单与优先级

### P0：形成闭环所必需

1. 今日 Message：origin、action/evidence ref → 精确对象/Task/Note/Session。
2. Project：Area/Goal（已有）；board/count → Task Tab；memory ref → Memory Tab。
3. Task：dependency → Task；assignee → Team Role；Session → Workbench；Workbench → 精确 Task。
4. Team：Role ↔ Resource（已有）；Role → Project（已有）；Resource ↔ Infra backend。
5. Team Role → Runtime Hand 类型；Infra 中带显式 `machine_ref` 的部署 → Machine；impacted capability → Team Resource。
6. Knowledge：Project Memory index ↔ Project Memory；Notebook ref → 精确 Note/目录。
7. System Source Health → 对应 owner 页面。

### P1：高价值解释链

1. Project instance：cron/card/hand/workflow → 对应 Job/Task/Hand/运行面。
2. Runtime Center：Project/Machine/Hand/Task/Session 双向跳转。
3. Assistant Automation：Profile/Skill/Deliver/Project → Team/System/Project。
4. Assistant Capabilities：owned component/shared dependency → Infra/Team/System Health。
5. Role Map：uses/child role → 节点；Skill/Tool → Team Resource（有稳定 ref 时）。
6. Object 当前活动 → 今日精确 Message。
7. Storage health item → 文件、知识、自动化或恢复面（有 `target_ref` 时）。

### P2：增量权威字段与完成状态

| 关系 | additive 字段 | 消费端状态 | 生产端状态 |
|---|---|---|---|
| 当前主线 → 对象 | `mainline_ref`、`weekly_refs` | 已接 | 派生 Focus 已生成；手工 Focus 可选提供 |
| Project instance → 目标 | `ref` | 已接 | 各 instance authority 可选提供 |
| Cron → Project/Profile/Run | `project_ref`、`profile_ref`、`last_session_ref` | 已接 | provider 可选提供，当前不猜 |
| Hands connection → Infra | `machine_ref`、`hand_ref` | 未接 | admission record 当前只有 label/engine，保持纯文本 |
| Storage item → 使用/修复面 | `target_ref`、未来 `runbook_ref` | `target_ref` 已接 | 四项静态权威目标已提供；runbook 待独立读取面 |
| Assistant generic record → 对象 | 未来 `object_ref` | 有 ref 时走统一 RefLink | owned unit 的 name / dependency id 已是 Infra 目录键；无身份记录保持纯文本 |

审计同时确认：Team Role 的 `hand` 是 Runtime Center `team.hands[].name` 类型键；Runner 的 `hand`
与 `machine_ref` 也已经是运行契约的显式关系。因此这两条已直接接通，不需要为同一身份再造第二套 ref 字段。

字段没有值时 UI 不渲染链接；optional 字段不会破坏旧生产端。

## 7. 页面落点映射

System source 的默认 owner 落点是闭集，而不是字符串猜测：

| source | 目标 |
|---|---|
| `projects` | 空间 → 项目 |
| `areas`、`goals`、`focus` | 空间 → 目标 |
| `kanban`、`tasks` | 空间 → 项目（等待选择具体 Project） |
| `team`、`team_resources` | 空间 → 团队 |
| `team_drafts` | 空间 → 团队 → 候选/晋级 |
| `infra`、`health` | 空间 → 基础设施 |
| `cron` | 助理 → 自动化 |
| `notebook` | 知识 → 笔记 |
| `memory` | 知识 → 记忆 |
| `desk` | 系统与设置 → 文件 |
| `storage` | 系统与设置 → 健康 |
| `project_intents` | 空间 → 项目 |
| `records`、`usage` | 无独立可信消费面，保留系统健康行 |

## 8. 实施顺序

### W0 设计与基线

- 固化本文、当前 git SHA、build/lint/E2E 基线。
- 记录现有 `RefLink`、URL state、对象路由和跨运行面路径。

### W1 统一引用与 Deep Link 基础

- 建 `cockpitRouteForRef` 闭集解析器。
- `RefLink/useRefAction` 统一分派 internal/external/copy。
- 补 `msg/task/note/doc/intent/...` URL 状态和 stale-param 清理。
- 纯函数测试覆盖合法、未知、恶意和编码输入。

### W2 P0 页面接线

- 今日、Project/Task、Team、Infra、Knowledge、System 逐页接入。
- 每完成一个页面立即 build + 定向 E2E，不堆到最后一起排错。

### W3 P1 解释链与 additive contract

- 先从现有稳定 ref 接线；名称空间不明确的地方先补 optional ref。
- Panel 构造式白名单同步，旧 authority 缺字段时诚实隐藏。

### W4 UE 与无障碍

- 统一 link/chip/action 文案、到达选中态、滚动和焦点。
- 验证 1440/1024/768/390、键盘、Esc、Back/Forward、新标签页。

### W5 完成审计

- 逐条核对 §1.3、P0、P1 和 contract 表。
- 执行 Web lint/build/Playwright、Panel build/smoke/contract。
- 用真实浏览器保存关键旅程截图或 trace；Fixture 只证明 UI，不冒充生产数据证据。

### W6 最终集成（实施计划最后一步）

- 所有本地验证通过后提交本轮改动。
- 再次拉取最新远端 `master`，在本分支处理所有冲突，不用覆盖式操作丢弃任一侧有效改动。
- 冲突解决后重新执行完整 Web/Panel/Python/Playwright 验证，而不是沿用拉取前的结果。
- 仅在完整复验通过后推送到远端 `master`，最后核对本地与 `origin/master` 指向同一提交。

## 9. 核心验收旅程

1. 今日硬门消息 → 精确 Task → 相关 Session → 返回同一 Task → Back 回今日消息。
2. Project → Memory → 复制深链 → 新页面恢复同一文档。
3. Notebook backlog → inbox 目录 → 精确 Note → Back 回消息。
4. Team Resource → Infra backend → Machine → Back 恢复 Resource。
5. Runtime active Session → Task → assignee Role → Runtime Hand；Runner 再沿显式 `machine_ref` → Machine。
6. System source failure → owner 页面；来源仍失败时显示 unavailable 而非空。
7. 未知 `repo://` 仍复制；HTTP(S) 新标签；站内 ref 不刷新整个应用。
8. 390px 下完成旅程 1 和 4，不依赖 hover，所有目标可键盘访问。

## 10. 逐页关系与实际落点（实施核对表）

以下是本轮按页面反查后的实际关系网。`精确`表示目标身份由稳定 ref/slug/id 给出；`筛选`
表示上游只提供闭集维度，界面会明确告诉用户这是筛选而非某个唯一对象；`可选`表示消费端已经
接好 additive 字段，生产端未提供时不显示链接。

| 来源页面 / 区块 | 可跳转关系 | 目标位置 | 精度 | 当前状态 |
|---|---|---|---|---|
| 今日 · 当前主线/本周重点 | Focus → Area/Goal/Project | 空间对应对象 | 可选精确 | 已接；派生 Focus 生成 ref，手工 Focus 可透传 ref |
| 今日 · Message | evidence/action ref | Task、Project、Note、Memory、Intent、Session 等 | 精确 | 已接 |
| 今日 · Message origin | Project/Infra/Team/Notebook | 对象或对应筛选/笔记 | 精确或筛选 | 已接 |
| 今日 · 系统摘要 | 不可达 source → owner | Project/Goal/Team/Infra/Automation/Knowledge/System | owner 落点 | 已接为真实链接 |
| 空间 · Area | Goal、承载 Project、当前 Message | 对象页 / 今日精确消息 | 精确 | 已接 |
| 空间 · Goal | 所属 Area、承载 Project、当前 Message | 对象页 / 今日精确消息 | 精确 | 已接 |
| 空间 · Project 列表 | Division、Task 计数、Instance | Team 筛选、工作 Tab、ref 对应目标 | 筛选/精确/可选 | 已接 |
| Project · 概览 | Area、Goal、Board/Task、Instance、Message | 对象、工作 Tab、ref、今日消息 | 精确/可选 | 已接 |
| Project · Task | dependency、assignee、Hand | 精确 Task、Team 筛选、Runtime Hand 行 | 精确/筛选 | 已接 |
| Task · 执行 | Session、Runner、Agent、Host、Machine、Hand | 执行台、Runtime 行、Infra Machine | 精确 | 已接 |
| Project · Memory | 文档、全局知识索引 | 精确正文、知识/记忆 | 精确 | 已接，支持 Back/Forward |
| Project · Intent | Intent node | 精确节点正文 | 精确 | 已接，支持 Back/Forward |
| 团队 · Role | Project、Resource、Hand | Project、Team Resource、Runtime Hand 行 | 精确 | 已接 |
| 团队 · Resource | consumer Role、Infra backend | Role、Infra 对象 | 精确 | 已接 |
| 团队 · Draft | Role、Project、target object_ref | 对象或语义引用动作 | 精确/复制 | 已接 |
| 基础设施 | impacted capability、machine_ref、Message | Team Resource、Machine、今日消息 | 精确 | 已接 |
| 知识 · Memory | Project memory 文档 → Project | Project Memory Tab 同一文档 | 精确 | 已接 |
| 知识 · Notebook | notebook ref → 文件/目录 | 精确笔记或展开目录 | 精确 | 已接 |
| 工作台 · Runtime Center | Project、Runner、Hand、Agent、Host、Machine、Task、Session | 对应对象/行/执行台 | 精确 | 已接 |
| 助理 · 自动化 | Profile、Skill、Delivery、Project、last Session | Team/System/Project/执行台 | 筛选；ref 存在时精确 | 可选 ref 消费链已接 |
| 助理 · Capabilities | owned unit、shared dependency | Infra 对象 | 权威目录键 | 已接；不对无 ID 记录造链接 |
| 助理 · 对话 | 当前行动对象 | 发起对话前所在对象 | 精确 | 已接 |
| 系统 · Source Health | source → owner | 所属业务模块 | owner 落点 | 已接；source 本身可深链定位 |
| 系统 · Role Map | child/uses Role、Skill/Tool、source owner | 精确 Role 节点、Team 筛选、所属模块 | 精确/筛选 | 已接 |
| 系统 · Storage Health | target_ref | Runtime、文件、连接、Notebook | 可选精确 | 四个权威固定落点已接 |
| 系统 · Files | `desk://`、文件树父子关系 | 精确 Desk 文件/目录 | 精确 | 已接，支持 Back/Forward |
| 系统 · Connections | 外部连接 | 既有连接管理位置 | 既有行为 | 本轮不改变 |

### 10.1 暂不造链接的关系

- Hands connection 的 `label/engine` 不是 Machine 或 Hand 身份；等待 `machine_ref/hand_ref`。
- `recover_how`、description、prompt、正文中的名称都是自然语言，不做自动实体识别。
- `repo://`、`resource://`、`oc-app://` 仍是“复制引用”，直到 Cockpit 拥有对应的授权读取面。
- Profile/Skill 只有显示名时只进入 Team 的可见筛选；不会跳到碰巧同名的 Role/Resource。
- Cron 精确 Project/Profile/Session 只在 provider 给出 `project_ref/profile_ref/last_session_ref` 时出现。

## 11. 已实现的稳定引用与降级契约

- `RefLink` 统一三态：Cockpit 站内 `→`、HTTP(S) 独立打开 `↗`、不可读语义 ref 复制 `⧉`。
- 所有站内入口输出真实 `<a href>`，支持状态栏预览、复制链接、Ctrl/Cmd/Shift 点击和新标签页；
  普通点击仍由轻量 URL 状态层接管，避免整页刷新。
- `msg/task/note/doc/intent/desk_path/job/runtime_resource/role_surface/role_ref/source` 是可分享位置；对象消失时
  保留父页面并显示“不可见或不存在”，不回退第一项。
- 文档读取带请求序列保护：快速切换或 Back 之后，旧响应不能覆盖当前选择。
- Focus、Project Instance、Cron、Storage 的新增引用字段全部 optional；Panel 和私域边界继续使用
  构造式白名单，旧生产端不升级也不会破坏页面。
