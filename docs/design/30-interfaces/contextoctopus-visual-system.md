---
doc: design
title: "ContextOctopus 视觉系统"
status: current
summary: "官网、共享工作区、原生宿主与静态手册共享品牌标记和语义基础，但保留独立组件、资源和交付边界。"
canon_ref: interfaces
last_reconciled: "2026-11-24"
owns: []
---

# ContextOctopus 视觉系统

术语：[Host](../glossary.md#host)、[principal](../glossary.md#principal)。

## 实现分层

当前视觉基础分为品牌几何、官网样式、产品 token、页面框架和原生窗口。
共享品牌不等于共用全部页面组件；官网和工作区独立构建，客户端也不从官网加载业务页面。

| 面 | 当前实现 | 边界 |
|---|---|---|
| 官网与账户 | `official/site` 的 HTML、样式与账户代码 | 解释、下载、官方账户；不导入 Workspace 页面 |
| 共享工作区 | `frontend/workspace` 的 token、控件、floorplans、实体面 | Client 与 Web 共用业务 UI；平台桥决定原生能力 |
| Client | `frontend/client` 入口加 `frontend/client/host` 原生窗口 | 安装包内界面、连接和本机生命周期；不是远程 Web iframe |
| Mobile Web | `/m` 的精简壳 | 消息、Provider 与工作，不伪装成完整桌面 |
| Handbook | Web 构建脚本输出独立 HTML/CSS | 旅程阅读页；手册样式为静态 publication，不运行 React |

代码锚点：
`official/site/src/styles.css:1`、
`frontend/workspace/src/design/styles/tokens.css:1`、
`frontend/client/src/main.tsx:1`、
`frontend/web/scripts/build-handbook.mjs:1`。

## 品牌来源和可验证范围

章鱼标记的几何单源为 `tools/brand/mark.mjs`，正文、腕线与珊瑚点是受检查的实际路径，
不是任意一幅章鱼插画。React `BrandMark`、产品入口、官网及手册生成器中的内嵌标记按该几何校验，
可生成的 SVG 也检查是否与源码一致。
统一文案 `Keep the work. Change the agent.` 由产品入口与官网合同检查。

`verify-contextoctopus-visual-contract.mjs` 比较官网和产品的共享 `--oc-brand-*` 值、标记几何与品牌文案。
它不检查每张页面像素，也不证明对比度、响应式或安装包资源已在真实环境通过验收。
Handbook 有自己的 CSS 变量，不能声称它所有 token 都自动继承产品主题。

代码锚点：
`tools/brand/mark.mjs:1`、
`frontend/workspace/src/ui/primitives/BrandMark.tsx:1`、
`frontend/workspace/src/platform/product-entry.ts:1`、
`tools/verify-contextoctopus-visual-contract.mjs:14`。

## 产品 token 的当前数值

下表来自共享 Workspace CSS（`tokens.css`），不是另立一份颜色常量表；修改以实现和对应校验为准。

品牌色 `--oc-brand-*`（abyss `#0b1117`、canvas `#f3f6f8`、trace `#087985`、trace-bright `#5cc6cf`、pulse `#ff6652` 等）
与官网共用并由脚本校验；产品界面不直接用它们，而用下一层的色调 token `--oc-color-*`。

**四套色调**（`data-oc-theme`；`:root` 即暖白）：

| token | 暖白 paper（默认） | 冷灰 cool | 暖黑 ink | 深海 abyss |
|---|---|---|---|---|
| canvas（侧栏、窗口底） | `#f5f3ee` | `#f7f7f8` | `#191816` | `#0b1117` |
| workspace（工具条、树、右栏） | `#faf8f4` | `#fafafb` | `#1c1b18` | `#0d151c` |
| instrument（内容面） | `#fffefc` | `#ffffff` | `#1f1e1b` | `#101820` |
| graphite / steel / muted（文字三级） | `#23211d` / `#645f55` / `#787266` | `#1a1d21` / `#5c636b` / `#6f767e` | `#ece8e0` / `#a9a397` / `#8f897d` | `#e7edf2` / `#93a3b0` / `#7d8e9b` |
| line / line-strong | `#e8e4da` / `#d9d3c6` | `#ebecee` / `#dcdee1` | `#2e2c28` / `#43403a` | `#1f2a33` / `#33434f` |
| chip / selected | `#f0ede5` / `#ebe7dc` | `#f1f2f3` / `#eef0f1` | `#2a2825` / `#33302b` | `#18232c` / `#1b2a34` |
| trace（唯一强调色） | `#0a6f7a` | `#087985` | `#5cc6cf` | `#5cc6cf` |
| attention / critical / success | `#875a08` / `#b4232d` / `#2a7a50` | `#8f5a08` / `#b4232d` / `#247a4b` | `#e2a84b` / `#f1747c` / `#63c58b` | 同暖黑 |

另有 `trace-soft`、`trace-strong`、`on-trace`、`attention-soft`、`attention-line`、`count`、`on-count`、`focus`。
`muted` 只用在内容面上（放在 canvas 或 selected 上对比度低于 4.5:1）。

| 角色 | 当前基础 |
|---|---|
| 字体 | Inter + 系统 CJK（标题与正文同一字族）；代码 Red Hat Mono |
| 字号 | 11 / 12 / 13 / 14（阅读区，行高 1.75）/ 18（标题）/ 24（首次启动标题），对应 `--oc-font-size-*` |
| 字重 | 只用 400 与 600：中文系统字体只有常规和粗体两档 |
| 尺寸 | 4px 空间基数；控件 28px，compact 26px；触控目标 44px；圆角 4 / 6 / 8 |
| 分隔 | 1px 细线；内容区不用阴影，只有菜单、悬停卡片、对话框、命令面板有 |
| 状态 | 6px 圆点 + 文字；数量是一种小圆角徽标；选中用 selected 底色，不用强调色底或左侧色条 |

外观是设备设置（`design/appearance.ts`，`localStorage` 键 `oc.appearance.v1`）：默认跟随系统，白天暖白、夜间暖黑；
入口在 应用设置 › 外观（左下；浏览器里叫「外观」）与命令面板「色调：…」。强制颜色（高对比）由 CSS 处理。
原生窗口的底色与 Windows 标题栏按钮区随色调更新（`windowState.setColors`）。

代码锚点：
`frontend/workspace/src/design/styles/tokens.css:1`、
`frontend/workspace/src/design/appearance.ts:1`、
`frontend/workspace/src/surfaces/app/appearance-settings.tsx:1`、
`frontend/client/host/lib/window-colors.cjs:1`。

## 导航与内容呈现

产品主导航是 Agent、项目、团队、工作、自动化、系统，二级分支与对象视角不混为同一个层级。
原生客户端有自己的窗口控制、连接入口、路径条和账户菜单；共享实体面在同一个工作区中呈现。
项目目录可展开为辅助索引，也可在窄屏作为临时选择器，不强迫正文永远让出第二条全局侧栏。

交互基础层使用唯一的 Radix 行为库，封装在 Workspace `ui/primitives`；工作面和平台入口
不得直接导入它或其子包。浮层、菜单和确认窗统一处理焦点、Escape、朗读和碰撞边界，
业务检查面保持非模态。列表/树虚拟化与可调整分栏分别复用 TanStack Virtual 和
react-resizable-panels，不自建滚动引擎或拖拽布局。触控使用更大的目标和堆叠布局，
精细指针才提供分栏调整；不能只以屏宽判断输入方式。

PatternFly 已退出三端依赖和 CSS。共享重置规则独立维护，字体改由锁定版本的
Fontsource Inter Variable 与 Red Hat Mono Variable 本地打包，不从远程站点加载字体；Ribbon 图标取自 Lucide（ISC），以路径数据写在 `ui/enterprise/ActionIcon.tsx`，不引入图标包。

业务正文优先是队列、目录、图、表、阅读器与租约控制面，状态色同时配文本和可读证据。
normal、partial、empty、error 与 unavailable 都有明确呈现；缺少 Provider 上报不能用绿色状态代替。
Markdown 通过受控解析显示；不把原始 HTML 当作可执行页面。

帮助入口随当前 surface 跳到匹配的用户旅程；客户端由 Host 将相对手册路径打开到当前实例。
静态手册含移动目录、跳到正文、本页目录和前后章；构建检查实际页面和章节链接。

代码锚点：
`frontend/workspace/src/app/navigation/navigation.model.ts:23`、
`frontend/client/src/app/shell/DesktopWorkspaceShell.tsx:1`、
`frontend/workspace/src/ui/patterns/markdown.tsx:1`、
`frontend/workspace/src/app/handbook.ts:48`、
`frontend/client/host/main.cjs:197`。

## 验证与交付

品牌脚本负责共享 token 和标记一致性；CSS token 检查、布局测试、浏览器与客户端 UI 合同和 axe 场景
分别提供不同证据。通过源码检查不能替代真实操作系统字体、窗口控件、系统浏览器、发布资源和可访问性验收。
Web、Client 与官网独立交付；某一面呈现完整，不证明当前公开安装包或线上站点使用了同一 revision。
