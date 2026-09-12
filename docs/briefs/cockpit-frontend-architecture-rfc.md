---
doc: rfc
title: "Cockpit 前端专业化架构 RFC"
status: accepted
owner: cockpit
reviewer: founder
decision: accepted-a+b
implementation: completed
created: "2026-08-31"
last_reconciled: "2026-08-31"
related:
  - cockpit
  - cockpit-frontend-professionalization-spec-and-plan
---

# Cockpit 前端专业化架构 RFC

> 2026-08-31 决策记录：Founder 批准 A+B。架构路线、详细计划与在冻结边界内的生产迁移均获授权；无需逐阶段等待二次批准。隔离验证与生产迁移由提交 `61b31511277dec7c1f49847ea66454e8e49e0c9b` 一并落地；原型在结论进入本 RFC、生产迁移完成后于 2026-09-12 退役，完整源码仍可从该提交恢复。

## 0. Review 摘要

本 RFC 定义并批准一条前端专业化路线：

1. 保留 React、TypeScript、Vite、Tailwind CSS、TanStack Query、Lucide、Cytoscape 和现有 URL/Contract；
2. 以 `react-aria-components` 补齐可访问交互原语层；
3. 建立 Cockpit 自己的 Design System 和页面模板，不采用通用 Dashboard 模板；
4. 以 Storybook 作为组件与页面模式的隔离评审面；
5. 以 Playwright 视觉对比、键盘旅程和结构 Contract 作为长期门禁；
6. Tree、Tree Grid、Graph、Embedded Workbench 分别治理，不用一个通用组件强行统一；
7. Omnigent 继续拥有 Session、Terminal、Files、Transcript、Diff 和工作台内部导航；Cockpit 不重写 Terminal。

**本 RFC 与随附技术验证已通过 Review；生产迁移获 A+B 授权，但仍必须遵守第 3 节冻结边界与实施计划中的批次门禁。**

> 2026-08-31 实施记录：生产迁移已覆盖全部 16 个页面面。验证证据见 [`cockpit-frontend-professionalization-validation.md`](./cockpit-frontend-professionalization-validation.md)。

## 1. 背景与问题

Cockpit 的一级导航、子 Tab、对象归属、URL、业务 Contract 和 Authority 已经过多轮产品讨论，当前问题不是信息
架构错误，而是前端表达缺乏统一层级：

- 二级导航被压缩到页面右上角，与标题同行且尺寸过小；
- 不同页面自行决定标题、Tab、工具栏、卡片、表单和错误状态的结构；
- Tab、Segment、Filter、Badge 和 Button 在视觉与语义上混用；
- 树、图谱、长文本、设置页、对话和执行台缺少各自稳定的页面模式；
- 复杂交互主要自行实现，产品承担了成熟原语库已经解决的焦点、键盘与可访问性成本；
- 功能 E2E 已有，但当前缺少覆盖现有全站的持续视觉基线。

现状不是“基础技术不先进”，而是“产品 UI 架构中层缺失”。业务页面经常直接从产品需求进入 JSX、全局 CSS、
Tailwind class 或 inline style，绕过页面模板和受控组件系统。

## 2. 当前技术分层与历史职责

| 层 | 当前能力 | 状态 | 原始职责 |
|---|---|---|---|
| 产品信息结构 | 一级导航、子 Tab、URL、对象归属、Contract | 强，冻结 | 决定用户能去哪里、信息属于哪里 |
| 页面模式 | Page identity、PageTabs、Toolbar、Collection、Detail | 缺失 | 让同级信息在所有页面使用相同语法 |
| 产品设计系统 | Token、组件、状态、密度 | 零散 | 建立统一视觉和交互合同 |
| 交互原语 | Dialog、Tabs、Tree、Select、Popover、Focus | 主要自行实现 | 处理键盘、焦点、ARIA、触控和组合行为 |
| 样式实现 | Tailwind CSS 4 + 全局 CSS | 已有 | 把视觉决策实现为 CSS |
| UI Runtime | React 19 + React DOM | 已有 | 组件、状态和 DOM 渲染 |
| Server state | TanStack Query | 已有 | 页面查询、缓存、失效、重验证、部分失败 |
| 工程工具 | TypeScript、Vite、Oxlint | 已有 | 类型、开发构建和静态检查 |
| 验收 | Playwright | 已有但视觉门禁不足 | 浏览器旅程、断点、Contract 和截图 |

TanStack Query 在 2026-08-27 的 Snapshot retirement 中引入，用于把全局整包加载改为路由级查询和失败隔离；
它解决数据架构，不解决视觉层级。早期前端 v2 设计曾明确提出 `Vite + React + TS + Tailwind + shadcn/Radix`，
但当前依赖中没有 shadcn/Radix；仓库无法证明是有意撤销还是未完成，结果是交互原语层没有落地。

## 3. 不可改变的边界

### 3.1 信息结构冻结

- 不新增、删除、合并、重命名或移动一级导航；
- 不新增、删除、合并、重命名或移动既有子 Tab；
- 不把页面内部视图切换提升成新导航，也不把现有子 Tab 降级为右上角菜单；
- 不改变对象、详情、动作和状态的业务归属；
- Omnigent 内部 Session/Project tree 属于 Provider 工作台内部导航，不并入 Cockpit 信息架构。

### 3.2 技术与业务边界冻结

- 不改变 URL 参数、深链和 Back/Forward 语义；
- 不改变 Browser → Panel → OC App 查询链路；
- 不改变 Contract、Authority、ACL、写入裁决或业务真相来源；
- 不在前端新增业务推断、权限分支或 Provider 数据副本；
- 不让视觉改造改变网络、认证、Session 或 Terminal 的 Authority。

### 3.3 Review 阶段边界（已完成）

Review 阶段只允许 RFC、隔离代码、隔离依赖、Storybook 静态构建、截图和验证报告，并已在未修改 `cockpit/web` 的情况下完成。A+B 批准后，生产修改按详细计划逐批执行。

## 4. 目标与非目标

### 4.1 目标

1. 用户进入任意页面能立即判断当前位置、子页面、当前对象、主要动作和异常下一步；
2. 同一级信息在所有页面使用同样的位置、尺寸、空间和行为；
3. 所有复杂交互有稳定的键盘、焦点、触控和屏幕阅读器语义；
4. 普通 Cockpit 页面和沉浸式 Workbench 共用视觉语言，但使用适合自身任务的布局；
5. 新页面无法轻易绕过 Design System 继续创造局部方言；
6. 视觉变化可以被 Review、记录并自动发现回归。

### 4.2 非目标

- 不重新设计 Cockpit 信息架构；
- 不替换 React、Vite、Tailwind 或 TanStack Query；
- 不在本 RFC 中给出全量逐文件实施计划和工期；
- 不复制或重写 Omnigent Workbench；
- 不承诺所有复杂层级数据都使用同一种 Tree；
- 不以“看起来像某个 SaaS”为验收标准。

## 5. 产品与设计要求

### 5.1 视觉方向：Precision Workspace

Cockpit 是超级个体长期高频使用的个人操作系统。目标不是营销感或模板感，而是安静、精密、可信、高效的工作空间：

- 中性背景和表面；异常、当前路径和可操作焦点才使用语义强调；
- 通过对齐、留白、类型尺度和分隔线建立层次，不依赖卡片墙和大面积阴影；
- 唯一视觉签名是“信号线”：用于当前导航、当前 Tab、树路径和实时运行状态；
- 中文 UI 使用系统字体，ID、时间和运行数据使用等宽字体与 tabular numerals；
- 不使用紫色渐变、玻璃拟态、无业务意义的氛围光和默认统计 Hero。

### 5.2 两种密度模式

| 模式 | 页面 | 目标 | 典型布局 |
|---|---|---|---|
| Cockpit | 今日、助理、运行中心、空间、知识、系统 | 判断、浏览、配置 | 稳定页面标题、Tab、Toolbar、内容/详情 |
| Workbench | Omnigent 执行台 | 沉浸操作、键盘优先 | 全高、可扩展、最少宿主装饰、Provider 自己的内部导航 |

一致性指相同语义使用相同组件，不代表所有页面拥有相同密度或都放在 Card 中。

## 6. 候选路线

### 6.1 方案 A：维持现状，只整理 CSS

**不采用。** 能短期改善观感，不能阻止页面继续自行创建 Header、Tab、Form、Tree 和 Overlay；无法解决长期漂移。

### 6.2 方案 B：Ant Design 或 MUI 全量接管

**不作为主路线。** 优点是完整、成熟、快速达到企业后台的基础下限；缺点是视觉语言和页面假设较强，现有 Tailwind
体系会与另一套主题/样式机制并存，复杂工作面仍需专项实现。它们保留为组件能力对照，不进入隔离验证的主路径。

### 6.3 方案 C：Radix + shadcn/ui

**不作为主路线。** Radix 擅长 Overlay、Menu、Tabs 等原语，shadcn 提供开放代码与良好默认配方；但 Cockpit
拥有大量 Tree、Collection、异步层级和键盘密集工作面。开放代码若缺乏强治理也会再次分叉。可参考其组件组织，
不把它作为核心行为层。

### 6.4 方案 D：React Aria + Cockpit Design System

**推荐。** React Aria 提供无样式、可组合的可访问组件，覆盖 Tree、Virtualizer、Table、Tabs、Overlay、Form、
Collection、选择、拖放、焦点和国际化；视觉继续由 Cockpit Token 与 Tailwind 控制。它保留产品差异化，同时把复杂
行为交给成熟原语。

代价是前期必须认真建立 Design System 和页面模式，不能只安装依赖后让业务页面直接调用原语。

## 7. 推荐目标架构

```text
Cockpit information architecture         冻结
        ↓
Page patterns                            新建
        ↓
Cockpit Design System                    新建
        ↓
React Aria behavior primitives           拟引入
        ↓
Tailwind tokens / CSS                    保留并收敛
        ↓
React + TanStack Query                   保留
        ↓
TypeScript + Vite                        保留
```

横向治理：Storybook、Playwright、a11y、结构 Contract、项目专属 Skill。

### 7.1 拟新增依赖

| 类型 | 依赖 | 决策 |
|---|---|---|
| Runtime | `react-aria-components` | 推荐；Spike 验证后才允许进入生产 |
| Dev | Storybook `@storybook/react-vite` | 推荐；隔离组件和页面模式 |
| Dev | `@storybook/addon-a11y` | 推荐；axe 自动审计作为第一道检查 |

### 7.2 保留依赖

- React、React DOM、TypeScript、Vite；
- Tailwind CSS；
- TanStack Query；
- Lucide；
- Cytoscape + dagre；
- Playwright。

### 7.3 条件性能力

以下不在 RFC 阶段直接引入：

- 大型数据表确实需要列固定、列显隐、服务端排序时，再评估 TanStack Table；
- Cockpit 自己出现多窗格编辑面时，再评估成熟 Resizable Panels 实现；
- Omnigent 官方 Workbench 无法满足并且 Authority 明确回归 Cockpit 时，才评估 xterm.js；
- Tree Grid 由 Spike 证明 React Aria Tree/Table 组合不足后，才评估专项组件。

## 8. Cockpit Design System 分层

```text
Foundations
├── Color / Type / Space / Radius / Border / Motion / Density
├── Focus / Touch / Safe area / Elevation
└── Light / Dark semantic tokens

Primitives
├── Button / Link / IconButton
├── Field / Input / Select / Checkbox / Switch
├── Tabs / Segment / FilterChip
├── Dialog / Drawer / Popover / Tooltip / Toast
└── Tree / Table / List / Toolbar

Patterns
├── PageScaffold / PageHeader / PageTabs / PageToolbar
├── Collection / DetailSurface / SettingsSection
├── TreeBrowser / SearchBrowser
├── Conversation / Operations
└── EmbeddedWorkbench

States
├── Loading / Empty / Partial / Error
├── Stale / Permission / Offline
└── Pending / Success / Warning / Critical
```

业务页面只能消费 Cockpit 组件和页面模式；React Aria 是内部实现细节，不成为各业务域随意组合的新入口。

## 9. 页面模式

所有普通页面遵循固定顺序：

```text
Global navigation
Page identity: h1 + responsibility + primary action
PageTabs: full-width, left-aligned
PageToolbar: search / filter / sort / view / refresh
Content: domain-specific pattern
Detail: route / drawer / dialog
```

定义六类模式：Attention Inbox、Conversation、Operations、Collection/Detail、Search/Browser、Settings。
Workbench 使用独立的 Full-height Embedded Workbench 模式，但 Global navigation 和现有“运行中心 / 执行台”子 Tab
仍保留。

## 10. Hierarchical UI Architecture

### 10.1 分类

| 类型 | 当前实例 | 交互合同 |
|---|---|---|
| Navigation Tree | Resource、Desk、Files | 展开、单选、路径、打开详情 |
| Action Tree | Role、Intent | 展开、焦点、状态、节点动作 |
| Tree Grid | 含 Owner/状态/时间的层级对象 | 层级导航 + 列语义 + 行操作 |
| Graph Canvas | Card graph、多父/循环关系 | 缩放、平移、选择、路径高亮 |

### 10.2 Tree 合同

- 展开、选择、勾选、焦点和当前路由是不同状态；
- Arrow、Home/End、typeahead、Escape 和行内操作遵循一致键盘语义；
- 搜索保留命中项的祖先路径；
- 节点异步加载有局部 loading/error/retry；
- stable key 保存展开状态，刷新和重新验证不导致树抖动；
- 超过 50 个可见节点验证 virtualization；
- 长文本、深层缩进和多列信息不能制造页面级横向滚动；
- 移动端使用 drill-down + breadcrumb，不压缩完整桌面树；
- 拖放必须有业务授权、键盘替代和明确落点；
- Graph 不因视觉统一被强制退化成 Tree。

## 11. Embedded Workbench Architecture

Omnigent 继续拥有 Terminal、Session、Files、Transcript、Diff、Agent 切换和内部 Project/Session tree。Cockpit：

- 只提供经过校验的 Provider URL 和业务对象到 Session 的 deep link；
- Pilot 保持跨 origin iframe，提供“独立打开”fallback；
- 不代理 Provider API/WS，不复制数据，不注入 token，不重写 Provider UI；
- 用全高模板避免双重页面滚动和普通 Card 包裹；
- 明确区分 loading、slow、authentication、unavailable、loaded；
- 处理 host/provider 快捷键边界、焦点进入/离开和全屏；
- theme 只通过 Provider 公开 seam 协商，不注入跨域 CSS；
- 移动端必须验证 Omnigent 内部真实 Session/Terminal，不能只证明 iframe 元素出现。

隔离 Spike 只验证宿主布局、状态、焦点入口和 fallback；真实跨域认证、WS、Terminal 与 ACL 继续由现有 Omnigent
集成验收负责，不在静态 Mock 中伪造通过。

## 12. 响应式与可访问性合同

- Desktop ≥1200：完整导航、双栏/宽表、并列或右侧详情；
- Tablet 768–1199：紧凑导航、Tab 横向滚动、单栏优先；
- Mobile <768：保留现有移动入口与更多菜单，Tab 44px 横向滚动，详情全屏；
- 支持 200% Zoom、键盘、屏幕阅读器基本语义和 `prefers-reduced-motion`；
- Icon-only Button 有 accessible name，装饰 Icon `aria-hidden`；
- Form 有 Label、name、autocomplete、inline error 和第一个错误焦点；
- 动作用 Button，导航用 Link；URL 继续承载 Tab、筛选和详情状态；
- Toast/异步反馈使用 live region；Sticky/Overlay 不遮挡焦点；
- 手机主要命中区至少 44px，支持 safe area，不禁用缩放。

## 13. 评审与门禁

### 13.1 Storybook

- Foundations、Primitives、Patterns 和 Shared States 各自拥有 Stories；
- 每个组件展示 normal、hover/focus、disabled、loading、empty/error 等适用状态；
- 页面模式以真实 Cockpit 文案和静态 fixture 展示；
- a11y addon 默认 `test: error`，但自动审计不替代键盘和人工语义检查。

### 13.2 Playwright

- 真实浏览器验证链接、Tab、Tree、Dialog、iframe fallback 和主题；
- 1440×960、1024×820、390×844 三个视口；
- Light/Dark；
- 生产阶段目标为 16 个核心页面面 × 3 视口 × 2 主题 = 96 个基础视觉基线；
- 共享状态在组件级覆盖，避免每个页面重复生成无意义组合爆炸。

### 13.3 结构 Contract

- 一级导航和子 Tab 名称、顺序、归属与 URL Contract；
- 页面只能有一个 `h1`；
- PageHeader、PageTabs、Toolbar 顺序稳定；
- 禁止业务页面新增裸 Dialog/Tree/Select 或硬编码非语义颜色；
- 迁移一页删除一页旧视觉实现，不长期叠加两套系统。

## 14. 隔离技术验证

验证代码曾位于已退役的 `experiments/cockpit-ui-architecture-spike/`，从未参与 Cockpit build、deploy 或 runtime。该原型以 `master@9c0b3440` 为生产基线，在 2026-08-31 随提交 `61b31511277dec7c1f49847ea66454e8e49e0c9b` 引入且之后没有独立修改。

### 14.1 验证表面

1. Standard Operations：页面身份、全宽子 Tab、Toolbar、数据列表、状态层级；
2. Tree Browser：搜索保留祖先、展开/选择、行内操作、长文本和窄屏 drill-down 候选；
3. Embedded Workbench：全高 iframe、provider 状态、独立打开和宿主边界；
4. Light/Dark 与 3 个视口；
5. Storybook build、React/Vite build、a11y panel 和 Playwright 交互。

### 14.2 不验证

- 真实 Cockpit API 与业务写入；
- Omnigent 真实登录、WS、Terminal、ACL 和 Session 生命周期；
- 全部 16 个页面面的最终视觉；
- 生产 bundle、迁移兼容层和旧 CSS 删除成本。

### 14.3 验证退出条件

- React Aria 与 React 19、Vite、Tailwind 组合构建通过；
- Storybook 可作为独立 Review 面静态构建；
- PageTabs、Tree 和 Overlay 使用键盘可操作且焦点可见；
- Tree 能表达 Cockpit 节点状态与行内操作，不破坏层级键盘导航；
- Workbench 宿主在三个视口不产生页面级横向溢出或双重宿主滚动；
- 自动 a11y 无 blocker；Web Interface Guidelines 人工审查无未说明 blocker；
- 所有限制和未验证项显式记录。

历史结果：React/Vite 与 Storybook 构建通过；Standard、Tree、Workbench 在 1440×960、1024×820、390×844 以及 Light/Dark 下通过；三个代表页面的 axe 扫描均为 0 violation。该实验没有验证真实 API、Omnigent 登录/WS/Terminal/ACL、50+ 节点虚拟化、Team Graph、生产 bundle 或全站视觉基线，因此不构成生产验收。原始报告与源码可用上述提交恢复。

## 15. 风险与缓解

| 风险 | 影响 | 缓解 |
|---|---|---|
| Design System 变成新一层包装负担 | 开发速度下降 | 先覆盖重复且高风险组件，不做无业务需求的组件库存 |
| React Aria Tree 不足以覆盖 Tree Grid | 层级数据仍分叉 | Spike 验证；Tree Grid 保留专项选型出口 |
| 新旧样式长期并存 | CSS 更复杂 | 未来计划必须按页面切片，迁移即删除旧实现 |
| Storybook 与生产环境漂移 | Stories 通过但页面失败 | 复用相同组件、Token、Vite 配置，并保留生产 E2E |
| 视觉统一损害密集工作面 | Tree/Workbench 可用性下降 | 两种密度模式；一致语义而非相同布局 |
| iframe 视觉与主题不可控 | Workbench 像外部拼接 | 明确边界、主题公开 seam、fallback；不靠 CSS hack |
| 自动 a11y 造成虚假安全感 | 真实键盘/语义问题漏检 | 自动审计 + Playwright 键盘 + 人工 Review 三层验收 |

## 16. 采纳后的后果

### 正向

- 业务页面不再自行发明通用 UI 语言；
- Tree、Overlay、Form 和 Collection 获得成熟的交互下限；
- 视觉决策有可浏览、可比较、可回归的载体；
- 保留 Cockpit 信息结构与产品差异化；
- 后续 AI 开发可以被项目专属组件、Skill 和 CI 同时约束。

### 成本

- 需要先建立组件和页面模式，再迁移业务页面；
- 团队要维护 Design System、Stories 和截图基线；
- React Aria 无样式，视觉质量仍需 Cockpit 自己做出并审查；
- 复杂 Tree Grid 和 Embedded Workbench 仍有专项验证成本。

## 17. Review 裁决（已完成）

Reviewer 已批准以下 4 项：

1. 是否批准“React Aria + Cockpit Design System”为主路线；
2. 是否接受 Standard / Tree Browser / Embedded Workbench 三类模板共用语言但不强求同布局；
3. 是否批准 Storybook + a11y + Playwright 作为长期前端门禁；
4. 隔离 Spike 的视觉方向和复杂工作面表达是否达到进入详细落地计划的条件。

四项于 2026-08-31 以 A+B 一并批准。下一阶段先冻结全量详细实施计划，再直接执行生产改造；只有必须改变 IA、URL、Contract、Authority、业务归属或本 RFC 主架构路线时才需要新的产品裁决。

## 18. 参考

- [`oc-cockpit-frontend-v2-spec-and-plan.md`](./oc-cockpit-frontend-v2-spec-and-plan.md)
- [`cockpit-web-query-architecture-snapshot-retirement-spec-and-plan.md`](./cockpit-web-query-architecture-snapshot-retirement-spec-and-plan.md)
- [`omnigent-runtime-plane-detailed-design.md`](./omnigent-runtime-plane-detailed-design.md)
- [React Aria Getting Started](https://react-aria.adobe.com/getting-started)
- [React Aria Tree](https://react-aria.adobe.com/Tree)
- [Storybook React + Vite](https://storybook.js.org/docs/get-started/frameworks/react-vite)
- [Storybook Accessibility Tests](https://storybook.js.org/docs/writing-tests/accessibility-testing)
- [Playwright Visual Comparisons](https://playwright.dev/docs/test-snapshots)
- [WAI-ARIA Authoring Practices](https://www.w3.org/WAI/ARIA/apg/)
- [xterm.js Security Guide](https://xtermjs.org/docs/guides/security/)
