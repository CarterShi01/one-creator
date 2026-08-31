---
doc: implementation-plan
title: "Cockpit 全站前端专业化迁移实施计划"
status: completed
owner: cockpit
approved_by: founder
approval: A+B
baseline: "master@9c0b3440"
created: "2026-08-31"
last_reconciled: "2026-08-31"
related:
  - cockpit-frontend-architecture-rfc
  - cockpit-frontend-professionalization-spec-and-plan
  - cockpit-frontend-professionalization-validation
---

# Cockpit 全站前端专业化迁移实施计划

## 0. 执行摘要

本计划执行已批准的 [`cockpit-frontend-architecture-rfc.md`](./cockpit-frontend-architecture-rfc.md)，覆盖 Cockpit **全部 16 个一级/二级页面面、所有对象详情、所有关键交互和 3 类复杂工作面**，不是首屏重绘。

迁移只改变前端表达与交互实现，不改变：

- 一级导航、二级 Tab 的名称、顺序、归属和数量；
- URL、query parameter、deep-link、Back/Forward；
- Browser → Panel → OC App Contract；
- Authority、ACL、写入裁决、业务对象归属和业务语义；
- Omnigent 对 Session、Terminal、Files、Transcript、Diff 和内部导航的所有权。

批准方式为 A+B：计划冻结后直接执行，不逐批等待人工批准。只有必须突破上述边界或否定 RFC 主路线时才暂停。

## 1. 完成定义

以下条件必须同时成立，才能把迁移视为完成：

1. 16 个页面面全部使用统一 PageScaffold、PageHeader、PageTabs 和适用的 PageToolbar；
2. 二级导航不再位于页面标题右上角的小型 segmented control；
3. 同语义 Button、Field、Tabs、Dialog、Drawer、Status、Surface、Table、Tree 使用统一组件合同；
4. Tree、Graph、Embedded Workbench 保持独立任务模型，又与普通页面共享 Foundations；
5. Desktop、Tablet、Mobile 均无页面级横向溢出，移动端复杂详情使用 drill-down/full-screen；
6. Light/Dark、默认/紧凑密度均可用；
7. 键盘、焦点、触控、屏幕阅读器基础语义和 reduced motion 通过；
8. 既有 E2E 全部通过，新增结构、视觉和复杂交互门禁通过；
9. 不存在为了兼容而永久保留的两套 PageHeader/PageTabs/Dialog 方言；
10. 生产 bundle 和关键页面性能没有未说明的显著回退；
11. `git diff` 证明没有 Contract、Authority 或后端业务修改；
12. 文档、Storybook、测试矩阵和删除清单与最终代码一致。

## 2. 冻结清单

### 2.1 一级导航

| 一级入口 | 当前 route ownership | 迁移后表达 |
|---|---|---|
| 今日 | `v=home` | Attention Inbox 模板 |
| 助理 | `v=assistant` | Conversation / Operations 模板 |
| 工作台 | `v=workbench` | Operations / Embedded Workbench 模板 |
| 空间 | `v=map&kind=*` 及兼容 route | Browser / Collection / Detail 模板 |
| 知识 | `v=memory/notebook` + `knowledge=*` | Search / Reader 模板 |
| 系统与设置 | `v=onboarding/storage` + `system=*` | Settings / Tree Browser 模板 |

`LeftRail` 的现有 6 个产品入口和 Mobile 的“今日 / 助理 / 工作台 / 更多”语义保持不变。

### 2.2 16 个页面面

| # | 一级入口 | 二级面 | URL 状态 | 页面模式 | 复杂点 |
|---:|---|---|---|---|---|
| 1 | 今日 | 无 | `v=home`、`act/f/mode/msg` | Attention Inbox | 队列/列表、triage、undo、消息 deep-link |
| 2 | 助理 | 对话 | `assistant=chat` | Conversation | streaming、composer、Session、错误恢复 |
| 3 | 助理 | 自动化 | `assistant=automation` | Operations | Cron list/form/detail、写入和状态反馈 |
| 4 | 助理 | 能力与连接 | `assistant=capabilities` | Collection | Hermes-owned 与共享资源边界 |
| 5 | 工作台 | 运行中心 | `workbench=center` | Operations | 资源表、配置表单、runtime deep-link |
| 6 | 工作台 | 执行台 | `workbench=execution` | Embedded Workbench | iframe、跨域、Session、全高布局 |
| 7 | 空间 | 目标 | `kind=goals`、`area` | Hierarchy / Detail | Area 展开、Goal 与项目关系 |
| 8 | 空间 | 项目 | `kind=projects`、`dim/group/q/obj` | Collection / Detail | 5 个分组维度、项目工作区 |
| 9 | 空间 | 团队 | `kind=team`、`lens/q/sel` | Graph / Operations | Panorama、Build、Review、Run |
| 10 | 空间 | 基础设施 | `kind=infra`、`axis/bucket/q/sel` | Collection / Detail | 4 个视角、跨对象关系 |
| 11 | 知识 | 记忆 | `knowledge=memory` | Search / Browser | memory list、source 状态 |
| 12 | 知识 | 笔记 | `knowledge=notebook`、`doc` | Reader | 双栏阅读、异步正文竞态 |
| 13 | 系统与设置 | 连接 | `system=connections` | Settings | onboarding 状态与连接动作 |
| 14 | 系统与设置 | 文件 | `system=files`、`desk_path` | Tree Browser | 搜索、目录、创建、移动、文件详情 |
| 15 | 系统与设置 | 健康 | `system=health`、`source` | Operations | source list/detail、storage health |
| 16 | 系统与设置 | 系统架构 | `system=map`、`role_surface/role_ref` | Tree Browser | 双 MCP 命令面、Role tree/detail |

### 2.3 页面内部稳定结构

- 项目详情 Tab：概览 / 意图 / 记忆 / 任务；保留 `ptab`；
- Team 镜头：能力全景 / 构建 / 审核 / 运行；保留 `lens`；
- Team Graph 层：Role + Skill + Tool / 只看 Skill / 只看 Tool；保留 `team_layer/team_node`；
- 项目维度：按领域 / 按性质 / 按职能 / 按可达性 / 按暴露面；保留 `dim/group`；
- Infra 视角：清单 / 分层 / 缺口 / 能力；保留 `axis/bucket`；
- 今日 lens/filter/mode；保留 `act/f/mode/msg`；
- MCP 命令面与 Role 节点；保留 `role_surface/role_ref`；
- Runtime、Task、Cron、Desk、Notebook 的所有 deep-link 参数保持不变。

## 3. 目标前端架构

```text
Frozen IA / URL / Contracts
           ↓
Page patterns
  PageScaffold / PageHeader / PageTabs / PageToolbar / DetailLayout
           ↓
Cockpit Design System
  Foundations / Primitives / Collections / Feedback / Overlays
           ↓
React Aria Components（行为实现，不暴露给业务页面随意拼装）
           ↓
Tailwind + product CSS / React 19 / TanStack Query
```

### 3.1 目录目标

```text
cockpit/web/src/ui/
├── foundations/
│   ├── tokens.css
│   ├── reset.css
│   └── responsive.css
├── primitives/
│   ├── Button.tsx
│   ├── Field.tsx
│   ├── Tabs.tsx
│   ├── Dialog.tsx
│   ├── Tooltip.tsx
│   └── Status.tsx
├── patterns/
│   ├── PageScaffold.tsx
│   ├── PageHeader.tsx
│   ├── PageTabs.tsx
│   ├── PageToolbar.tsx
│   ├── CollectionLayout.tsx
│   ├── TreeBrowserLayout.tsx
│   └── EmbeddedWorkbenchLayout.tsx
├── states/
│   ├── AsyncState.tsx
│   └── EmptyState.tsx
├── styles/
│   ├── primitives.css
│   ├── patterns.css
│   └── states.css
└── index.ts
```

业务域可以提供内容、数据和业务动作，不得重新实现通用 Tabs、Dialog、Drawer、Field、Button 或 PageHeader。

### 3.2 视觉方向

采用 RFC 的 `Precision Workspace`：

- 中性 canvas、安静 surface、细分隔线；异常与当前路径才使用信号色；
- 页面层级主要靠对齐、类型尺度、间距和边界，不靠 Card wall；
- “信号线”作为唯一签名：当前一级入口、当前二级 Tab、Tree path 与实时状态；
- 正文中文系统字体，ID/时间/运行数据使用等宽与 tabular numerals；
- 普通 Cockpit 与 Workbench 使用两种密度，不强求相同布局；
- 不使用渐变、玻璃拟态、装饰性 glow 或营销式大 Hero。

### 3.3 Token 合同

建立语义 Token，而不是让业务组件选择 hex：

- surfaces：`canvas / surface / subtle / raised / overlay`；
- text：`ink / ink-soft / muted / faint / on-signal`；
- borders：`line / line-strong / focus`；
- signal：`signal / signal-strong / signal-soft`；
- states：`success / warning / critical` 及 soft backgrounds；
- sizes：4px spacing grid、3 个 radius、3 个 control height、页面 gutter、measure；
- motion：140–180ms，只有 transform/opacity/color/border/shadow，尊重 reduced motion；
- density：comfortable / compact 只改 spacing/control height，不降低文字可读性。

## 4. 迁移原则

1. **先中层，后页面。** 不允许再以全局 CSS 追加修补替代组件合同；
2. **每批 vertical slice。** 组件、页面、Story、E2E、视觉证据和旧代码删除一起完成；
3. **URL 先于本地 state。** 现有深链状态不降级成仅 `useState`；
4. **导航用 Link，动作用 Button。** 保持 Cmd/Ctrl+click 与 Back/Forward；
5. **Tab、Segment、Filter 分开。** 二级导航是 Tabs；模式切换是 Segment；筛选是 Filter；
6. **Overlay 使用成熟原语。** focus trap、Escape、dismiss、return focus 不再分散自制；
7. **Tree 状态分离。** expanded、selected、focused、checked、current route 不混用；
8. **Graph 有非画布替代。** Cytoscape 负责探索，键盘节点索引与详情保持可达；
9. **Workbench 不重写 Provider。** 宿主只治理边界、状态、尺寸、fallback 与焦点；
10. **迁移即删除。** 页面完成后删掉它的旧 header/tab/overlay 样式，不叠加永久兼容层。

## 5. 分阶段执行清单

### Phase 0 — 决策与证据基线

- [x] 拉取最新 `master@9c0b3440`；
- [x] RFC + 隔离 React Aria / Storybook Spike；
- [x] 3 页面 × 3 viewport，Light/Dark 与键盘验证；
- [x] axe 3 页面 × 2 theme 零 violations；
- [x] A+B 批准；
- [ ] 生产 `npm run build`、`npm run lint`、全量 E2E 基线；
- [ ] 保存生产迁移前 16 面截图与关键 DOM/URL contract 快照。

回滚点：`master@9c0b3440`。

### Phase 1 — Foundations 与工程门禁

- [ ] production 安装 `react-aria-components`；
- [ ] dev 安装 Storybook React/Vite 与 addon-a11y；
- [ ] 建立 `src/ui` 与唯一 export boundary；
- [ ] 把现有两段 token、重复 controls 和断点收敛到 Foundations；
- [ ] 建立 Light/Dark、comfortable/compact、focus、safe-area、touch contracts；
- [ ] Storybook 配置与 Foundations/Primitives stories；
- [ ] 添加禁止业务域直接 import React Aria 的 lint/grep gate；
- [ ] 添加页面唯一 h1、PageHeader→PageTabs→Toolbar 顺序 contract tests。

回滚：只撤销依赖与 `src/ui`，页面尚未迁移。

### Phase 2 — Primitives 与 Page Patterns

- [ ] Button / IconButton / LinkButton；
- [ ] TextField / SearchField / Select / Checkbox / Switch；
- [ ] PageTabs / Segment / FilterChip；
- [ ] Dialog / Drawer / Popover / Tooltip / Toast boundary；
- [ ] StatusBadge / SourceNotice / Empty / Error / Loading / Stale；
- [ ] Table shell / Toolbar / ActionGroup；
- [ ] PageScaffold / PageHeader / PageTabs / PageToolbar；
- [ ] CollectionDetail / TreeBrowser / EmbeddedWorkbench patterns；
- [ ] component states、keyboard、a11y Stories。

回滚：UI exports 可整体移除；没有业务 Contract 变化。

### Phase 3 — Global Shell 与导航

- [ ] Shell 添加 skip link、稳定 main identity 与滚动边界；
- [ ] TopBar 收敛为 global command / observation / utility；
- [ ] LeftRail 保留信息结构，应用统一 signal line、触控和 compact 行为；
- [ ] Mobile More 改用受控 overlay/menu primitive；
- [ ] 统一 6 个一级入口的 active/focus/hover/disabled 表达；
- [ ] 迁移 5 组二级 Tabs 到标题下方全宽 PageTabs；
- [ ] 保留所有 URL 参数与 legacy redirect；
- [ ] 3 viewport shell contract 与截图基线。

回滚：页面内容仍可嵌回旧 main，Shell 单独回退。

### Phase 4 — 今日与助理

- [ ] 今日：TodayOverview、MessageDeck、MessageCard、DecisionQueue；
- [ ] 今日：queue/list、lens/filter、message deep-link、triage/undo；
- [ ] 助理对话：AssistantChat、streaming、Session、composer、empty/error；
- [ ] 自动化：CronDomain、CronPanel、CronFormDrawer、CronJobDrawer；
- [ ] 能力与连接：AssistantCapabilities；
- [ ] CreateComposer / IntentComposer / CommandPalette 使用统一 Overlay/Field；
- [ ] 既有 assistant/create/palette/ui-actions/cross-module E2E 全绿。

### Phase 5 — 工作台

- [ ] RuntimeCenter 的摘要、资源表、配置 Field、deep-link；
- [ ] RuntimeWorkbench 使用 EmbeddedWorkbenchLayout；
- [ ] loading/slow/auth/unavailable/loaded 状态；
- [ ] iframe title、focus 入口/退出、独立打开与 full-height；
- [ ] 跨域 URL/credential/session contract 保持 fail-closed；
- [ ] Mobile 实机尺寸验证，无双重宿主滚动；
- [ ] 真实 Omnigent 环境可用时补认证/WS/Terminal 验收，静态环境不伪造。

### Phase 6 — 空间：目标与项目

- [ ] MapDomain 统一 PageScaffold/PageTabs；
- [ ] GoalDomain 的 Area hierarchy、展开、关系和异常状态；
- [ ] ProjectDomain 的 5 个维度、搜索、组、列表与创建入口；
- [ ] ProjectWorkspace 保留 4 Tab 与 `ptab`；
- [ ] Intent / Memory / Tasks / TaskExecutionPanel；
- [ ] Board、Card Graph、Task DAG、Session deep-link；
- [ ] 对象页 ResourceObjectPage 的统一 back/breadcrumb/detail/action；
- [ ] project-tasks/task-sessions/cross-module/ref-routing E2E 全绿。

### Phase 7 — 空间：团队与基础设施

- [ ] Team PageHeader/Toolbar/Lens；
- [ ] Capability Panorama 画布、图例、搜索、Layer、详情；
- [ ] Graph 键盘节点索引、focus/selection、reduced motion、fallback；
- [ ] Build/Review/Run 表单与 Provider/Authority 边界；
- [ ] Infra 4 视角、查询、Collection/Detail 与跨对象导航；
- [ ] 390px Graph 不制造页面级横向溢出；
- [ ] team-panorama/performance/cross-module E2E 全绿。

### Phase 8 — 知识与系统

- [ ] Knowledge Memory Browser；
- [ ] Notebook 双栏 Reader、mobile single pane、异步正文竞态；
- [ ] Connections Settings；
- [ ] Desk Tree Browser：目录、搜索、创建、移动、文件详情；
- [ ] Health Sources：list/detail、StorageHealth；
- [ ] RoleMap：command surface Tabs、Tree、detail；
- [ ] Tree >50 visible node virtualization 实测；
- [ ] system-navigation/performance/cross-module E2E 全绿。

### Phase 9 — 旧方言删除与最终验收

- [ ] 删除所有被替换的 `oc-page-head / oc-segment / oc-lens` 页面导航实现；
- [ ] 删除自制 focus trap、重复 overlay、重复 Field/Button 样式；
- [ ] `index.css` 从累积式历史文件拆成 Foundations + 组件/域样式；
- [ ] 搜索 inline semantic color、裸 Dialog/Tree/Select、重复 token；
- [ ] `npm run lint`、`npm run build`、全量 E2E；
- [ ] axe：16 面 × Light/Dark；
- [ ] keyboard：一级导航、二级 Tabs、Dialog/Drawer、Tree、Graph fallback；
- [ ] visual：16 面 × 3 viewport × 2 theme = 96 基线；
- [ ] zoom 200%、long content、empty/loading/error/partial/stale；
- [ ] production bundle 与主要交互性能对比；
- [ ] Web Interface Guidelines 最终逐文件审查；
- [ ] 确认 `cockpit/contract`、Panel、OC App 与 Authority 无迁移差异；
- [ ] 更新 README、RFC consequence、最终验证报告和删除清单。

## 6. 测试矩阵

### 6.1 每批必跑

```bash
cd cockpit/web
npm run lint
npm run build
npm run e2e:layout
```

并运行该批对应 spec。跨导航、URL、Overlay 或 shared primitive 改动必须跑全量 `npm run e2e`。

### 6.2 视觉矩阵

| 维度 | 值 |
|---|---|
| 页面 | 16 个二级面 |
| viewport | 1440×960、1024×820、390×844 |
| theme | Light、Dark |
| 总数 | 96 个稳定基础基线 |

时间、动态图与异步状态只 mask 最小不稳定区域；不得 mask 整个内容面来制造绿色结果。

### 6.3 复杂交互旅程

- 今日消息 → 精确 Task → Back 恢复同一消息；
- Task → Hand → Runtime resource → Session；
- Project 详情 4 Tab 的 bookmark/Back/Forward；
- Team Graph search/layer/node → 详情 → 关系对象；
- Infra resource → backend/machine；
- Notebook 深链快速切换，旧响应不覆盖新正文；
- Desk 深链 → 子目录/文件 → Back 父目录；
- Cron URL → Drawer → Back 关闭；
- Workbench business deep-link → Provider Session；
- Mobile More → 所有隐藏一级入口；
- Dialog/Drawer Escape、outside press、return focus；
- Tree keyboard、搜索 ancestor、mobile drill-down。

## 7. 风险与控制

| 风险 | 早期信号 | 控制 |
|---|---|---|
| UI 中层变成包装税 | 页面继续直接 import React Aria | export boundary + gate + review |
| 新旧 CSS 互相覆盖 | specificity 与断点持续追加 | vertical slice 删除旧 selector |
| 二级 Tab 视觉迁移破坏 URL | tab 只存 local state | contract E2E + existing `useParam` adapter |
| React Aria 与现有测试 selector 冲突 | role/name 变化 | 保持 accessible name，按语义更新测试 |
| Tree 大数据性能下降 | >50 nodes 卡顿 | virtualization gate，不以小 fixture 证明 |
| Graph 只有鼠标可用 | canvas 无键盘路径 | DOM node index + detail + focus sync |
| Workbench 看似一致但失真 | CSS 注入 Provider | 只治理 host seam，保留 provider ownership |
| Storybook 通过、生产失败 | fixture 无查询/权限 | production E2E 与 error/partial state |
| 全量改造难以回滚 | 一个巨大 commit/diff | phase boundary、feature-compatible slices |
| 最新 master 并发变化 | 新页面遗漏 | 每批开头 fetch/reconcile surface inventory |

## 8. 回滚策略

- Phase 0 基线：`9c0b3440`；
- 每个 Phase 保持可构建、可运行、可测试；
- 不修改数据 schema、Contract 或后端，因此视觉层回滚不需要数据迁移；
- 共享组件先以兼容 props 承接现有业务，页面完成后删除旧实现；
- 若某个复杂表面失败，只回退该表面的 pattern adapter，不回退已通过的 Foundations；
- 不使用全局 feature flag 长期维持双系统；临时 adapter 必须有删除项与所在 Phase。

## 9. 变更控制

执行中无需用户逐批确认。只有以下情况需要集中提请裁决：

1. 必须新增、删除、重命名、移动一级导航或二级 Tab；
2. 必须改变 URL/deep-link/Back-Forward 语义；
3. 必须改变 Contract、Authority、ACL、写入裁决或业务归属；
4. React Aria + Cockpit Design System 被证明确实无法满足核心 Tree/Overlay/Form；
5. 真实 Omnigent 接口要求宿主承担当前明确属于 Provider 的能力。

普通视觉判断、组件 API、CSS 拆分、测试补充、无障碍修复、性能修复和在冻结边界内的交互统一由本计划直接推进。

## 10. 执行对账（2026-08-31）

### 10.1 已完成

- Phase 0：最新 master、RFC、隔离 Spike、批准、生产基线与截图完成；
- Phase 1–2：React Aria、Storybook、UI boundary、Foundations、核心 primitives、Page patterns 和共享 states 完成；
- Phase 3–8：Shell 与全部 16 个页面面完成迁移；Tree、Graph、Embedded Workbench 和 Overlay 分别按任务模型治理；
- Phase 9：旧 Page/Tabs/Dialog/Drawer/Tree 方言删除，80 项 E2E、32 面 axe、96 面视觉矩阵、生产与 Storybook 构建完成；
- Contract、Panel、OC App、Authority、ACL 和后端业务不在变更集内。

### 10.2 与初始目录草案的合理差异

- `PageScaffold/PageHeader/PageToolbar` 合并在一个小型 `patterns/Page.tsx`，避免为只有一处导出的薄组件制造文件噪声；
- Drawer 使用统一 Dialog primitive 的 `placement="drawer"`，不建立第二套 Overlay 行为；
- 现有数据量通过 disclosure 控制可见 Tree 节点；Team 默认只展开域、深链才强制展开目标分支，因此没有在本轮引入会增加焦点/滚动复杂度的 Tree virtualization；
- 域内少量 `oc-*` controls 继续作为 product CSS 使用，但 Page、Tabs、Dialog/Drawer、Tree 和共享状态的旧方言已移除；UI boundary 禁止新增业务域直连 React Aria；
- 真实 Omnigent 认证、WebSocket 与 Terminal 内容属于 Provider 环境验收；Cockpit 宿主边界、URL、安全 sandbox、deep-link、尺寸和 fallback 已自动验证。

最终证据与数值见 [`cockpit-frontend-professionalization-validation.md`](./cockpit-frontend-professionalization-validation.md)。
