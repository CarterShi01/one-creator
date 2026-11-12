---
doc: design
title: "运行时架构"
status: current
summary: "OC App 持有业务与租约，原生实例监督服务进程；独立 Autopilot 在 Agent 机器轮询租约并驱动本机会话。"
canon: runtime
last_reconciled: "2026-11-12"
owns: [runtime]
acceptance_questions:
  - "OC App、原生监督器、Autopilot 和外部 Agent 分别拥有什么？"
  - "automatic Task 从 Ready 到完成经过哪些调用？"
  - "Project、执行 Workspace 和任务正文怎样分开？"
  - "Agent 等人、暂停、停止和崩溃时怎样处理租约？"
  - "后台 Worker、上报记录和本机会话控制怎样区分？"
---

# 运行时架构

术语：[Host](../glossary.md#host)、[Role](../glossary.md#role)、
[authority](../glossary.md#authority)、[Object DB](../glossary.md#object-db)、
[Task Context](../glossary.md#task-context)、[Task Lease](../glossary.md#task-lease)、
[principal](../glossary.md#principal)、[Module API](../glossary.md#module-api)、
[Task DAG](../glossary.md#task-dag)。

## 1. 进程与事实边界

| 组件 | 当前职责 | 不拥有 |
|---|---|---|
| OC App Service Host | `/mcp`、Human `/v1`、原生 Web 静态入口、认证与派发清扫线程 | 供应商主聊天、模型账号、终端和 Agent 安装 |
| Work | Task、依赖、分配、独占租约、控制指令、时间线、Agent presence | 供应商会话数据库 |
| 原生 supervisor | 启停、健康等待、日志和服务进程重启 | Task 业务判定 |
| 独立 OC Autopilot | 本机配置、机器/并发槽、任务轮询、定时创建任务、会话轮次与重启 | 另一张 Task DAG、代替 Agent 提交验收 |
| 本机 Omnigent / 供应商 Agent | 会话、harness、模型登录、实际命令执行 | OC 业务状态最终判定 |
| Resident | Provider、自动化与连接的上报账和新鲜度 | 托管所有 Provider 的调度时钟 |

原生本机 placement 只有 `oc-app` 服务进程，默认回环端口 `8787`，正文为 local content。
Linux 公网 placement 增加 Caddy `edge`，业务进程仍只监听回环。
仓库内部 core compose 还声明独立 Architecture、通知/用量等组件，不等于每个用户实例都运行它们。
Architecture 只披露结构，不是业务运行时指挥进程。部署细节见
[实例部署](../50-delivery/instance-deployment.md)。

## 2. 从任务到会话

automatic Task 需要 ready、材料已提交，以及可派发分配或 `no_team_required`。
Agent 经 `work/claim/next-task` 领取一次性租约令牌和执行描述，再进入描述指定的执行入口读取正文、
发布证据、汇报进展，最后调用 `submit-task`。正文从内容接口按需读，不塞进租约表。
Task 可以关联 Project，也可以没有 Project；后者受全局派发控制，不虚构一个默认 Project。

使用 Autopilot 时，它先确认本机引擎 ready，登记机器与 Agent，轮询 `next-task`，
为适配的 unattended Task 建会话并附上本次 MCP 连接。它通过 `check-lease` 续租和读取控制，
会话未提交即结束时可继续下一轮；卡住或失败时按本机上限重启或交回。完成仍由 Agent 提交给 Work，
不是 Autopilot 看到会话 idle 就标为完成。

## 3. Project 与执行 Workspace

Project 是业务关联和访问边界；Workspace 是某机器明确上报的执行目录及其指纹。
目录可以未绑定 Project；一次观察不等于验证。Project Binding 回执证明同机器/根之后，
Project 才能选择固定执行路由。新观察不会悄悄切换现有路由。
当前 Workspace schema 要求规范化的 `/` 绝对路径，不能推断支持 Windows 盘符路径。

Autopilot 的 Project→本机文件夹、Agent allowlist、并发和 `full_access` 来自本机配置；
OC 不能通过任务正文重配这些设置。工作目录、供应商 Home、实例 Storage 和账户不是同一个根。

## 4. 人工控制与故障

`ask-human` 将租约置为 `waiting_human`；回答使其恢复，答案由持有者读取。
暂停/改方向是待消费指令，停止会关闭租约；无独立驱动的 Agent 只能在下次调用时获知，
不能声称服务端能即时杀掉任意供应商进程。Autopilot 轮询控制并调用本机引擎停止/继续会话，
但同样不是同步硬实时保证。

租约到期会回收并可重新派发，达到配置次数则阻塞。租约与 Task 的跨存储更新保留 pending
give-back，后续调用/清扫补齐，不承诺单个跨介质事务。默认规则见
[领取、租约与唤醒](task-automation-runtime.md)；可选后台入口见
[进程与集成](integrations.md)。

## 5. 证据入口

- `oc_app/hosts/service/main.py:1`、`oc_app/hosts/service/application.py:1`。
- `deployment/native/services.py:1`、`deployment/native/supervisor.py:1`。
- `oc_app/modules/work/application/leases.py:1`、`oc_app/modules/work/policies/task_lease.py:1`。
- `autopilot/oc_autopilot/driver.py:1`、`autopilot/oc_autopilot/config.py:1`。
- `oc_app/modules/project/domain/workspace.py:1`、
  `oc_app/modules/project/application/workspace.py:1`。
