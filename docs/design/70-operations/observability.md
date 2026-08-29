---
doc: design
title: "可观测性与故障诊断"
status: current
summary: "存活、依赖健康、席位在场、业务状态和验证收据各自独立；页面查询保留 unknown/unavailable，不把缺信号解释为正常。"
canon_ref: operations
last_reconciled: "2026-08-27"
owns: [observability]
---

# 可观测性与故障诊断

术语索引：[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、[owner Module](../glossary.md#owner-module)、[authority](../glossary.md#authority)、[Runner](../glossary.md#runner)、[WorkItem](../glossary.md#workitem)。

## 1. 信号分层

| 信号 | 回答 | 来源 |
|---|---|---|
| liveness | 进程能否响应 | `/health/live`、容器 healthcheck |
| dependency health | Storage/Provider/服务是否可用 | Doctor 与安全 receipt |
| presence | AgentNode 最近是否上报、是否有容量 | Activity heartbeat + TTL policy |
| workflow | flow attempt 是否运行/重试 | Prefect |
| business state | Card、WorkItem、Project 当前状态 | owner Module / 外部 authority |
| verification receipt | 某档合同测试是否通过 | verification/e2e report |

这些信号不能互相推出。服务 live 不表示依赖可用，Runner presence 不表示正在执行，Card complete 不表示
WorkItem 验收通过。

## 2. unknown、freshness 与页面隔离

缺行、过期或探针不可达必须保留 unknown/unavailable；不能转成空列表或绿色。Activity 使用 policy 中的
TTL 即时派生 fresh/schedulable；health receipt 携带生成时间。Panel 在每次页面请求内记录各上游来源
状态；某一来源失败只使对应 section 降级，不写入跨请求缓存，也不把旧值冒充当前值。

## 3. 请求路径与诊断路径

请求路径只读轻量状态或预先刷新的 receipt，不递归扫目录、不启动容器命令、不跑全量验证。Doctor 在
显式运维路径执行重探针，产出明细并以非零退出表示失败。修复是另一步，便于保留故障证据。

诊断 Cockpit 时按链路逐层探测 `/api/health`、`/api/me` 和目标页面 API；整包数据接口不属于当前合同。

Contexture 只有一套 Disclosure：业务和系统 Role 都沿同一编译图渐进打开。完整的 parent/members 与
uses/dependents 关系由 `architecture` Tool 显式查询，不自动混入普通 `open`。健康、版本、连接、队列
深度、实例列表和业务指标不是通用 Node 字段，由责任所有者的 read-only Tool 或专业监控给出。

Contexture Runtime 在披露链路之外自动记录最小 Node 使用统计：Role/Skill 进入次数、Tool 调用次数、
错误次数和最后使用时间。上报失败不得改变业务调用结果，统计也不能反向影响 Agent 路由。授权 Agent
确需查看时，通过 `operations/telemetry/node-usage` 这个普通 Tool 查询，而不是把统计混入每次 `open`。

代码锚点：`oc_app/hosts/service/health.py:1`、`oc_app/modules/activity/domain/observations.py:1`、
`ops/observe/doctor.py:171`、`ops/observe/infra_view.py:1`、
`cockpit/panel/src/experience/assemble.ts:1`、`storage/health.py:1`。
