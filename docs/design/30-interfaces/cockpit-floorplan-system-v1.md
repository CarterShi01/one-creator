---
doc: design
title: "Cockpit 页面结构与恢复"
status: current
summary: "共享路由清单将对象选择映射到页面家族；URL、局部状态、焦点和端限制分别控制刷新恢复、详情呈现与可用性。"
canon_ref: interfaces
last_reconciled: "2026-11-22"
owns: []
---

# Cockpit 页面结构与恢复

术语索引：[Project](../glossary.md#project)、[Team](../glossary.md#team)。

术语：[Task DAG](../glossary.md#task-dag)、[Root Task](../glossary.md#root-task)、
[principal](../glossary.md#principal)、[Projection](../glossary.md#projection)。

本章说明当前 React 页面怎样组织对象、详情、导航与恢复，不声明某一版本已经发布。
业务动作边界见[Cockpit](cockpit.md)，颜色与品牌来源见[视觉系统](contextoctopus-visual-system.md)。

## 路由到页面

`frontend-core` 对参数白名单、顺序、规范化及历史策略作纯函数处理。
`resolveSurface` 将规范化路由映射为 surface、floorplan、context、detail 和 restoration 声明；
清单中的 `support` 是代码状态，不是端到端验收。
URL 保存用户能复原的对象与视角，局部存储只保存允许的偏好和辅助 UI 状态。

| 选择 | 主要参数 | 表达 |
|---|---|---|
| 消息 | `today_view`、`msg`、`f`、`act` | 视角、消息选择和筛选 |
| Agent | `v=agent`、`agent_view`、`agent`、`run`、`job` | 连接、知识计划或外部自动化选择 |
| Project | `v=projects`、`obj=project:…`、`ptab` | 项目、概况/内容 |
| Project 内容 | `content_view`、`path`、`doc`、`promotion` | 目录、正文或候选审核 |
| Work | `v=work`、`project`、`work_view`、`task`、`sel` | 项目筛选、Root 与执行节点 |
| Team | `v=team`、`team_node`、`team_view` | 目录与精确节点 |
| System | `v=system`、`system`（files / settings / health / architecture）和页面参数 | 文件；设置里的成员与权限、访问地址、版本更新；诊断里的健康与架构 |

`project` 不选表示所有可见任务，`none` 表示无项目任务，不强制每个 Task 都属于 Project。
Root 看板与执行 DAG 不是两个同义列表；前者一张卡对应完整事项，后者才展开执行闭包。
上级对象、返回来源和恢复焦点由各工作面显式传给页面框架。

代码锚点：
`frontend/frontend-core/src/route.ts:3`、
`frontend/frontend-core/src/route.ts:427`、
`frontend/frontend-core/src/surface.ts:147`、
`frontend/workspace/src/surfaces/work/work-page.tsx`。

## 已注册的页面家族

| 家族 | 当前职责与使用 |
|---|---|
| F1 attention worklist | 消息队列、方向与详情 |
| F2 object workspace | 项目概况、Team 对象 |
| F3 list-object / index-reader | 项目目录、项目资料、外部自动化 |
| F4 hierarchy browser | 角色目录、文件、架构 |
| F5 dense operations | Agent、派发、健康 |
| F6 board-task-object | Root Task 分列看板及事项详情 |
| F7 graph-object-detail | Task DAG、节点与执行详情 |
| F8 conversation | 框架保留的布局类型；没有当前注册的原生聊天 surface |
| F10 settings-admission | 成员权限与受管地址（「程序访问」已并入 Agent › 接入新 Agent 的「已允许」） |

F0 是外层 Context Shell，不是 surface ID。编号不表示页面必须覆盖 F0 到 F10 的每个数字。
manifest 中的逻辑 slots 与 React frame 的 `identity / tertiaryNavigation / toolbar / primary / secondary / detail / evidence`
分别描述页面意图与具体插槽，不能据逻辑槽名推断已经有独立控件。

`FloorplanFrame` 统一处理 normal、loading、empty、error、partial、unavailable；
partial 仍保留已读内容，其他中断态显示状态面板。具体来源错误与重试由工作面传入，
框架不为缺失数据编造成功读数。

代码锚点：
`frontend/workspace/src/floorplans/floorplans.tsx:71`、
`frontend/workspace/src/floorplans/floorplans.tsx:125`、
`frontend/frontend-core/src/surface.ts:133`。

## 详情、历史与焦点

详情由 `detailParam`、`selectionActive`、`detailPersistent` 与呈现方式决定。
有选中对象才打开的抽屉和常驻分栏是不同合同。关闭临时详情删除其参数、替换当前历史条目，
并触发 `cockpit-route-change` 与焦点恢复；返回来源可指定独立 `restorationKey`。
刷新和历史恢复从 URL 重建选择，不以旧缓存授权取代服务端重读。

宽工作区可分栏显示详情；容器收窄后堆叠，再到手机宽度可只显示被选中详情并保留返回路径。
并非所有详情都是模态框：frame 的详情是 `aside`，项目目录在窄窗口才使用原生 dialog。
项目目录的搜索、树展开和位置独立于产品全局导航；可选目录不是第二条永久业务侧栏。资源页的详情态把它放进左侧的
资源浏览栏（返回箭头、只过滤树的搜索、树），见 [Cockpit 人类界面](cockpit.md)「资源页模板」。

代码锚点：
`frontend/workspace/src/floorplans/floorplans.tsx:86`、
`frontend/workspace/src/floorplans/floorplans.css:1`、
`frontend/workspace/src/surfaces/space/project-explorer.tsx:1`、
`frontend/workspace/src/app/workspace/workspace-route.tsx:1`。

## 导航与端差异

全局层级固定为消息、Agent、项目、团队、工作、系统。二级导航来自同一分支模型；
平台支持决定可见分支，对象自己的分区与视角仍由工作面提供；Agent、工作的视角只在页内页签。
每个 surface 当前声明 desktop/web 支持，mobile 清单只保留消息、执行、
工作看板/依赖图和文件，共 5 面（`frontend/frontend-core/src/surface.ts` 的 `MOBILE_SURFACES`）。清单不替代细粒度写权限，也不保证所有手机控件均可写。

`/m` 不复刻整套桌面布局：独立壳只有等你、工作、审阅三个入口，任务深入链接进入共享工作面；
旧的 `/m/chat` 落到 `/m`。
直接访问不支持面时，框架保留当前位置并显示转客户端提示，而不是降级成假成功。

代码锚点：
`frontend/workspace/src/app/navigation/navigation.model.ts:23`、
`frontend/workspace/src/app/workspace/SurfaceWorkspace.tsx:44`、
`frontend/frontend-core/src/surface.ts:57`、
`frontend/web/src/mobile-next/MobileNextApplication.tsx:25`。

## 验证

`frontend/workspace/tests/app/navigation.test.mjs` 检查纯路由与导航合同；
`frontend/client/ui-contract/desktop-workspace.spec.ts` 覆盖可选目录、窄屏选择器、返回与焦点；
`frontend/web/ui-contract/layout.spec.ts`、`a11y.spec.ts` 覆盖布局及无障碍场景。
UI fixture 证明的是指定输入的呈现与调用，不能单独证明远端 owner、身份服务、发布安装包或外部 Agent 已就绪。
