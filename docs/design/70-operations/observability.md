---
doc: design
title: "可观测性与故障诊断"
status: current
summary: "存活、依赖健康、Agent 可达性、业务状态和验证收据各自独立；页面查询保留 unknown/unavailable，不把缺信号解释为正常。"
canon_ref: operations
last_reconciled: "2026-11-10"
owns: [observability]
---

# 可观测性与故障诊断

术语索引：[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、[Telemetry](../glossary.md#telemetry)、[owner Module](../glossary.md#owner-module)、[authority](../glossary.md#authority)。

## 1. 信号分层

| 信号 | 回答 | 来源 |
|---|---|---|
| liveness | 进程能否响应 | `/health/live`、容器 healthcheck |
| dependency health | Storage/Provider/服务是否可用 | Doctor 与安全 receipt |
| Agent 可达性 | 某个 Agent 多久能响应「有任务可领」 | Work `dispatch-status`（`GET /v1/work/dispatch`）的 Agent 段 |
| 执行进展 | 某个 Task 由谁持有、最近一次汇报、是否在等人 | Work `task-lease`（`GET /v1/work/lease`） |
| business state | Work Task、Project 当前状态 | owner Module / 外部 authority |
| verification receipt | 某档合同测试是否通过 | verification/e2e report |
| external tool binding | 外部 MCP 声明、session 与合同是否一致 | Team McpBinding + AgentGatewayChannel registry |

这些信号不能互相推出。服务 live 不表示依赖可用；Agent 显示随叫随到不表示它会领到某个 Task；租约 active
只表示持有者按时汇报，Task 是否完成仍以 Work 状态为准。

## 2. unknown、freshness 与页面隔离

缺行、过期或 Provider 不可达必须保留 unknown/unavailable；不能转成空列表或绿色。Agent 的进程与会话
状态 OC 看不到，可达性只来自 Agent 自己的调用与探测响应；health receipt 携带生成时间。前端视图层在每次页面读取内记录各上游来源
状态；某一来源失败只使对应 section 降级，不写入跨请求缓存，也不把旧值冒充当前值。

## 3. 请求路径与诊断路径

请求路径只读轻量状态或预先刷新的 receipt，不递归扫目录、不启动容器命令、不跑全量验证。Doctor 在
显式运维路径执行重探针，产出明细并以非零退出表示失败。修复是另一步，便于保留故障证据。

诊断 Cockpit 时按链路逐层探测 `/health/live`、`/v1/server-info`、`/v1/me` 和目标页面读取的 `/v1` 接口；整包数据接口不属于当前合同。

Contexture Disclosure 只包含当前稳定的产品 Role。健康、版本、连接、队列深度、实例列表和业务指标
不是通用 Node 字段，由 owner Module、provider 接口、Doctor 或专业监控给出。Architecture 面只披露
静态结构，不提供 live 查询。

External Tool 状态是只读内存投影，不落新表：`declared`、`warming`、`ready`、`degraded`、`unavailable`、
`contract-drift`。`GET /v1/system/external-tools` 将 Team 声明、运行观测和 agentgateway deployed-unit ref 组合；
前端直接读取该接口。错误先清洗 Authorization/Bearer/token，页面不展示参数或 secret。
声明工具数与观测工具数分开；不可达不是 0 个工具，合同漂移不是普通网络失败。

Operations 图把 `github-mcp` 落到 core 的官方 HTTP provider，把 `cointent` 落到 Beijing 公网 leaf，
把 a-browser/a-win/a-cu 分别落到三条 Windows socat bridge；`host.docker.internal` 只是容器访问宿主
bridge 的地址，不是一个无主外部服务。
External Tools 可以因此区分“静态合同已声明”和“本次启动因 credential/leaf 不可达而 unavailable”。

Contexture Runtime 在披露链路之外自动记录最小 Node 使用统计：Role/Skill 进入次数、Tool 调用次数、
错误次数和最后使用时间。上报失败不得改变业务调用结果，统计也不能反向影响 Agent 路由；当前没有
公开的通用 Telemetry Tool。

代码锚点：`oc_app/hosts/service/health.py:1`、`oc_app/modules/work/policies/task_lease.py:1`、
`ops/observe/doctor.py:171`、`ops/observe/infra_view.py:1`、
`frontend/workspace/src/query/views/assemble.ts:1`、`storage/health.py:1`。
