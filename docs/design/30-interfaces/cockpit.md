---
doc: design
title: "Cockpit 人类界面"
status: current
summary: "客户端是完整前端主入口，Web 是兼容适配；两者复用 Workspace 内核、独立发布，同一 OC origin 经 Panel 访问业务。"
canon_ref: interfaces
last_reconciled: "2026-11-07"
owns: [cockpit]
---

# Cockpit 人类界面

术语索引：[Task DAG](../glossary.md#task-dag)、[Root Task](../glossary.md#root-task)、[owner Module](../glossary.md#owner-module)、
[principal](../glossary.md#principal)、[Domain](../glossary.md#domain)、[Hand](../glossary.md#hand)、
[Capability](../glossary.md#capability)、[Adapter](../glossary.md#adapter)、[canon](../glossary.md#canon)、[Host](../glossary.md#host)。

业务调用链是 `Browser → Nginx → Panel/BFF → tailscale-panel → OC App :8932`。
Account Session 的 Bearer credential 由 Panel 逐请求转发；OC App 做认证、ACL、业务规则、CAS、幂等和审计，
Panel 只做输入收窄、页面组合、构造式字段白名单、路径脱敏和上游错误翻译。浏览器不直连 OC App。

工作台的「执行现场」调用链独立为 `Browser → runtime HTTPS origin → Omnigent Server`。执行现场 iframe 和“独立打开”
复用上游响应式 Web UI；terminal/chat/files/Session API、WebSocket 与 SSE 不经过 Panel 或 OC App。
Omnigent 的 HttpOnly session/ACL 负责运行面身份；构建参数、URL query 与 localStorage 都不携带 bearer。
生产使用与 Cockpit 同 registrable site 的 HTTPS sibling，首次登录循环时在顶层完成登录。

客户端前端位于 `cockpit/desktop`，是完整功能与交互设计的主入口；`cockpit/web-next` 保留
Web/mobile/Account/setup 适配，可采用滞后的已发布产物。两者从 `cockpit/workspace` 复用路由、
导航、主体/组件判定、Query/Mutation 与实体工作面，不复制业务状态；纯合同仍归 `frontend-core/contract`。
共享内核不得反向 import 平台入口，客户端不得 import Web 源码。Web 的旧桌面提示兼容入口仅委托客户端壳。
桌面使用一条完整业务侧栏、左下账户和注册路由跳转面板；默认只展开当前或正在预览的分类。
侧栏能显示相同二级导航时，正文不重复；侧栏/分支收起后正文保留切换入口。对象分区与分区视角始终保留。
项目目录从当前路径旁按需打开：宽工作区可显示 240px 目录，窄工作区采用原生 HTML dialog，
选择/关闭后恢复焦点，不丢目录搜索、树、对象页面或直接链接。原生 48px 标题栏保留系统窗口控件、
完整应用菜单、历史操作和右上当前主 OC 地址/角色/可达性；产品路径栏为 40px。
连接态只记录所选主脑地址并检查可达性，不申请机器 workload credential、不检查 WSL/Agent/Host。
Workspace/Account 位于 full-width sandboxed `WebContentsView`，无 preload、Node 或管理 IPC。
只有本机受信主 frame 可调用启动/停止主脑、连接/断开、账户与复制指引等窄入口。
Agent 安装与执行接入由目标机器 Agent 主动执行 `/setup` 指引，桌面不提供扫描/注册/启用执行按钮。
原生连接设置是独立低权限工具页面，显示业务工作面时不再同时占据第二条 240px 安装侧栏。
官方账户打开私有 OC 时，只在最终 Workspace 路径保留桌面展示参数，不修改签名交接或 SSO callback。
手机/浏览器 Web Push 接入面不在桌面展示，桌面不冒充已有原生通知能力；Message 查询和业务处置仍然共用。

客户端与 Web 分别构建；`/cockpit?surface=desktop` 选择独立客户端 HTML/`/_oc_desktop/` 资源，
普通 `/cockpit` 选择 Web。两者仍在所选 OC HTTPS origin，cookie/CSRF/SSO 与业务 HTTP 权威不变。
客户端发布到独立 `/var/www/oc-cockpit-desktop/current` 指针，可不重建 Web；产物缺失明确 503，不能冒充旧 Web。
完整功能盘点与交互规则见[客户端优先设计](../../briefs/oc-client-first-interaction-design.md)。

## 1. 页面查询

Shell 只读取 `/api/me`。各路由独立查询：今日 `/api/overview`，工作 `/api/work`，全局或 Project Task 看板
`/api/tasks/board`，Task DAG `/api/tasks/dag`，Task 历史记录 `/api/tasks/records`，空间 `/api/space`，其余页面使用各自资源 API。
全局与 Project 看板都按状态列发出有界查询，后者只增加 Project filter；单 Task 可由
`/api/projects/:slug/tasks/:id` 直接恢复，不需要先下载整列。
正文、Task DAG、日志和运行输出仅在用户打开详情时读取。Panel 没有全局读模型接口、跨请求数据缓存、
双读或静态同步回退；一个页面失败不阻塞 Shell 和其他页面。

任务 surface 的现行语义不在前端另行定义：全局与 Project 任务看板都只展示 Root Task，一张卡代表一件
完整任务；执行 DAG 才展示这个 Root 上游闭包里的具体 Task。上层事项详情与下层执行详情使用不同信息预算，
DAG route 保存进入来源并准确返回原全局或 Project 看板；完整结构合同见
[`20-modules/work.md`](../20-modules/work.md)。

「知识 → 记忆」统一承载“资料库 / 长期记忆 / 任务记录”三个三级入口。资料库是 principal 级可管理文件树；
长期记忆是全局与 Project 的筛选后复用材料；任务记录是一次执行的工作与归档证据。任务记录先选 Project，
分页列出包含 archived 的 Root；只在选中 Root 后加载 DAG，只在选中节点后读取 Context 正文。三者共用
OpenViking 正文 provider，但各自的 owner、授权、可信度和写入动作不合并。Root 详情中的“事项说明/完整任务
记录”直接进入同一链路。Project 详情的“项目文档”继续展示六文种开关和 Desk/Git 单写目标。

`/api/overview` 是唯一允许跨少量领域组合的首屏接口，只回答当前主线、待决策和活跃工作；它不返回全站
Project、Team、Infra、Knowledge 等库存。响应中的 `assembled_at` 只表示本次请求的组合时间，不承诺跨
来源原子一致性。列表使用批量摘要避免 N+1，详情使用单资源查询。

「系统与设置 → 系统架构」读取 `/api/system/role-map`。Panel 只校验并返回构建期生成、带 digest 的
[Contexture](../glossary.md#contexture) 双 MCP [Role](../glossary.md#role) 图谱，不临时扫描源码或访问业务
Provider。页面先切换 Runtime/Architecture 命令面，再用可搜索、可展开的树选择节点；详情按需显示职责、
边界、source contract、子 Role、Skill 与 Tool。Architecture Tool 统一标成“结构事实”，不能从页面执行。

Team 页面以「能力全景」承载 Role、资源目录与复用关系：以 Runtime Role Map 的 Team
子树为归属骨架，展示 Team → Role → Skill/Tool，并把同名 Skill/Tool 聚合为共享节点；聚合只服务人类
理解，详情仍保留全部真实 ref。搜索、Role/Skill/Tool 分层、平移缩放和键盘节点索引共同支持从全景下钻；
点击节点显示说明、程序、执行边界、依赖和所有消费 Role。业务 Team Portal 只补充 Hand、division、草案
与健康事实。一级子页固定为「能力全景 / 构建 / 审核 / 运行」：全景回答当前 Team 是什么；构建接收
已审证据并发起 stage-only 优化；审核合并 Provider candidate、`/learn` drafts 与结构体检；运行管理
Provider 状态、原生 cron routine 和统一 RunReceipt。日/周任务不另建一级 Tab，因为频率是运行方式，
不是新的 Team 对象。

Team Ops 写动作经 Panel 收窄后进入 OC App Human HTTP，与 Agent Contexture Tool 调用相同的
[Application](../glossary.md#application) `TeamOpsApplication`。界面必须明确展示 Provider 权限上限、`adopt` 是否暴露与 scheduler availability；
部署环境没有系统 cron 时禁用创建/恢复，不能用前端假状态代替 Provider 的真实调度结果。

Panel 不发布本地概念目录，也不做关键词语义检索或 prompt 拼装。系统结构上下文以双 MCP Role 图谱为
唯一静态投影；当前业务事实和正文由各 owner Module 在 principal/project scope 授权后按需读取。
两者不复制彼此，也不把历史设计卡烘进 Panel 镜像。

## 2. 前端状态

Web 使用 TanStack Query，以资源身份构造 query key。路由拥有 loading/empty/partial/unavailable/error
边界；写后只失效受影响的 query。导航、弹层和筛选可保留在本地或 URL 中，业务对象不复制到全局 store。
principal、permission revision 或 access revision 变化时 Desktop/Phone 清空除身份探针外的全部 query；
logout/401 同样清理，Panel 不缓存 Account self 授权投影。

## 3. 写动作与 Agent

按钮和 command palette 生成闭集 action，Panel 映射到 OC App Human HTTP。前端隐藏按钮或 role 判断不
是授权；最终裁决始终在 OC App。写成功后重新查询受影响资源，不在浏览器模拟业务状态。

一级“消息”直接 Pull `/api/messages`；PC 与 Phone 共用 `cockpit/contract/message.ts` 的 canonical DTO。
Panel 不再在 overview GET 中扫描 Runtime Center、Task 列、Operations 或 Notebook 猜消息，Account 也不保存
另一份 triage 真相。`kind/priority` 决定展示，`subject_refs/evidence_refs` 指回 owner；
`completion_policy=source` 只能回源处理，read/snooze 不能冒充解决。
浏览器与桌面共用“消息 / 外部 Agent / Agent / 空间 / 系统”五个一级入口。
“Agent”包含“运行中心 / Agent 与连接 / 知识同步 / 自动化”；“空间”包含“项目 / 团队 / 笔记 / 架构”。
团队继续下钻“角色与能力 / 能力建设 / 治理 / 能力优化”，项目对象保留“概况 / 内容 / 工作”及工作内的看板和执行 DAG。
“自动化”读取 Provider 与 Automation Definition/Run，并只在公开合同支持时显示控制按钮；
“系统 → 信息集成”读取 Provider/Offer/Connection 的 freshness-qualified 投影，不编码供应商品牌。

Cockpit 不提供绑定特定 Agent 的聊天 relay。外部 Agent 从自己的客户端主动调用 OC MCP/HTTP；模型、Session、
transcript、MCP 与凭据都留在 Agent。工作台的「运行中心」展示 OC 拥有的 Attempt/Binding/Observation，
「执行现场」可由浏览器直连可选 Omnigent origin，用于 Session、terminal 和 files；这不使 Omnigent 成为
Core Agent Runtime。

Message 只携带 typed owner refs。外部 Agent主动打开 `message` Role，再按 ref 打开所需业务域；Runtime Center
不把 Message 翻译成供应商 Session，OC 也不创建或继续任何 native conversation。

「系统」包含「接入与权限 / 信息集成 / 健康 / 基础设施」四个二级页。“接入与权限”管理机器、普通 Code
Agent、程序凭据、成员与权限；“信息集成”展示常驻 Provider 的 Offer 与 Connection。两者不合并成一张
列表，因为前者是 OC 的安全准入边界，后者是常驻执行宿主的能力和外部连接目录。Team external MCP 与
agentgateway 仍只在既有外部工具页出现。

「接入与权限」中的“外部工具”读取 `/api/system/external-tools`，展示 binding、Role ref、稳定 route、声明/观测
工具数、ready/degraded/unavailable/contract-drift 和最近成功。它是 Team binding 与 Runtime observation 的
只读投影，不是 Team Resource、Machine 或修复控制台；手动刷新只重读状态。机器页面继续回答基础设施身份，
Team 页面继续回答业务责任，两者不会因同一次 Windows 操作而合并。

“成员与权限”消费 `/v1/account/access`、成员角色/Capability 与 Project Membership API，支持邀请、状态、
Tenant Role、能力覆盖和 Project role。它仍位于既有“系统”Tab，不增加新的一级导航，也不改变“空间”、
“知识”或 Message 的产品含义；按钮可见性只是体验，后端对 direct API 重新裁决。

Agent 请求由 OC App 认证 principal；业务对象写入权威仍属 OC App。Cockpit 不建立 Agent、model、toolset
或 workspace，完整 Agent 能力不等于复制业务 [authority](../glossary.md#authority)。

Panel 的 `/api/resident/*` 兼容读面只做 DTO 白名单、跨 Provider 页面组合和 ref 校验；Agent-reported Provider
只显示宿主通过 OC MCP 记账的 freshness-qualified 事实。页面不扫描 Agent Home 或供应商组件库存。

Cockpit Next 是 `oc.enjoyapier.cloud` 上唯一 Web 产品。其他 Web 实现不作为故障逃生、未支持
Surface fallback 或回滚目标；发布回滚只在 Next 的不可变 revision 之间移动原子指针。

共享工作面：[controller](../../../cockpit/workspace/src/app/workspace/useWorkspaceController.ts)、
[route lifecycle](../../../cockpit/workspace/src/app/workspace/workspace-route.tsx)、
[surface dispatch](../../../cockpit/workspace/src/app/workspace/SurfaceWorkspace.tsx)、
[desktop shell](../../../cockpit/desktop/src/app/shell/DesktopWorkspaceShell.tsx)。
代码锚点：`cockpit/panel/src/server.ts:1`、`cockpit/panel/src/messages.ts:1`、
`cockpit/workspace/src/query/api-client.ts:1`、`cockpit/workspace/src/query/message.api.ts:1`、
`cockpit/workspace/src/surfaces/agent/automation-surface.tsx:1`、
`cockpit/workspace/src/surfaces/system/information-connections.tsx:1`、
`cockpit/workspace/src/surfaces/workbench/center-surface.tsx:1`、
`cockpit/workspace/src/surfaces/operations/architecture-surface.tsx:1`、
`cockpit/workspace/src/surfaces/operations/team-panorama.tsx:1`、
`cockpit/workspace/src/surfaces/operations/team-surface.tsx:1`、`cockpit/panel/src/role-map.ts:1`。
