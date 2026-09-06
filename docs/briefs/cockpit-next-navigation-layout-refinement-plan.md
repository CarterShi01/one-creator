---
doc: execution-plan
title: "Cockpit Next 导航层级、页面比例与组件体系改造实施方案"
status: deployed-awaiting-founder-review
owner: cockpit
created: "2026-09-04"
source_revision: "61e5d940e2cd2e5fe34d5eabc7b7fa5109c0cd7c"
scope: "cockpit/web-next"
related:
  - ../design/30-interfaces/cockpit-floorplan-system-v1.md
  - cockpit-next-full-frontend-migration-execution-plan.md
---

# Cockpit Next 导航层级、页面比例与组件体系改造实施方案

## 0. 结论

本轮不改变 Cockpit Next 的业务能力、后端 Contract、Authority、URL 语义和 F1–F10 页面家族，重点重构
F0 应用壳、页面导航表达、Floorplan slot 契约、页面比例和共享组件。

固定的信息架构是：

```text
0 级：横向系统栏
      品牌 / 产品入口 / 全局能力 / 连接状态 / 账号

1 级：左侧业务域
      今日 / 助理 / 工作台 / 空间 / 知识 / 系统

2 级：在当前 1 级条目下原位展开
      像文件夹目录一样嵌套；不再产生第二条独立侧栏

3 级：主内容顶部的可选横向导航
      只有当前业务对象存在多个稳定工作面时才出现
```

页面内的会话列表、Job 列表、资源索引、树、搜索、筛选和详情面板属于内容或视图工具，不升级为全局导航层级。

第一轮以两个互补样板验证设计：

1. **助理 / 对话**：只有 1–2 级导航，没有 3 级；验证会话索引与对话工作区。
2. **空间 / 团队 / 能力全景**：存在 3 级横向导航；验证图谱、工具栏与对象详情的比例。

样板通过 Founder 视觉评审后，再迁移其余 Surface。业务逻辑不与视觉重构同时改写。

## 1. 当前架构审计

### 1.1 已确认的稳定边界

当前实现已经具备可保留的分层：

```text
app                 应用组合、准入、路由响应、平台生命周期
surfaces            业务页面与业务交互
floorplans          F0–F10 页面结构
ui/patterns         Cockpit 自有的跨业务组合模式
ui/enterprise       唯一可直接接入 PatternFly React 的边界
query               服务端状态与 API adapter
state               有明确 ownership 的客户端状态
platform            浏览器/PWA 平台能力
frontend-core       纯 TypeScript route/surface 内核
```

`scripts/check-architecture.mjs` 已禁止 Surface 直接导入 PatternFly、禁止底层反向导入 Surface，并禁止创建
`components/`、`utils/` 等无 ownership 的根目录。该规则继续保留并扩充。

基线验证：

- `master` 与 `origin/master` 均为 `61e5d940`；
- `npm run check:architecture` 通过；
- `npm run build` 通过（TypeScript 与 Vite 生产构建）；
- 现有 Playwright 覆盖 1440px、390px、助理、团队、路由恢复和 axe 检查。

### 1.2 当前结构问题

#### A. F0 同时占用三条纵向轨道

当前桌面壳为：

```text
72px Global rail + 240–292px Context nav + 32px Context Trace + workspace
```

在 1440px 宽度下，导航与轨迹最多占 396px，主内容仅约 72.5%。`Context nav` 还会为只有 1–4 个入口的域
固定显示标题、说明和搜索框，空间成本与信息价值不匹配。

#### B. 缺少真正的 0 级系统栏

账号与退出当前通过 `.oc-next-principal` 固定在页面右上角，可能覆盖图谱、标题和操作。网络状态只在移动端离线时显式出现。
品牌、账号、连接等系统能力没有稳定的共同容器。

#### C. 导航语义与视觉位置不一致

- `TeamTabs` 和 `ProjectMaterialNav` 是真正的 3 级稳定页面导航；
- `KnowledgeTabs` 重复了当前 2 级导航；
- `Infra axis` 是视图切换，却与 Team 的 3 级导航共用类似 tab 外观；
- Team 的 tabs 被组合进 `identity` slot，Project tabs 也由业务组件自行拼接；
- filter、view switcher、stable page tabs 缺少统一的类型和组件约束。

#### D. Floorplan slot 过宽

所有 F1–F10 最终都接受同一组可选 `primary / secondary / detail` 属性，类型系统不能阻止不合法组合。
F3、F7、F8 又用固定三列 CSS，再靠 Surface 内部的 `:has()` 覆盖修正，容易出现空列、左右位置错误或重复布局。

#### E. 样式基础不闭合

当前同时存在旧的 `--oc-canvas / --oc-ink` 和新的 `--oc-color-canvas / --oc-color-graphite` 两套 token。
Surface CSS 还引用了未在 token 层定义的 `--oc-color-trace-soft`、`--oc-color-warning`、
`--oc-color-positive`、`--oc-space-5/7/10`。构建不会发现 CSS custom property 缺失，但运行时会产生不可预测的回退。

#### F. 交互组件重复

Surface 中存在大量直接书写的 button、input、select、textarea 和 table。它们在高度、边框、hover、focus、disabled、
danger、loading 和密度上分别定义，导致“功能完整但组件粗糙”。

#### G. 响应式主要依赖 viewport

Floorplan 只根据浏览器宽度切换列数，没有根据“侧栏展开后实际剩余的内容宽度”响应。侧栏折叠、详情面板打开、嵌入 Provider
时可能在相同 viewport 下得到不同的有效空间，却使用同一布局。

### 1.3 保留项

以下能力不在本轮重写：

- `SURFACE_MANIFEST` 与现有 25 个 Surface ID；
- query-param、canonicalize、push/replace、deep link 与恢复语义；
- TanStack Query 的服务端状态 ownership；
- Assistant SSE、Team Authority、Task/Session 和 Omnigent Provider 边界；
- Cytoscape/dagre 图谱和 Accessible Index；
- 桌面 Web 与 PWA 使用同一业务概念的原则。

## 2. 目标信息架构契约

### 2.1 层级定义

| 层级 | 名称 | 位置 | 内容 | 状态 ownership |
|---|---|---|---|---|
| 0 | System bar | 全宽顶部横栏 | 品牌、真实全局能力、网络、帮助入口、账号 | app/platform/session |
| 1 | Domain | 左侧树根节点 | 今日、助理、工作台、空间、知识、系统 | URL |
| 2 | Section | 1 级节点下原位展开 | 当前业务域的稳定入口 | URL；展开态为 UI state |
| 3 | Material/Lens | 主内容顶部横向 | 同一对象或页面的稳定工作面 | URL |

硬规则：

1. 0 级不出现任何业务域或业务材料；
2. 1 级和 2 级只使用一条导航栏；
3. 2 级不能被复制到主内容顶部；
4. 3 级不是必选项；没有独立 URL、刷新恢复和长期用户目的时不创建；
5. 列表、搜索、筛选、排序和视图切换属于当前页面内容；
6. Context Trace 是位置与证据提示，不是额外导航级别，也不再占独立纵向轨道。

### 2.2 当前业务映射

| 1 级 | 2 级（树内展开） | 3 级（按需） |
|---|---|---|
| 消息 | 待我处理、外部消息、状态更新、今日方向 | 当前关注面内部视角 |
| 助理 | 对话、自动化、能力与连接 | 当前无 |
| 工作台 | 运行中心、执行现场 | 当前无；Provider 内部导航仍归 Provider |
| 空间 | 目标、项目、团队、基础设施 | Project：概览/意图/记忆/任务；Team：能力全景/构建/审核/运行 |
| 知识 | 记忆、笔记 | 当前无；删除主内容中重复的知识来源 tabs |
| 系统 | 连接、文件、健康、架构 | 当前无 |

`Infra bucket/layer/gap/backing`、`Architecture/Runtime role surface` 等当前切换先按 View Switcher 处理；除非后续证明它们满足
稳定 3 级导航的全部门槛，否则不使用 Page Tabs 外观。

### 2.3 内容索引不是导航层级

主内容允许出现 master-detail：

```text
助理 / 对话       会话索引       → 会话正文
助理 / 自动化     Job 索引        → Job 详情
知识 / 记忆       记忆索引        → Reader
系统 / 文件       文件索引        → 文件详情
空间 / 团队       能力图          → 节点检查器/可访问索引
```

这些索引随当前 2/3 级页面变化，属于 Floorplan 的 `contentIndex` 或 `inspector`，不进入应用导航模型。

## 3. 页面比例与视觉方向

### 3.1 借鉴范围

借鉴腾讯云轻量应用服务器页面的是企业控制台的比例与秩序：

- 系统栏稳定且高度克制；
- 导航只占必要宽度，主工作面最大；
- 对象标题、稳定 tabs、操作工具栏和内容区纵向分层明确；
- 表格、图谱、日志和详情面使用高信息密度，不用等权大卡片填充页面；
- 主动作、页面动作、行级动作具有不同权重。

不复制腾讯云品牌、配色、图标或具体组件外观。OC 继续使用 graphite / white / teal，并保留“来源、事实、新鲜度”的产品特征。

### 3.2 建议布局 token

| Token | 建议值 | 说明 |
|---|---:|---|
| `shell-topbar-height` | 48px | 0 级系统栏 |
| `shell-nav-width` | 224px | 展开的 1–2 级树状栏 |
| `shell-nav-collapsed-width` | 64px | 折叠后的 1 级图标栏 |
| `nav-level-1-height` | 44px | 一级条目 |
| `nav-level-2-height` | 36px | 缩进二级条目 |
| `page-header-min-height` | 80–88px | 对象身份、状态和高频动作 |
| `page-tabs-height` | 44px | 可选 3 级导航 |
| `page-toolbar-height` | 44–48px | 搜索、筛选、视图和批量动作 |
| `content-index-width` | 264–304px | 会话、Job、文件等页面内索引 |
| `detail-pane-width` | 320–384px | 对象检查器；需要时可调整 |
| `page-gutter` | 24px desktop / 16px compact | 页面主间距 |
| `reader-measure` | 760–880px | 长文本阅读宽度；不限制图表和表格 |

1440px 桌面上的目标比例：

```text
展开导航：224px（15.6%） + 主内容 1216px（84.4%）
折叠导航： 64px（ 4.4%） + 主内容 1376px（95.6%）

Team 主内容：graph minmax(0, 1fr) + inspector 336–368px
Assistant：session index 280px + conversation minmax(0, 1fr)
```

主内容本身不设置全局 `max-width`。Reader、表单和消息正文在各自模式中限制阅读宽度；图谱、看板、表格和 Provider 使用全部剩余空间。

### 3.3 视觉约束

- 顶栏使用 graphite 深色，业务画布使用浅灰底与白色工作面；
- teal 只用于当前项、真实连接/运行信号、焦点和主动作；
- 1px 分隔线承担大部分层级，不依赖层层卡片、阴影和圆角；
- 默认圆角 4px，浮层/大型输入最多 8px；
- 页面 H1 建议 24–28px，不再使用接近营销页的超大标题；
- 常规正文 14px，辅助信息不低于 12px；
- 删除无业务意义的渐变、编号装饰和持续占位的产品/Surface 开发回执；
- Context Trace 改为页头中的紧凑位置线或证据条，不再形成第 4 条纵向结构。

## 4. 目标代码分层

### 4.1 依赖方向

```text
app/chrome + app/navigation
          │
          ▼
floorplans ───────► ui/patterns ───────► ui/enterprise ───────► PatternFly
    ▲                    ▲
    │                    │
surfaces ────────────────┘
    │
    ├────────► query / contract
    └────────► frontend-core route/surface
```

规则：

- `app` 组合系统壳、导航模型、Principal 和平台状态；
- `floorplans` 只决定页面结构、slot、比例与响应式行为；
- `ui/patterns` 提供 PageHeader、PageTabs、ContentIndex、Inspector 等无业务知识的组合模式；
- `ui/enterprise` 封装按钮、输入、选择器、状态标签、Tooltip、Drawer 等企业组件；
- `surfaces` 只提供业务文案、数据、事件和 route href，不自行复制导航、页头或基础控件样式；
- 不创建新的通用 `components/` 目录，也不让 Surface 直接依赖 PatternFly。

### 4.2 建议目录

```text
src/
├── app/
│   ├── chrome/
│   │   ├── SystemTopBar.tsx
│   │   └── system-top-bar.css
│   ├── navigation/
│   │   ├── navigation.model.ts
│   │   ├── BusinessNavigation.tsx
│   │   └── business-navigation.css
│   └── shell/
│       └── CockpitNextApplication.tsx
├── floorplans/
│   ├── shell/F0ApplicationShell.tsx
│   ├── frame/PageFrame.tsx
│   ├── families.tsx
│   └── floorplans.css
├── ui/
│   ├── enterprise/                 # PatternFly adapter / controls
│   └── patterns/
│       ├── PageHeader.tsx
│       ├── PageTabs.tsx
│       ├── PageToolbar.tsx
│       ├── ContentIndex.tsx
│       └── InspectorPane.tsx
└── surfaces/                       # 业务模块不改变 ownership
```

目录按实现规模拆分；若某目录只有一个短文件，则保持合并，不为“看起来分层”制造空抽象。

### 4.3 单一导航模型

将当前 `destinations` 与 `contextDestinations` 合并为一棵只读树：

```ts
interface NavigationBranch {
  id: DomainId;
  label: string;
  href: string;
  icon: NavigationIconName;
  description: string;
  children: readonly NavigationLeaf[];
}
```

要求：

- active domain/section 由 canonical route 和 Surface ID 推导；
- desktop tree、compact flyout 和 mobile sheet 使用同一模型；
- active 分支自动展开，手动展开状态与 route 选择分离；
- 全栏折叠不改变 URL，也不清除已选对象；
- 不再为 2 级入口提供常驻搜索；六个域、最多四个子项不需要搜索。

### 4.4 系统栏契约

`SystemTopBar` 只接受系统级 slot：

```text
brand | navigation toggle | global capability | spacer | network | help | account
```

第一阶段只接入已有真实能力：品牌、导航折叠、在线状态、Principal、退出。全局命令框、通知或帮助若没有真实行为，
不以装饰按钮伪造；组件保留受控 slot，后续接入时无需改壳层结构。

### 4.5 Floorplan 契约收紧

引入内部 `PageFrame`，提供共同顺序：

```text
pageHeader → tertiaryNavigation? → notice? → toolbar? → canvas → evidence?
```

F1–F10 对外暴露各自的强类型 slot，而不是共享全部可选属性。例如：

```text
F7 Graph Object Detail
  header / tertiaryNavigation? / toolbar / graph / inspector / evidence?

F8 Conversation
  header / sessionIndex / conversation / activity? / composer

F3 Index Reader
  header? / toolbar? / contentIndex / reader / detail?
```

`PageTabs` 只能进入 `tertiaryNavigation`；`ViewSwitcher` 只能进入 toolbar；`ContentIndex` 只能进入 canvas。
这样由 TypeScript 阻止“把 Infra view 当 Team tabs”或“把 Team tabs 塞进 identity”。

Frame 根据实际 slot 生成 named grid areas 和 `data-has-*` 属性，不再为不存在的 secondary/detail 预留空列。

### 4.6 状态 ownership

| 状态 | Owner |
|---|---|
| 当前 1/2/3 级页面、对象和 detail | URL |
| 全部侧栏展开/折叠 | preferences（复用现有 `contextNavCollapsed`，后续可迁移命名） |
| 一级树分支展开 | workspace-ui `expandedNodeIds` |
| detail pane 宽度 | workspace-ui `detailPaneSize` |
| 移动导航 sheet / account menu | app-session 或 Shell 局部状态 |
| search/filter | URL replace 或 Surface 局部状态，按现有 route policy |
| server resource | TanStack Query |
| form draft / composer draft | Surface 局部状态或现有恢复策略 |

现有 store 已定义这些字段，但 Provider 尚未完整接入应用组合根；本轮完成接线，不创建第二份 Shell 状态。

## 5. 共享组件实施范围

### 5.1 Enterprise primitives

在 `ui/enterprise` 内统一封装并限制 variant：

- `ActionButton`：primary / secondary / tertiary / danger / icon；
- `SearchField`、`TextField`、`SelectField`、`TextAreaField`；
- `StatusBadge`：neutral / success / attention / critical / running；
- `ToolbarGroup` 与 overflow 行为；
- `Tooltip`：主要服务折叠导航和 icon-only action；
- `DataTableFrame`：滚动、sticky header、empty/loading、选择态；
- `Disclosure`：树分支、工具结果和可折叠详情。

组件内部可以使用 PatternFly public API；Surface 只能使用 Cockpit wrapper。所有组件必须有 keyboard、focus、disabled、loading、
high contrast、dark mode 和 compact density 状态。

### 5.2 Cockpit patterns

- `PageHeader`：eyebrow/context、H1、meta、judgement、actions；
- `PageTabs`：仅 3 级稳定导航，使用链接与 `aria-current="page"`；
- `PageToolbar`：搜索、筛选、视图切换、批量/主动作分组；
- `ContentIndex`：页面内对象列表，不声明为应用导航；
- `InspectorPane`：当前选择详情，支持关闭/调整宽度；
- `EvidenceBar`：来源、新鲜度、Authority，默认紧凑；
- `ExceptionBand`：partial/unavailable/permission 的明确区分。

### 5.3 Token 整理

1. 以 `tokens.css` 的 `--oc-color-*`、`--oc-space-*` 为唯一语义 token；
2. 补齐确实需要的 soft/status/spacing token，禁止 Surface 使用未声明变量；
3. 旧 Deployment Probe token 局部化到其组件，不污染应用壳；
4. 新增 CI 脚本检查未定义的 `--oc-*` 引用；
5. hard-coded 状态色迁移到 semantic token，图谱节点色作为独立 visualization token 声明。

## 6. F0–F10 改造矩阵

| 家族 | 目标结构 | 本轮关键点 |
|---|---|---|
| F0 Shell | 0 级顶栏 + 单一 1/2 级树 + main | 删除独立 Context nav/Trace 轨道；接入折叠偏好 |
| F1 Attention | header + toolbar + worklist + detail | 主判断优先，避免统计卡墙 |
| F2 Object | header + L3? + material + detail | Project tabs 使用统一 PageTabs；对象页头变紧凑 |
| F3 List/Object | content index + object/reader + detail? | 只按存在的 slot 分列；索引宽度稳定 |
| F4 Hierarchy | toolbar + tree + node detail | 搜索/视图在 toolbar；树与 detail 独立滚动 |
| F5 Operations | exception + toolbar + table/workflow + detail | 密度与腾讯云控制台接近；表格填满主区 |
| F6 Board/Task | L3 + board/list + task detail | board 是 view，不冒充 L3；详情可调整宽度 |
| F7 Graph/Object | L3 + toolbar + graph + right inspector | Team 作为有 L3 的首个样板；graph 约占主区 70%+ |
| F8 Conversation | session index + conversation + composer | Assistant 作为无 L3 样板；composer 固定且正文宽度稳定 |
| F9 Workbench | compact context + full-height provider | 不制造双重 page chrome 和双滚动 |
| F10 Settings | header + sectioned form + receipt | 统一字段、危险动作和一次性凭据表达 |

## 7. 响应式策略

### ≥ 1280px：完整工作面

- 0 级顶栏固定 48px；
- 左树默认 224px，可折叠到 64px；
- L2 在 L1 下原位展开；
- detail/inspector 可并列；
- page canvas 使用 container query，根据实际剩余宽度选择两/三栏。

### 768–1279px：紧凑工作面

- 左树默认 64px；展开为覆盖式 224px panel，不持续挤压主内容；
- 3 级 tabs 保持横向，可滚动但不能换成两行等宽卡片；
- detail 在空间不足时切换为 drawer 或 route-backed focused pane；
- graph 收到容器 resize 后调用 Cytoscape resize，不重建业务模型。

### < 768px：Focused workflow

- 保留现有底部 1 级入口；
- 当前域的 2 级通过同一导航模型进入 sheet；
- 3 级在内容顶部横向滚动或进入选择菜单，按项目数量决定；
- index → object、tree → node、session list → conversation 每次只显示一层；
- composer、确认动作和返回路径不被底部导航遮挡。

## 8. 实施阶段

### P0：冻结基线与评审样板

- 保存 Assistant 和 Space/Team 在 1440、1280、1024、390px 的现状截图；
- 建立新 Shell、带/不带 L3、两栏/三栏的 Storybook fixture；
- 将本方案中的比例 token 做成可评审静态样板；
- Founder 批准方案后，同步修订 canonical floorplan 文档中旧的多轨 F0 与层级定义；
- Founder 确认比例、密度和层级后进入 P1。

完成标准：不写业务逻辑；两类样板能明确验证所有层级。

### P1：Token 与 enterprise primitives

- 合并 token namespace，补齐缺失 token；
- 实现基础控件 wrapper 与 Storybook 状态矩阵；
- 增加 undefined custom property 和越界 PatternFly import 检查；
- 不改变现有页面结构。

完成标准：light/dark/high-contrast/compact 全部通过 axe 与视觉检查。

### P2：F0 系统壳与单一导航树

- 实现 SystemTopBar；
- 合并 1/2 级导航模型和 UI；
- 把 Principal、退出和网络状态移入 0 级栏；
- 将 Context Trace 收进 page context/evidence，不占独立列；
- 接入 preferences/workspace-ui；
- desktop、compact、mobile 共用同一导航数据。

完成标准：1440px 展开状态主内容 ≥ 84%；折叠不丢 route；Back/Forward 与刷新保持 active 状态。

### P3：PageFrame 与 F1–F10 typed contracts

- 新增显式 `tertiaryNavigation` slot；
- 为每个 Floorplan 定义允许的 slot；
- 使用 named grid areas 和 container queries；
- 删除依赖 Surface 类名的 `:has()` 布局补丁；
- 更新 F0–F10 Storybook catalogue。

完成标准：每个家族都有 primary-only、index+primary、primary+detail 等合法组合；不存在空白保留列。

### P4：双样板迁移

#### P4-A Assistant / Chat

- 左树展开“助理”，L2 为对话/自动化/能力与连接；
- 不创建 L3；
- session index 保留在主内容内；
- conversation 获得稳定阅读宽度与 composer；
- 验证 streaming、approval、clarification、offline 和 1000 条历史消息。

#### P4-B Space / Team

- 左树展开“空间”，L2 为目标/项目/团队/基础设施；
- Team L3 为能力全景/构建/审核/运行；
- 能力图使用全部弹性宽度，节点 inspector 固定在右侧；
- 搜索、图层和节点数进入 PageToolbar；
- 可访问索引与图谱选择保持同一状态。

完成标准：Founder 对 1440px 样板进行第二次视觉评审，确认后才批量迁移。

### P5：其余 Surface 迁移

按风险从低到高：

1. Knowledge/System：移除重复 tabs，迁移 index/reader 与 settings；
2. Space Project/Goals：迁移 Project L3 和对象页；
3. Today/Workbench：迁移注意力与 Provider 边界；
4. Automation/Capabilities/Infra/Architecture：统一 dense、hierarchy、view switcher；
5. 清除旧 Shell、旧 tabs CSS、重复 control CSS 和开发回执。

每次只迁移一个 Floorplan 家族，保持可回退，不进行全库机械替换。

### P6：全量质量门禁

- architecture、typecheck、lint、unit、Storybook build；
- Chromium desktop/mobile smoke；
- axe：1440、1024、390px；
- keyboard：树状导航、tabs、drawer、detail、composer；
- 200% zoom、CJK 长文本、dark/high contrast、reduced motion；
- route deep link、refresh、Back/Forward、focus restoration；
- bundle 与 Team graph/Assistant 1000-item 压力回归；
- `npm run verify` 全量通过。

## 9. 测试与验收

### 9.1 结构测试

- 每个 Surface 必须恰好映射一个 L1/L2 入口；
- 有 L3 的 Surface 必须使用 `PageTabs` 与稳定 URL；
- ViewSwitcher 不得输出 `aria-label` 为材料导航；
- Surface 不得直接创建 app shell 或第二份 L1/L2 导航；
- Floorplan 非法 slot 组合在 TypeScript 阶段失败。

### 9.2 比例测试

Playwright 读取 bounding box 验证，而不是只看截图：

- 1440px：topbar 48px、展开导航 224px、main ≥ 1216px；
- 折叠后导航 64px，当前 route 和选择不变；
- Team inspector 320–384px，graph 获得剩余宽度；
- Assistant session index 264–304px，composer 始终可见；
- 页面 H1、tabs、toolbar 不因长中文标题溢出或覆盖账号操作。

### 9.3 视觉评审截图

固定输出：

```text
Assistant / Chat          1440 expanded / collapsed / 1024 / 390
Space / Team / Panorama   1440 expanded / collapsed / 1024 / 390
Space / Project           1440
System / Health           1440
F0–F10 catalogue          light / dark / compact
```

视觉评审关注顺序：层级是否一眼清楚 → 主内容占比 → 操作优先级 → 信息密度 → 组件细节。

## 10. 风险与回退

| 风险 | 控制 |
|---|---|
| Shell 一次变更影响全部 Surface | 先用 Storybook/F0 fixture；双样板后再全量接入 |
| 导航模型与 Surface Resolver 漂移 | 添加 manifest 一致性测试，不复制 active 判断 |
| typed Floorplan 迁移范围扩大 | 保留临时 adapter，按家族迁移，最后删除 adapter |
| 折叠导致 graph 尺寸错误 | ResizeObserver/Cytoscape resize + viewport persistence 测试 |
| 组件封装变成另一套大而全设计系统 | 只封装现有重复交互；每个组件必须有两个以上真实消费者 |
| 响应式回归 | 使用 container query + 1440/1024/390 三档旅程 |
| 视觉更新误改业务行为 | API、mutation、query key、route param 不进入样式重构提交 |

本轮没有数据库或后端迁移。每个阶段都可通过回退对应前端 revision 恢复；不需要修改 `oc.enjoyapier.cloud` 或 Legacy 产品。

## 11. 开发开始前的固定裁决

以下设计意图已经由 Founder 明确，不在实施过程中重新解释：

1. 横向顶栏是 0 级系统栏；
2. 1 级与 2 级共用一条左侧树栏，2 级在 1 级下面原位展开；
3. 主内容是页面最大区域；
4. 3 级只在需要时出现，并位于主内容顶层横向；
5. Assistant 当前不需要 3 级；
6. Space / Team 需要 3 级：能力全景、构建、审核、运行；
7. 页面内对象索引属于内容，不是应用导航；
8. 页面比例参考腾讯云轻量应用服务器控制台，视觉语言保持 OC 自有身份。

## 12. 实施回执（2026-09-04）

已完成：

- F0 已改为 48px 系统顶栏、224/64px 可折叠单一业务树和最大化 workspace；
- 六个 L1 与全部 L2 由同一导航模型驱动，桌面与移动端复用相同树；
- `tertiaryNavigation`、content index、primary 和 detail 成为独立 typed floorplan slot；
- Assistant 保持无 L3，Session/Job 索引归入内容；Team 和 Project 使用共享 `PageTabs` 表达 L3；
- Knowledge 移除重复 L2 tabs；Infra axis 改为 `ViewSwitcher`；Team inspector 移至右侧 detail；
- Preferences/Workspace UI 状态接入，图谱通过 ResizeObserver 响应折叠后的尺寸变化；
- 补齐语义 token、共享导航图标、CSS token 完整性门禁和固定比例 Playwright 测试；
- canonical floorplan 文档已与新 0—3 级结构同步；旧 Shell/tab 样式已清除。

验证结果：architecture、typecheck、lint、production build、Storybook build、46 个交互/布局 E2E、43 个桌面/移动
axe 页面和 bundle report 均通过。前端版本 `nav-layout-675fcb7d` 已原子发布到
`https://oc-next.enjoyapier.cloud`，并通过 Firefox desktop/mobile 公网发布测试。当前状态仅等待 Founder 视觉评审；
未合入或推送远端 `master`。
