---
doc: design
title: "Cockpit 人类界面"
status: current
summary: "Cockpit 通过 Gateway、Panel、Web 三层把 OC App 查询组装成 exception-first Snapshot，并把动作路由回显式 HTTP；它不拥有业务状态。"
canon_ref: interfaces
last_reconciled: "2026-08-26"
owns: [cockpit]
---

# Cockpit 人类界面

术语索引：[owner Module](../glossary.md#owner-module)、[principal](../glossary.md#principal)。

Cockpit 是给人的接收者[投影](../glossary.md#projection)，由三层组成：Gateway 做浏览器准入和反向代理；
Panel 调用 OC App Human HTTP 并组装 view model；Web 渲染页面和交互。浏览器不直连 OC App，也不持
业务 credential。

## 1. Snapshot

Panel 并行查询 goals、projects、work、team、activity、infra、memory、schedule 等显式 HTTP 资源，
组装统一 Snapshot。每个数据源 fail-soft：一个域不可用时保留其他域，并在对应 section 标明 unavailable，
不能用空数组冒充“没有问题”。短时 cache 按 principal 分区，cache 只提升读取体验。

## 2. 页面与语义

Web 以首页决策队列、目标、项目、工作、运行、团队、知识和基础设施等页面呈现同一 Snapshot 的切片。
`cockpit/contract` 定义前后端共享 TypeScript wire contract；semantic catalog 提供页面和概念导航，
不成为 OC App 的业务 schema。

## 3. 写动作

按钮和 command palette 生成受控 action，Panel 将其映射到具体 Human HTTP route。高影响动作需要明确
用户意图和后端业务审批；隐藏按钮、前端 role 或 optimistic UI 都不能替代 owner Module 授权。写后
重新查询投影，而不是把前端本地对象当成提交结果。

## 4. Agent 对话

Cockpit 的 Agent 面是可观察中继：由 OC App Agent Run/Conversation 能力持状态，Web 展示消息、批准、
澄清和取消。Panel 不实现第二个 planner 或业务 orchestrator。

代码锚点：`cockpit/gateway/src/server.ts:1`、`cockpit/panel/src/server.ts:1`、
`cockpit/panel/src/snapshot/assemble.ts:1`、`cockpit/contract/snapshot.ts:1`、
`cockpit/web/src/App.tsx:1`。
