---
doc: design
title: "交互、自动执行与外部 Agent"
status: current
summary: "三条入口共享 OC 业务边界，自动链路由 Kanboard、Prefect、Omnigent 分段负责。"
canon_ref: system
last_reconciled: "2026-11-06"
owns: [end-to-end-flows]
---

# 三条主线路

术语索引：[Root Task](../glossary.md#root-task)、[Task DAG](../glossary.md#task-dag)、
[Task Context](../glossary.md#task-context)、
[Hand](../glossary.md#hand)、[Host](../glossary.md#host)、[Role](../glossary.md#role)、
[authority](../glossary.md#authority)、[principal](../glossary.md#principal)。

## 交互式 Hand

人在 Omnigent Workbench 或任意外部 Agent 中工作；同一 Agent 可打开多个独立 Session，
也可把多个 Session 关联到同一 Task。Project/Resource、Team/Role、Notebook
等业务操作调用 OC App；Goal、Area 与长期 Memory 只是 Project 的 tag/content，不拥有另一条调用链。
Session、terminal、files 和 transcript 归 Omnigent。Hand 不是业务
authority。关联 Task 后，Agent 打开 Work 按 DAG 身份选择的 ordinary/root execution Role，先 list、再按需
read 专属上下文，并在完成前遵循该 Role 声明的 Publication。

## automatic Task

1. 人或 Agent 先预览 `root_key + tasks`，再把一件完整工作提交为 Kanboard 原生 Task DAG；Root 是最终
   集成与整体验收的唯一汇点，OC 不另存事项或成员关系。
2. OC 完整创建全部 Task、依赖和 brief 后才整批发布；Prefect dispatcher 只扫描依赖完成、状态为 ready、
   材料已发布的 automatic Task。
3. 一个 Prefect flow reserve 一条 Task/flow 引用，创建或恢复一条 Task/Session binding。
4. Omnigent Host 在选定 workspace 调用 Agent；Agent 按 execution descriptor 读取 Task Context，并通过
   Publication 发布 Task 结果；Prefect 轮询 sanitized Session 状态和 usage。
5. 上游 Task 的 `findings.md` 沿直接依赖编译到下游 `inherited.md`；elicitation 暂停 flow，失败把 Task 标
   blocked，只有交付物和验收证据齐全时才能标 done。

## 外部 Agent

常驻或按需 Agent 都从自身运行环境主动连接 OC。模型、Session、transcript、Workspace、MCP、Connector
与凭据归 Agent；OC 只认证 principal，披露被授权的 Role，保存业务事实、desired/observed state、lease、
command ack 与结果证据。低延迟通道也由 Agent 发起 long-poll/SSE/WebSocket，OC 不保存供应商 token 后反向调用。

共同不变量：跨系统只保存 opaque ref，失败关闭，cache/snapshot/日志不冒充 authority。

代码锚点：`oc_app/modules/work/application/service.py:1`、
`oc_app/modules/project/adapters/openviking_resources.py:1`、`hands/task_sessions/application.py:1`、
`automation/application.py:1`、`oc_app/modules/schedule/application/service.py:1`、
`oc_app/modules/resident/application/service.py:1`。
