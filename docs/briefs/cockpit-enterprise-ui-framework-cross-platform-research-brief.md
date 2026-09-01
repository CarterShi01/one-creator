---
doc: topic-brief
title: "Cockpit 企业级 UI 框架、Floorplan 与跨平台架构调研任务书"
status: proposed
owner: cockpit
summary: "冻结 Cockpit 既有信息结构和业务能力，基于全量页面深度、树/图/表/终端交互以及 Web、移动 Web、iOS、Windows 目标，重新评估能够长期约束产品表达的成熟 UI 框架、页面 Floorplan 与跨平台交付架构。"
created: "2026-09-01"
last_reconciled: "2026-09-01"
related:
  - cockpit-frontend-architecture-rfc
  - cockpit-frontend-professionalization-spec-and-plan
  - cockpit-deep-interaction-design
---

# Cockpit 企业级 UI 框架、Floorplan 与跨平台架构调研任务书

> 这是下一轮独立 Session 的**启动文档**。它不是框架选型结论、迁移计划或编码授权。
>
> 新 Session 必须从 Cockpit 的真实产品结构和交互任务出发，重新论证“哪一层需要成熟框架约束”。
> 不得默认 PatternFly、Fiori、Ant Design、Carbon、MUI 或当前 React Aria 路线已经胜出，也不得在调研期间修改生产前端。

## 0. 调研要回答的最终问题

Cockpit 已经有稳定的产品概念、导航层级、对象关系、URL 和业务能力，但前端表达仍缺少跨页面、跨深度、跨终端的稳定语法。
本轮不是再找一套更好看的组件，而是回答以下问题：

1. Cockpit 需要的究竟是组件库、Design System、应用级 UI 框架、页面 Floorplan 方法，还是它们的组合？
2. 哪套成熟体系能约束一级导航、上下文导航、对象工作台、主从视图、树、图、表格、抽屉、终端等复杂页面，而不是只统一按钮和颜色？
3. 在**不改变现有信息结构和功能**的前提下，哪套体系能让每个页面具有一致、专业、可预测的层级表达？
4. 面向 Web、移动 Web、未来 iOS App 和 Windows App，应选择 Web 容器复用、原生/自绘多端，还是分层混合路线？
5. 哪些代码和规范可以跨端共享，哪些必须按平台分别实现？
6. 框架不能覆盖的 Cockpit 专属部分有多少，是否会再次滑向大量自由拼装？
7. 迁移能否渐进发生，并持续证明导航、功能、Authority、深链和 Omnigent 边界没有受损？

最终输出必须是一项有证据、有取舍、有反证的架构决定，而不是“几个框架都不错”。

## 1. 为什么要重新调研

上一轮 [`cockpit-frontend-architecture-rfc.md`](./cockpit-frontend-architecture-rfc.md) 选择了
`React Aria + Cockpit Design System + 页面模式 + Storybook/Playwright`。这条路线已经补上了可访问交互原语、
基础组件、Token 和工程门禁，也改善了大的页面结构。

但实际结果暴露出一个更高层问题：

- React Aria 主要提供**无样式、可组合的行为原语**，不会替产品决定应用壳、导航层级、对象页、主从视图和复杂控制台应如何组织；
- 自建 Design System 如果主要落在按钮、Tabs、Toolbar、Surface 等组件层，业务页面仍能自由拼装出不同的页面语法；
- 页面模板数量不等于应用级治理。若没有成熟 Floorplan、路由到布局的映射和强制约束，深层页面依然会逐页漂移；
- Cockpit 的复杂度并非普通 Dashboard：它包含 8—9 层的工作路径、多个树形导航、图谱、长文阅读、密集表格、对话、审批和嵌入式执行台；
- 新增 iOS 和 Windows App 目标后，框架选择还会影响未来能否复用 UI、交互状态、设计 Token 和测试资产。

因此，本轮不是否定上一轮的工作，而是重新打开其未充分解决的上层决策：

```text
产品概念与信息结构（冻结）
        ↓
应用导航模型 / 路由语义
        ↓
应用级 Shell + Floorplans           ← 本轮核心
        ↓
产品 Design System / Patterns       ← 本轮核心
        ↓
交互原语 / 企业组件库               ← 重新比较
        ↓
Web / iOS / Windows 渲染与应用容器  ← 新增核心
```

## 2. 产品定位与设计对象

### 2.1 产品是什么

Cockpit 是超级个体长期、高频使用的个人操作系统和控制台。它把目标、项目、Agent、自动化、知识、团队能力和基础设施组织在一个可判断、可追踪、可执行的工作环境中。

它不是：

- 营销网站；
- 单纯数据大屏；
- 常规 CRUD 后台；
- 只由几张指标卡组成的 Dashboard；
- Omnigent 的第二套 Terminal 或 Session 客户端。

### 2.2 核心用户任务

用户进入任意深度时，都应快速知道：

1. 我在哪里；
2. 我在看哪个业务对象；
3. 当前最重要的状态或缺口是什么；
4. 我可以做什么；
5. 判断依据和真相源在哪里；
6. 如何返回上一个真实工作上下文，而不是丢失选择和筛选。

### 2.3 设计方向

专业化目标是“安静、精密、可信、高效的工作空间”，不是把通用后台模板直接套在页面上。
信息层级主要由位置、空间、排版、分隔、状态和交互反馈表达；不能依靠等权卡片墙、任意颜色、无限嵌套圆角和局部小 Tab 制造结构。

## 3. 冻结边界：调研不得重新发明产品

### 3.1 信息结构冻结

- 保留六个一级入口：**今日、助理、工作台、空间、知识、系统与设置**；
- 不新增、删除、合并、重命名或移动既有一级入口和子 Tab；
- 保留空间中的四个稳定工作域：**目标、项目、团队、基础设施**；
- 保留项目对象内的 **概览、意图、记忆、任务**；
- 保留团队的 **能力全景、构建、审核、运行**；
- 保留系统与设置的 **连接、文件、健康、系统架构**；
- 保留所有既有 Segment、Filter、Search、View switcher、对象选择、详情、编辑和跳转能力；
- 可以调整位置、尺寸、响应式呈现、渐进披露和容器关系，但不得把稳定导航伪装成筛选器，也不得把筛选器提升成信息架构。

### 3.2 业务和技术语义冻结

- 不改变对象概念、归属和相互关系；
- 不改变 URL 参数、深链、刷新和 Back/Forward 语义；
- 不改变 Contract、Authority、ACL、写入裁决或真相来源；
- 不改变 Browser → Panel → OC App 的数据链路；
- 不在前端复制业务真相，不新增前端业务推断；
- 不因为框架不方便而删减字段、操作、错误状态或异常证据。

### 3.3 Omnigent 边界冻结

- Cockpit 拥有运行资源的观察、配置、业务回链和进入执行现场的入口；
- Omnigent 拥有执行现场内部的 Session、Terminal、Files、Transcript、Diff 和工作台导航；
- 新框架必须能专业地承载全高 iframe/WebView、加载失败、重新连接和独立打开，但不重写 Terminal；
- App 容器内是否允许、如何安全承载 Omnigent，必须作为独立兼容性课题验证。

### 3.4 本文不授权的事项

- 不修改 `cockpit/web`；
- 不安装或移除生产依赖；
- 不迁移页面；
- 不提交框架选型 ADR；
- 不以一个漂亮 Demo 代替全量路径映射。

## 4. 前端分层模型与当前技术基线

### 4.1 本轮采用的主分层

以下 L0—L5 是本轮调研的主分析轴。这个理解整体正确，也比按框架名称直接比较更接近真正的架构问题：

```text
L0 语言 / Web 平台    TypeScript、ECMAScript、DOM
L1 渲染框架           React、Vue、Solid、Angular
L2 样式方案           CSS、Sass、Tailwind、CSS-in-JS
L3 设计系统 / 组件层  PatternFly、EUI、Ant Design、MUI、shadcn、Fiori/UI5 等
L4 页面架构方法论     Floorplan、App Shell、Page Template、Object Page、主从布局
L5 业务应用           Cockpit 的产品概念、页面、对象、任务和操作
```

需要做几项精确修正：

1. TypeScript 是语言和静态类型工具，ECMAScript 是语言标准，DOM 是 Web 平台 API；它们可以在调研图中合并为 L0，但不是完全相同的技术类别。
2. React、Vue、Solid 更偏 UI 渲染/组合层；Angular 覆盖路由、依赖注入、表单等更宽的应用框架能力。比较时不能因它们同处 L1 就假设替换成本和治理能力相同。
3. Tailwind 是样式工程和 Utility 体系，不会决定页面信息层级；换 CSS 方案不能自动补上 L4。
4. L3 的产品边界不同：PatternFly、Ant Design、MUI、Carbon、EUI 提供不同广度的组件和规范；shadcn 主要是开放代码配方，不等价于集中治理的完整企业 Design System；Fiori 是更宽的设计体系，UI5/Web Components 是其实现路径之一。
5. L4 并非必然“只有文档”。成熟体系常把部分方法论编码成 `Page`、`ProLayout`、`Object Page`、`Flexible Column Layout`、`PageTemplate` 等受约束构件；真正需要比较的是规范、实现和治理是否闭环。

### 4.2 三条横向能力轴

L0—L5 适合解释页面是怎样构成的，但完整架构还必须增加三条横向轴：

```text
A. Application infrastructure
   Router / URL / Server state / Client state / Forms / Data contracts

B. Interaction quality
   Behavior primitives / Accessibility / Focus / Keyboard / Touch / i18n

C. Delivery and governance
   Browser / PWA / WebView / Native renderer / App lifecycle
   Tokens / Storybook / Visual regression / E2E / Upgrade policy / UI boundary lint
```

React Aria 位于 L1 与 L3 之间的“行为原语”位置；TanStack Query 属于 A；Storybook、Playwright 和 UI Boundary 属于 C。
它们很重要，但任何一项都不会单独产生专业的 L4 页面架构。

### 4.3 对当前 Cockpit 的初步层级诊断

这只是待验证假设，不是预设选型：

| 层 | 当前状态假设 | 新 Session 必须验证什么 |
|---|---|---|
| L0 | Web 基线成熟；未来原生 Renderer 未决定 | DOM/WebView 是否足以覆盖 iOS、Windows，还是需要 Native/Flutter 等 Renderer |
| L1 | React 19 可用且现有投资较大 | React 是否仍是最佳长期核心；若替换，收益是否足以覆盖全量重建 |
| L2 | Tailwind/CSS 能实现视觉，但全局与局部规则仍可漂移 | 问题是工具不足还是 Token、作用域、组件边界和治理不足 |
| 行为原语 | React Aria 已补充焦点、键盘和 ARIA | 覆盖是否足够，是否与未来 L3/L4 重叠或冲突 |
| L3 | Cockpit 自建组件存在，但成熟度、覆盖和强制力仍不完整 | 采用外部完整体系、混合体系或继续自建，哪个长期成本最低 |
| L4 | 已有 PageScaffold/PageTabs 等局部模式；疑似仍是最大缺口 | 是否缺完整 App Shell、Context navigation、Object page、Master-detail 和路由到 Floorplan 的约束 |
| L5 | 产品语义、对象关系和功能较强，但页面表达不统一 | 冻结语义后，能否让同级信息在所有页面使用同一交互语法 |
| 横向 C | Web 测试基础已建立；App 交付架构未建立 | 四端测试、分发、升级、安全、深链、文件和生命周期如何治理 |

“L4 疑似最大缺口”必须被证据验证。不得因为已有实现位于 React 生态，就反向限定答案只能是 React 组件库；
也不得因为从零重建在技术上可行，就忽略已经稳定的业务 Contract、迁移风险和机会成本。

### 4.4 当前实现只是比较基线，不是保护对象

以 2026-09-01 仓库 [`cockpit/web/package.json`](../../cockpit/web/package.json) 为准：

| 层 | 当前实现 | 本轮态度 |
|---|---|---|
| UI Runtime | React 19.2 | 现状基线，不是冻结项 |
| 构建 | Vite 8、TypeScript 6 | 现状基线，不是冻结项 |
| Server state | TanStack Query 5 | 能力基线；它解决数据状态，不解决页面结构 |
| 样式 | Tailwind CSS 4 + 全局 CSS | 能力基线；允许重选或重建治理方式 |
| 行为原语 | React Aria Components 1.20 | 作为现状候选参评，不自动保留或淘汰 |
| 图谱 | Cytoscape + Dagre | 功能必须保留，实现可经证据重选 |
| 图标 | Lucide | 可保留或由统一图标策略替换，不能混用多套语言 |
| 隔离评审 | Storybook 10 | 所解决的评审能力必须保留，实现工具可评估 |
| 浏览器验证 | Playwright + axe | 所解决的验证能力必须保留，并扩展为跨平台验证 |

必须先承认：技术栈“新”不等于产品层级会自动专业。React、Tailwind、Vite 和 React Aria 都位于较低层；
当前真正需要重新评估的是应用级框架、Floorplan、组件治理和跨平台渲染边界。

本轮允许得出以下任何结论，只要证据充分：

- 保留 L0—L2，只替换或补强 L3/L4；
- 保留 React，但采用一套更完整的企业 UI/Floorplan 体系；
- 保留 Web 端 React，同时为 iOS/Windows 使用不同 Renderer；
- 采用新的跨平台渲染框架并逐步重建；
- 从零建立新客户端，让旧 Cockpit 只在迁移期间作为功能对照。

真正冻结的是第 3 节的产品语义和能力，不是今天的前端实现。

## 5. 当前完整信息与交互深度

新 Session 必须先用代码、URL Contract 和真实页面再次核对以下 Screen Graph。不得只画到二级 Tab。

### 5.1 全站骨架

```text
Cockpit
├── 今日
│   ├── 今日方向与状态
│   └── 待你处理
│       ├── 阅读模式：队列 / 列表
│       ├── 行动性：全部 / 等我拍板 / 该我知道 / 可忽略
│       ├── 来源：全部 / 决策 / 早报 / 工作流 / 基建 / 成本
│       └── 消息 → 动作 / 证据 / 来源对象 / 记忆 / 收起 / 稍后 / 撤销
├── 助理
│   ├── 对话
│   │   ├── 会话列表 → 会话
│   │   ├── 消息流 → Tool 调用详情
│   │   ├── 人工批准 / 澄清
│   │   └── Composer / 快捷动作 / 停止 / 错误恢复
│   ├── 自动化
│   │   └── Job 列表 → Job 详情 → 编辑 / 启停 / 运行记录 / 输出 / 关联对象
│   └── 能力与连接
│       └── Capability / Skill / MCP / Plugin / 依赖与来源
├── 工作台
│   ├── 运行中心
│   │   ├── 运行态势与来源
│   │   ├── Project 工作区与自动化 → 配置 / 确认 / 启停
│   │   ├── Runner → Machine / Hand / Agent / Host / 状态操作
│   │   ├── Hand / Agent / Host 资源
│   │   └── Session → 绑定的 Project / Task → 打开执行台
│   └── 执行台
│       └── Omnigent → Session → Terminal / Files / Transcript / Diff
├── 空间
│   ├── 左侧上下文资源树（可展开、折叠、选择、深链）
│   │   ├── 目标 → Area / Goal
│   │   ├── 项目 → 分组 / Project
│   │   ├── 团队 → Role / Team resource
│   │   └── 基础设施 → Infra object
│   ├── 目标
│   │   ├── Area → Goal 组合 / 配额 / Gap / Project 承接
│   │   └── Goal 对象 → 成功判据 / 关系 / 消息 / 证据
│   ├── 项目
│   │   ├── 分组方式 / 搜索 / 创建 / Project 列表
│   │   └── Project 对象
│   │       ├── 概览 → 当前工作 / 配置 / 战略关系 / 消息 / 运行实例
│   │       ├── 意图 → Intent tree → Node → 约束 / 前提 / 决策 / 证据
│   │       ├── 记忆 → 文档索引 → 文档阅读器 / 跨项目回链
│   │       └── 任务
│   │           ├── 看板 / DAG 视图与筛选
│   │           └── Task → 状态 / 依赖 / 描述 / 执行策略 / 运行尝试
│   │               └── Attempt / Session → Omnigent 执行现场
│   ├── 团队
│   │   ├── 能力全景 → Graph / Tree → Role 或 Resource 对象
│   │   ├── 构建 → 输入证据 / 候选 / 能力优化动作
│   │   ├── 审核 → Draft / Candidate / Health → 详情与晋级动作
│   │   └── 运行 → Routine / Provider / Run → 详情与操作
│   └── 基础设施
│       ├── 分组轴：按桶 / 按层 / 哪张牌不在手 / 能用什么
│       ├── 搜索 / 全部 / 只看承重 / Findings / Alerts
│       └── Infra object → 状态 / Backing / Recovery / 关系 / 真相源
├── 知识
│   ├── 记忆 → 范围 / Project / 文档索引 → 阅读器 → Project 回链
│   └── 笔记 → Folder / Path / Document → 阅读器
└── 系统与设置
    ├── 连接 → 接入引导 / Hand / 凭证签发与撤销 / 状态
    ├── 文件 → Path / Folder / File → 阅读 / 移动等文件操作
    ├── 健康
    │   ├── Source probes → Source 详情 / 所属模块
    │   └── Storage health → 指标 / 异常 / 修复指向
    └── 系统架构
        ├── 命令面：Architecture / Runtime
        └── Role tree → Role 详情 → 子 Role / Skill / Tool / Uses / 来源
```

### 5.2 最深的真实路径

候选框架至少要能清楚表达以下 8—9 层工作路径：

```text
Cockpit
→ 空间
→ 项目
→ algorithm_practice
→ 任务
→ Task
→ 执行尝试
→ Session
→ Omnigent
→ Terminal / Files
```

框架不能把所有层都做成横向 Tab，也不能通过删层、合并概念或隐藏入口来让 Demo 显得简单。

### 5.3 空间为何是特殊压力点

空间同时存在两种结构：

1. 页面级稳定工作域：目标、项目、团队、基础设施；
2. 全局左侧区域中可展开的上下文资源树，可直接定位分组和对象。

这不是普通的“一级菜单下面套二级菜单”。新 Session 必须判断：

- 全局产品导航与当前空间的 Context Navigator 如何视觉分层；
- 展开空间后如何再次折叠，且折叠不改变当前对象；
- 点击 Goal、Project、Role、Infra object 后，选中、页面标题、面包屑、返回路径和 URL 如何一致；
- 桌面宽屏、普通 Laptop、移动 Web、iOS 和 Windows 窗口缩窄时，资源树如何变体；
- 资源树与页面 Tabs 不应互相冒充，也不应重复表达得让用户不知道哪个才是当前层级。

## 6. 需要成熟框架约束的交互语法

候选体系必须为以下语义给出稳定、可执行的规则，而非只提供同名组件：

| 语义 | Cockpit 实例 | 必须回答的问题 |
|---|---|---|
| Global navigation | 六个一级入口 | 位置、选中、折叠、移动端替代、应用窗口状态 |
| Context navigation | 空间资源树 | 与全局导航如何分层，如何搜索、折叠、定位对象 |
| Page navigation | 助理/工作台/空间/知识/系统 Tabs | 什么是页面，什么是同页视图；窄屏如何处理 |
| Object navigation | Project 四个对象 Tab、Role surface | 对象身份和对象内部材料如何保持连续 |
| View switcher | 队列/列表、看板/DAG、基础设施分组轴 | 不与导航和筛选混淆 |
| Filter / search | 消息来源、项目筛选、团队搜索 | 状态可见、可清除、可 URL 化 |
| Master-detail | 文档、文件、Role、资源、Job | 路由、两栏/三栏、Drawer、移动端返回语义 |
| Hierarchical browser | Intent、Role、Files、资源目录 | 搜索、虚拟化、展开、选择、多级深链、键盘 |
| Graph canvas | Team、Task DAG、关系图 | 缩放、平移、节点选择、详情、可访问替代视图 |
| Dense operations | Runtime tables、Infra tables | 固定列、批量/行操作、编辑、溢出、移动端降级 |
| Object page | Goal、Project、Role、Infra | 身份、状态、下一步、属性、关系、证据的稳定顺序 |
| Conversation | Assistant | 会话、流式输出、工具细节、批准、Composer、错误 |
| Long-form reader | Memory、Notebook、Intent evidence | 索引与正文、目录、宽度、代码块、跨对象回链 |
| Overlay | Job drawer、Task detail、Dialog、Popover | 何时覆盖，何时成为页面；焦点、Back、深链 |
| Embedded workbench | Omnigent | 全高布局、WebView/iframe、键盘、登录、恢复和边界 |
| System feedback | Loading/empty/partial/error/stale/permission | 不能把不可达伪装成空数据，必须给下一步 |

## 7. “成熟框架”的分层定义

调研中不得把不同层级的产品放进同一个“组件库排行榜”。至少区分：

| 层 | 解决什么 | 示例类别 |
|---|---|---|
| Accessibility primitives | 焦点、键盘、ARIA、Overlay、Selection 等行为 | React Aria |
| Component system | Button、Tabs、Tree、Table、Drawer、Token、Theme | PatternFly、Carbon、Ant Design、MUI、Fluent、UI5 |
| App shell | Masthead、Sidebar、Navigation、Page container、Responsive shell | PatternFly Page、Ant ProLayout、EUI Page Template 等 |
| Floorplans | 一类产品任务应使用何种页面骨架 | Fiori Object Page、List Report、Flexible Column Layout 等 |
| Product patterns | Cockpit 特有的 Context spine、Evidence、Embedded Workbench | 需要产品自己定义，但应被上层体系约束 |
| Platform renderer | DOM/WebView 或 iOS/Windows 原生控件 | Web stack、Tauri/Capacitor、React Native/React Native Windows |

可以得出“一个实现库 + 一套 Floorplan 方法 + 少量 Cockpit 专属模式”的组合结论，但必须说明治理边界、升级责任和避免视觉拼接的方法。

## 8. 开放式技术版图与候选范围

框架名称不是起点。新 Session 必须先根据第 4 节逐层判断需要补的是 L3、L4、平台 Renderer，还是多层同时重建，
再形成决赛名单。以下列表是保证重要方向不被漏掉的种子，不是限制候选的白名单。

### 8.1 Stage 0：广度扫描

在深入比较前，先对至少以下技术族做一轮轻量但有官方证据的 Landscape scan：

- React 企业 Web：PatternFly、Ant Design/ProComponents、Carbon、MUI、Fluent UI、EUI、React Spectrum；
- Web Component / 企业方法论：SAP Fiori + UI5 Web Components，以及其他有成熟 Shell/Floorplan 的体系；
- 可访问原语 + 自建系统：React Aria、Radix/shadcn 等，但要如实计算自建 L3/L4 的成本；
- 其他 Web 应用框架：Angular + Material/CDK 等能够从 L1 提供更强约束的路线；
- Web-first App 容器：Capacitor、Tauri、Electron 及其 UI/WebView 限制；
- 原生或自绘多端：React Native/Expo + React Native Windows、Flutter；
- 专项能力：成熟 Tree/Grid/Graph/Terminal 组件只能作为组合件，不能冒充完整产品架构。

Stage 0 的任务是发现技术版图、淘汰明显不适配者，并决定哪些选项进入深度评估。不得因当前代码使用 React 就跳过
L1/Renderer 级替代方案；也不得为了显得“从零思考”而让每个小众框架都进入昂贵 PoC。

### 8.2 初始 A 组：Web L3/L4 的重点种子

| 候选 | 为什么进入 | 必须重点查证 |
|---|---|---|
| 当前 React Aria + Cockpit DS | 当前基线；可访问、定制自由 | 是否能通过更强 Page/Floorplan 编译层解决问题，还是自由度仍过高；不得享有保留优先权 |
| PatternFly 6 | 面向复杂企业控制台，含 Page、Navigation、Tree、Table、Drawer、Primary-detail 等 | React 19/Vite 适配、中文/品牌化、移动与 App WebView、视觉可塑性 |
| Ant Design 6 + ProComponents | React 企业产品生态广，ProLayout 有路由到菜单/面包屑能力 | 深层对象页和 Space Context tree 是否会模板化；主题、包体、移动端和跨端边界 |
| Carbon | 强设计治理、Shell、数据与可访问性规范 | 深层树、应用 Floorplan 覆盖、React 19、紧凑模式和中文体验 |
| SAP Fiori + UI5 Web Components for React | Floorplan 方法最完整，含 Object Page 和 Flexible Column Layout | 产品视觉是否过强、学习成本、非 SAP 场景适配、React/Vite 和复杂自定义面 |

### 8.3 初始 B 组：对照种子

| 候选 | 重点 |
|---|---|
| MUI Core + MUI X | 组件成熟度、Tree/Data Grid 能力、Pro 商业许可、App shell/Floorplan 缺口 |
| Fluent UI v9 | Windows 原生感、React Web 与 Fluent UI React Native 的关系、iOS/Windows 复用边界 |
| Elastic EUI | 高密度可观测控制台经验；必须优先审查许可和项目对外复用风险 |
| React Spectrum 2 | React Aria 的完整视觉系统路线；品牌约束、Floorplan 和企业控制台覆盖 |
| Angular + Material/CDK | 更宽的 L1 应用框架治理是否能减少自由拼装，以及全量重建成本 |
| Flutter | Web、iOS、Windows 的单 Renderer 潜力；复杂 Web 控制台、可访问性、现有 React 迁移和生态缺口 |

允许新 Session 用官方证据重组 A/B 组。某个候选进入深度评估的理由必须是它匹配 Cockpit，而不是“组件多”或
“GitHub Star 多”；当前实现也不得因为已有沉没成本自动进入最终 Top 2。

### 8.4 暂不作为单独答案的选项

- Tailwind、CSS Modules：样式实现，不是应用框架；
- shadcn/ui、Radix：可作为配方或行为原语比较，但单独不能提供完整 Floorplan 治理；
- Dashboard 模板：可以展示布局，不足以成为长期产品架构；
- 只生成静态页面的 AI Skill：可以辅助产出，不能替代版本化组件、可访问性、路由和架构约束。

## 9. Web、移动、iOS、Windows 的新增硬约束

### 9.1 先拆分“产品一致”与“像素一致”

未来四个交付面必须共享：

- 信息概念和对象关系；
- 导航语义和 URL/Deep Link 标识；
- Design Token 的语义层；
- 数据 Contract、Authority 和业务动作；
- 状态机、错误分类、可访问名称和测试场景；
- 页面任务与 Floorplan 意图。

但不应预设它们共享 100% JSX、DOM 或像素布局。手机上的对象页、Windows 宽屏三栏和 Web 中等宽度可以是同一语义模式的不同变体。

### 9.2 必须并列研究的三条交付路线

#### 路线 P1：Web-first + 应用容器

```text
React DOM UI
├── Browser / PWA
├── iOS: Capacitor 或 Tauri WebView 容器
└── Windows: Tauri 或 Electron/WebView2 容器
```

优点假设：当前代码和企业 Web UI 框架复用最高，最快形成四端一致能力。

必须验证的风险：

- iOS WebView 中 Tree、Drag、Context menu、Keyboard、文件选择、下载和登录；
- Windows 多窗口、系统托盘、文件系统、自动更新和代码签名；
- Omnigent iframe/WebView 的嵌套、安全策略、登录和键盘焦点；
- 离线、深链、通知、剪贴板、文件访问和恢复；
- Web 框架在触控端不是简单缩小桌面 UI；
- iOS App Store 与 Windows 分发要求。

#### 路线 P2：原生或自绘多端 Renderer

```text
Shared domain/state/tokens
├── 方案例 1：React Native / Expo + React Native Web + React Native Windows
└── 方案例 2：Flutter Web + Flutter iOS + Flutter Windows
```

优点假设：更接近原生交互、平台控件和 App 生命周期。

必须验证的风险：

- PatternFly、Ant Design、Carbon、MUI、React Aria 等 DOM 组件不能直接复用于 Native/Flutter Renderer；
- Tree、Data Grid、Graph、Markdown reader、Resizable panes 等复杂桌面能力需要不同生态或自建；
- Cytoscape、iframe、Terminal/Omnigent 如何在 Native/WebView 边界工作；
- Windows 与 iOS 组件覆盖度不完全相同；
- 现有 Web 的迁移成本和长期双实现成本；
- React Native Windows 或 Flutter 的构建、升级、插件成熟度和平台专用开发环境成本。

#### 路线 P3：分层混合

```text
Shared IA + contracts + state machines + tokens
├── Web / Windows dense cockpit: React DOM
├── iOS focused workflows: native or WebView hybrid
└── Omnigent / graph / terminal: designated Web surface
```

这条路线允许移动 App 只把高频、适合触控的工作流做成原生模式，而密集控制台和执行现场使用受控 Web surface。
必须验证它是否会带来不可接受的两套 UI、路由分叉和功能不对等。

### 9.3 跨平台研究的决策顺序

不能先选 Web 组件库再把 App 包装方式留到最后。正确顺序是：

1. 明确 iOS 和 Windows 第一版的用户任务与功能对等要求；
2. 明确是否必须原生控件、离线、通知、后台任务、本地文件、多窗口和系统集成；
3. 选择 P1/P2/P3 的目标路线，并在 P2 内比较至少 React Native 系与 Flutter；
4. 再筛选与该路线兼容的 UI 框架和 Design System；
5. 对最复杂工作面做真机/真实窗口验证。

如果产品需求尚不足以在 P1/P2/P3 中终局选择，调研必须给出：推荐的可逆起点、保留的抽象边界、触发改道的量化条件。

## 10. 硬门槛

候选未通过任一硬门槛，不进入加权评分：

1. 不要求改变第 3 节冻结的信息结构和业务能力；
2. 能覆盖目标平台；若不兼容 React 19、TypeScript 或 Vite，必须给出完整替代架构、迁移路径和足以抵偿重建成本的收益证据；
3. 许可证允许未来商业产品和计划中的分发方式；
4. 核心交互具备键盘、焦点、ARIA、触控和高对比支持；
5. 支持中文/CJK、动态文本长度、深色模式和语义 Token；
6. 能表达桌面高密度工作区，也能给出移动端语义等价变体；
7. 能与 Cytoscape、Markdown/Code、iframe/WebView、Omnigent 共存；
8. 允许渐进迁移和新旧页面短期共存；
9. 不依赖停止维护、治理权高度不透明或缺乏稳定外部承诺的关键包；
10. App 路线具有明确的 iOS、Windows 可行性，且不把未知成本写成“以后适配”。

## 11. 选择原则与加权评估矩阵（100 分）

选择顺序是：**Cockpit 需求适配第一，框架权威性和生态健康第二，当前实现迁移便利第三。**

- 不满足产品和平台硬门槛的候选，生态再大也淘汰；
- 两个候选都满足要求时，优先选择治理可信、版本活跃、文档完整、人才和插件生态充足的体系；
- “权威”不等于品牌名气或 Star 数。要看维护组织、近 24 个月发行节奏、活跃维护者、公开 Roadmap、
  Breaking change 纪律、长期使用者、问题响应、许可证稳定性和关键插件质量；
- 小众方案只有在显著解决 Cockpit 独特难题、且存在可控替换边界时才能进入关键路径。

硬门槛通过后再评分。每项必须引用官方文档、源码、发行说明、许可证或 PoC 证据。

| 维度 | 权重 | 核心问题 |
|---|---:|---|
| IA、导航与 Floorplan | 20 | Shell、Context nav、Tabs、Breadcrumb、Object page、Master-detail、响应式变体是否完整 |
| 树、图、表与深层交互 | 16 | Tree/Tree grid、虚拟化、Data grid、Graph 共存、Drawer、复杂焦点是否成熟 |
| 跨平台与应用容器 | 16 | Web/移动 Web/iOS/Windows 的共享层、原生桥接、深链、文件、通知、多窗口和 WebView 风险 |
| 技术架构与迁移 | 10 | 现有栈适配或替代架构的完整性、共存、迁移成本、测试、包体 |
| 可访问性与响应式 | 10 | WCAG、键盘、屏幕阅读器、触控、缩放、高对比、reduced motion |
| 主题、品牌、CJK、密度 | 8 | 是否能形成 Cockpit 身份而非模板；中文排版和紧凑控制台是否稳定 |
| 权威性、生态与治理 | 13 | 维护组织、发行活跃度、文档、生态、版本纪律、人才供给、长期升级成本 |
| 许可与商业风险 | 7 | Runtime/Pro 组件、双许可证、分发、商标、App 商店约束 |

评分必须同时给出：

- 0—5 原始分；
- 加权分；
- 证据链接；
- 已验证、官方声明、合理推断、未知四种置信标签；
- Cockpit 需要自建的缺口；
- 否决理由或残余风险。

## 12. 必须执行的页面到 Floorplan 映射

新 Session 必须把第 5 节的每一个终端节点映射到候选体系，而不是只比较首页：

| Cockpit 页面族 | 需要比较的目标模式 |
|---|---|
| 今日 | Attention inbox / Worklist / Triage queue |
| 助理对话 | Conversation master-detail / Streaming activity |
| 自动化 | List-detail / Object page / Edit drawer |
| 运行中心 | Dense operations / Data grid / Resource detail |
| 执行台 | Full-height embedded workspace |
| 空间资源树 | Context navigator / Hierarchical side panel |
| Goal / Project / Role / Infra | Object page / Dynamic page / Related objects |
| Project Intent | Tree-detail / Hierarchical editor-reader |
| Project Task | Board or DAG + Task object + execution detail |
| Team | Graph selection + object detail + operational workflows |
| Infra | Analytical list / Dense table / exception-first operations |
| Knowledge / Files | Index-reader / File browser / Flexible columns |
| System health | Monitoring list / exception detail |
| System architecture | Tree-detail / three-level hierarchy |

对每个候选必须回答：

1. 官方是否有对应 Floorplan；
2. 若没有，组合哪些稳定组件；
3. 需要多少 Cockpit 自建布局和行为；
4. 桌面、移动 Web、iOS、Windows 分别如何变体；
5. URL、返回、焦点、选择和滚动位置由谁管理；
6. 相同模式能否跨多个页面复用，还是每页继续手工拼装。

## 13. 隔离验证场景

完成文档调研并形成 2 个决赛方案后，才进入隔离 PoC。PoC 不得修改生产前端，必须使用真实结构和有意义的数据，不能使用 Lorem ipsum。

### PoC A：空间与深层项目路径（最高优先级）

- 展开/折叠空间；
- 资源树中定位 `algorithm_practice`；
- 打开 Project 对象并切换概览、意图、记忆、任务；
- 从 Task 到执行尝试和 Session；
- 验证 Breadcrumb、Back、Deep link、刷新、选中状态；
- 同时展示桌面、窄屏和手机变体。

### PoC B：三种层级内容

- Role 或 Intent 的多级 Tree；
- 节点搜索、展开、键盘移动、选择和详情；
- 大数据下虚拟化；
- 手机改为 drill-in 或 list-detail，而不是压缩成不可用的两栏。

### PoC C：运行中心

- 高密度 Project/Runner 表格；
- 固定/隐藏列、行操作、编辑、错误和部分数据不可达；
- 资源详情用 route、side panel 或 drawer 的选择依据；
- Windows 宽窗口与 Laptop 普通窗口验证。

### PoC D：Team 图谱

- Cytoscape 节点选择、缩放、筛选和对象详情；
- 图谱不可访问时的树/列表等价入口；
- Drawer 或 detail pane 不遮蔽关键上下文。

### PoC E：知识与文件

- Folder/Document 主从浏览；
- 长文、代码块和文档内导航；
- 桌面双栏/三栏与手机单栏 drill-in；
- 深链、返回和滚动恢复。

### PoC F：应用容器

- 同一候选至少在真实 iOS Simulator/Device 与 Windows 构建中启动；
- 登录、Universal Link/Deep Link、剪贴板、文件选择/下载、网络恢复；
- Omnigent 入口和 WebView/外部浏览器切换；
- 键盘、触控、安全区域、系统缩放、深色模式；
- 冷启动、包体、内存和关键页面交互延迟。

## 14. 调研方法与证据规则

1. 截止日期使用新 Session 实际启动日；记录框架和关键包的准确版本；
2. 技术断言只使用官方文档、官方仓库、正式发行说明、许可证和标准；
3. 第三方文章只能用于发现线索，不能作为评分证据；
4. 区分“官方组件存在”和“适合 Cockpit 语义”，不得见到 `Tabs` 就视为导航问题已解决；
5. 必须读取 License；Pro/Enterprise 功能要标出价格、授权范围和替代方案；
6. 必须检查最近发布、Breaking changes、React 19/TypeScript 兼容和 issue 响应；
7. 每个高分必须有证据，每个未知必须明确列出，不能用主观印象补齐；
8. 先完成 Screen Graph 和平台需求，再评框架；
9. 用同一批 Cockpit 场景比较所有候选，不给不同框架准备不同难度 Demo；
10. 给出反向论证：什么证据会推翻推荐方案。
11. 先分别得出“忽略当前实现时的最佳终态”和“考虑迁移成本后的最佳路径”，再判断二者是否应该相同；
12. 所有沉没成本只作为迁移事实，不作为架构正确性的证据。

## 15. 新 Session 的交付物

### 第一阶段：研究报告，不写生产代码

1. 经代码核对的完整 Screen Graph 和交互清单；
2. L0—L5 与三条横向轴的逐层现状/缺口审计；
3. “忽略现状的最佳终态”与“考虑迁移的最佳路径”两份独立结论；
4. iOS/Windows 第一版能力假设表及未知项；
5. P1/P2/P3 跨平台路线比较与推荐；
6. Stage 0 开放式技术版图和进入深度评估的理由；
7. 决赛组全量证据表和对照组摘要；
8. 硬门槛淘汰记录；
9. 100 分加权矩阵；
10. 每个页面族到候选 Floorplan/组件的映射；
11. Top 2 方案、明确的自建缺口和迁移边界；
12. 隔离 PoC 计划；
13. 一份可供 Founder Review 的框架 RFC 草案。

### 第二阶段：隔离 PoC，仍不写生产代码

1. Top 2 的同场景可运行原型；
2. Web 桌面、移动 Web、iOS、Windows 截图与操作录像；
3. 键盘、触控、a11y、深链和容器兼容结果；
4. Bundle、性能、许可、升级和自建代码量对比；
5. 最终推荐、备选方案和否决理由。

### Founder 需要决策的唯一关口

Founder 在上述材料完成后，只需要决定：

1. 采用哪条跨平台交付路线；
2. 采用哪套 UI/Floorplan 组合；
3. 是否批准进入全量迁移计划。

通过 Review 后，才编写全量落地执行计划；执行计划继续以“功能不丢失、信息结构不改变、可逐批回退”为门禁。

## 16. 预期的 RFC 决策格式

```markdown
# Cockpit UI 与跨平台架构 RFC

## Decision
- Rendering/platform route:
- Implementation component system:
- Floorplan methodology:
- Cockpit-owned patterns:
- Migration/coexistence boundary:

## Why
- Cockpit evidence:
- Official evidence:
- PoC evidence:

## Rejected alternatives
- Candidate:
- Concrete rejection reason:
- Revisit trigger:

## Frozen semantics
- IA:
- URL/deep link:
- Authority/contracts:
- Omnigent boundary:

## Cross-platform sharing model
- Shared across all platforms:
- Web-specific:
- iOS-specific:
- Windows-specific:

## Risks and mitigations
- License:
- Upgrade:
- Accessibility:
- Performance:
- Migration:
```

## 17. 官方资料起点（必须在新 Session 中核对最新版）

### 当前基线

- [React Aria：无样式、可访问、可组合组件](https://react-spectrum.adobe.com/react-aria/getting-started.html)
- [React Spectrum 2](https://react-spectrum.adobe.com/)

### 企业组件系统与 Floorplan

- [PatternFly 开发入口](https://www.patternfly.org/get-started/develop/)
- [PatternFly Navigation](https://www.patternfly.org/components/navigation/)
- [PatternFly Primary-detail](https://www.patternfly.org/patterns/primary-detail/design-guidelines/)
- [PatternFly Page](https://www.patternfly.org/components/page/)
- [SAP Fiori Floorplan Overview](https://experience.sap.com/fiori-design-web/floorplan-overview/)
- [SAP Fiori：When to Use Which Floorplan](https://experience.sap.com/fiori-design-web/when-to-use-which-floorplan/)
- [SAP Fiori Flexible Column Layout](https://experience.sap.com/fiori-design-web/flexible-column-layout-web-component/)
- [UI5 Web Components for React](https://ui5.github.io/webcomponents/docs/frameworks/React/)
- [Carbon Tree View](https://carbondesignsystem.com/components/tree-view/usage/)
- [Carbon Tabs](https://carbondesignsystem.com/components/tabs/usage/)
- [Carbon 官方仓库](https://github.com/carbon-design-system/carbon)
- [Ant Design Navigation Spec](https://ant.design/docs/spec/navigation/)
- [Ant Design Layout](https://ant.design/components/layout/)
- [Ant Design ProLayout](https://next-procomponents.ant.design/en-US/components/layout/)
- [MUI X Tree View](https://mui.com/x/react-tree-view/quickstart/)
- [Fluent 2 Web / React 组件](https://fluent2.microsoft.design/components/web/react/)
- [Fluent 2 多平台开发入口](https://fluent2.microsoft.design/get-started/develop)
- [Angular Material CDK](https://material.angular.dev/cdk)
- [Elastic EUI Page Template](https://eui.elastic.co/docs/components/templates/page-template/)
- [Elastic EUI 官方仓库与许可证](https://github.com/elastic/eui)

### 跨平台与应用容器

- [Capacitor 官方文档](https://capacitorjs.com/docs)
- [Tauri 2：What is Tauri](https://v2.tauri.app/start/)
- [Tauri 2 分发与签名](https://v2.tauri.app/distribute/)
- [Tauri 2 平台前置条件](https://v2.tauri.app/start/prerequisites/)
- [Expo Web 与 Universal App](https://docs.expo.dev/workflow/web/)
- [Expo Deep Linking](https://docs.expo.dev/linking/overview/)
- [React Native Windows](https://microsoft.github.io/react-native-windows/)
- [React Native Windows Getting Started](https://microsoft.github.io/react-native-windows/docs/getting-started/)
- [Flutter 支持的平台](https://docs.flutter.dev/reference/supported-platforms)
- [Electron 官方文档](https://www.electronjs.org/docs/latest/)

这些链接只用于启动调研，不代表推荐。新 Session 必须补齐 Fluent UI、许可、版本、App 容器安全和真实设备证据。

## 18. 可直接复制到新 Session 的启动 Prompt

```text
请完整阅读 docs/briefs/cockpit-enterprise-ui-framework-cross-platform-research-brief.md，
并把它作为本 Session 的冻结任务边界。

我要重新调研 Cockpit 的成熟 UI 框架、应用级 Floorplan 和跨平台架构。不要修改生产前端，
不要默认上一轮 React Aria 路线或 PatternFly/Fiori/Ant Design 等候选已经胜出，也不要把
React 19、Vite、Tailwind 或当前代码当作必须保留的前提。我接受有充分证据支持的从零重建。

先从仓库代码、URL Contract 和现有文档核对完整 Screen Graph，一直追踪到最深对象、Task、
Session、Terminal/File 层；冻结六个一级入口、所有子 Tab、对象概念、业务功能、URL、Authority
和 Omnigent 边界。

先按文档中的 L0 语言/Web 平台、L1 渲染框架、L2 样式方案、L3 设计系统/组件、L4 页面架构、
L5 Cockpit 业务应用，以及应用基础设施、交互质量、交付治理三条横向轴，完成逐层缺口审计。
不要直接假设系统只缺一个 L3 组件库；需要用证据判断真正缺的是哪一层。

新增硬要求：产品现在有 Web 和移动 Web，未来必须交付 iOS App 和 Windows App。
请先比较 Web-first 容器、原生/自绘多端 Renderer、分层混合三条路线，
明确共享层和平台专属层，再对 UI 框架进行筛选，不能把跨平台问题留到框架选定之后。

先做开放式 Stage 0 技术版图扫描，不受文档举例限制；至少覆盖主要 React 企业体系、Fiori/UI5、
Angular Material/CDK、Web-first App 容器、React Native/Expo/React Native Windows、Flutter。
然后基于 Cockpit 适配性形成决赛组。需求适配第一，框架权威性、生态活跃度和治理可信度第二，
当前迁移便利第三。技术结论只引用官方文档、官方仓库、发行说明和许可证。

按任务书中的硬门槛、100 分矩阵和页面到 Floorplan 映射交付第一阶段报告。
必须明确框架覆盖什么、Cockpit 仍需自建什么、Top 2 是什么、哪些证据可能推翻推荐。
同时分别给出“忽略当前实现时的最佳终态”和“考虑迁移成本后的最佳路径”，避免沉没成本锚定。
第一阶段结束后直接继续完成 Top 2 隔离 PoC；研究和 PoC 都完成后再让我 Review。全过程不要改
生产代码、不要写全量迁移计划、不要提交 master。
```

## 19. 完成定义

本轮调研只有在以下条件全部满足时才算完成：

- 不是只优化首屏，而是覆盖第 5 节所有导航深度和页面族；
- 没有通过删功能、改概念、合并层级来迁就框架；
- 清楚区分原语、组件、Shell、Floorplan、产品模式和平台 Renderer；
- iOS 和 Windows 不是一句“以后可以封装”，而是有路线、限制、PoC 和分发证据；
- 推荐方案能约束未来新页面，不依赖每位开发者自己理解“专业”；
- Founder 可以基于一份材料完成关键决策，之后再启动庞大的全量迁移计划。
