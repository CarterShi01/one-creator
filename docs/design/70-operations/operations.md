---
doc: design
title: "运维架构"
status: current
summary: "运维目录和部署事实保持内部投影；独立 Architecture 只读取显式设计声明，不把现场或目录变成产品 Role。"
canon: operations
last_reconciled: "2026-08-29"
owns: [operations]
acceptance_questions:
  - "产品责任、Deployed Unit 和现场健康分别回答什么？"
  - "为什么运维目录不再映射为 Role？"
  - "部署记录在架构抽象重建前怎样保持为内部事实？"
  - "健康检查怎样避免请求路径上的重探针和假绿色？"
  - "运维工具可以访问哪些边界，又不能拥有哪些业务规则？"
---

# 运维架构

术语索引：[canon](../glossary.md#canon)、[Contexture](../glossary.md#contexture)、[Role](../glossary.md#role)、[Capability](../glossary.md#capability)、[Hand](../glossary.md#hand)、[authority](../glossary.md#authority)、[Deployed Unit](../glossary.md#deployed-unit)、[Runtime Provider](../glossary.md#runtime-provider)、[Telemetry](../glossary.md#telemetry)、[Runner](../glossary.md#runner)、[Host](../glossary.md#host)。

运维不是产品责任 ontology。`hands/`、`hermes/` 与 `substrate/` 是明确的产品/底座 owner；`storage/`、
`distribution/`、`cockpit/` 与 `ops/` 是 custody、交付、界面或环境结构。目录不会自动成为 Contexture
Role；OC App 只为稳定的人/Agent 抽象提供 Capability，容器、连接、进程和任务实例不进入 Disclosure。

## 1. 产品责任与物理事实

Contexture 图只表达已稳定的产品责任。Operations 的 Deployed Unit 目录表达物理实例，保留
`deployed-unit://core/` ref 和 lifecycle `owner_ref`。这些 ref 不解析成 Role，因为物理拓扑不能污染产品
模型。compose 单元从 owner-local fragment 确定性生成，再投影到 Operations；手写 `ops` 总表不是 authority。

OC App 的 Infrastructure Capability 只公开 Machine 身份和 assurance；canonical catalog 位于
`substrate/machines`。Omnigent 等 Hands Provider 拥有 Host/Harness/Session 现场真相；各 owner 的
`runtime.yaml` 不直接编译成 child Role。

## 2. 操作面

`ops/environments` 选择 owner fragments，`ops/generate_runtime.py` 确定性生成 stack、Deployed Unit、probe
plan 与 secret refs；`ops/deploy` 负责应用，`ops/observe` 负责只读诊断，`tools/migration` 只放有明确删除
条件的一次性 authority cutover。Operations Module 仅供内部 HTTP/诊断投影使用，不暴露同名 Role 或通用 status Tool。
健康、连接、队列等状态由 Doctor、专业监控或具体 provider 接口读取；请求路径不执行重探针，也不会把
“没有回执”解释为健康。

修复命令与探针分离：Doctor 默认观察并输出证据，不在检查失败时悄悄改变现场。Contexture 可以记录
最小 Runtime Telemetry，但当前不通过 Operations Role 对外披露，它也不代表系统健康。

Architecture/Brain 已作为独立只披露服务恢复，但没有 `architecture/search`、`architecture/inspect` 或
运行诊断 Tool。Operations 只向 release-time differential gate 提供显式部署声明；Architecture 进程不读取
live health，不依赖 Runtime readiness，失败或下线也不影响 `:8932` 业务面。

## 3. 安全纪律

运维脚本显式解析目标和配置，危险操作先做只读定位；凭据来自环境或受管 secret，不写入仓；业务写
通过 OC App 合同，不能直接改 owner 表。`tools` 属于开发生命周期，生产 Host/Worker 不依赖它。

## 4. 代码锚点

- `tools/architecture/contracts/system/owners.yaml:1`
- `ops/environments/core.yaml:1`
- `ops/generate_runtime.py:1`
- `oc_app/modules/operations/adapters/declarations.py:1`
- `ops/compose/stack.yml:1`
- `ops/deploy/up.sh:1`
- `ops/observe/doctor.py:1`
- `tools/migration/hands_execution_authority.py:1`
