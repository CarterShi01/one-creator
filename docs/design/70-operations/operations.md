---
doc: design
title: "运维架构"
status: current
summary: "每个系统责任由 Contexture Role 表达，Operations 只聚合跨域部署事实、健康回执和恢复流程。"
canon: operations
last_reconciled: "2026-08-29"
owns: [operations]
acceptance_questions:
  - "系统 Role、Deployed Unit 和现场健康分别回答什么？"
  - "异构运行时怎样映射到同一 Role/Skill/Tool 图？"
  - "部署记录怎样归属到 owner Role 并保持同步？"
  - "健康检查怎样避免请求路径上的重探针和假绿色？"
  - "运维工具可以访问哪些边界，又不能拥有哪些业务规则？"
---

# 运维架构

术语索引：[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、[Deployed Unit](../glossary.md#deployed-unit)、[Runtime Provider](../glossary.md#runtime-provider)、[Telemetry](../glossary.md#telemetry)、[Runner](../glossary.md#runner)、[Domain](../glossary.md#domain)、[Host](../glossary.md#host)、[Hand](../glossary.md#hand)。

运维不是另一套 ontology。Hermes、Runner、External、Storage、Infra、Distribution、Cockpit 和
Operations 都是 OC App 中的普通 Contexture Role；稳定子责任继续建 child Role，工作方法建 Skill，
查询或改变世界的接口建 Tool。容器、连接、进程和任务实例只是 Tool 返回的数据，不进入 Disclosure。

## 1. 两层事实

Contexture 图表达稳定责任：`hermes/scheduling`、`runner/durable-flow`、
`external/gateway/agentgateway`、`infra/connectivity` 等。Operations 的 Deployed Unit 目录表达物理实例：
它保留 `infra://` 兼容 ref，并以 `owner_ref` 指向负责该实例的 Role。`operations/deployment/validate-registry`
会校验所有 owner_ref 都解析到当前编译图中的 Role，因此声明不能静默脱离架构。

Infra 仅拥有 Machine 身份和共享物理底座。Runtime Provider 拥有 Host/Harness/Session 现场真相；存量
`hand://` 文件只是旧 placement 引用的兼容输入。外部 runtime 的稳定边界由各自 `runtime.yaml` 直接编译成
External child Role，不再以通用 Component 类型重复建模。

## 2. 操作面

`ops/deploy` 负责可重复部署，`ops/observe` 负责只读诊断，`ops/migrations` 只放有明确删除条件的一次性
数据/路径变换。各 owner Role 的 `status` Tool 从 Operations 目录中只查询自身及 child Role 的部署单元。
健康、连接、队列等领域状态应由责任自己的 Tool 返回；Doctor 回执是这些 Tool 当前复用的适配数据，
不在请求路径执行重探针，也不会把“没有回执”解释为健康。

修复命令与探针分离：Doctor 默认观察并输出证据，不在检查失败时悄悄改变现场。
Contexture 自身的调用次数、错误次数和最后使用时间由 Runtime Telemetry 自动记录，可从
`operations/telemetry/node-usage` 查询；它不代表系统健康。

`/brain` 打开 `architecture/brain` Skill。Agent 不知道责任时先 `architecture/search`，再用
`architecture/inspect` 确认 owner、成员和依赖；随后进入 owner Role，并在需要现场证据时调用该 Role 的
status Tool。Brain 是平级 Agent 的只读定向方法，不是常驻 master，也不保存静态系统清单。

## 3. 安全纪律

运维脚本显式解析目标和配置，危险操作先做只读定位；凭据来自环境或受管 secret，不写入仓；业务写
通过 OC App 合同，不能直接改 owner 表。`tools` 属于开发生命周期，生产 Host/Worker 不依赖它。

## 4. 代码锚点

- `oc_app/modules/operations/adapters/declaration_data/core/deployed_units.yaml:1`
- `oc_app/modules/operations/adapters/declarations.py:1`
- `oc_app/capabilities/architecture/role.py:1`
- `ops/capability_interface.py:1`
- `ops/compose/stack.yml:1`
- `ops/deploy/up.sh:1`
- `ops/observe/doctor.py:1`
- `ops/migrations/infra-to-ops-host-paths.sh:1`
