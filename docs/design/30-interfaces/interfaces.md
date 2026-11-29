---
doc: design
title: "入站协议与交互边界"
status: current
summary: "Runtime MCP 与 Human HTTP 进入同一业务公开面，独立 Architecture MCP 只披露结构，客户端与动作目录不拥有业务执行权威。"
canon: interfaces
last_reconciled: "2026-11-12"
acceptance_questions:
  - "人和 Agent 各通过哪个协议进入业务用例？"
  - "Runtime 与 Architecture 的工具面为何不同？"
  - "动作按钮是否会让服务端运行 Agent？"
  - "领取合同和普通任务编辑有何不同？"
  - "哪些入口需要独立的凭据与公开路径门禁？"
---

# 入站协议与交互边界

术语索引：[Project](../glossary.md#project)。

[Contexture](../glossary.md#contexture) 负责能力协议；
协议是 [Application](../glossary.md#application) 的入站适配器，
不是新的 [authority](../glossary.md#authority)。
所有业务写入进入相应 [owner Module](../glossary.md#owner-module)，
不能因为接入方式不同建立第二套 Task、Project 或消息。

| 入口 | 接收者 | 当前合同 | 执行边界 |
|---|---|---|---|
| Runtime `/mcp` | Agent、执行 worker | 五个 Contexture gateway tools | 调用模块能力 |
| Human `/v1` | Cockpit / Client | 显式路由及专用控制器 | 调用同一模块公开面 |
| 独立 `/architecture/mcp` | 架构阅读 Agent | 三个披露 tools 与 Brain Prompt | 不执行 Runtime 业务 |
| `GET /v1/actions` | 动作按钮和短句客户端 | owner-local Action 元数据 | 只列目录 |
| Account / OAuth / setup | 人、安装器和 MCP 客户端 | 专用身份与安装合同 | 准入，不是任意业务代理 |

## 1. 相同业务，不同分辨率

HTTP 为人的页面提供组合查询与明确写操作；
MCP 的 [Role](../glossary.md#role)、[Skill](../glossary.md#skill) 和 Tool
让 Agent 逐步发现并执行所需能力。
二者都调用 [Module API](../glossary.md#module-api)，HTTP 不转成通用 Tool RPC。

资源动作如 `project/organize` 是所属模块内的 Skill；
短句交给用户自己的 Agent 打开，并非后端自动调用模型的命令。
Action 的同意要求、请求凭据、资源授权和租约持有是不同检查。

## 2. 执行与披露分开

Runtime 返回可执行业务树；Architecture 返回独立结构树。
Architecture 内出现 Runtime ref 只表示来源映射，
不会授予 invoke，也不让 Brain Prompt 成为常驻任务调度器。
完整生成树见 [双 MCP 图谱](mcp-role-map.md)，网关合同见 [MCP](mcp.md)。

Work 的 `work/claim` 返回租约、执行引用和控制指令；
编辑任务状态的 HTTP/MCP 操作不是租约 Token 的替代品。
独立 Autopilot worker 使用同一 Work 业务权威，但在自身执行环境驱动会话。

## 3. 可达不等于获权

[Host](../glossary.md#host) 处理传输准入，Account 处理凭据，
owner 用例执行当前 [principal](../glossary.md#principal) 的资源权限。
机器公开入口有路径闭集；匿名安装发现、[Hand](../glossary.md#hand) MCP、人类 Session、
Client Device 和 Architecture 凭据不能互换。
源码入口、已生成合同、通过测试、现场连接和发布资产分别提供不同层次证据。

## 代码证据

- `oc_app/hosts/service/application.py:1`：Runtime 与 HTTP 的挂载。
- `oc_app/http_api/application.py:1`：专用控制器与显式路由。
- `oc_app/http_api/routes.py:1`：动作目录和模块操作。
- `oc_app/hosts/architecture/service.py:1`：独立披露 Host。
- `oc_app/capabilities/actions.py:1`：按钮与过程的真实合同。
- `oc_app/capabilities/work/claim.py:1`：领取工具。
