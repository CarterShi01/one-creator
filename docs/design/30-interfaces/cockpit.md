---
doc: design
title: "Cockpit 人类界面"
status: current
summary: "客户端是完整前端主入口，Web 是兼容适配；两者复用 Workspace 内核、独立发布，直接调用 OC App 唯一的人类 API `/v1`。"
canon_ref: interfaces
last_reconciled: "2026-11-08"
owns: [cockpit]
---

# Cockpit 人类界面

术语索引：[Task DAG](../glossary.md#task-dag)、[Root Task](../glossary.md#root-task)、[owner Module](../glossary.md#owner-module)、
[principal](../glossary.md#principal)、[Domain](../glossary.md#domain)、[Hand](../glossary.md#hand)、
[Capability](../glossary.md#capability)、[Adapter](../glossary.md#adapter)、[canon](../glossary.md#canon)、[Host](../glossary.md#host)。

服务端只有一套面向人的 API：OC App（`:8932`）的 `/v1`。网页版调用链是 `Browser → Edge(Nginx) /v1/ → OC App`，
浏览器以 HttpOnly、`SameSite=Lax` 的 `oc_session` cookie（Account 签发的 `oc1.` 会话）认证；客户端调用链是
`Renderer → window.oc.api → Electron 主进程 → https://<OC origin>/v1`，主进程附加本设备的 `app_session` 凭证。
OC App 做认证、ACL、业务规则、CAS、幂等和审计；cookie 认证的修改类请求还必须带允许的同源 `Origin` 或
`Sec-Fetch-Site: same-origin`，否则在路由前被拒绝。原 Node Panel/BFF 已删除：它做的页面组合、字段白名单与 DTO
整形改由浏览器内的视图层 `frontend/workspace/src/query/views/` 完成，只调用 `/v1` 并整形，不承担授权判断。

工作台的「执行现场」调用链独立为 `Browser → runtime HTTPS origin → Omnigent Server`。执行现场 iframe 和“独立打开”
复用上游响应式 Web UI；terminal/chat/files/Session API、WebSocket 与 SSE 不经过 OC App。
Omnigent 的 HttpOnly session/ACL 负责运行面身份；构建参数、URL query 与 localStorage 都不携带 bearer。
生产使用与 Cockpit 同 registrable site 的 HTTPS sibling，首次登录循环时在顶层完成登录。

客户端前端位于 `frontend/client`，是完整功能与交互设计的主入口；`frontend/web` 保留
Web/mobile/Account/setup 适配，可采用滞后的已发布产物。两者从 `frontend/workspace` 复用路由、
导航、主体/组件判定、Query/Mutation、视图层与实体工作面，不复制业务状态；纯合同归 `frontend/contract`，
纯 TS 路由与 surface 清单归 `frontend/frontend-core`；每个 surface 声明 desktop/web/mobile 可用性，不支持的端显示“请在客户端中使用”。
共享内核不得反向 import 平台入口，客户端与 Web 互不 import。
桌面使用一条完整业务侧栏、左下账户和注册路由跳转面板；默认只展开当前或正在预览的分类。
侧栏能显示相同二级导航时，正文不重复；侧栏/分支收起后正文保留切换入口。对象分区与分区视角始终保留。
项目目录从当前路径旁按需打开：宽工作区可显示 240px 目录，窄工作区采用原生 HTML dialog，
选择/关闭后恢复焦点，不丢目录搜索、树、对象页面或直接链接。原生 48px 标题栏保留系统窗口控件、
完整应用菜单、历史操作和右上当前主 OC 地址/角色/可达性；产品路径栏为 40px。
连接态只记录所选主脑地址并检查可达性，不申请机器 workload credential、不检查 WSL/Agent/Host。
整个客户端界面随安装包发布，从 `oc-app://workspace` 加载，不再嵌入远程页面；页面没有 Node，只经 preload 的
`window.oc` 窄桥（api.request、auth、server 控制、openAccount、openExternal、selectFile、openMenu）请求主进程，
设备凭证封存在系统钥匙串，页面永远看不到。连接页 `/connect` 承担设为主/连接已有 OC、首个 Owner 认领、登录、
启停本机服务端、Agent 接入指引与卸载准备；`contextoctopus://connect?origin=` 可预填连接。账户管理与 Workbench
都用系统浏览器打开（官网 `/account` 与 Workbench 地址）。
Agent 安装与执行接入由目标机器 Agent 主动执行 `/setup` 指引，桌面不提供扫描/注册/启用执行按钮。
连接页与业务工作面是同一应用的不同路由，显示业务工作面时不再同时占据第二条 240px 安装侧栏。
官方账户“打开 Workspace”只跳转到实例的 `/v1/auth/start`，由实例经签名身份交接自行建立会话。
手机/浏览器 Web Push 接入面不在桌面展示，桌面不冒充已有原生通知能力；Message 查询和业务处置仍然共用。

客户端与 Web 分别构建、分别发布：Web 由服务端 Edge 在 `/cockpit` 提供；客户端界面只随安装包发布，服务端不再提供
`/cockpit?surface=desktop` 或 `/_oc_desktop/`，只回答数据请求。客户端连接后读取 `/v1/server-info` 的 `api_contract`
做版本兼容检查，不兼容时提示升级而不是进入工作区。
完整功能盘点与交互规则见[客户端优先设计](../../briefs/oc-client-first-interaction-design.md)。

## 1. 页面查询

Shell 只读取 `/v1/me`。各路由独立查询：今日由视图层 `overviewPage` 组合，全局或 Project Task 看板读
`/v1/work/board`，Task DAG `/v1/work/dag`，Task 历史记录 `/v1/work/records`，空间由 `spacePage` 组合，其余页面使用各自资源 API。
全局与 Project 看板都按状态列发出有界查询，后者只增加 Project filter；单 Task 可由
`/v1/work/task?project=&task_id=` 直接恢复，不需要先下载整列。
正文、Task DAG、日志和运行输出仅在用户打开详情时读取。视图层没有全局读模型接口、跨请求数据缓存、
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

今日概览（`overviewPage`）是唯一允许跨少量领域组合的首屏视图，只回答当前主线、待决策和活跃工作；它不返回全站
Project、Team、Infra、Knowledge 等库存。响应中的 `assembled_at` 只表示本次请求的组合时间，不承诺跨
来源原子一致性。列表使用批量摘要避免 N+1，详情使用单资源查询。

「系统与设置 → 系统架构」读取 `/v1/system/role-map`。OC App 返回构建期生成、带 digest 的
`oc_app/architecture/mcp-role-map.v2.json`（managed graph 开启时以 graph 实际服务的 Runtime surface 替换 Runtime 部分），即
[Contexture](../glossary.md#contexture) 双 MCP [Role](../glossary.md#role) 图谱，不临时扫描源码或访问业务
Provider。页面先切换 Runtime/Architecture 命令面，再用可搜索、可展开的树选择节点；详情按需显示职责、
边界、source contract、子 Role、Skill 与 Tool。Architecture Tool 统一标成“结构事实”，不能从页面执行。

Team 页面以「能力全景」承载 Role、资源目录与复用关系：**static 模式**以 offline Runtime Role Map 的 Team
子树为归属骨架，展示 Team → Role → Skill/Tool，并把同名 Skill/Tool 聚合为共享节点；聚合只服务人类
理解，详情仍保留全部真实 ref。搜索、Role/Skill/Tool 分层、平移缩放和键盘节点索引共同支持从全景下钻；
点击节点显示说明、程序、执行边界、依赖和所有消费 Role。业务 Team Portal 只补充 Hand、division、草案
与健康事实。一级子页固定为「能力全景 / 构建 / 审核 / 运行」：全景回答当前 Team 是什么；构建接收
已审证据并发起 stage-only 优化；审核合并 Provider candidate、`/learn` drafts 与结构体检；运行管理
Provider 状态、原生 cron routine 和统一 RunReceipt。日/周任务不另建一级 Tab，因为频率是运行方式，
不是新的 Team 对象。

**本地 opt-in managed 候选**改为 `OC GET /v1/team/tree → 视图层 teamTree →
oc.team-tree/2 → Web Team directory`，不拼接构建期 Role Map 与 managed roster。OC producer 在真实
`AcceptedTeamCatalog.request` pin 内，先通过现有 Team domain read，再从同一 accepted plan 构造授权
过滤的 summary NodeCatalog 和 roster，响应仍经 worker transfer、current credential/routing 与 Core
exit fence。`one-creator:team` 的 typed root marker 由实际编译 Index 中的 Team 实例捕获并进入 accepted
声明；root/ref 不按 `team` 名称推断。旧 accepted 声明缺少 marker、未授权 root、缺失祖先或部分 Profile
subtree 都显式拒绝，不能用静态图或空 roster 伪造成功。没有配置 trusted managed context 的默认 OC
返回经 Team read 授权的 static source marker，视图层据此用 `/v1/system/role-map` 与 `/v1/team/roster` 组合
`oc.team-tree/1`；旧后端没有 source endpoint（404）时明确拒绝，404 本身不证明 static authority。即便明确 static，任何含 `graph_version` 的 roster 都不能与 offline artifact 合成。

`/2` 保留 graph/node/revision/generation、returned ref、Skill IDs 和独立业务 Profile ID；角色改名只改变
display label。浏览器视图层校验重复 IDs、完整树、counts/member/parent、Profile/Skill/ref 与同代约束。
View digest 只标识当前 actor/authority revision 的**可见、脱敏响应**，不是全局 Graph version、签名或
permission；隐藏节点不进入 counts、uses/dependents 或 digest。graph/node/revision/generation 是经
Team read 授权的版本 metadata，definition/manifest 全局 digest 仍属于 owner Profile API 的受权字段，
不出现在这个 human DTO。视图层验证上游 digest 后仅脱敏展示文字，保留所有身份/ref，并重算可见 digest。
metadata-only catalog 不携带 instruction material 或可执行 Tool 合同，managed Profile 显示不可分配：
尚未签收 installed worker capabilities，不能把目录可见性变成执行授权。

Web 身份与计数来自同一 `/2` snapshot，不使用另一个 Portal 请求中的旧 roster、MCP/resource consumer
列表补全 accepted 结构；草案/健康仍是明确标注的独立治理读取。同名成员聚合只是 presentation，真实 ref
全部保留；路由以 graph + stable node ID 定位 Role，成员用 backend returned generation ref。旧 version
链接若不属于新读取得到的当前授权代则明确拒绝，不按名字改指向。请求内旧 pin 可保留旧材料，但每次新 GET
读取新的 accepted 代。managed HTTP 不返回 304，OC App 响应 no-store，Team query
`staleTime=0/gcTime=0`；拒绝时清掉旧 Team data，401/403 或 actor 漂移在该 rejection settle 后清除
其他业务 data：inactive query 移除，active query 保留 observer 并 reset/refetch 当前 owner，不能删除
active 父 query 把页面困在 pending。失败 Team query 不因 ancestor remount 自动重试，身份探针保留并
刷新。前端判断只是防错，最终权限仍由 OC 裁决。

该接线尚未宣称生产激活、部署签收或 worker adoption。以下 run2 门禁记录写于 Panel 删除前，其中 Node Panel
相关项已随 Panel 删除失效，对应校验现由视图层单测与 OC App 自测承担。Node/BFF、browser fixture、type/lint/build 与
不创建 Journal/SQL 的 projection unit gate 在本机执行；完整 native Journal/SQL、实际 OC + Node Panel
loopback 与 captured-wire browser gate 必须由 parent 执行
`docs/verification/devbox-team-cockpit-20261107-run2/run-parent-native.py`，写入新的独立 parent label，
不能用旧 HTTP receipt 或 synthetic wire 代签本轮 native journey。
run1 的 repository TMPDIR 全 gate 失败与中断证据保留，不作为 native 资格。run2 基于 `febf5a24`
master，要求 native local 的 7 producer tests、40 Graph、16 HTTP/executor、94 Panel、14 web script +
19 core、96 UI 和 captured-wire browser；部署豁免不覆盖这些本地验证。集成浏览器的显式 fixture 已确认
改名 Role、稳定 Profile、new Skill、精确 ref、键盘与旧代拒绝，但不代签完整 browser suite 或授权 journey。

Team Ops 写动作由前端直接调用 OC App Human HTTP，与 Agent Contexture Tool 调用相同的
[Application](../glossary.md#application) `TeamOpsApplication`。界面必须明确展示 Provider 权限上限、`adopt` 是否暴露与 scheduler availability；
部署环境没有系统 cron 时禁用创建/恢复，不能用前端假状态代替 Provider 的真实调度结果。

前端不发布本地概念目录，也不做关键词语义检索或 prompt 拼装。系统结构上下文以双 MCP Role 图谱为
唯一静态投影；当前业务事实和正文由各 owner Module 在 principal/project scope 授权后按需读取。
两者不复制彼此，也不把历史设计卡烘进前端产物。

## 2. 前端状态

Web 使用 TanStack Query，以资源身份构造 query key。路由拥有 loading/empty/partial/unavailable/error
边界；写后只失效受影响的 query。导航、弹层和筛选可保留在本地或 URL 中，业务对象不复制到全局 store。
principal、permission revision 或 access revision 变化时 Desktop/Phone 清空除身份探针外的全部 query；
logout/401 同样清理，前端不跨请求缓存 Account self 授权投影。

## 3. 写动作与 Agent

按钮和 command palette 生成闭集 action，前端直接映射到 OC App Human HTTP。前端隐藏按钮或 role 判断不
是授权；最终裁决始终在 OC App。写成功后重新查询受影响资源，不在浏览器模拟业务状态。

一级“消息”直接 Pull `/v1/messages`（视图层整形）；PC 与 Phone 共用 `frontend/contract/message.ts` 的 canonical DTO。
前端不在概览读取中扫描 Runtime Center、Task 列、Operations 或 Notebook 猜消息，Account 也不保存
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

「接入与权限」中的“外部工具”读取 `/v1/system/external-tools`，展示 binding、Role ref、稳定 route、声明/观测
工具数、ready/degraded/unavailable/contract-drift 和最近成功。它是 Team binding 与 Runtime observation 的
只读投影，不是 Team Resource、Machine 或修复控制台；手动刷新只重读状态。机器页面继续回答基础设施身份，
Team 页面继续回答业务责任，两者不会因同一次 Windows 操作而合并。

“成员与权限”消费 `/v1/account/access`、成员角色/Capability 与 Project Membership API，支持邀请、状态、
Tenant Role、能力覆盖和 Project role。它仍位于既有“系统”Tab，不增加新的一级导航，也不改变“空间”、
“知识”或 Message 的产品含义；按钮可见性只是体验，后端对 direct API 重新裁决。

Agent 请求由 OC App 认证 principal；业务对象写入权威仍属 OC App。Cockpit 不建立 Agent、model、toolset
或 workspace，完整 Agent 能力不等于复制业务 [authority](../glossary.md#authority)。

视图层对 `/v1/resident/*` 的读取只做 DTO 白名单、跨 Provider 页面组合和 ref 校验；Agent-reported Provider
只显示宿主通过 OC MCP 记账的 freshness-qualified 事实。页面不扫描 Agent Home 或供应商组件库存。

Cockpit Next 是 `oc.enjoyapier.cloud` 上唯一 Web 产品。其他 Web 实现不作为故障逃生、未支持
Surface fallback 或回滚目标；发布回滚只在 Next 的不可变 revision 之间移动原子指针。

共享工作面：[controller](../../../frontend/workspace/src/app/workspace/useWorkspaceController.ts)、
[route lifecycle](../../../frontend/workspace/src/app/workspace/workspace-route.tsx)、
[surface dispatch](../../../frontend/workspace/src/app/workspace/SurfaceWorkspace.tsx)、
[desktop shell](../../../frontend/client/src/app/shell/DesktopWorkspaceShell.tsx)。
代码锚点：`oc_app/http_api/session/application.py:1`、`oc_app/platform/http/browser.py:1`、
`frontend/workspace/src/query/views/routes.ts:1`、`frontend/workspace/src/query/views/messages.ts:1`、
`frontend/workspace/src/query/api-client.ts:1`、`frontend/workspace/src/query/message.api.ts:1`、
`frontend/workspace/src/surfaces/agent/automation-surface.tsx:1`、
`frontend/workspace/src/surfaces/system/information-connections.tsx:1`、
`frontend/workspace/src/surfaces/workbench/center-surface.tsx:1`、
`frontend/workspace/src/surfaces/operations/architecture-surface.tsx:1`、
`frontend/workspace/src/surfaces/operations/team-panorama.tsx:1`、
`frontend/workspace/src/surfaces/operations/team-surface.tsx:1`、`oc_app/http_api/server_info.py:1`、
`frontend/client/host/lib/api-proxy.cjs:1`。
