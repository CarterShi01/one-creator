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

术语索引：[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、[Telemetry](../glossary.md#telemetry)、[owner Module](../glossary.md#owner-module)、[authority](../glossary.md#authority)、[Runner](../glossary.md#runner)、[WorkItem](../glossary.md#workitem)。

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

Contexture Disclosure 只包含当前稳定的产品 Role。健康、版本、连接、队列深度、实例列表和业务指标
不是通用 Node 字段，由 owner Module、provider 接口、Doctor 或专业监控给出。Architecture 查询面当前暂停。

Contexture Runtime 在披露链路之外自动记录最小 Node 使用统计：Role/Skill 进入次数、Tool 调用次数、
错误次数和最后使用时间。上报失败不得改变业务调用结果，统计也不能反向影响 Agent 路由；当前没有
公开的通用 Telemetry Tool。

代码锚点：`oc_app/hosts/service/health.py:1`、`oc_app/modules/activity/domain/observations.py:1`、
`ops/observe/doctor.py:171`、`ops/observe/infra_view.py:1`、
`cockpit/panel/src/experience/assemble.ts:1`、`storage/health.py:1`。
