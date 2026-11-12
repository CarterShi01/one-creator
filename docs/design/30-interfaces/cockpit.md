---
doc: design
title: "Cockpit 人类界面"
status: current
summary: "Client 与 Web 复用 Workspace 路由、查询和业务工作面；人类操作经 /v1 到 owner，界面声明、交付产物和实例可用性分别验证。"
canon_ref: interfaces
last_reconciled: "2026-11-12"
owns: [cockpit]
---

# Cockpit 人类界面

术语：[principal](../glossary.md#principal)、[owner Module](../glossary.md#owner-module)、
[Projection](../glossary.md#projection)、[Task DAG](../glossary.md#task-dag)、
[Task Lease](../glossary.md#task-lease)、[Role](../glossary.md#role)、
[Capability](../glossary.md#capability)、[Skill](../glossary.md#skill)、
[Application](../glossary.md#application)。

## 组成与请求边界

`frontend/client` 是原生客户端的 React 入口，`frontend/web` 提供浏览器、移动入口和接入确认页面；
二者复用 `frontend/workspace` 的导航、路由控制、查询、视图组装与实体工作面。
纯路由和 surface 清单位于 `frontend/frontend-core`，跨端 DTO 位于 `frontend/contract`。
业务事实和授权不归 React，查询组合是面向当前 principal 的 Projection，不是新的 owner。

| 路径 | 页面和身份 | 数据请求 |
|---|---|---|
| Client | 安装包内页面由 `oc-app://workspace` 加载；连接页负责选择 OC、认领、登录及本机服务控制 | Renderer 的 `nativeFetch` 经 `window.oc.api.request` 到主进程，由主进程访问当前实例 |
| Web `/cockpit` | 实例工作区，先查询 `/v1/me`；未认证走 `/v1/auth/start` | 共享 `ApiClient` 请求实例 `/v1`，默认同源凭据 |
| Web `/setup`、`/link` | 所选 OC 的接入合同和设备确认 | `/api/setup` 与显式设备授权接口 |
| Web `/m` | 独立精简壳：消息、Agent、工作 | 共享身份、消息与工作查询；不是完整桌面壳 |
| 官网 `/account` | 官方账户/实例列表，不是私有工作区 | 官方账户边界；工作区只提供跳转 |

客户端 `main.tsx` 注入原生传输，不让页面持有设备秘密；本地协议将页面限制在包内文件，
路径逃逸与未知静态文件拒绝。工作区不通过通用 Tool RPC 执行业务。
连接页要求可达、登录完成及 API 合同兼容；本机启动是否成功还取决于宿主实际运行时。
普通 MCP Agent 接入、客户端设备登录和独立自动驾驶注册是三条不同链。

代码锚点：
`frontend/client/src/main.tsx:24`、
`frontend/client/host/lib/app-protocol.cjs:31`、
`frontend/workspace/src/query/api-client.ts:27`、
`frontend/web/src/app/App.tsx:10`。

## 导航与当前工作面

导航来自单一 `navigationBranches`，按组件开关与平台清单裁剪。直接链接仍由 `SurfaceWorkspace`
检查组件和平台；组件隐藏不删数据，平台不支持则显示转客户端提示。
服务端仍负责权限判定，导航可见不是访问授权。

| 域 | 当前页面与动作 | 不承担什么 |
|---|---|---|
| 消息 | 待我处理、状态更新、今日方向、外部信息阶段与 Officer 受理；按完成政策已读/确认/稍后提醒 | 已读不替代来源完成；“去聊天”不托管原生会话 |
| Agent | 运行、接入及响应探测、Provider 观察、自动驾驶机器注册、显式上传知识计划、自动化上报 | 普通接入按钮不扫描/启动 Agent；Provider 观察不控制原生 cron |
| 项目 | 目录/标签筛选、概况/意图、资料写入、长期文档政策与沉淀审核 | 目录没有通用创建/接管表单；创建与结构修改交已授权 Agent |
| 工作 | 三种推进方式创建 Task、Root 看板、依赖图、派发和项目自动化说明；租约问答与控制 | 自动 Task 不靠人点“完成”绕过验收；派发暂停不停止已有租约 |
| 团队 | 当前授权目录、受控建设、治理、能力优化与版本 | 候选、mock 演练或批准 Draft 都不是已生效；批准只授权后续实施，精确引用不能由旧名称替代 |
| 系统 | 程序访问、成员权限、受管地址、工具台账、信息集成、健康、基础设施、文件与架构 | 架构树是结构读取，不是任意工具执行器；空间 ZIP 不是全实例备份 |

独立自动驾驶程序会在执行机器启动 Agent 会话；“服务端不启动 Agent”不能扩成所有交付组件均不启动。
OC App 不托管 Agent 本机排期，独立工具则可按本机定时创建 Task。该工具不在默认客户端本机服务列表，
公开安装产物也不能由页面存在推出。安装引导依赖实例实际下载配置、一次性注册、受支持系统、
Agent 登录与项目目录。机器在线与真正完成一次验收分别证明。

代码锚点：
`frontend/workspace/src/app/navigation/navigation.model.ts:23`、
`frontend/workspace/src/app/workspace/SurfaceWorkspace.tsx:16`、
`frontend/workspace/src/surfaces/work/work-surface.tsx:137`、
`frontend/workspace/src/surfaces/agent/autopilot-surface.tsx:38`。

## 查询、对象与写入

`query/views` 通过有界资源查询组装页面，不提供新的后台聚合服务。
看板各列以 `level=root` 和游标读取；单 Task 直接按 ID 恢复，选择后才读取 DAG、上下文与租约。
Project 目录按页读取；意图和资料正文按选择读取。来源不可达、部分成功与确认空数据保留不同状态。

写入用明确业务 API 和其修订/摘要/幂等合同。界面收到成功回执后重读相关查询，
不以按钮点击代替持久化。知识同步先生成精确计划，再批准特定摘要；现有绑定可暂停/撤销，
不提供新建持续绑定或自动捕获所有原生日常对话。
文件编辑只在允许的项目资料文本范围开放；工作记录只读，团队写入经治理。

“交给 Agent”读取 `/v1/actions` 目录、生成带对象上下文的指令并复制。它不在浏览器执行 Skill，
也不自动派发或创建会话。没有动作目录时按钮不显示，其他页面功能不因此失效。

代码锚点：
`frontend/workspace/src/query/views/work.ts:59`、
`frontend/workspace/src/surfaces/actions/module-actions.tsx:17`、
`frontend/workspace/src/surfaces/agent/agent-knowledge.tsx:141`、
`frontend/workspace/src/surfaces/system/files-surface.tsx:102`。

## 身份恢复、帮助与可用性

身份探测失败与匿名分开显示；401 触发身份重读，不盲目重放业务写入。账号或访问修订改变时清理业务查询。
返回前台/原生恢复也刷新当前事实。URL、历史和焦点恢复合同见[页面结构](cockpit-floorplan-system-v1.md)。

帮助链接由 surface 与路由视角映射到 `docs/handbook` 的当前旅程。Web 构建将 17 篇固定源文件
生成 HTML、CSS 与带摘要的 manifest，检查集合、唯一 H1、页面链接和章节锚点。
客户端不内嵌这份手册：宿主把 `/handbook` 链接打开到当前 OC 的浏览器地址，所以独立发布时可能有版本差异。

源码清单的 `complete` 只是声明状态。平台清单当前 26 面支持 desktop/web，mobile 子集为 7 面；
`/m` 另为三页精简入口。公开产物包含什么、实例部署了什么、外部依赖是否就绪、指定身份能否完成旅程，
必须另外核验，不能从 manifest 或夹具测试推出“已上线可用”。

代码锚点：
`frontend/workspace/src/app/workspace/WorkspaceApplication.tsx:54`、
`frontend/frontend-core/src/surface.ts:65`、
`frontend/workspace/src/app/handbook.ts:48`、
`frontend/client/host/main.cjs:197`、
`frontend/web/scripts/build-handbook.mjs:9`。

## 验证边界

- `frontend/workspace/tests/app/navigation.test.mjs`：导航、路由、组件/平台裁剪、逐面帮助和关键视角映射。
- `frontend/web/scripts/build-handbook.test.mjs`：固定源集合、渲染安全、生成物、真实帮助标题、断链/断锚点拒绝。
- `frontend/web/ui-contract/handbook-admission.spec.ts`：浏览器帮助入口、认证返回与邮箱授权表单合同。
- `frontend/client/ui-contract/first-run.spec.ts`：客户端首次登录/连接/首个 Agent 引导和可跳过条件。

这些测试的存在定义可复验合同，不是一次真实下载、安装、线上身份或远程执行的验收证明。
具体用户步骤与完成标准见[Handbook](../../handbook/README.md)。
