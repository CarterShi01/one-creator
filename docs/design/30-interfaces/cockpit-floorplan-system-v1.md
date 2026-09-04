---
doc: design
title: "Cockpit Floorplan System v1"
status: current
summary: "Cockpit Next 用 F0–F10 页面家族把稳定路由、对象层级、响应式布局和恢复语义编译为桌面与移动 Web 工作面。"
canon_ref: interfaces
last_reconciled: "2026-09-04"
owns: []
---

# Cockpit Floorplan System v1

术语索引：[Application](../glossary.md#application)、[Capability](../glossary.md#capability)、[Domain](../glossary.md#domain)、
[Hand](../glossary.md#hand)、[Host](../glossary.md#host)、[Role](../glossary.md#role)。

本章记录已经投入生产候选的页面系统。它固定 Cockpit 的信息结构、URL、Contract、Authority 与
Omnigent 边界，定义“同一种任务必须如何表达”。

## 1. 设计命题

### 1.1 具体产品、用户和单一职责

- 产品：超级个体长期使用的个人操作系统与控制台；
- 用户：同时判断目标、项目、Agent、自动化、知识和基础设施的 Founder；
- 单一职责：无论进入多深，都让用户在十秒内回答“我在哪个对象、什么最重要、下一步是什么、依据在哪里”。

### 1.2 视觉方向：Instrument Workspace

Cockpit 不模仿营销 SaaS，也不模仿机舱仪表盘。它更像一个精密工作台：位置稳定、读数可信、工作面尽量安静，
只有当前路径、待裁决信号和实时运行状态被强调。

设计风险只花在一个地方：**Context Trace（上下文轨迹）**。它把 Global → Context → Object → Material → Detail
的真实层级压成一条可交互的细轨，不把 8—10 层全部堆进 breadcrumb，也不再用更多横向 Tab 伪装深度。
它不是装饰线；每一段都对应 route manifest 中一个可返回的稳定节点。

## 2. 设计 token

### 2.1 色彩

实现从语义 token 映射，不直接覆盖框架内部 selector。

| 名称 | Light | Dark | 用途 |
|---|---|---|---|
| `canvas` | `#EEF2F4` | `#0D1217` | 应用底面 |
| `workspace` | `#FAFBFC` | `#121920` | 主工作面 |
| `instrument` | `#FFFFFF` | `#18212A` | 表、树、详情面 |
| `graphite` | `#172029` | `#E7EDF2` | 主文字 |
| `steel` | `#586A78` | `#93A3B0` | 次级文字 |
| `trace` | `#087C89` | `#54C8D3` | 当前路径/焦点/实时信号 |
| `attention` | `#9A5A00` | `#E2A84B` | 待判断/部分不可用 |
| `critical` | `#B4232D` | `#F1747C` | 失败/风险 |

这里保留当前 cyan/teal 信号语义，但降低大面积使用。`trace` 只用于当前路径、可见焦点、实时状态和主动作；
不能成为所有链接、徽标和插图的默认颜色。

### 2.2 字体角色

- 页面与对象标题：`Source Han Sans SC` / `Noto Sans CJK SC`，600—650，紧凑但不压缩；
- UI 正文：浏览器系统 CJK 字体栈（`PingFang SC`、`Microsoft YaHei UI`、`Noto Sans CJK SC`），
  让桌面与移动 Web 文字测量稳定；
- ID、route、time、runtime value：`IBM Plex Mono`，fallback 到系统等宽；
- 10—11px 只用于短 utility label；任何业务说明、时间和错误文本不低于 12px。

没有使用夸张 display face：这里的个性来自结构和读数，不来自营销标题。标题字体的角色是建立对象身份，
不是制造海报感。

### 2.3 空间与密度

```text
base unit        4px
control compact  28 / 32px，仅 desktop dense table/toolbar
control regular  36 / 40px
touch target     min 44px（移动 focused workflow 可提高到 48px）
page gutter      16 / 24 / 32px，按容器宽度而非设备名
reader measure   68–82 CJK 字符或约 760–880px
radius           0 / 4 / 8px；不嵌套多层圆角
separator        1px；层级主要靠对齐、空间与分隔
```

## 3. 自我审查与修订

第一版方向可能把 Context Trace 画成贯穿页面的发光 cyan 线，这会滑向常见“暗色控制台 + 霓虹强调”模板。
修订后它是一条 1px 中性轨道，只有当前段使用 `trace`，并在对象/材料切换时做 120ms 的位置过渡；
`prefers-reduced-motion` 下立即切换。其价值来自编码 route 深度，而不是气氛。

第二个风险是直接套 Fiori Object Page 或 PatternFly Card。修订后框架只提供受控构件；Cockpit 的视觉主体始终是
消息队列、树、图、表、阅读器或执行台，不是等权卡片墙。

## 4. L4 编译模型

每个可路由页面必须在 Surface Manifest 中声明页面家族、层级、slot、responsive intent 和 restoration policy。

```ts
// 说明性伪代码，不是生产授权
defineSurface({
  id: "space.project.tasks",
  match: { v: "map", kind: "projects", obj: "project:*", ptab: "work" },
  floorplan: "F6-board-object",
  context: ["global:space", "domain:projects", "object:project", "material:tasks"],
  slots: ["identity", "judgement", "object-nav", "view-toolbar", "canvas", "detail", "evidence"],
  detail: { param: "task", desktop: "side-pane", phone: "push-route" },
  restore: ["context-expanded", "canvas-viewport", "detail-scroll", "focus-return"],
});
```

门禁：

1. 业务页面不得直接创建 Shell、Page Header、Page Tabs、Primary-detail 或 Overlay；
2. 一个 surface 只能注册一个主 floorplan；局部 pattern 通过 slot 插入；
3. stable navigation、view switcher、filter 必须是不同 schema 类型；
4. detail 声明 route、drawer、dialog 或 inline，不允许组件内部临时猜测；
5. desktop/tablet/phone 是同一 route intent 的变体，不创建另一套业务 route；
6. manifest 生成结构测试、Storybook fixture、Playwright journey 和 deep-link codec。

## 5. 层级模型

### 5.1 五种导航不能互相冒充

| 层 | 例子 | 控件语义 | URL 行为 |
|---|---|---|---|
| Global | 今日、助理、工作台、空间、知识、系统与设置 | app navigation | push；清除前一域私有参数 |
| Context | Space resource tree、Folder tree、Role tree | hierarchical navigation | push 选择；expand 通常 replace/local persisted |
| Page | 助理/工作台/空间/知识/System tabs | stable sibling pages | push |
| Object material | Project 概览/意图/记忆/任务 | 同一对象的稳定材料 | push；保留对象身份 |
| View/Filter | 看板/DAG、Infra axis、队列/列表、来源 | presentation/query state | replace；除非进入详情 |

### 5.2 Context Trace

宽屏：位于 Context Navigator 和 workspace 之间，占 32px。只显示段标记和 hover/focus label，避免另一条文字 rail。

```text
● Product       Space
│
● Domain        Projects
│
● Object        algorithm_practice
│
● Material      Tasks
│
◆ Detail        Task #305
│
○ Provider      Session / Omnigent
```

Laptop：折成 workspace 顶部的一行 compact trace，只保留上一级、当前对象、当前材料；完整路径由 popover 展开。

Phone：变成 top app bar 的“返回 + 当前标题 + depth menu”，每次只显示一个面；系统 Back 与界面 Back 使用同一 route stack。

Trace 不替代 breadcrumb。Breadcrumb 用于文件/文档等用户认识的路径；Trace 用于跨语义层级，不能显示为文件路径。

## 6. Shell 响应式结构

### 6.1 ≥ 1440：Full instrument

```text
┌──────┬─────────────┬───┬──────────────────────────────┬──────────────┐
│Global│Context nav  │Tr.│ Identity / judgement / tabs │ Detail       │
│ 72   │ 240–300     │32 │ Primary work surface         │ 320–420      │
│      │ tree/search │   │ table / graph / reader       │ resizable    │
└──────┴─────────────┴───┴──────────────────────────────┴──────────────┘
```

- Global rail 和 Context nav 使用不同背景/宽度/section heading；
- Context nav 折叠不改变当前对象；折叠后 Trace 仍显示对象归属；
- Detail 只有在同一任务需要连续切换主列表项目时并列，否则使用 full object route。

### 6.2 1024—1439：Compact instrument

```text
┌──────┬──────────────────────────────────────────────┐
│Global│ compact trace + identity + page tabs        │
│ 64   │ primary work surface                        │
│      │ detail overlays or replaces right 40–48%    │
└──────┴──────────────────────────────────────────────┘
Context nav = dismissible side sheet; selected context remains visible in trace.
```

### 6.3 < 768 / 移动 Web：Focused workflow

```text
┌────────────────────────────┐
│ ‹ Back  Current object   ⋯ │  safe-area aware app bar
├────────────────────────────┤
│ material tabs / view menu  │  stable navigation scrolls; filters use sheet
├────────────────────────────┤
│ one task surface           │  list OR detail, tree level OR node, never both
│                            │
├────────────────────────────┤
│ Today Assist Work Space ⋯  │  Knowledge/System in More; six IA entries remain
└────────────────────────────┘
```

手机不能出现：完整桌面 tree + detail 挤成两栏、横向滚动对象页、hover-only 操作、非模态右侧 drawer 遮住主动作。

## 7. F0—F10 Floorplan catalogue

### F0 Context Shell

用途：全站 Shell、Space resource tree、Global/Context 分层。

固定 slot：`global-nav / context-nav / trace / workspace / transient-layer`。

规则：workspace 的 route 选择与 context tree 的 expanded state 分离；折叠 tree 不清 route；移动端 tree 是 full-height
drill-in sheet，并在选择后返回 workspace。

### F1 Attention Worklist

用途：今日方向、消息分诊、待批准。

```text
Identity + current direction
Judgement band: needs decision / unavailable sources
View toolbar: queue/list | actionability | source
Primary: worklist or one-item queue
Secondary: evidence/source/action detail
```

消息动作后焦点移动到下一条；Undo 是同一动作的临时恢复，不是新导航层。

### F2 Object Workspace

用途：Goal、Project、Role、Infra object。

固定顺序：

1. identity（类型、名称、可见性、真实返回）；
2. judgement（归属、状态/Gap、下一步）；
3. object navigation（稳定材料）；
4. material workspace；
5. evidence footer（truth source、freshness、unavailable facts）。

Object page 不能用一组等权 summary card 取代 judgement；对象动作按“页面级 / 当前材料 / 行级”分层放置。

### F3 List–Object / Index–Reader

用途：Automation、Knowledge、Notebook、Files。

桌面可两/三栏：`scope/index → item list → object/reader`。Phone 每次一层。选择 item 使用 route param，filter/search
使用 replace；Back 先关 detail，再回上一个真实 surface。

### F4 Hierarchy Browser

用途：Intent、System architecture、Role tree、File tree。

```text
search + hierarchy toolbar
tree/list pane      node detail/reader
ancestor matches    properties / relations / evidence
```

超过 50 visible node 即测试 virtualization；1000+ fixture 必测。搜索结果显示 ancestor chain；树不是 data table，
需要多列时升级 Tree Grid，不在 label 中拼表格。

### F5 Dense Operations

用途：Runtime、Infra、Health、Automation run history。

Exception band 位于 filter/table 之前但默认压缩；table toolbar 拥有 search/filter/column/density；detail 选择原则：

- 频繁逐行巡检：side pane；
- 可独立分享/编辑的资源：object route；
- 短暂确认/低字段编辑：drawer/dialog；
- phone：全屏 detail。

### F6 Board/DAG + Task Object

用途：Project Task。

Board/DAG 是 view switcher，不是 object tab。Task detail 是 route-backed detail；Attempt/Session 放在 Task 的 execution
section，进入 Omnigent 才离开当前 object route。

Phone 默认 task list（按状态分组）而非横向 board；DAG 提供 dependency list 等价入口。

### F7 Graph + Object Detail

用途：Team capability、关系图。

Graph 始终配套 searchable DOM index；屏幕阅读器/键盘从 index 选择同一 graph node；detail pane 不盖住选中节点的必要
邻接上下文。Phone 以 index→detail 为主，Graph 是可选概览。

### F8 Conversation

用途：Assistant chat。

稳定区域：session list、message stream、tool activity、approval/clarification、composer。Streaming 不移动 composer；
tool detail 是 disclosure；approval 是高优先 inline action；network loss 保留 draft 并给出重试/复制。

Phone session list 与 conversation 单面切换。Desktop 可 master-detail，但 message column 有稳定阅读宽度。

### F9 Embedded Workbench

用途：Omnigent。

Shell 只保留 provider boundary、Session identity、loading/auth/unavailable/reconnect、独立打开和 focus exit。loaded 后
provider 获得全部剩余高度；禁止普通 page card、双重滚动和宿主快捷键抢占 Terminal。

桌面与移动 Web 均可嵌入；若 Provider 的登录、cookie、keyboard 或 download 边界不可用，则明确显示
不可用状态并提供独立打开，而不是伪装成空白成功页。

### F10 Settings / Admission

用途：Connections、credential、登录、局部配置。

设置按业务责任分 section，不按组件类型分组。危险动作独立；issued credential 只显示一次；form error 聚焦首错；
permission/unreachable 不是 empty。

## 8. 全量页面族映射

| 入口 | 终端节点/工作面 | Floorplan | Desktop/Laptop | 移动 Web | Detail 与 restoration |
|---|---|---|---|---|---|
| 今日 | 方向与状态 | F1 | judgement + worklist | 顺序列表 | 恢复 queue cursor |
| 今日 | 待你处理 queue/list | F1 | list/one-item queue | 单消息 drill-in | `msg`; action 后焦点下一条 |
| 今日 | 动作/证据/来源/记忆 | F1 + F3 detail | side detail 或 route | full detail | Back 关 detail |
| 助理 | 会话列表→会话 | F8 | master-detail | session list→chat | `assistant_session`; 恢复 draft/scroll |
| 助理 | Tool/批准/澄清 | F8 inline disclosure | stream 内稳定块 | 全宽块 | focus return composer |
| 自动化 | Job list→detail→edit | F3/F10 | primary-detail/drawer | push detail/form | `job`; unsaved guard |
| 能力与连接 | Capability/Skill/MCP/Plugin | F3/F4 | index-detail | drill-in | dependency selection |
| 工作台 | Project workspace config | F5 | dense list/object route | focused list/action | selection/filter |
| 工作台 | Runner/Machine/Hand/Agent/Host | F5 | table + pane/object | grouped list→detail | `runtime_resource` |
| 工作台 | Session→Project/Task | F5 | cross-links | link list | route stack |
| 执行台 | Omnigent/Terminal/Files | F9 | full-height embedded | external/controlled Web | `session`; focus boundary |
| 空间 | Context resource tree | F0 | persistent | full-height drill-in sheet | expanded independently persisted |
| 目标 | Area→Goal | F2/F3 | collection→object | list→object | `area`/`obj` |
| Goal | criteria/relations/messages/evidence | F2 | object workspace | stacked object | object scroll per material |
| 项目 | group/search/list | F3 | collection | grouped list | `dim/group/q` |
| Project | Overview | F2 | judgement + overview | stacked | `obj`; one H1 |
| Project | Intent tree→node | F2 + F4 | tree-detail | tree level→node | `ptab/intent`; tree expanded |
| Project | Memory index→reader | F2 + F3 | index-reader | index→reader | `ptab/doc`; reader scroll |
| Project | Board/DAG→Task | F2 + F6 | canvas + detail pane | grouped list→Task | `ptab/task`; canvas viewport |
| Task | execution→Attempt→Session | F6 + F9 link | execution section | focused execution | Task stays truth context |
| Team | capability graph/tree | F7 | graph + index + detail | index→detail; graph optional | `team_layer/team_node` |
| Team | Build | F5/F10 | evidence + action workflow | step form | form draft |
| Team | Review | F5/F3 | queue + object detail | queue→detail | selected candidate |
| Team | Run | F5 | routine/provider/run table | grouped runs | filters/selection |
| Role/Resource | object detail | F2 | object route | object route | `obj` |
| Infra | bucket/layer/gap/backing | F5 | axis + compact table | axis menu + list | `axis/q/bucket` |
| Infra | finding/alert/object | F5 + F2 | exception band→object | exception list→object | `obj` |
| Knowledge | memory index→reader | F3 | 2/3 columns | index→reader | `doc`; scroll |
| Knowledge | notebook folder/path/doc | F3/F4 | folder/index/reader | folder→doc | `note`; scroll |
| System | Connections/credentials | F10 | settings sections | stacked form | sensitive data lifecycle |
| System | Files | F3/F4 | path/list/reader | folder→file | `desk_path`; scroll |
| System | Health source | F5 | exception list→detail | list→detail | `source` |
| System | Storage health | F5 | metrics + exception detail | list | probe freshness |
| System | Architecture/Runtime role tree | F4 | tree-detail | drill-in | `role_surface/role_ref` |

## 9. PatternFly 实现边界

### 9.1 PatternFly

- `Page` 只实现 F0 shell，不让业务页直接使用任意 `PageSection`；
- `Primary-detail` 实现 F3/F4/F5，宽度、dismiss 和 mobile route 由 Cockpit wrapper 决定；
- PatternFly Tree/Table/Drawer/Form 是 L3；F0—F10 仍由 Cockpit registry 约束；
- Topology/ChatBot/Log extension 只有在依赖、a11y 和品牌评估后使用，不能因存在就自动采用。

Fiori/UI5 只保留为历史研究对照，不进入运行时。当前唯一 L3 主题/interaction system 是受 Cockpit
wrapper 约束的 PatternFly；F0–F10、路由、Authority 和恢复语义仍由 Cockpit 自己拥有。

## 10. 评审清单

每次界面评审的截图与录像必须能回答：

- 当前 Global / Context / Object / Material / Detail 分别是什么；
- 页面最重要的 judgement 是否先于统计装饰；
- 主动作、当前材料动作和行级动作是否分层；
- tree/tab/filter/view 是否视觉和键盘语义不同；
- 失效深链、部分不可达、权限和空数据是否不同；
- Back、refresh、scroll、focus 是否回到真实工作上下文；
- 390px 是否重新编排，而非缩小桌面；
- 200% zoom、high contrast、reduced motion、CJK 长文本是否稳定；
- 当前画面有无可以删除且不损害理解的装饰。若有，删除后再评审。

代码锚点：`cockpit/frontend-core/src/surface.ts:1`、`cockpit/frontend-core/src/route.ts:1`、
`cockpit/web-next/src/floorplans/floorplans.tsx:1`、`cockpit/web-next/src/app/shell/CockpitNextApplication.tsx:1`、
`cockpit/web-next/e2e/release-quality.spec.ts:1`。
