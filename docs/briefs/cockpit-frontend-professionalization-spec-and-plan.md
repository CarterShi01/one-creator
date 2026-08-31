---
doc: plan
title: "Cockpit 全站前端专业化：视觉系统、页面骨架与交互治理方案"
status: working-notes
owner: cockpit
summary: "冻结现有一级导航、子 Tab、URL、合同与页面归属，只统一全站视觉层级、页面骨架、组件语言、交互反馈和响应式表达。"
design_refs: [cockpit]
last_reconciled: "2026-08-31"
---

# Cockpit 全站前端专业化方案

> 本文保留前期讨论与页面矩阵，属于工作底稿，不是生产改造授权。正式架构裁决见
> [`cockpit-frontend-architecture-rfc.md`](./cockpit-frontend-architecture-rfc.md)。其中 §11 的迁移顺序仅为早期假设；
> 在 RFC 和隔离技术验证通过 Review 之前，不据此修改 `cockpit/web`。

## 0. 结论与边界

这不是首页改版，也不是重新设计信息架构。本方案覆盖 Cockpit 的每一个一级导航、子 Tab、对象详情、
表格、表单、弹层、状态反馈和移动端形态，但严格冻结以下内容：

1. 不新增、删除、合并、重命名或移动一级导航；
2. 不新增、删除、合并、重命名或移动现有子 Tab；
3. 不改变 URL 参数、深链、浏览器 Back/Forward 语义；
4. 不改变 Browser → Panel → OC App 查询链路、业务 Contract、Authority 或写入裁决；
5. 不改变页面承载的业务信息、对象归属和动作闭集；
6. 不用通用 Dashboard 模板替代 Cockpit 的产品语义。

本轮只治理前端表达：同一级信息必须在所有页面拥有同样的位置、字号、空间、状态和行为；用户进入任意页面，
都能立即判断“我在哪、有哪些子页面、当前看什么、主要动作是什么、失败后怎么办”。

## 1. 产品与视觉方向

### 1.1 具体产品与用户

Cockpit 是超级个体长期高频使用的个人操作系统。它不是营销网站，也不是给运维团队共用的传统监控大盘；
它把无界系统压缩成一个人的有限注意力界面，并提供通向真实工作现场的路径。

目标体验是 **Precision Workspace（精密工作空间）**：

- 安静：常态信息低噪音，异常和待判断事项才获得语义强调；
- 精密：同级元素严格对齐，字号、间距、控件高度和状态反馈可预测；
- 可信：空、不可用、过期、无权限和错误绝不混为一谈；
- 高效：导航稳定，页面主动作明确，键盘和触控都能快速完成任务；
- 商用：任何页面都像同一个成熟产品，不像多轮局部实现拼成的内部工具。

### 1.2 视觉签名

唯一的视觉签名是“信号线”：一条克制的青蓝色线或短轨，用于表达当前导航、当前 Tab、队列游标和实时运行状态。
它来自 Cockpit 的感知/控制语义，不是装饰。除信号线外，背景、卡片、按钮和表格保持中性、平整、低噪音。

### 1.3 自我审查

拒绝三种通用答案：

- 不使用一屏三到四张同权重统计卡作为所有页面的默认开头；
- 不使用大面积紫色渐变、玻璃拟态或无业务含义的氛围光；
- 不把所有标签、筛选、Tab 和状态都做成相同胶囊按钮。

## 2. 全站页面与交互表面矩阵

| 一级导航 | 保留的子 Tab / 局部视图 | 页面类型 | 主要内容 | 专业化重点 |
|---|---|---|---|---|
| 今日 | 无稳定子 Tab；队列/列表属于视图工具 | Attention Inbox | 当前主线、待判断、状态消息、来源异常 | 首屏优先级、队列节奏、渐进筛选 |
| 助理 | 对话 / 自动化 / 能力与连接 | Conversation + Operations | Resident Hermes、Cron、能力依赖 | 对话焦点、自动化表格、连接状态 |
| 工作台 | 运行中心 / 执行台 | Operations + Embedded Workbench | Runner、Host、Session、执行现场 | 密集数据层级、跨现场路径、嵌入边界 |
| 空间 | 目标 / 项目 / 团队 / 基础设施 | Collection / Detail | 四个既有 Context index | 统一索引、筛选、对象详情和资源关系 |
| 知识 | 记忆 / 笔记 | Search / Browser | Memory、Notebook | 检索优先、列表/正文分栏、长文本阅读 |
| 系统与设置 | 连接 / 文件 / 健康 / 系统架构 | Settings + Browser + Diagnostics | 连接、Desk、Source、MCP Role map | 设置页秩序、故障下一步、树形导航 |
| 登录 | 登录 / 邀请码激活（现有模式切换） | Admission | 身份验证 | 商用入口、字段反馈、移动端键盘 |

所有对象详情、Task、Session、Cron job、Role-map node、文件正文、Intent node、Memory document 继续属于现有页面；
本方案只为它们提供统一的详情骨架。

## 3. 全站层级合同

### 3.1 五层结构

```text
┌──────────────────── Global chrome ────────────────────────────┐
│ Primary navigation / Command / System status                  │
├───────────────────────────────────────────────────────────────┤
│ Page identity                                                 │
│ 页面标题 + 一句话职责                              Primary action │
├──────────────────── Secondary navigation ─────────────────────┤
│ 子 Tab 左对齐，占满页面宽度，位置稳定                           │
├──────────────────────── Toolbar ───────────────────────────────┤
│ Search / Filter / Sort / View / Refresh                       │
├──────────────────────── Content ───────────────────────────────┤
│ Section / Collection / Table / Conversation / Settings        │
└───────────────────────────────────────────────────────────────┘
                         └── Detail / Drawer / Dialog
```

### 3.2 页面身份区 `PageHeader`

- 页面标题是唯一 `h1`，桌面 24px，手机 22px；
- 页面说明为一句用户语言，最多两行，不解释系统实现；
- 页面级主动作固定在右侧；没有主动作就留空，不用状态或筛选填位置；
- 面包屑只在对象详情出现，并位于标题上方；
- 标题区与子 Tab 分行，不再把二级导航缩在右上角。

### 3.3 二级导航 `PageTabs`

- 助理、工作台、空间、知识、系统与设置的现有 Tab 名称和顺序完全不变；
- 固定在 `PageHeader` 下方，左对齐、横向占满内容宽度；
- 桌面高度 42px，手机最小触控高度 44px；
- 选中态使用信号线 + 字重，不依赖一个小型浅色背景；
- 不与筛选、视图切换、状态 Badge 共用组件；
- 手机横向滚动并保留当前项可见，不折成难发现的右上角菜单。

### 3.4 页面工具栏 `PageToolbar`

- 只承载搜索、筛选、排序、刷新、密度和视图方式；
- 主筛选左侧，视图/刷新等工具右侧；
- 低频筛选进入 Popover，不把六到十个禁用 Pill 常驻首屏；
- 工具栏可在长列表中 sticky，但不能覆盖键盘焦点；
- URL 中已有的筛选/Tab 状态继续保持可刷新、可分享和可返回。

### 3.5 内容和详情

- 页面内容区不再自行创造新的标题/Tab 组合；
- Collection、Table、Conversation、Settings 使用各自固定模板；
- 对象详情使用统一的 `DetailHeader + Metadata + Sections + Related`；
- 临时详情使用 Drawer，创建/确认使用 Dialog，简短选项使用 Popover；
- Drawer/Dialog 必须管理 focus trap、Escape、关闭后焦点归还和滚动隔离。

## 4. 视觉系统

### 4.1 核心色板

| Token | Light | Dark | 用途 |
|---|---:|---:|---|
| Canvas | `#F4F6F8` | `#0C1117` | 页面背景 |
| Surface | `#FFFFFF` | `#121922` | 主要内容面 |
| Raised | `#F8FAFB` | `#17212D` | 浮层/次级面 |
| Ink | `#17202D` | `#E8EEF5` | 主文字 |
| Muted | `#667386` | `#93A3B6` | 次级文字 |
| Signal | `#167A9B` | `#55C5E3` | 当前路径/交互焦点 |

语义色独立：Success `#17825F`、Warning `#A96D12`、Critical `#C6474F`。常态库存不用语义色。

### 4.2 字体角色

- UI / 中文正文：`system-ui, -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei UI", sans-serif`；
- 数据 / ID / 时间：`ui-monospace, "SFMono-Regular", Consolas, monospace`；
- 不依赖公网字体，避免中文与拉丁字体静默回退产生基线错位；
- 字重只使用 400 / 500 / 600 / 700 四档。

### 4.3 字号

| 角色 | 尺寸 / 行高 |
|---|---|
| Page title | 24 / 32 |
| Section title | 18 / 26 |
| Subsection title | 15 / 22 |
| Body | 14 / 22 |
| Control | 13 / 20 |
| Caption | 12 / 18 |
| Data small | 11 / 16 |

### 4.4 间距、圆角和层次

- 4px 基线；常用间距为 4 / 8 / 12 / 16 / 24 / 32 / 40；
- 控件圆角 7px，卡片 10px，Drawer/Dialog 14px；
- 页面不依赖阴影分区，常规分区主要靠留白和 1px 中性分隔线；
- Shadow 只用于 Popover、Drawer、Dialog；
- 卡片不是默认容器：只有内容确实构成独立对象或操作边界时才使用。

### 4.5 控件高度

- Desktop compact 28px，default 34px，prominent 40px；
- Mobile 所有主要交互命中区至少 44px；
- 同一工具栏中的 Button、Select、Search、Segment 高度必须一致。

## 5. 页面模板

### 5.1 Attention Inbox（今日）

顺序固定：Focus → Action queue → Status update → Exception summary。没有异常时不铺系统库存；
队列/列表属于工具栏视图切换，来源属于次级筛选。

### 5.2 Conversation（助理 / 对话）

对话正文占主区，Session/Context 作为次级信息；输入区固定在可见区域底部，运行状态和 Stop/Approve/Clarify
使用统一事件组件。空对话给出能做什么，不展示大面积装饰。

### 5.3 Operations（自动化 / 运行中心）

异常摘要优先，常态资源进入表格；创建和配置不在表格行内无限展开，进入 Drawer/Dialog；
详情按需读取，表格操作列固定，危险动作和主动作分离。

### 5.4 Collection / Detail（空间四域）

四个现有 Tab 共用同一 PageTabs；每个域可以拥有自己的过滤维度，但使用同一 Toolbar、Collection、Table、
Empty、Detail 骨架。目标/项目/Role/Infra 的业务字段不同，页面语法相同。

### 5.5 Search / Browser（知识、文件、架构）

搜索和树在左，正文/详情在右；窄屏变成列表 → 正文单页路径。长文本有合适阅读宽度，ID 和 Ref 不挤压标题。

### 5.6 Settings（系统与设置）

连接、健康、系统架构仍是既有子 Tab；设置项按“身份/连接/状态/危险区”分组，字段错误就近显示，
Source failure 必须同时给出 owner 和下一步。

## 6. 统一组件清单

```text
AppShell
PageScaffold
├── PageHeader
├── PageTabs
├── PageToolbar
├── ContentSection
└── DetailSurface

Navigation: NavItem / Breadcrumb / RouteLink / CommandPalette
Actions: Button / IconButton / Menu / SplitButton
Selection: Tabs / SegmentedControl / FilterChip / Select / Combobox
Feedback: Badge / Toast / InlineNotice / Progress / Skeleton
Overlays: Tooltip / Popover / Dialog / Drawer / BottomSheet
Data: DataTable / DefinitionList / Stat / Timeline / ResourceList
Forms: FormField / TextField / TextArea / Checkbox / Radio / Switch
States: LoadingState / EmptyState / PartialState / ErrorState / PermissionState
```

Tab、SegmentedControl、FilterChip 三者必须分开：Tab 切页面；Segment 切同一数据的表现；Filter 缩小数据集合。

## 7. 交互专业化规则

### 7.1 导航

- 导航用链接语义；动作使用按钮；站内导航支持 Cmd/Ctrl+Click 和中键；
- 当前页、当前 Tab、当前对象和当前筛选使用不同但一致的选中语法；
- 新开对象/抽屉后 Back 一次只撤销一层；
- 所有状态型交互继续优先落 URL。

### 7.2 表单

- 所有输入有可点击 Label、name、autocomplete 或显式关闭、正确 type/inputmode；
- Placeholder 给出格式示例并使用 `…`；
- 提交后按钮保留动作名，同时显示进度；
- 错误在字段附近显示，并把焦点移动到第一个错误；
- 未保存离开有保护；危险动作确认或提供 Undo。

### 7.3 表格和长列表

- 数字列使用 tabular numerals；表头 sticky，行 hover/focus 明确；
- 行本身可打开详情时必须同时支持键盘；真正导航仍使用链接；
- 超过 50 行使用 virtualization 或 `content-visibility`；
- 手机不把完整宽表硬缩小：转为关键字段列表，详情再展开完整字段。

### 7.4 状态与反馈

- Loading 延迟出现，避免快速请求闪烁；
- Empty 说明“为什么为空”和可执行下一步；
- Error 说明原因、影响范围和修复入口；
- Partial 与 Empty 分开；Stale 显示观测时间；
- Toast 使用 live region；写动作防重复提交，成功后刷新对应资源。

### 7.5 焦点和触控

- 统一 `:focus-visible`；复合控件使用 `:focus-within`；
- Sticky header、底栏和 Overlay 不覆盖焦点元素；
- Drawer/Dialog 滚动隔离，关闭后焦点归还触发器；
- `touch-action: manipulation`，移动端命中区至少 44px；
- `prefers-reduced-motion` 下关闭非必要动画。

## 8. 当前实现审计摘要

以下是系统性问题，不作为局部修补清单：

- `web/src/index.css:1133`：Page title 只有 15px，页面身份层级不足；
- `web/src/index.css:2160`：Tab 使用小型 Segment 语法，页面导航与视图切换混用；
- `AssistantDomain.tsx:34`、`WorkbenchDomain.tsx:15`、`MapDomain.tsx:35`、`KnowledgeDomain.tsx:15`、
  `SystemDomain.tsx:24`：Page title 与子 Tab 同行两端，子导航被压成右上角附属控件；
- `web/src/index.css:549,1517` 与多处 `outline-none`：依赖全局焦点兜底，复合输入缺少稳定 focus-within 表达；
- `RuntimeCenter.tsx:96,105` 等：按钮触发站内导航，不能完整支持链接语义；
- 多个创建/设置表单缺少统一 Field、错误定位、autocomplete/name 和未保存保护；
- 当前 67 个组件、3420 行单体全局 CSS、225 个全局类和 423 处内联样式导致局部修补持续互相覆盖；
- Playwright 覆盖合同、断点和基础焦点，但缺少全站视觉状态矩阵。

## 9. 响应式合同

| 视口 | Global navigation | PageTabs | Content | Detail |
|---|---|---|---|---|
| ≥1200 | 完整侧栏 | 左对齐完整显示 | 宽表/双栏 | 右侧 Drawer 或并列 |
| 768–1199 | 紧凑侧栏或横栏 | 横向可滚 | 单栏优先 | Overlay Drawer |
| <768 | 当前四入口底栏 + 既有更多 | 横向可滚，44px | 卡片/列表 | 全屏或 Bottom Sheet |

安全区使用 `env(safe-area-inset-*)`；禁止横向页面滚动，只有明确的 Table/Tab 容器可局部滚动。

## 10. 原型与视觉验收矩阵

原型必须展示并可点击切换：

1. 今日：正常队列、清空、来源异常；
2. 助理：对话、自动化、能力与连接；
3. 工作台：运行中心、执行台；
4. 空间：目标、项目、团队、基础设施、对象详情；
5. 知识：记忆、笔记、正文详情；
6. 系统与设置：连接、文件、健康、系统架构；
7. Command Palette、Drawer、Dialog、Toast；
8. Desktop 1440×960、Tablet 1024×820、Mobile 390×844；
9. Light / Dark；
10. Loading / Empty / Normal / Partial / Error / Permission denied。

## 11. 生产迁移顺序（原型批准后）

### M0：基线与冻结

- 固化页面/Tab/URL/Contract 矩阵；
- 建立当前截图和关键用户任务基线；
- 不改业务组件。

### M1：Design foundation

- Tokens、Base、Typography、Focus、Motion；
- PageScaffold、PageHeader、PageTabs、PageToolbar；
- Button、Form、Overlay、StateBoundary；
- 独立组件目录和视觉回归。

### M2：Shell + 今日

- 只迁移表达，不改导航顺序、查询或分诊语义；
- 作为首个完整 vertical slice 验证桌面/移动和明暗主题。

### M3：助理 + 工作台

- 统一 Conversation 和 Operations 模板；
- 收敛行内表单、Drawer 和执行状态。

### M4：空间四域 + 对象详情

- 保留四个 Tab 和领域字段；
- 统一 Toolbar、Collection/Table 和 DetailSurface。

### M5：知识 + 系统与设置 + 登录

- 统一 Browser、Settings 和 Admission；
- 收口文件、健康、图谱、表单和错误恢复。

### M6：删除旧系统与质量门禁

- 删除迁移页面的旧 CSS 和重复组件；
- 完成全站视觉、键盘、触控、Zoom、性能与状态矩阵；
- 禁止新页面绕过 PageScaffold 和 UI primitives。

## 12. 完成定义

1. 现有一级导航和子 Tab 的名称、顺序、归属、URL 与业务行为无变化；
2. 所有页面使用统一五层结构，不再出现右上角微型二级导航；
3. Tab、Filter、Segment、Badge 和 Button 的语义与视觉不再混用；
4. 每个页面覆盖完整异步状态和移动端形态；
5. 页面标题、工具栏、表格、表单、抽屉和错误反馈在全站一致；
6. 1440 / 1024 / 390 与 Light / Dark 的核心截图通过人工批准和自动视觉回归；
7. 关键任务成功率 ≥95%，消息到现场 ≤2 次点击，Project → Task → Session 路径不退化；
8. WCAG 2.2 AA、200% Zoom、键盘、Reduced Motion 和移动触控验收通过；
9. 不因专业化改造新增业务真相、前端推断或权限分支；
10. 新旧视觉系统不长期叠加，迁移一页删除一页旧实现。
