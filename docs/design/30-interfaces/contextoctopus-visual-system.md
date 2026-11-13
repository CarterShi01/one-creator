---
doc: design
title: "ContextOctopus 视觉系统"
status: current
summary: "官网、共享工作区、原生宿主与静态手册共享品牌标记和语义基础，但保留独立组件、资源和交付边界。"
canon_ref: interfaces
last_reconciled: "2026-11-12"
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

下表来自共享 Workspace CSS，不是另立一份颜色常量表；修改以实现和对应校验为准。

| 角色 | 当前基础 |
|---|---|
| 品牌 | abyss `#0b1117`、canvas `#f3f6f8`、instrument `#ffffff` |
| 文字与线 | graphite `#18242d`、steel `#5f6f7a`、rule `#dde5ea` |
| 信号 | trace `#087985`、trace-soft `#e7f3f4`、trace-bright `#5cc6cf`、pulse `#ff6652` |
| 工作区语义 | workspace `#f7f9fa`、attention `#9a5a00`、critical `#b4232d`、success `#247a4b` |
| 字体 | display 为 Red Hat Display + 系统 CJK；body 为 Red Hat Text + 系统 CJK；代码使用独立等宽栈 |
| 尺寸 | 4px 空间基数；控件 34px，compact 30px；触控目标 44px；阅读宽度 52rem |
| 导航 | 共享壳顶栏 token 48px、展开栏 224px、折叠栏 64px；各平台可再覆写 |

计数和元数据的 `--oc-font-data` 当前复用正文字体，不能笼统说所有读数都用等宽。
暗色和高对比由 `data-oc-theme` 覆写语义 token，高对比使用系统颜色。
主题与密度是偏好，不改变 principal、业务状态或资源权限。动效缩减由相关 CSS 响应系统偏好。

代码锚点：
`frontend/workspace/src/design/styles/tokens.css:13`、
`frontend/workspace/src/design/styles/tokens.css:72`、
`frontend/workspace/src/state/preferences/preferences.store.ts:1`、
`frontend/workspace/src/floorplans/floorplans.css:1`。

## 导航与内容呈现

产品主导航是消息、Agent、项目、团队、工作、系统，二级分支与对象视角不混为同一个层级。
原生客户端有自己的窗口控制、连接入口、路径条和账户菜单；共享实体面在同一个工作区中呈现。
项目目录可展开为辅助索引，也可在窄屏作为临时选择器，不强迫正文永远让出第二条全局侧栏。

交互基础层使用唯一的 Radix 行为库，封装在 Workspace `ui/primitives`；工作面和平台入口
不得直接导入它或其子包。浮层、菜单和确认窗统一处理焦点、Escape、朗读和碰撞边界，
业务检查面保持非模态。列表/树虚拟化与可调整分栏分别复用 TanStack Virtual 和
react-resizable-panels，不自建滚动引擎或拖拽布局。触控使用更大的目标和堆叠布局，
精细指针才提供分栏调整；不能只以屏宽判断输入方式。

PatternFly 已退出三端依赖和 CSS。共享重置规则独立维护，字体改由锁定版本的
Fontsource Red Hat Text / Display / Mono Variable 本地打包，不从远程站点加载字体。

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
