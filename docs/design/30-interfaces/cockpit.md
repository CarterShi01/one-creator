---
doc: design
title: "Cockpit 人类界面"
status: current
summary: "Cockpit 业务页经 Panel 查询 OC App；Runtime Workbench 由浏览器直连 Omnigent origin。Panel 不代理运行流量，也不拥有任一侧状态。"
canon_ref: interfaces
last_reconciled: "2026-08-30"
owns: [cockpit]
---

# Cockpit 人类界面

术语索引：[owner Module](../glossary.md#owner-module)、[principal](../glossary.md#principal)、[Domain](../glossary.md#domain)。

业务调用链是 `Browser → Nginx → Panel/BFF → tailscale-panel → OC App :8932`。
Account Session 的 Bearer credential 由 Panel 逐请求转发；OC App 做认证、ACL、业务规则、CAS、幂等和审计，
Panel 只做输入收窄、页面组合、构造式字段白名单、路径脱敏和上游错误翻译。浏览器不直连 OC App。

Runtime 调用链独立为 `Browser → runtime HTTPS origin → Omnigent Server`。Workbench iframe 和“独立打开”
复用上游响应式 Web UI；terminal/chat/files/Session API、WebSocket 与 SSE 不经过 Panel 或 OC App。
Omnigent 的 HttpOnly session/ACL 负责运行面身份；构建参数、URL query 与 localStorage 都不携带 bearer。
生产使用与 Cockpit 同 registrable site 的 HTTPS sibling，首次登录循环时在顶层完成登录。

## 1. 页面查询

Shell 只读取 `/api/me`。各路由独立查询：今日 `/api/overview`，工作 `/api/work`，Project Task
`/api/projects/:slug/tasks`，空间 `/api/space`，其余页面使用各自资源 API。
正文、Card 子图、日志和运行输出仅在用户打开详情时读取。Panel 没有全局读模型接口、跨请求数据缓存、
双读或静态同步回退；一个页面失败不阻塞 Shell 和其他页面。

`/api/overview` 是唯一允许跨少量领域组合的首屏接口，只回答当前主线、待决策和活跃工作；它不返回全站
Project、Team、Infra、Knowledge 等库存。响应中的 `assembled_at` 只表示本次请求的组合时间，不承诺跨
来源原子一致性。列表使用批量摘要避免 N+1，详情使用单资源查询。

「系统与设置 → 图谱」读取 `/api/system/role-map`。Panel 只校验并返回构建期生成、带 digest 的
[Contexture](../glossary.md#contexture) 双 MCP [Role](../glossary.md#role) 图谱，不临时扫描源码或访问业务
Provider。页面先切换 Runtime/Architecture 命令面，再用可搜索、可展开的树选择节点；详情按需显示职责、
边界、source contract、子 Role、Skill 与 Tool。Architecture Tool 统一标成“结构事实”，不能从页面执行。

Panel 不发布本地概念目录，也不做关键词语义检索或 prompt 拼装。系统结构上下文以双 MCP Role 图谱为
唯一静态投影；当前业务事实和正文由 Agent Relay 在 principal/project scope 授权后从 owner Module 按需
读取。两者不复制彼此，也不把历史设计卡烘进 Panel 镜像。

## 2. 前端状态

Web 使用 TanStack Query，以资源身份构造 query key。路由拥有 loading/empty/partial/unavailable/error
边界；写后只失效受影响的 query。导航、弹层和筛选可保留在本地或 URL 中，业务对象不复制到全局 store。

## 3. 写动作与 Agent

按钮和 command palette 生成闭集 action，Panel 映射到 OC App Human HTTP。前端隐藏按钮或 role 判断不
是授权；最终裁决始终在 OC App。写成功后重新查询受影响资源，不在浏览器模拟业务状态。

Cockpit 的 Agent 面是可观察中继：由 OC App Agent Run/Conversation 能力持状态，Web 展示消息、批准、
澄清和取消。Panel 不实现第二个 planner 或业务 orchestrator，`oc-cockpit` 也不是
Team profile。OC App 固定将该入口交给唯一常驻 `hermes-agent`，与 Hermes WebUI 共用
Provider Home、SOUL、记忆、会话与完整工具面（shell/文件/委派/cron/OC App）。

Panel 仅能发消息、session id 和闭集目标 ref，不能指定 profile/model/provider/toolsets。
OC App 先完成 principal/project scope 授权，再把目标编译为 server-side run instructions；
`project://<slug>` 同时对齐 resident workspace `/workspace/<slug>`。业务真相和写入权威仍属
OC App，完整 agent 能力不等于复制业务 [authority](../glossary.md#authority)。

代码锚点：`cockpit/panel/src/server.ts:1`、`cockpit/panel/src/experience/assemble.ts:1`、
`cockpit/web/src/query/experience.ts:1`、`cockpit/web/src/components/RuntimeWorkbench.tsx:1`、
`cockpit/web/src/components/RoleMapDomain.tsx:1`、`cockpit/panel/src/role-map.ts:1`。
